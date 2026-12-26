"""Compras no cartão. A despesa nasce uma vez; o saldo bancário só muda no pagamento da fatura."""
from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal, ROUND_DOWN

from django.db import IntegrityError

from financeiro.cartao_service import _grupo, ciclo_aberto
from financeiro.lancamento_service import (
    LancamentoInvalido,
    _anexar,
    _atomico,
    _classificacao,
    _data,
    _valor,
)
from financeiro.models import (
    AuditoriaCompra,
    AuditoriaLancamento,
    Cartao,
    CompraCartao,
    CompraRecorrente,
    FaturaCartao,
    Lancamento,
    ParcelaCompra,
)
from financeiro.painel_service import dinheiro

TIPOS = dict(CompraCartao.TIPOS)
ORIGENS = dict(CompraCartao.ORIGENS)


class CompraInvalida(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


class CompraProtegida(Exception):
    def __init__(self, detalhe: dict, codigo: int = 409):
        self.detalhe = detalhe
        self.codigo = codigo


def _texto(valor, limite: int) -> str:
    return " ".join(str(valor or "").split())[:limite]


def _competencia(valor, campo: str) -> date:
    texto = str(valor or "").strip()
    if len(texto) == 7 and texto[2] == "/":
        texto = f"{texto[3:]}-{texto[:2]}-01"
    elif len(texto) == 7:
        texto = f"{texto}-01"
    try:
        dia = date.fromisoformat(texto[:10])
    except ValueError as exc:
        raise CompraInvalida({campo: "Informe a competência em MM/AAAA."}) from exc
    return dia.replace(day=1)


def _cartao_cobranca(cartao: Cartao) -> Cartao:
    if cartao.principal_id:
        try:
            return cartao.principal or cartao
        except Cartao.DoesNotExist:
            return cartao
    return cartao


def _ciclo_da_competencia(competencia: date, dia_fechamento: int, dia_vencimento: int) -> dict:
    vencimento = date(competencia.year, competencia.month, min(dia_vencimento, calendar.monthrange(competencia.year, competencia.month)[1]))
    if dia_vencimento <= dia_fechamento:
        mes_fechamento = competencia.month - 1 or 12
        ano_fechamento = competencia.year if competencia.month > 1 else competencia.year - 1
    else:
        mes_fechamento = competencia.month
        ano_fechamento = competencia.year
    fechamento = date(ano_fechamento, mes_fechamento, min(dia_fechamento, calendar.monthrange(ano_fechamento, mes_fechamento)[1]))
    return {"fechamento": fechamento, "vencimento": vencimento, "fatura": f"{competencia.month:02d}/{competencia.year}"}


def _somar_mes(origem: date, meses: int = 1) -> date:
    base = origem.month - 1 + meses
    return date(origem.year + base // 12, base % 12 + 1, 1)


def dividir_parcelas(total: Decimal, quantidade: int) -> list[Decimal]:
    if quantidade < 1:
        raise CompraInvalida({"parcelas": "Informe a quantidade de parcelas."})
    base = (total / Decimal(quantidade)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    valores = [base] * quantidade
    valores[-1] = dinheiro(total - base * (quantidade - 1))
    return valores


def _fatura(cartao: Cartao, competencia: date) -> FaturaCartao:
    cobranca = _cartao_cobranca(cartao)
    ciclo = _ciclo_da_competencia(competencia, cobranca.dia_fechamento, cobranca.dia_vencimento)
    fatura, _ = FaturaCartao.objects.get_or_create(
        cartao=cobranca,
        competencia=competencia,
        defaults={"fechamento": ciclo["fechamento"], "vencimento": ciclo["vencimento"], "situacao": FaturaCartao.ABERTA},
    )
    return fatura


def _fatura_editavel(fatura: FaturaCartao):
    if fatura.situacao in {FaturaCartao.FECHADA, FaturaCartao.PAGA, FaturaCartao.PARCIAL}:
        raise CompraProtegida({"detail": "Esta fatura já foi fechada ou paga e não recebe compra automática."})


def _competencia_aberta(cartao: Cartao, competencia: date) -> date:
    """Compra antiga entra na próxima fatura ainda aberta. A fatura fechada permanece intacta."""
    atual = competencia
    cobranca = _cartao_cobranca(cartao)
    for _ in range(24):
        fatura = FaturaCartao.objects.filter(cartao=cobranca, competencia=atual).first()
        if fatura is None or fatura.situacao == FaturaCartao.ABERTA:
            return atual
        atual = _somar_mes(atual)
    raise CompraProtegida({"detail": "Não há fatura aberta para registrar esta compra."})


def sugerir(cartao: Cartao, data_compra: date) -> dict:
    cobranca = _cartao_cobranca(cartao)
    ciclo = ciclo_aberto(data_compra, cobranca.dia_fechamento, cobranca.dia_vencimento)
    competencia = date(ciclo["vencimento"].year, ciclo["vencimento"].month, 1)
    aberta = _competencia_aberta(cartao, competencia)
    ciclo_aberto_fatura = _ciclo_da_competencia(aberta, cobranca.dia_fechamento, cobranca.dia_vencimento)
    return {
        "competencia": aberta.isoformat(),
        "fatura": ciclo_aberto_fatura["fatura"],
        "fechamento": ciclo_aberto_fatura["fechamento"].isoformat(),
        "vencimento": ciclo_aberto_fatura["vencimento"].isoformat(),
        "melhor_dia": ciclo["melhor_dia"].isoformat(),
        "lancamento_atrasado": aberta != competencia,
        "competencia_original": competencia.isoformat(),
    }


def _cartao_grupo(cartao: Cartao) -> Cartao:
    if not cartao.principal_id:
        return cartao
    try:
        return cartao.principal or cartao
    except Cartao.DoesNotExist:
        return cartao


def _ids_grupo(cartao: Cartao) -> list[int]:
    grupo = _cartao_grupo(cartao)
    ids = [grupo.id]
    ids.extend(grupo.vinculados.values_list("id", flat=True))
    return ids


def _utilizado_grupo(cartao: Cartao) -> Decimal:
    total = Decimal("0.00")
    for compra in CompraCartao.objects.filter(cartao_id__in=_ids_grupo(cartao), realizada=True):
        total += dinheiro(compra.valor_total)
    return total


def _utilizado_cartao(cartao: Cartao) -> Decimal:
    total = Decimal("0.00")
    for compra in CompraCartao.objects.filter(cartao=cartao, realizada=True):
        total += dinheiro(compra.valor_total)
    return total


def limites_projetados(cartao: Cartao, valor: Decimal) -> dict:
    grupo = _cartao_grupo(cartao)
    usado_grupo = _utilizado_grupo(cartao)
    usado_cartao = _utilizado_cartao(cartao)
    if cartao.principal_id:
        limite_grupo = dinheiro(grupo.limite)
        disponivel_grupo = limite_grupo - usado_grupo
        teto_proprio = None
        if cartao.sublimite is not None:
            teto_proprio = dinheiro(cartao.sublimite)
        elif cartao.limite_modo == Cartao.INDIVIDUAL:
            teto_proprio = dinheiro(cartao.limite)
        disponivel_proprio = None if teto_proprio is None else teto_proprio - usado_cartao
        disponivel = disponivel_grupo if disponivel_proprio is None else min(disponivel_grupo, disponivel_proprio)
        corpo = {
            "limite_total": f"{limite_grupo:f}",
            "limite_utilizado": f"{usado_cartao:f}",
            "limite_utilizado_grupo": f"{usado_grupo:f}",
            "limite_disponivel": f"{disponivel:f}",
            "limite_disponivel_grupo": f"{disponivel_grupo:f}",
            "limite_apos": f"{(disponivel - valor):f}",
            "sublimite": teto_proprio is not None,
        }
        if teto_proprio is not None:
            corpo.update({
                "sublimite_total": f"{teto_proprio:f}",
                "sublimite_utilizado": f"{usado_cartao:f}",
                "sublimite_disponivel": f"{disponivel_proprio:f}",
            })
        return corpo
    limite = dinheiro(cartao.limite)
    disponivel = limite - usado_grupo
    return {
        "limite_total": f"{limite:f}",
        "limite_utilizado": f"{usado_grupo:f}",
        "limite_disponivel": f"{disponivel:f}",
        "limite_apos": f"{(disponivel - valor):f}",
        "sublimite": False,
    }


def composicao_utilizado(cartao: Cartao, hoje: date) -> dict:
    from financeiro.cartao_service import ciclo_aberto

    ids = [cartao.id] if cartao.principal_id else _ids_grupo(cartao)
    cobranca = _cartao_cobranca(cartao)
    ciclo = ciclo_aberto(hoje, cobranca.dia_fechamento, cobranca.dia_vencimento)
    atual = date(ciclo["vencimento"].year, ciclo["vencimento"].month, 1)
    fatura_atual = futuras = anteriores = Decimal("0.00")
    parcelas = ParcelaCompra.objects.filter(compra__cartao_id__in=ids, compra__realizada=True).select_related("fatura")
    for parcela in parcelas:
        valor = dinheiro(parcela.valor)
        if parcela.fatura.competencia == atual:
            fatura_atual += valor
        elif parcela.fatura.competencia > atual:
            futuras += valor
        else:
            anteriores += valor
    return {
        "fatura_atual": f"{fatura_atual:f}",
        "parcelas_futuras": f"{futuras:f}",
        "faturas_anteriores": f"{anteriores:f}",
        "saldo_inicial": "0.00",
        "base": "O limite utilizado soma as compras realizadas. A fatura atual é só a parcela deste ciclo; o restante fica em parcelas futuras ou faturas anteriores.",
    }


def _ler(dados: dict, hoje: date) -> dict:
    erros = {}
    cartao = Cartao.objects.filter(pk=dados.get("cartao_id") or dados.get("cartao"), ativo=True).select_related("principal").first()
    if cartao is None:
        erros["cartao_id"] = "Escolha um cartão ativo da loja."
    descricao = _texto(dados.get("descricao"), 200)
    if not descricao:
        erros["descricao"] = "Informe a descrição da compra."
    try:
        data_compra = _data(dados.get("data_compra") or dados.get("data") or hoje.isoformat(), "data_compra")
    except LancamentoInvalido as exc:
        erros.update(exc.erros)
        data_compra = hoje
    try:
        data_original = _data(dados.get("data_original") or data_compra.isoformat(), "data_original")
    except LancamentoInvalido as exc:
        erros.update(exc.erros)
        data_original = data_compra
    try:
        valor = dinheiro(_valor(dados.get("valor_total") or dados.get("valor")))
        if valor <= 0:
            erros["valor_total"] = "Informe um valor maior que zero."
    except Exception:
        erros["valor_total"] = "Informe um valor válido."
        valor = Decimal("0.00")
    tipo = _texto(dados.get("tipo_compra") or dados.get("modalidade") or dados.get("tipo"), 20) or CompraCartao.AVISTA
    if tipo in {"despesa", "receita", "transferencia"}:
        tipo = CompraCartao.AVISTA
    if tipo not in TIPOS:
        erros["tipo_compra"] = "Escolha à vista, parcelada ou recorrente."
    parcelas = 1
    if tipo == CompraCartao.PARCELADA:
        try:
            parcelas = int(dados.get("parcelas") or dados.get("quantidade") or 0)
        except (TypeError, ValueError):
            parcelas = 0
        if parcelas < 2:
            erros["parcelas"] = "A compra parcelada precisa de pelo menos duas parcelas."
    origem = _texto(dados.get("origem"), 20) or CompraCartao.MANUAL
    if origem not in ORIGENS:
        erros["origem"] = "A origem da compra é inválida."
    try:
        categoria, sub, nome = _classificacao(
            Lancamento.DESPESA, dados.get("categoria_id"), dados.get("subcategoria_id"),
        )
    except LancamentoInvalido as exc:
        erros.update(exc.erros)
        categoria, sub, nome = None, None, ""
    competencia = None
    if dados.get("competencia") or dados.get("data_competencia"):
        try:
            competencia = _competencia(dados.get("competencia") or dados.get("data_competencia"), "competencia")
        except CompraInvalida as exc:
            erros.update(exc.erros)
    primeira = None
    if dados.get("primeira_fatura") or dados.get("fatura"):
        try:
            primeira = _competencia(dados.get("primeira_fatura") or dados.get("fatura"), "primeira_fatura")
        except CompraInvalida as exc:
            erros.update(exc.erros)
    if erros:
        raise CompraInvalida(erros)
    if competencia is None:
        competencia = data_compra.replace(day=1)
    if primeira is None:
        primeira = date.fromisoformat(sugerir(cartao, data_compra)["competencia"])
    elif not dados.get("importacao"):
        primeira = _competencia_aberta(cartao, primeira)
    return {
        "cartao": cartao,
        "descricao": descricao,
        "estabelecimento": _texto(dados.get("estabelecimento"), 160),
        "data_compra": data_compra,
        "data_original": data_original,
        "competencia": competencia,
        "valor_total": valor,
        "categoria": categoria,
        "subcategoria": sub,
        "categoria_nome": nome,
        "tipo": tipo,
        "parcelas_qtd": parcelas,
        "primeira_fatura": primeira,
        "observacoes": str(dados.get("observacoes") or "")[:2000],
        "origem": origem,
        "identificacao_externa": _texto(dados.get("identificacao_externa") or dados.get("identificador_transacao"), 80),
        "anexos": dados.get("comprovantes") or [],
        "chave": _texto(dados.get("chave_idempotencia"), 64),
    }


def previa(dados: dict, hoje: date) -> dict:
    limpo = _ler(dados, hoje)
    valores = dividir_parcelas(limpo["valor_total"], limpo["parcelas_qtd"])
    linhas = []
    competencia = limpo["competencia"]
    fatura_comp = limpo["primeira_fatura"]
    cobranca = _cartao_cobranca(limpo["cartao"])
    for indice, valor in enumerate(valores, start=1):
        ciclo = _ciclo_da_competencia(fatura_comp, cobranca.dia_fechamento, cobranca.dia_vencimento)
        linhas.append({
            "numero": indice,
            "total": limpo["parcelas_qtd"],
            "rotulo": f"{indice}/{limpo['parcelas_qtd']}",
            "competencia": competencia.isoformat(),
            "fatura": ciclo["fatura"],
            "vencimento": ciclo["vencimento"].isoformat(),
            "valor": f"{valor:f}",
        })
        competencia = _somar_mes(competencia)
        fatura_comp = _somar_mes(fatura_comp)
    sugestao = sugerir(limpo["cartao"], limpo["data_compra"])
    return {
        "sugestao": sugestao,
        "limites": limites_projetados(limpo["cartao"], limpo["valor_total"] if limpo["tipo"] != CompraCartao.RECORRENTE or limpo["data_compra"] <= hoje else Decimal("0.00")),
        "parcelas": linhas,
        "compromete_limite": limpo["tipo"] != CompraCartao.RECORRENTE or limpo["data_compra"] <= hoje,
        "lancamento_atrasado": bool(sugestao.get("lancamento_atrasado")),
    }


def _foto(compra: CompraCartao) -> dict:
    return {
        "descricao": compra.descricao,
        "valor_total": f"{dinheiro(compra.valor_total):f}",
        "tipo": compra.tipo,
        "cartao_id": compra.cartao_id,
        "origem": compra.origem,
        "realizada": compra.realizada,
    }


def _auditar(compra: CompraCartao, acao: str, antes: dict, depois: dict, usuario_id: int | None):
    AuditoriaCompra.objects.create(
        compra=compra, compra_descricao=compra.descricao, acao=acao, antes=antes, depois=depois, usuario_id=usuario_id,
    )


def apresentar_parcela(parcela: ParcelaCompra) -> dict:
    return {
        "id": parcela.id,
        "numero": parcela.numero,
        "total": parcela.total,
        "rotulo": f"{parcela.numero}/{parcela.total}",
        "competencia": parcela.competencia.isoformat(),
        "fatura": f"{parcela.fatura.competencia.month:02d}/{parcela.fatura.competencia.year}",
        "vencimento": parcela.fatura.vencimento.isoformat(),
        "valor": f"{dinheiro(parcela.valor):f}",
        "lancamento_id": parcela.lancamento_id,
        "fatura_situacao": parcela.fatura.get_situacao_display(),
    }


def apresentar(compra: CompraCartao) -> dict:
    parcelas = list(compra.parcelas.select_related("fatura").all())
    return {
        "id": compra.id,
        "cartao_id": compra.cartao_id,
        "principal_id": compra.cartao.principal_id,
        "cartao": compra.cartao.nome,
        "cartao_final": compra.cartao.final,
        "instituicao": compra.cartao.instituicao,
        "instituicao_codigo": compra.cartao.instituicao_codigo,
        "descricao": compra.descricao,
        "estabelecimento": compra.estabelecimento,
        "data_compra": compra.data_compra.isoformat(),
        "competencia": compra.competencia.isoformat(),
        "valor_total": f"{dinheiro(compra.valor_total):f}",
        "categoria_id": compra.categoria_id,
        "subcategoria_id": compra.subcategoria_id,
        "categoria": compra.categoria.nome if compra.categoria_id else "",
        "subcategoria": compra.subcategoria.nome if compra.subcategoria_id else "",
        "tipo": compra.tipo,
        "tipo_rotulo": TIPOS.get(compra.tipo, compra.tipo),
        "parcelas_qtd": compra.parcelas_qtd,
        "observacoes": compra.observacoes,
        "origem": compra.origem,
        "origem_rotulo": ORIGENS.get(compra.origem, compra.origem),
        "responsavel_usuario_id": compra.responsavel_usuario_id,
        "compartilhado": compra.compartilhado,
        "responsavel": __import__("financeiro.visao_service", fromlist=["rotulo_responsavel"]).rotulo_responsavel(
            compra.responsavel_usuario_id, compra.compartilhado,
        ),
        "identificacao_externa": compra.identificacao_externa,
        "conciliacao": compra.conciliacao,
        "realizada": compra.realizada,
        "primeira_fatura": parcelas[0].fatura.competencia.isoformat() if parcelas else "",
        "parcelas": [apresentar_parcela(item) for item in parcelas],
        "limites": limites_projetados(compra.cartao, Decimal("0.00")),
        "versao": compra.atualizado_em.isoformat() if compra.atualizado_em else "",
    }


def _gravar_parcelas(compra: CompraCartao, usuario_id: int | None, anexos):
    valores = dividir_parcelas(dinheiro(compra.valor_total), compra.parcelas_qtd)
    competencia = compra.competencia
    fatura_comp = date.fromisoformat(compra._primeira_fatura.isoformat()) if hasattr(compra, "_primeira_fatura") else compra.competencia
    primeiro_lancamento = None
    for indice, valor in enumerate(valores, start=1):
        fatura = _fatura(compra.cartao, fatura_comp)
        if not getattr(compra, "_importacao", False):
            _fatura_editavel(fatura)
        descricao = compra.descricao if compra.parcelas_qtd == 1 else f"{compra.descricao} · {indice}/{compra.parcelas_qtd}"
        lancamento = None
        if compra.realizada:
            lancamento = Lancamento.objects.create(
                tipo=Lancamento.DESPESA,
                status=Lancamento.PREVISTO,
                descricao=descricao[:200],
                valor=valor,
                valor_pago=dinheiro(0),
                data_competencia=competencia,
                data_vencimento=fatura.vencimento,
                categoria=compra.categoria,
                subcategoria=compra.subcategoria,
                categoria_nome=(
                    f"{compra.categoria.nome} · {compra.subcategoria.nome}" if compra.subcategoria_id and compra.categoria_id
                    else (compra.categoria.nome if compra.categoria_id else "")
                ),
                conta=None,
                forma="cartao_credito",
                observacoes=compra.observacoes,
                parcelas=compra.parcelas_qtd,
                ocorrencia=indice,
                usuario_id=usuario_id,
                responsavel_usuario_id=compra.responsavel_usuario_id,
                compartilhado=compra.compartilhado,
            )
            AuditoriaLancamento.objects.create(
                lancamento=lancamento, lancamento_numero=lancamento.id, descricao=lancamento.descricao,
                acao="criada", antes={}, depois={"origem": "compra_cartao", "compra_id": compra.id}, usuario_id=usuario_id,
            )
            if primeiro_lancamento is None:
                primeiro_lancamento = lancamento
        ParcelaCompra.objects.create(
            compra=compra, fatura=fatura, lancamento=lancamento, numero=indice, total=compra.parcelas_qtd,
            competencia=competencia, valor=valor,
        )
        competencia = _somar_mes(competencia)
        fatura_comp = _somar_mes(fatura_comp)
    if primeiro_lancamento is not None and anexos:
        _anexar(primeiro_lancamento, anexos, usuario_id)


def criar(dados: dict, hoje: date, usuario_id: int | None) -> tuple[CompraCartao, bool]:
    chave = _texto((dados or {}).get("chave_idempotencia"), 64)
    if chave:
        existente = CompraCartao.objects.filter(chave_idempotencia=chave).first()
        if existente is not None:
            return existente, True
    identificacao = _texto((dados or {}).get("identificacao_externa") or (dados or {}).get("identificador_transacao"), 80)
    if identificacao:
        existente = CompraCartao.objects.filter(
            cartao_id=dados.get("cartao_id") or dados.get("cartao"),
            identificacao_externa=identificacao,
        ).first()
        if existente is not None:
            return existente, True
    limpo = _ler(dados or {}, hoje)
    try:
        with _atomico():
            Cartao.objects.select_for_update().filter(pk=limpo["cartao"].id).first()
            if chave:
                existente = CompraCartao.objects.filter(chave_idempotencia=chave).first()
                if existente is not None:
                    return existente, True
            recorrencia = None
            realizada = True
            if limpo["tipo"] == CompraCartao.RECORRENTE:
                from financeiro.visao_service import ler_responsavel

                resp_id, compartilhado = ler_responsavel(dados or {}, usuario_id)
                informado = bool((dados or {}).get("responsavel_usuario_id") or (dados or {}).get("compartilhado") or (dados or {}).get("responsavel"))
                if not informado:
                    if limpo["cartao"].responsavel_usuario_id or limpo["cartao"].compartilhado:
                        resp_id, compartilhado = limpo["cartao"].responsavel_usuario_id, limpo["cartao"].compartilhado
                    elif (dados or {}).get("importacao"):
                        resp_id, compartilhado = None, False
                recorrencia = CompraRecorrente.objects.create(
                    cartao=limpo["cartao"], descricao=limpo["descricao"], estabelecimento=limpo["estabelecimento"],
                    valor=limpo["valor_total"], categoria=limpo["categoria"], subcategoria=limpo["subcategoria"],
                    dia=limpo["data_compra"].day, observacoes=limpo["observacoes"], usuario_id=usuario_id,
                    responsavel_usuario_id=resp_id, compartilhado=compartilhado,
                )
                realizada = limpo["data_compra"] <= hoje
            from financeiro.visao_service import ler_responsavel

            resp_id, compartilhado = ler_responsavel(dados or {}, usuario_id)
            informado = bool((dados or {}).get("responsavel_usuario_id") or (dados or {}).get("compartilhado") or (dados or {}).get("responsavel"))
            if not informado:
                if limpo["cartao"].responsavel_usuario_id or limpo["cartao"].compartilhado:
                    resp_id, compartilhado = limpo["cartao"].responsavel_usuario_id, limpo["cartao"].compartilhado
                elif (dados or {}).get("importacao"):
                    resp_id, compartilhado = None, False
            compra = CompraCartao.objects.create(
                cartao=limpo["cartao"], descricao=limpo["descricao"], estabelecimento=limpo["estabelecimento"],
                data_compra=limpo["data_compra"], data_original=limpo["data_original"], competencia=limpo["competencia"],
                valor_total=limpo["valor_total"], valor_informado=limpo["valor_total"], categoria=limpo["categoria"], subcategoria=limpo["subcategoria"],
                tipo=limpo["tipo"], parcelas_qtd=limpo["parcelas_qtd"], observacoes=limpo["observacoes"],
                origem=limpo["origem"], identificacao_externa=limpo["identificacao_externa"],
                recorrencia=recorrencia, realizada=realizada, chave_idempotencia=chave, usuario_id=usuario_id,
                responsavel_usuario_id=resp_id, compartilhado=compartilhado,
            )
            compra._primeira_fatura = limpo["primeira_fatura"]
            compra._importacao = bool((dados or {}).get("importacao"))
            _gravar_parcelas(compra, usuario_id, limpo["anexos"])
            _auditar(compra, "criada", {}, _foto(compra), usuario_id)
    except IntegrityError:
        existente = CompraCartao.objects.filter(chave_idempotencia=chave).first() if chave else None
        if existente is not None:
            return existente, True
        raise
    return compra, False


def listar(cartao_id=None, visao=None) -> dict:
    from financeiro.visao_service import combina, filtrar_cartoes

    compras = CompraCartao.objects.select_related("cartao", "categoria", "subcategoria").all()
    if cartao_id:
        compras = compras.filter(cartao_id=cartao_id)
    compras = [item for item in compras if combina(visao, item.responsavel_usuario_id, item.compartilhado)]
    cartoes = [
        {
            "id": cartao.id,
            "nome": cartao.nome,
            "final": cartao.final,
            "instituicao": cartao.instituicao,
            "instituicao_codigo": cartao.instituicao_codigo,
            "ativo": cartao.ativo,
        }
        for cartao in filtrar_cartoes(Cartao.objects.filter(ativo=True), visao)
    ]
    return {"compras": [apresentar(item) for item in compras], "cartoes": cartoes}


def detalhar(compra: CompraCartao) -> dict:
    corpo = apresentar(compra)
    anexos = []
    primeira = compra.parcelas.select_related("lancamento").first()
    if primeira and primeira.lancamento_id:
        for item in primeira.lancamento.comprovantes.all():
            anexos.append({"id": item.id, "nome": item.nome, "tipo": item.tipo, "tamanho": item.tamanho})
    corpo["comprovantes"] = anexos
    corpo["historico"] = [
        {"id": item.id, "acao": item.acao, "quando": item.criado_em.isoformat() if item.criado_em else "", "usuario_id": item.usuario_id}
        for item in compra.auditorias.all()
    ]
    return corpo


def fatura_atual_valor(cartao: Cartao, hoje: date) -> Decimal:
    cobranca = _cartao_cobranca(cartao)
    ciclo = ciclo_aberto(hoje, cobranca.dia_fechamento, cobranca.dia_vencimento)
    competencia = date(ciclo["vencimento"].year, ciclo["vencimento"].month, 1)
    fatura = FaturaCartao.objects.filter(cartao=cobranca, competencia=competencia).first()
    if fatura is None:
        return Decimal("0.00")
    parcelas = fatura.parcelas.select_related("compra")
    if cartao.id != cobranca.id:
        parcelas = parcelas.filter(compra__cartao=cartao)
    total = Decimal("0.00")
    for parcela in parcelas:
        if parcela.compra.realizada:
            total += dinheiro(parcela.valor)
    return total


def totais_faturas(hoje: date) -> dict:
    mes = Decimal("0.00")
    aberto = Decimal("0.00")
    vencido = Decimal("0.00")
    from financeiro.fatura_service import _saldo, fechar_vencidas

    fechar_vencidas(hoje)
    for fatura in FaturaCartao.objects.exclude(situacao=FaturaCartao.PAGA):
        total = _saldo(fatura)
        if total == 0:
            continue
        aberto += total
        if fatura.vencimento.month == hoje.month and fatura.vencimento.year == hoje.year:
            mes += total
        if fatura.vencimento < hoje:
            vencido += total
    return {
        "faturas_mes": f"{mes:f}",
        "faturas_aberto": f"{aberto:f}",
        "faturas_vencidas": f"{vencido:f}",
        "mes_faturas": f"{hoje.month:02d}/{hoje.year}",
        "base_faturas_mes": (
            f"Faturas do mês {hoje.month:02d}/{hoje.year}: soma das faturas com vencimento neste mês civil. "
            "A fatura atualmente aberta pode vencer em outro mês."
        ),
    }
