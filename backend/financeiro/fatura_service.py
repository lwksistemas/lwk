"""Faturas e limites do cartão. Pagamento e estorno entram na etapa seguinte."""
from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from django.utils import timezone

from financeiro.cartao_service import BANDEIRAS, TIPOS, _grupo, _limite_exibido, _tem_vinculados, _utilizado, ciclo_aberto
from financeiro.compra_service import _cartao_cobranca, _ciclo_da_competencia, _fatura, _utilizado_cartao
from financeiro.lancamento_service import _atomico
from financeiro.models import AuditoriaFatura, Cartao, FaturaCartao, GeracaoFechamento, ParcelaCompra
from financeiro.painel_service import dinheiro

logger = logging.getLogger(__name__)

SITUACOES = {
    "aberta": "Aberta",
    "fechada": "Fechada",
    "parcial": "Parcialmente paga",
    "paga": "Paga",
    "vencida": "Vencida",
}


class FaturaInvalida(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


class FaturaProtegida(Exception):
    def __init__(self, detalhe: dict, codigo: int = 409):
        self.detalhe = detalhe
        self.codigo = codigo


def _competencia(valor) -> date | None:
    texto = str(valor or "").strip()
    if not texto:
        return None
    if len(texto) == 7 and texto[2] == "/":
        texto = f"{texto[3:]}-{texto[:2]}-01"
    elif len(texto) == 7:
        texto = f"{texto}-01"
    try:
        return date.fromisoformat(texto[:10]).replace(day=1)
    except ValueError as exc:
        raise FaturaInvalida({"competencia": "Informe a competência em MM/AAAA."}) from exc


def _total(fatura: FaturaCartao) -> Decimal:
    total = Decimal("0.00")
    for parcela in fatura.parcelas.select_related("compra"):
        if parcela.compra.realizada:
            total += dinheiro(parcela.valor)
    return total


def _saldo(fatura: FaturaCartao) -> Decimal:
    return max(_total(fatura) - dinheiro(fatura.valor_pago), Decimal("0.00"))


def situacao_exibida(fatura: FaturaCartao, hoje: date) -> str:
    saldo = _saldo(fatura)
    pago = dinheiro(fatura.valor_pago)
    if saldo <= 0 and pago > 0:
        return "paga"
    if pago > 0 and saldo > 0:
        return "parcial"
    if fatura.vencimento < hoje and saldo > 0:
        return "vencida"
    if fatura.situacao == FaturaCartao.FECHADA:
        return "fechada"
    return "aberta"


def _rotulo(fatura: FaturaCartao) -> str:
    return f"{fatura.cartao.nome} · {fatura.competencia.month:02d}/{fatura.competencia.year}"


def _auditar(fatura: FaturaCartao, acao: str, antes: dict, depois: dict, usuario_id: int | None):
    AuditoriaFatura.objects.create(
        fatura=fatura, fatura_rotulo=_rotulo(fatura), acao=acao, antes=antes, depois=depois, usuario_id=usuario_id,
    )


def _foto(fatura: FaturaCartao) -> dict:
    return {
        "situacao": fatura.situacao,
        "fechamento": fatura.fechamento.isoformat(),
        "vencimento": fatura.vencimento.isoformat(),
        "valor_pago": f"{dinheiro(fatura.valor_pago):f}",
    }


def fechar_vencidas(hoje: date, usuario_id: int | None = None) -> int:
    fechadas = 0
    for fatura in FaturaCartao.objects.select_related("cartao").filter(situacao=FaturaCartao.ABERTA, fechamento__lte=hoje):
        if fechar(fatura, hoje, usuario_id, automatico=True):
            fechadas += 1
    return fechadas


def fechar(
    fatura: FaturaCartao,
    hoje: date,
    usuario_id: int | None,
    automatico: bool = False,
    confirmar: bool = False,
    confirmar_antecipado: bool = False,
) -> bool:
    if not automatico and not confirmar:
        raise FaturaProtegida({"detail": "O fechamento manual exige confirmação.", "exige_confirmacao": True})
    with _atomico():
        atual = FaturaCartao.objects.select_for_update().select_related("cartao").get(pk=fatura.pk)
        if atual.situacao != FaturaCartao.ABERTA:
            return False
        if automatico and atual.fechamento > hoje:
            return False
        if not automatico and atual.fechamento > hoje and not confirmar_antecipado:
            raise FaturaProtegida({
                "detail": "O fechamento está sendo feito antes da data prevista.",
                "exige_confirmacao": True,
                "antecipado": True,
            })
        antes = _foto(atual)
        atual.situacao = FaturaCartao.FECHADA
        atual.fechada_em = timezone.now()
        atual.save(update_fields=["situacao", "fechada_em", "atualizado_em"])
        _auditar(atual, "fechada_automatica" if automatico else "fechada_manual", antes, _foto(atual), usuario_id)
        return True


def _registrar_fechamento(inicio, situacao: str, fechadas: int, detalhe: str):
    GeracaoFechamento.objects.create(
        iniciado_em=inicio,
        situacao=situacao,
        fechadas=fechadas,
        detalhe=detalhe[:500],
    )


def fechar_loja(hoje: date) -> dict:
    """Fecha as faturas vencidas desta loja e registra o resultado. Fechadas permanecem fechadas."""
    inicio = timezone.now()
    try:
        fechadas = fechar_vencidas(hoje)
    except Exception:
        _registrar_fechamento(inicio, "falha", 0, "Falha ao fechar faturas. A próxima execução tenta de novo.")
        logger.exception("Falha no fechamento automático de faturas")
        raise
    _registrar_fechamento(inicio, "ok", fechadas, "")
    return {"situacao": "ok", "fechadas": fechadas}


def fechar_faturas(hoje: date | None = None) -> str:
    """Fecha no worker as faturas cuja data de fechamento já chegou no fuso America/Sao_Paulo.

    Não depende de o usuário abrir o sistema. Recupera fechamentos pendentes se o worker
    ficou indisponível, porque fecha toda fatura aberta com fechamento até a data de hoje.
    Uma loja com falha não impede as outras.
    """
    from financeiro.recorrencia_service import _abrir, lojas_financeiras
    from tenants.middleware import set_current_loja_id, set_current_tenant_db

    dia = hoje or timezone.localdate()
    falhou = False
    for loja in lojas_financeiras():
        try:
            if not _abrir(loja):
                falhou = True
                logger.error("Loja financeira %s sem banco acessível para o fechamento de faturas", loja.id)
                continue
            fechar_loja(dia)
        except Exception:
            falhou = True
            logger.exception("Fechamento de faturas da loja %s", loja.id)
        finally:
            set_current_loja_id(None)
            set_current_tenant_db("default")
    if falhou:
        raise RuntimeError("O fechamento automático ficou incompleto.")
    return "ok"


def atualizar_abertas_do_cartao(cartao: Cartao):
    """Datas novas valem só para faturas ainda abertas. Fechadas permanecem como estavam."""
    cobranca = _cartao_cobranca(cartao)
    for fatura in FaturaCartao.objects.filter(cartao=cobranca, situacao=FaturaCartao.ABERTA):
        ciclo = _ciclo_da_competencia(fatura.competencia, cobranca.dia_fechamento, cobranca.dia_vencimento)
        if fatura.fechamento != ciclo["fechamento"] or fatura.vencimento != ciclo["vencimento"]:
            fatura.fechamento = ciclo["fechamento"]
            fatura.vencimento = ciclo["vencimento"]
            fatura.save(update_fields=["fechamento", "vencimento", "atualizado_em"])


def _limites(cartao: Cartao, ver_limites: bool) -> dict:
    if not ver_limites:
        return {}
    usado = _utilizado(cartao)
    limite = _limite_exibido(cartao)
    return {
        "limite_total": f"{limite:f}",
        "limite_utilizado": f"{usado:f}",
        "limite_disponivel": f"{(limite - usado):f}",
        "limite_modo": cartao.limite_modo,
        "limite_modo_rotulo": "Compartilhado" if cartao.limite_modo == Cartao.COMPARTILHADO else "Individual",
        "limite_rotulo": "Limite do grupo" if _tem_vinculados(cartao) else ("Limite compartilhado" if cartao.limite_modo == Cartao.COMPARTILHADO else "Limite individual"),
        "sublimite": f"{dinheiro(cartao.sublimite):f}" if cartao.sublimite is not None else "",
        "sublimite_disponivel": f"{(dinheiro(cartao.sublimite) - _utilizado_cartao(cartao)):f}" if cartao.sublimite is not None else "",
        "consolidada": _tem_vinculados(cartao),
        "obrigacao_rotulo": "Obrigação consolidada" if _tem_vinculados(cartao) else "Obrigação",
    }


def apresentar(fatura: FaturaCartao, hoje: date, ver_limites: bool = True) -> dict:
    cartao = fatura.cartao
    total = _total(fatura)
    pago = dinheiro(fatura.valor_pago)
    codigo = situacao_exibida(fatura, hoje)
    ciclo = ciclo_aberto(hoje, cartao.dia_fechamento, cartao.dia_vencimento)
    atual = date(ciclo["vencimento"].year, ciclo["vencimento"].month, 1)
    if fatura.competencia == atual:
        faixa = "atual"
    elif fatura.competencia < atual:
        faixa = "anterior"
    else:
        faixa = "futura"
    corpo = {
        "id": fatura.id,
        "cartao_id": cartao.id,
        "cartao": cartao.nome,
        "instituicao": cartao.instituicao,
        "instituicao_codigo": cartao.instituicao_codigo,
        "bandeira": cartao.bandeira,
        "bandeira_rotulo": BANDEIRAS.get(cartao.bandeira, cartao.bandeira),
        "final": cartao.final,
        "tipo": cartao.tipo,
        "tipo_rotulo": TIPOS.get(cartao.tipo, cartao.tipo),
        "titular": cartao.titular,
        "titular_usuario_id": cartao.titular_usuario_id,
        "responsavel_usuario_id": cartao.responsavel_usuario_id,
        "compartilhado": cartao.compartilhado,
        "responsavel": __import__("financeiro.visao_service", fromlist=["rotulo_responsavel"]).rotulo_responsavel(
            cartao.responsavel_usuario_id, cartao.compartilhado,
        ),
        "fatura_consolidada": cartao.principal_id is None,
        "competencia": f"{fatura.competencia.month:02d}/{fatura.competencia.year}",
        "competencia_iso": fatura.competencia.isoformat(),
        "fechamento": fatura.fechamento.isoformat(),
        "vencimento": fatura.vencimento.isoformat(),
        "valor_total": f"{total:f}",
        "valor_pago": f"{pago:f}",
        "saldo_aberto": f"{_saldo(fatura):f}",
        "situacao": codigo,
        "situacao_rotulo": SITUACOES[codigo],
        "faixa": faixa,
        "melhor_dia_estimado": True,
        "versao": fatura.atualizado_em.isoformat() if fatura.atualizado_em else "",
    }
    corpo.update(_limites(cartao, ver_limites))
    return corpo


def _periodo_faturas(hoje: date, params) -> tuple[date, date]:
    competencia = _competencia(params.get("competencia"))
    if competencia:
        if competencia.month == 12:
            fim = date(competencia.year + 1, 1, 1)
        else:
            fim = date(competencia.year, competencia.month + 1, 1)
        from datetime import timedelta
        return competencia, fim - timedelta(days=1)
    inicio = hoje.replace(day=1)
    if hoje.month == 12:
        fim = date(hoje.year, 12, 31)
    else:
        from datetime import timedelta
        fim = date(hoje.year, hoje.month + 1, 1) - timedelta(days=1)
    return inicio, fim


def _indicadores(hoje: date, params, visao=None) -> dict:
    inicio, fim = _periodo_faturas(hoje, params)
    vistos = set()
    mes = aberto = fechado = vencido = pago = total_aberto = Decimal("0.00")
    qtd = {"mes": 0, "abertas": 0, "fechadas": 0, "vencidas": 0}
    for fatura in FaturaCartao.objects.select_related("cartao").all():
        if fatura.id in vistos:
            continue
        if not _fatura_na_visao(fatura, visao):
            continue
        vistos.add(fatura.id)
        saldo = _saldo(fatura)
        situacao = situacao_exibida(fatura, hoje)
        if inicio <= fatura.vencimento <= fim:
            mes += saldo
            qtd["mes"] += 1
            pago += dinheiro(fatura.valor_pago)
        if situacao == "aberta":
            aberto += saldo
            qtd["abertas"] += 1
        if situacao in {"fechada", "parcial"}:
            fechado += saldo
            qtd["fechadas"] += 1
        if situacao == "vencida":
            vencido += saldo
            qtd["vencidas"] += 1
        total_aberto += saldo
    return {
        "faturas_mes": f"{mes:f}",
        "faturas_abertas": f"{aberto:f}",
        "faturas_fechadas": f"{fechado:f}",
        "faturas_vencidas": f"{vencido:f}",
        "pago_periodo": f"{pago:f}",
        "total_aberto": f"{total_aberto:f}",
        "quantidade_mes": qtd["mes"],
        "quantidade_abertas": qtd["abertas"],
        "quantidade_fechadas": qtd["fechadas"],
        "quantidade_vencidas": qtd["vencidas"],
        "mes_referencia": f"{inicio.month:02d}/{inicio.year}",
        "base_periodo": (
            f"Faturas do mês {inicio.month:02d}/{inicio.year}: vencimento neste mês civil"
            + (" ou na competência selecionada." if params.get("competencia") else ".")
            + " A fatura atualmente aberta pode vencer em outro mês."
        ),
        "base_obrigacoes": "Abertas, fechadas, vencidas e total em aberto consideram todas as obrigações, sem repetir a mesma fatura.",
    }


def _fatura_na_visao(fatura: FaturaCartao, visao) -> bool:
    from financeiro.visao_service import combina

    if not visao or visao.get("modo") == "global":
        return True
    cartao = fatura.cartao
    if combina(visao, cartao.responsavel_usuario_id, cartao.compartilhado):
        return True
    for parcela in fatura.parcelas.select_related("compra", "compra__cartao"):
        compra = parcela.compra
        if combina(visao, compra.responsavel_usuario_id, compra.compartilhado):
            return True
        if combina(visao, compra.cartao.responsavel_usuario_id, compra.cartao.compartilhado):
            return True
    return False


def listar(hoje: date, params, ver_limites: bool = True, visao=None) -> dict:
    fechar_vencidas(hoje)
    for cartao in Cartao.objects.filter(ativo=True, principal_id__isnull=True):
        garantir_fatura_atual(cartao, hoje)
    cartao_id = str(params.get("cartao_id") or "")
    titular = str(params.get("titular_usuario_id") or params.get("titular") or "")
    competencia = _competencia(params.get("competencia"))
    faturas = FaturaCartao.objects.select_related("cartao").all()
    if cartao_id:
        cartao = Cartao.objects.filter(pk=cartao_id).first()
        if cartao is not None:
            cobranca = _cartao_cobranca(cartao)
            faturas = faturas.filter(cartao=cobranca)
    if titular:
        ids = list(Cartao.objects.filter(titular_usuario_id=titular).values_list("id", flat=True))
        ids.extend(Cartao.objects.filter(titular=titular).values_list("id", flat=True))
        cobrancas = set()
        for item in Cartao.objects.filter(id__in=ids):
            cobrancas.add(_cartao_cobranca(item).id)
        faturas = faturas.filter(cartao_id__in=cobrancas)
    if competencia:
        faturas = faturas.filter(competencia=competencia)
    linhas = [apresentar(item, hoje, ver_limites) for item in faturas if _fatura_na_visao(item, visao)]
    indicadores = _indicadores(hoje, params, visao)
    from financeiro.visao_service import filtrar_cartoes

    cartoes = [
        {
            "id": item.id,
            "nome": item.nome,
            "final": item.final,
            "titular": item.titular,
            "titular_usuario_id": item.titular_usuario_id,
            "instituicao_codigo": item.instituicao_codigo,
        }
        for item in filtrar_cartoes(Cartao.objects.filter(ativo=True), visao)
    ]
    titulares = []
    vistos = set()
    for item in Cartao.objects.all():
        chave = item.titular_usuario_id or item.titular
        if chave in vistos:
            continue
        vistos.add(chave)
        titulares.append({"id": item.titular_usuario_id or item.titular, "nome": item.titular})
    return {"faturas": linhas, "cartoes": cartoes, "titulares": titulares, "indicadores": indicadores}


def detalhar(fatura: FaturaCartao, hoje: date, ver_limites: bool = True) -> dict:
    fechar_vencidas(hoje)
    fatura.refresh_from_db()
    corpo = apresentar(fatura, hoje, ver_limites)
    compras = []
    for parcela in fatura.parcelas.select_related("compra", "compra__cartao", "compra__categoria", "compra__subcategoria").order_by("compra__data_compra", "numero"):
        compra = parcela.compra
        if not compra.realizada:
            continue
        cartao = compra.cartao
        compras.append({
            "parcela_id": parcela.id,
            "compra_id": compra.id,
            "descricao": compra.descricao,
            "estabelecimento": compra.estabelecimento,
            "data_compra": compra.data_compra.isoformat(),
            "categoria": compra.categoria.nome if compra.categoria_id else "",
            "subcategoria": compra.subcategoria.nome if compra.subcategoria_id else "",
            "parcela": f"{parcela.numero}/{parcela.total}",
            "valor": f"{dinheiro(parcela.valor):f}",
            "cartao": cartao.nome,
            "cartao_tipo": cartao.tipo,
            "cartao_tipo_rotulo": TIPOS.get(cartao.tipo, cartao.tipo),
            "cartao_final": cartao.final,
            "titular": cartao.titular,
            "instituicao_codigo": cartao.instituicao_codigo,
        })
    corpo["compras"] = compras
    corpo["historico"] = [
        {"id": item.id, "acao": item.acao, "quando": item.criado_em.isoformat() if item.criado_em else "", "usuario_id": item.usuario_id}
        for item in fatura.auditorias.all()
    ]
    return corpo


def faturas_fluxo(hoje: date, visao=None) -> list[dict]:
    fechar_vencidas(hoje)
    linhas = []
    for fatura in FaturaCartao.objects.select_related("cartao").exclude(situacao=FaturaCartao.PAGA):
        if visao and visao.get("modo") != "global":
            cartao = fatura.cartao
            from financeiro.visao_service import combina

            pagamento_ok = False
            if cartao.conta_pagamento_id:
                conta = cartao.conta_pagamento
                pagamento_ok = combina(visao, conta.responsavel_usuario_id, conta.compartilhada)
            titular_ok = combina(visao, cartao.responsavel_usuario_id, cartao.compartilhado)
            if not (titular_ok or pagamento_ok):
                continue
        saldo = _saldo(fatura)
        if saldo <= 0:
            continue
        situacao = situacao_exibida(fatura, hoje)
        linhas.append({
            "id": fatura.id,
            "vencimento": fatura.vencimento,
            "saldo": saldo,
            "situacao": situacao,
            "situacao_rotulo": SITUACOES.get(situacao, situacao),
            "instituicao": fatura.cartao.instituicao,
            "cartao": fatura.cartao.nome,
            "tipo": fatura.cartao.tipo,
            "tipo_rotulo": TIPOS.get(fatura.cartao.tipo, fatura.cartao.tipo),
            "final": fatura.cartao.final,
            "competencia": f"{fatura.competencia.month:02d}/{fatura.competencia.year}",
            "principal": fatura.cartao.principal_id is None,
        })
    return linhas


def garantir_fatura_atual(cartao: Cartao, hoje: date) -> FaturaCartao:
    cobranca = _cartao_cobranca(cartao)
    ciclo = ciclo_aberto(hoje, cobranca.dia_fechamento, cobranca.dia_vencimento)
    competencia = date(ciclo["vencimento"].year, ciclo["vencimento"].month, 1)
    return _fatura(cobranca, competencia)
