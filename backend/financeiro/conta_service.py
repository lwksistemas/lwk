"""Cadastro de contas e carteiras. O saldo inicial compõe o saldo da conta e não vira receita."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db.models import ProtectedError, Q

from .instituicoes import POR_CODIGO
from .models import AuditoriaConta, Conta, Lancamento
from .painel_service import dinheiro, entra_no_disponivel, saldo_calculado, totais_contas, _partes

TIPOS_CADASTRO = ("corrente", "poupanca", "digital", "carteira", "investimento", "outros")
ROTULOS = dict(Conta.TIPOS)
CORES = ("#0B1F3A", "#16A34A", "#0E7490", "#7C3AED")
ICONES = ("banco", "carteira", "poupanca", "investimento")
CAMPOS_SENSIVEIS = ("saldo_inicial", "data_saldo", "tipo", "considerar_disponivel")


class ContaInvalida(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


class ContaProtegida(Exception):
    pass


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


def vinculos(conta: Conta) -> int:
    return Lancamento.objects.filter(Q(conta=conta) | Q(conta_destino=conta)).count()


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
    return _partes(lancamentos, {conta.id: conta.data_saldo for conta in contas})


def apresentar(conta: Conta, saldo: Decimal, movimentos: int, auditoria: list | None = None) -> dict:
    return {
        "id": conta.id,
        "nome": conta.nome,
        "tipo": conta.tipo,
        "tipo_rotulo": ROTULOS.get(conta.tipo, conta.tipo),
        "instituicao": conta.instituicao,
        "instituicao_codigo": conta.instituicao_codigo,
        "titular": conta.titular,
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
        "pode_excluir": movimentos == 0,
        "no_disponivel": entra_no_disponivel(_dict_conta(conta)),
        "auditoria": auditoria or [],
    }


def listar() -> dict:
    contas = list(Conta.objects.exclude(tipo=Conta.CARTAO))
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
    conta = Conta.objects.create(**limpo)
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


def excluir(conta: Conta, usuario_id: int | None):
    if vinculos(conta):
        raise ContaProtegida()
    nome = conta.nome
    antes = _foto(conta)
    try:
        conta.delete()
    except ProtectedError:
        raise ContaProtegida() from None
    _registrar(None, nome, "excluida", antes, {}, usuario_id)


def extrato(conta: Conta) -> dict:
    entradas, saidas = _saldos()
    saldo = saldo_calculado(_dict_conta(conta), entradas, saidas)
    itens = []
    consulta = Lancamento.objects.filter(Q(conta=conta) | Q(conta_destino=conta)).order_by("data_vencimento", "id")
    for item in consulta:
        if item.tipo == "transferencia" and item.conta_destino_id == conta.id and item.conta_id != conta.id:
            sentido = "entrada"
        elif item.tipo == "receita":
            sentido = "entrada"
        else:
            sentido = "saida"
        itens.append({
            "id": item.id,
            "data": (item.data_pagamento or item.data_vencimento).isoformat(),
            "descricao": item.descricao,
            "tipo": item.tipo,
            "status": item.status,
            "sentido": sentido,
            "valor": f"{dinheiro(item.valor_pago or item.valor):f}",
            "entra_no_saldo": item.status == "realizado" and item.data_pagamento is not None and (
                conta.data_saldo is None or item.data_pagamento >= conta.data_saldo
            ),
        })
    return {
        "conta_id": conta.id,
        "saldo_inicial": f"{dinheiro(conta.saldo_inicial):f}",
        "data_saldo": conta.data_saldo.isoformat() if conta.data_saldo else "",
        "saldo_atual": f"{dinheiro(saldo):f}",
        "mensagem": "O extrato reúne as movimentações desta conta. Novos lançamentos passam a aparecer quando o módulo de lançamentos estiver em uso.",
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
