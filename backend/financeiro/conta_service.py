"""Cadastro de contas e carteiras. O saldo inicial compõe o saldo da conta e não vira receita."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import ProtectedError, Q

from .instituicoes import POR_CODIGO
from .models import AuditoriaConta, Baixa, Cartao, Conta, Lancamento, Serie
from .painel_service import dinheiro, entra_no_disponivel, saldo_calculado, totais_contas, _partes
from .visao_service import filtrar_contas, ler_responsavel, rotulo_responsavel

TIPOS_CADASTRO = ("corrente", "poupanca", "digital", "carteira", "investimento", "outros")
ROTULOS = dict(Conta.TIPOS)
CORES = ("#0B1F3A", "#16A34A", "#0E7490", "#7C3AED")
ICONES = ("banco", "carteira", "poupanca", "investimento")
CAMPOS_SENSIVEIS = ("saldo_inicial", "data_saldo", "tipo", "considerar_disponivel")


class ContaInvalida(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


class ContaProtegida(Exception):
    def __init__(self, mensagem: str = ""):
        self.mensagem = mensagem or "Esta conta tem pagamento ou recebimento realizado. Inative para preservar o histórico."


class AjustePendente(Exception):
    pass


def _texto(valor, limite: int) -> str:
    return str(valor or "").strip()[:limite]


def _decimal(valor) -> Decimal:
    if isinstance(valor, str):
        bruto = valor.strip().replace(" ", "")
        if "," in bruto:
            bruto = bruto.replace(".", "").replace(",", ".")
        valor = bruto
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        raise ContaInvalida({"saldo_inicial": "Informe um valor válido."}) from None
    numero = numero.quantize(Decimal("0.01"))
    if numero.copy_abs() >= Decimal("1000000000000"):
        raise ContaInvalida({"saldo_inicial": "O valor ultrapassa o limite da conta."})
    return numero


def _data(valor, hoje: date) -> date:
    if isinstance(valor, date):
        dia = valor
    else:
        texto = str(valor or "").strip()[:10]
        try:
            dia = datetime.strptime(texto, "%Y-%m-%d").date()
        except ValueError:
            raise ContaInvalida({"data_saldo": "Informe a data de referência."}) from None
    if dia > hoje:
        raise ContaInvalida({"data_saldo": "A data de referência não pode ser futura."})
    return dia


def ler_conta(dados: dict, hoje: date) -> dict:
    erros = {}
    nome = _texto(dados.get("nome"), 120)
    if not nome:
        erros["nome"] = "Informe o nome da conta."
    tipo = _texto(dados.get("tipo"), 20) or Conta.CORRENTE
    if tipo not in TIPOS_CADASTRO:
        erros["tipo"] = "Escolha um tipo de conta."
    codigo = _texto(dados.get("instituicao_codigo"), 40)
    instituicao = _texto(dados.get("instituicao"), 120)
    agencia = _texto(dados.get("agencia"), 15)
    numero = _texto(dados.get("numero"), 20)
    if tipo == "carteira":
        agencia = ""
        numero = ""
        instituicao = ""
        codigo = ""
    elif codigo and codigo not in POR_CODIGO:
        erros["instituicao_codigo"] = "Escolha uma instituição da lista ou Outros."
    elif codigo and codigo != "outros":
        instituicao = POR_CODIGO[codigo]["nome"]
    elif not instituicao:
        erros["instituicao"] = "Informe a instituição ou escolha Outros."
    cor = _texto(dados.get("cor"), 7).upper() or "#0B1F3A"
    if cor not in CORES:
        erros["cor"] = "Escolha uma das cores de identificação."
    icone = _texto(dados.get("icone"), 20) or "banco"
    if icone not in ICONES:
        erros["icone"] = "Escolha um ícone de identificação."
    try:
        saldo = _decimal(dados.get("saldo_inicial", "0"))
    except ContaInvalida as exc:
        erros.update(exc.erros)
        saldo = Decimal("0.00")
    try:
        referencia = _data(dados.get("data_saldo") or hoje.isoformat(), hoje)
    except ContaInvalida as exc:
        erros.update(exc.erros)
        referencia = hoje
    if erros:
        raise ContaInvalida(erros)
    considerar = bool(dados.get("considerar_disponivel", True))
    if tipo == "investimento":
        considerar = False
    return {
        "nome": nome,
        "tipo": tipo,
        "instituicao_codigo": codigo,
        "instituicao": instituicao,
        "titular": _texto(dados.get("titular"), 120),
        "agencia": agencia,
        "numero": numero,
        "saldo_inicial": saldo,
        "data_saldo": referencia,
        "cor": cor,
        "icone": icone,
        "considerar_disponivel": considerar,
        "observacoes": _texto(dados.get("observacoes"), 500),
        "ativa": bool(dados.get("ativa", True)),
    }


def _foto(conta: Conta) -> dict:
    return {
        "nome": conta.nome,
        "tipo": conta.tipo,
        "instituicao": conta.instituicao,
        "instituicao_codigo": conta.instituicao_codigo,
        "titular": conta.titular,
        "responsavel_usuario_id": conta.responsavel_usuario_id,
        "compartilhada": conta.compartilhada,
        "agencia": conta.agencia,
        "numero": conta.numero,
        "saldo_inicial": f"{dinheiro(conta.saldo_inicial):f}",
        "data_saldo": conta.data_saldo.isoformat() if conta.data_saldo else "",
        "cor": conta.cor,
        "icone": conta.icone,
        "considerar_disponivel": conta.considerar_disponivel,
        "observacoes": conta.observacoes,
        "ativa": conta.ativa,
    }


def _registrar(conta: Conta | None, nome: str, acao: str, antes: dict, depois: dict, usuario_id: int | None):
    AuditoriaConta.objects.create(
        conta=conta,
        conta_nome=nome[:120],
        acao=acao,
        antes=antes,
        depois=depois,
        usuario_id=usuario_id,
    )


def _banco_da_loja() -> str:
    from tenants.middleware import get_current_tenant_db

    return get_current_tenant_db() or "default"


def vinculos(conta: Conta) -> int:
    return Lancamento.objects.filter(Q(conta=conta) | Q(conta_destino=conta)).count()


def _lancamentos_da(conta: Conta):
    return Lancamento.objects.filter(Q(conta=conta) | Q(conta_destino=conta))


def historico_realizado(conta: Conta) -> bool:
    if Baixa.objects.filter(conta=conta).exists():
        return True
    return _lancamentos_da(conta).filter(Q(status=Lancamento.REALIZADO) | Q(valor_pago__gt=0)).exists()


def _planejados(conta: Conta) -> tuple[int, int]:
    lancamentos = _lancamentos_da(conta).exclude(status=Lancamento.REALIZADO).filter(valor_pago=0).count()
    series = Serie.objects.filter(conta=conta).count()
    return lancamentos, series


def contas_substitutas(conta: Conta) -> list[dict]:
    return [
        {"id": item.id, "nome": item.nome}
        for item in Conta.objects.exclude(tipo=Conta.CARTAO).exclude(pk=conta.pk).filter(ativa=True).order_by("nome", "id")
    ]


def situacao_exclusao(conta: Conta) -> dict:
    lancamentos, series = _planejados(conta)
    substitutas = contas_substitutas(conta)
    motivo = ""
    if Cartao.objects.filter(conta_pagamento=conta).exists():
        motivo = "Esta conta paga um cartão. Troque a conta do cartão ou inative para preservar o histórico."
    elif historico_realizado(conta):
        motivo = "Esta conta tem pagamento ou recebimento realizado. Inative para preservar o histórico."
    elif series and not substitutas:
        motivo = "Cadastre a conta correta antes de excluir. As recorrências precisam de uma conta."
    return {
        "pode_excluir": motivo == "",
        "motivo_bloqueio": motivo,
        "exige_substituta": motivo == "" and (lancamentos > 0 or series > 0) and bool(substitutas),
        "lancamentos_planejados": lancamentos,
        "series": series,
        "contas_substitutas": substitutas,
    }


def _dict_conta(conta: Conta) -> dict:
    return {
        "id": conta.id,
        "nome": conta.nome,
        "instituicao": conta.instituicao,
        "tipo": conta.tipo,
        "saldo_inicial": conta.saldo_inicial,
        "data_saldo": conta.data_saldo,
        "ativa": conta.ativa,
        "considerar_disponivel": conta.considerar_disponivel,
    }


def _saldos() -> tuple[dict[int, Decimal], dict[int, Decimal]]:
    contas = list(Conta.objects.all())
    from financeiro.views import _lancamentos_painel

    return _partes(_lancamentos_painel(), {conta.id: conta.data_saldo for conta in contas})


def apresentar(conta: Conta, saldo: Decimal, movimentos: int, auditoria: list | None = None) -> dict:
    exclusao = situacao_exclusao(conta)
    return {
        "id": conta.id,
        "nome": conta.nome,
        "tipo": conta.tipo,
        "tipo_rotulo": ROTULOS.get(conta.tipo, conta.tipo),
        "instituicao": conta.instituicao,
        "instituicao_codigo": conta.instituicao_codigo,
        "titular": conta.titular,
        "responsavel_usuario_id": conta.responsavel_usuario_id,
        "compartilhada": conta.compartilhada,
        "responsavel": rotulo_responsavel(conta.responsavel_usuario_id, conta.compartilhada),
        "agencia": conta.agencia,
        "numero": conta.numero,
        "saldo_inicial": f"{dinheiro(conta.saldo_inicial):f}",
        "data_saldo": conta.data_saldo.isoformat() if conta.data_saldo else "",
        "cor": conta.cor,
        "icone": conta.icone,
        "considerar_disponivel": conta.considerar_disponivel and conta.tipo != "investimento",
        "observacoes": conta.observacoes,
        "ativa": conta.ativa,
        "saldo_atual": f"{dinheiro(saldo):f}",
        "movimentos": movimentos,
        "pode_excluir": exclusao["pode_excluir"],
        "motivo_bloqueio": exclusao["motivo_bloqueio"],
        "exige_substituta": exclusao["exige_substituta"],
        "lancamentos_planejados": exclusao["lancamentos_planejados"],
        "series": exclusao["series"],
        "contas_substitutas": exclusao["contas_substitutas"],
        "no_disponivel": entra_no_disponivel(_dict_conta(conta)),
        "auditoria": auditoria or [],
    }


def listar(visao=None) -> dict:
    contas = filtrar_contas(Conta.objects.exclude(tipo=Conta.CARTAO), visao)
    ids = [conta.id for conta in contas]
    entradas, saidas = _saldos()
    origem = {}
    for item in Lancamento.objects.filter(conta_id__in=ids).values_list("conta_id", flat=True):
        origem[item] = origem.get(item, 0) + 1
    destino = {}
    for item in Lancamento.objects.filter(conta_destino_id__in=ids).values_list("conta_destino_id", flat=True):
        destino[item] = destino.get(item, 0) + 1
    linhas = []
    for conta in contas:
        movimentos = origem.get(conta.id, 0) + destino.get(conta.id, 0)
        saldo = saldo_calculado(_dict_conta(conta), entradas, saidas)
        linhas.append(apresentar(conta, saldo, movimentos))
    linhas.sort(key=lambda item: (not item["ativa"], item["nome"].lower()))
    brutos = [_dict_conta(conta) for conta in contas]
    lancamentos = [
        {
            "tipo": item.tipo,
            "status": item.status,
            "valor": item.valor,
            "valor_pago": item.valor_pago,
            "pagamento": item.data_pagamento,
            "conta_id": item.conta_id,
            "conta_destino_id": item.conta_destino_id,
        }
        for item in Lancamento.objects.all()
    ]
    totais = totais_contas(brutos, lancamentos)
    return {
        "saldo_disponivel": f"{dinheiro(totais['disponivel']):f}",
        "contas_ativas": totais["ativas"],
        "saldo_investimentos": f"{dinheiro(totais['investimentos']):f}",
        "patrimonio": f"{dinheiro(totais['patrimonio']):f}",
        "contas": linhas,
    }


def criar(dados: dict, hoje: date, usuario_id: int | None) -> Conta:
    limpo = ler_conta(dados, hoje)
    responsavel_id, compartilhada = ler_responsavel(dados, usuario_id)
    conta = Conta.objects.create(**limpo, responsavel_usuario_id=responsavel_id, compartilhada=compartilhada)
    _registrar(conta, conta.nome, "criada", {}, _foto(conta), usuario_id)
    return conta


def _exige_confirmacao(conta: Conta, limpo: dict, movimentos: int, confirmar: bool):
    if movimentos <= 0:
        return
    atual = _foto(conta)
    novo = {**atual, "saldo_inicial": f"{limpo['saldo_inicial']:f}", "data_saldo": limpo["data_saldo"].isoformat()}
    novo["tipo"] = limpo["tipo"]
    novo["considerar_disponivel"] = limpo["considerar_disponivel"]
    mudou = any(atual.get(campo) != novo.get(campo) for campo in CAMPOS_SENSIVEIS)
    if mudou and not confirmar:
        raise AjustePendente()


def atualizar(conta: Conta, dados: dict, hoje: date, usuario_id: int | None) -> Conta:
    limpo = ler_conta(dados, hoje)
    movimentos = vinculos(conta)
    _exige_confirmacao(conta, limpo, movimentos, bool(dados.get("confirmar_ajuste")))
    antes = _foto(conta)
    for campo, valor in limpo.items():
        setattr(conta, campo, valor)
    if "responsavel_usuario_id" in dados or "compartilhada" in dados or "responsavel" in dados:
        conta.responsavel_usuario_id, conta.compartilhada = ler_responsavel(
            dados, usuario_id, conta.responsavel_usuario_id, conta.compartilhada,
        )
    conta.save()
    depois = _foto(conta)
    if antes != depois:
        acao = "saldo_inicial" if any(antes.get(campo) != depois.get(campo) for campo in ("saldo_inicial", "data_saldo")) else "editada"
        _registrar(conta, conta.nome, acao, antes, depois, usuario_id)
    return conta


def situacao(conta: Conta, ativa: bool, usuario_id: int | None) -> Conta:
    if conta.ativa == ativa:
        return conta
    antes = _foto(conta)
    conta.ativa = ativa
    conta.save(update_fields=["ativa"])
    _registrar(conta, conta.nome, "reativada" if ativa else "inativada", antes, _foto(conta), usuario_id)
    return conta


def _substituta(conta: Conta, conta_substituta_id) -> Conta | None:
    if conta_substituta_id in (None, ""):
        return None
    try:
        substituta_id = int(conta_substituta_id)
    except (TypeError, ValueError):
        raise ContaInvalida({"conta_substituta_id": "Escolha a conta que recebe os lançamentos."}) from None
    substituta = Conta.objects.exclude(tipo=Conta.CARTAO).filter(pk=substituta_id, ativa=True).first()
    if substituta is None or substituta.id == conta.id:
        raise ContaInvalida({"conta_substituta_id": "Escolha outra conta ativa desta loja."})
    return substituta


def _mover_planejados(conta: Conta, substituta: Conta | None):
    destino_id = substituta.id if substituta is not None else None
    Lancamento.objects.filter(conta=conta).exclude(status=Lancamento.REALIZADO).filter(valor_pago=0).update(conta_id=destino_id)
    Lancamento.objects.filter(conta_destino=conta).exclude(status=Lancamento.REALIZADO).filter(valor_pago=0).update(conta_destino_id=destino_id)
    if substituta is not None:
        Serie.objects.filter(conta=conta).update(conta=substituta)


def excluir(conta: Conta, usuario_id: int | None, conta_substituta_id=None):
    situacao_atual = situacao_exclusao(conta)
    if not situacao_atual["pode_excluir"]:
        raise ContaProtegida(situacao_atual["motivo_bloqueio"])
    substituta = _substituta(conta, conta_substituta_id)
    if situacao_atual["exige_substituta"] and substituta is None:
        raise ContaInvalida({"conta_substituta_id": "Escolha a conta que recebe os lançamentos previstos."})
    if situacao_atual["series"] and substituta is None:
        raise ContaProtegida("Cadastre a conta correta antes de excluir. As recorrências precisam de uma conta.")
    nome = conta.nome
    antes = _foto(conta)
    try:
        with transaction.atomic(using=_banco_da_loja()):
            _mover_planejados(conta, substituta)
            conta.delete()
    except ProtectedError:
        raise ContaProtegida() from None
    depois = {"conta_substituta_id": substituta.id} if substituta is not None else {}
    _registrar(None, nome, "excluida", antes, depois, usuario_id)


def _dia(valor) -> date | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def _dia_local(quando: datetime | None) -> date | None:
    if quando is None:
        return None
    from django.utils import timezone

    if timezone.is_aware(quando):
        return timezone.localtime(quando).date()
    return quando.date()


def _conta_no_lancamento(item: Lancamento, conta_id: int) -> bool:
    return item.conta_id == conta_id or item.conta_destino_id == conta_id


def _sentido_liquidacao(item: Lancamento, conta_id: int) -> str:
    if item.tipo == "transferencia" and item.conta_destino_id == conta_id and item.conta_id != conta_id:
        return "entrada"
    if item.tipo == "receita":
        return "entrada"
    return "saida"


def _natureza_liquidacao(item: Lancamento) -> str:
    if item.tipo == "transferencia":
        return "transferencia"
    if item.tipo == "receita":
        return "recebimento"
    return "pagamento"


def _oposto(sentido: str) -> str:
    return "saida" if sentido == "entrada" else "entrada"


def _linha_extrato(chave: str, item: Lancamento, dia: date, natureza: str, sentido: str, valor, entra: bool, ordem: int, baixa_id: int | None = None, parcial: bool = False) -> dict:
    descricao = item.descricao if natureza != "estorno" else f"Estorno · {item.descricao}"
    return {
        "id": item.id,
        "numero": item.id,
        "chave": chave,
        "baixa_id": baixa_id,
        "parcial": parcial,
        "data": dia.isoformat(),
        "descricao": descricao,
        "tipo": item.tipo,
        "natureza": natureza,
        "status": "estornado" if natureza == "estorno" else "realizado",
        "sentido": sentido,
        "valor": f"{dinheiro(valor):f}",
        "entra_no_saldo": entra,
        "ordem": ordem,
        "_valor": dinheiro(valor),
    }


def _liquidacoes_sem_baixa(item: Lancamento) -> list[tuple[int, date, Decimal]]:
    """Pagamentos antigos, gravados no lançamento antes de existir a baixa."""
    achadas = []
    for aud in item.auditorias.all().order_by("id"):
        antes = aud.antes or {}
        depois = aud.depois or {}
        if antes.get("status") == "realizado" or depois.get("status") != "realizado":
            continue
        dia = _dia(depois.get("data_pagamento"))
        if dia is None:
            continue
        achadas.append((aud.id, dia, dinheiro(depois.get("valor_pago") or depois.get("valor") or item.valor)))
    if achadas:
        return achadas
    if item.status == "realizado" and item.data_pagamento:
        return [(0, item.data_pagamento, dinheiro(item.valor_pago or item.valor))]
    return []


def _data_reversao(item: Lancamento, baixa) -> date:
    """A data escolhida no estorno integral prevalece. A baixa avulsa usa o dia em que foi estornada."""
    escolhidas = [
        estorno.data_efetiva
        for estorno in item.estornos.all()
        if estorno.motivo == baixa.motivo_estorno and estorno.data_efetiva != baixa.data_efetiva
    ]
    if len(escolhidas) == 1:
        return escolhidas[0]
    return _dia_local(baixa.estornado_em) or baixa.data_efetiva


def _linhas_da_conta(item: Lancamento, conta: Conta) -> list[dict]:
    from financeiro.painel_service import _afeta_saldo

    referencia = conta.data_saldo
    if item.tipo != "transferencia":
        baixas = [baixa for baixa in item.baixas.all() if baixa.conta_id == conta.id]
        if baixas:
            linhas = []
            sentido = _sentido_liquidacao(item, conta.id)
            natureza = _natureza_liquidacao(item)
            for baixa in baixas:
                entra = _afeta_saldo(baixa.data_efetiva, referencia)
                parcial = dinheiro(baixa.valor) < dinheiro(item.valor)
                linhas.append(_linha_extrato(
                    f"baixa-{baixa.id}", item, baixa.data_efetiva, natureza, sentido, baixa.valor, entra, 0,
                    baixa.id, parcial,
                ))
                if baixa.estornada:
                    linhas.append(_linha_extrato(
                        f"estorno-baixa-{baixa.id}", item, _data_reversao(item, baixa), "estorno",
                        _oposto(sentido), baixa.valor, entra, 1, baixa.id, parcial,
                    ))
            return linhas
    if not _conta_no_lancamento(item, conta.id):
        return []
    linhas = []
    sentido = _sentido_liquidacao(item, conta.id)
    for chave, dia, valor in _liquidacoes_sem_baixa(item):
        linhas.append(_linha_extrato(
            f"liquidacao-{item.id}-{chave}", item, dia, _natureza_liquidacao(item), sentido, valor,
            _afeta_saldo(dia, referencia), 0,
        ))
    for estorno in item.estornos.all():
        if conta.id == item.conta_id:
            efeito = dinheiro(estorno.efeito_origem)
        elif conta.id == item.conta_destino_id:
            efeito = dinheiro(estorno.efeito_destino)
        else:
            continue
        if efeito == 0 and not linhas:
            continue
        valor = abs(efeito) if efeito != 0 else dinheiro(item.valor)
        if efeito > 0:
            sentido_estorno = "entrada"
        elif efeito < 0:
            sentido_estorno = "saida"
        else:
            sentido_estorno = _oposto(sentido)
        linhas.append(_linha_extrato(
            f"estorno-{estorno.id}", item, estorno.data_efetiva, "estorno", sentido_estorno, valor, efeito != 0, 1,
        ))
    return linhas


def extrato(conta: Conta, inicio: date | None = None, fim: date | None = None) -> dict:
    entradas, saidas = _saldos()
    saldo = saldo_calculado(_dict_conta(conta), entradas, saidas)
    bruto = []
    consulta = (
        Lancamento.objects.filter(Q(conta=conta) | Q(conta_destino=conta))
        .prefetch_related("baixas", "estornos", "auditorias")
    )
    for item in consulta:
        bruto.extend(_linhas_da_conta(item, conta))
    bruto.sort(key=lambda linha: (linha["data"], linha["ordem"], linha["chave"]))
    corrido = dinheiro(conta.saldo_inicial)
    abertura = corrido
    itens = []
    for linha in bruto:
        dia = date.fromisoformat(linha["data"])
        if inicio and dia < inicio:
            if linha["entra_no_saldo"]:
                corrido += linha["_valor"] if linha["sentido"] == "entrada" else -linha["_valor"]
            abertura = corrido
            continue
        if fim and dia > fim:
            continue
        if linha["entra_no_saldo"]:
            corrido += linha["_valor"] if linha["sentido"] == "entrada" else -linha["_valor"]
        linha["saldo"] = f"{corrido:f}"
        linha.pop("_valor")
        linha.pop("ordem")
        itens.append(linha)
    fechamento = dinheiro(itens[-1]["saldo"]) if itens else abertura
    entradas = sum((dinheiro(item["valor"]) for item in itens if item["entra_no_saldo"] and item["sentido"] == "entrada"), dinheiro(0))
    saidas = sum((dinheiro(item["valor"]) for item in itens if item["entra_no_saldo"] and item["sentido"] == "saida"), dinheiro(0))
    return {
        "conta_id": conta.id,
        "saldo_inicial": f"{dinheiro(conta.saldo_inicial):f}",
        "data_saldo": conta.data_saldo.isoformat() if conta.data_saldo else "",
        "saldo_atual": f"{dinheiro(saldo):f}",
        "inicio": inicio.isoformat() if inicio else "",
        "fim": fim.isoformat() if fim else "",
        "saldo_periodo_inicial": f"{abertura:f}",
        "saldo_periodo_final": f"{fechamento:f}",
        "total_entradas": f"{entradas:f}",
        "total_saidas": f"{saidas:f}",
        "mensagem": "Cada pagamento, recebimento, transferência ou estorno realizado aparece como uma movimentação. O saldo inicial não é receita.",
        "itens": itens,
    }


def historico(conta: Conta) -> list[dict]:
    from django.contrib.auth.models import User

    registros = list(conta.auditorias.all()[:12])
    ids = {item.usuario_id for item in registros if item.usuario_id}
    nomes = {}
    if ids:
        nomes = {
            usuario.id: (usuario.get_full_name() or usuario.username)
            for usuario in User.objects.using("default").filter(id__in=ids)
        }
    return [
        {
            "acao": item.acao,
            "quando": item.criado_em.isoformat(),
            "usuario": nomes.get(item.usuario_id, ""),
            "antes": item.antes,
            "depois": item.depois,
        }
        for item in registros
    ]
