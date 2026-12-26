"""Conciliação de compras da fatura. Valor igual sozinho não concilia."""
from __future__ import annotations

import re
import unicodedata
from datetime import timedelta
from decimal import Decimal

from financeiro.models import Cartao, CompraCartao, Lancamento, ParcelaCompra
from financeiro.painel_service import dinheiro

JANELA_DIAS = 3
FORMAS_DESPESA_COMUM = {"pix", "debito", "dinheiro", "ted", "doc", "transferencia", "boleto"}

GENERICOS = {
    "compra", "loja", "mercado", "supermercado", "farmacia", "drogaria", "pagamento",
    "cartao", "credito", "debito", "parcela", "brasil", "ltda", "eireli",
}

ABREVIACOES = {
    "superm": "supermercado",
    "super": "supermercado",
    "merc": "mercado",
    "farm": "farmacia",
    "drog": "drogaria",
    "rest": "restaurante",
    "posto": "posto",
    "comb": "combustivel",
    "pagto": "pagamento",
    "pgto": "pagamento",
}

ALIAS = {
    "shell": {"posto", "combustivel"},
    "extra": {"supermercado", "mercado"},
    "drogasil": {"drogaria", "farmacia"},
    "raia": {"drogaraia", "drogaria", "farmacia"},
    "paguemenos": {"farmacia", "drogaria"},
}


def normalizar(texto: str) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(ch for ch in bruto if not unicodedata.combining(ch))
    limpo = re.sub(r"[^a-z0-9]+", " ", sem_acento.casefold())
    partes = []
    for parte in limpo.split():
        partes.append(ABREVIACOES.get(parte, parte))
    return " ".join(partes)


def _tokens_brutos(texto: str) -> set[str]:
    return {parte for parte in normalizar(texto).split() if len(parte) >= 3 and not parte.isdigit()}


def _tokens(texto: str) -> set[str]:
    return {parte for parte in _tokens_brutos(texto) if parte not in GENERICOS}


def _valor_busca(valor) -> Decimal:
    texto = str(valor or "0").strip().replace("R$", "").replace(" ", "")
    if "," in texto and "." in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return dinheiro(texto)
    except Exception:
        return Decimal("0.00")


def semelhantes(esquerda: str, direita: str) -> bool:
    a = normalizar(esquerda)
    b = normalizar(direita)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    ta, tb = _tokens(esquerda), _tokens(direita)
    if ta and tb and (ta & tb):
        return True
    ba, bb = _tokens_brutos(esquerda), _tokens_brutos(direita)
    for chave, relacionados in ALIAS.items():
        a_marca = chave in a or chave in ba
        b_marca = chave in b or chave in bb
        if a_marca and b_marca:
            return True
        if a_marca and (b in relacionados or bb & relacionados):
            return True
        if b_marca and (a in relacionados or ba & relacionados):
            return True
    return False


def nomes_compra(compra: CompraCartao) -> list[str]:
    return [compra.descricao or "", compra.estabelecimento or ""]


def nomes_linha(item: dict) -> list[str]:
    return [item.get("descricao") or "", item.get("estabelecimento") or ""]


def nomes_parecidos(item: dict, compra: CompraCartao) -> bool:
    for esquerda in nomes_linha(item):
        for direita in nomes_compra(compra):
            if semelhantes(esquerda, direita):
                return True
    return False


def grupo_cartoes(cartao: Cartao) -> list[Cartao]:
    cobranca = cartao.principal if cartao.principal_id else cartao
    ids = [cobranca]
    ids.extend(list(cobranca.vinculados.filter(ativo=True)))
    vistos = []
    for item in ids:
        if item.id not in {atual.id for atual in vistos}:
            vistos.append(item)
    return vistos


def ids_grupo(cartao: Cartao) -> list[int]:
    return [item.id for item in grupo_cartoes(cartao)]


def _perto(data_linha, data_compra) -> bool:
    if not data_linha or not data_compra:
        return False
    return abs((data_linha - data_compra).days) <= JANELA_DIAS


def _apresentar_compra(compra: CompraCartao, parcela: ParcelaCompra | None = None) -> dict:
    return {
        "id": compra.id,
        "descricao": compra.descricao,
        "estabelecimento": compra.estabelecimento,
        "data_compra": compra.data_compra.isoformat(),
        "valor_total": f"{dinheiro(compra.valor_total):f}",
        "parcela": f"{parcela.numero}/{parcela.total}" if parcela else f"1/{compra.parcelas_qtd}",
        "valor_parcela": f"{dinheiro(parcela.valor if parcela else compra.valor_total):f}",
        "cartao_id": compra.cartao_id,
        "cartao": compra.cartao.nome,
        "final": compra.cartao.final,
        "categoria": compra.categoria.nome if compra.categoria_id else "",
        "conciliacao": compra.conciliacao,
    }


def _apresentar_despesa(item: Lancamento) -> dict:
    return {
        "id": item.id,
        "descricao": item.descricao,
        "valor": f"{dinheiro(item.valor):f}",
        "forma": item.forma,
        "data_vencimento": item.data_vencimento.isoformat() if item.data_vencimento else "",
        "status": item.status,
        "conta_id": item.conta_id,
    }


def candidatas_parcela(cartao: Cartao, item: dict, fatura, usados: set[int]) -> list[tuple[CompraCartao, ParcelaCompra]]:
    valor = abs(dinheiro(item["valor"]))
    numero = int(item.get("parcela_numero") or 1)
    parcelas = (
        ParcelaCompra.objects.filter(
            fatura=fatura,
            compra__cartao_id__in=ids_grupo(cartao),
            compra__realizada=True,
            numero=numero,
        )
        .exclude(compra_id__in=usados)
        .select_related("compra", "compra__cartao", "compra__categoria")
    )
    achadas = []
    for parcela in parcelas:
        if dinheiro(parcela.valor) != valor:
            continue
        if not _perto(item["data_compra"], parcela.compra.data_compra):
            continue
        achadas.append((parcela.compra, parcela))
    return achadas


def candidatas_valor_data(cartao: Cartao, item: dict, usados: set[int]) -> list[CompraCartao]:
    valor = abs(dinheiro(item["valor"]))
    inicio = item["data_compra"] - timedelta(days=JANELA_DIAS)
    fim = item["data_compra"] + timedelta(days=JANELA_DIAS)
    compras = (
        CompraCartao.objects.filter(
            cartao_id__in=ids_grupo(cartao),
            realizada=True,
            data_compra__gte=inicio,
            data_compra__lte=fim,
        )
        .exclude(pk__in=usados)
        .select_related("cartao", "categoria")
    )
    achadas = []
    for compra in compras:
        if dinheiro(compra.valor_total) == valor:
            achadas.append(compra)
            continue
        if compra.parcelas.filter(valor=valor).exists():
            achadas.append(compra)
    return achadas


def despesas_parecidas(item: dict, visao=None) -> list[dict]:
    from financeiro.visao_service import combina

    valor = abs(dinheiro(item["valor"]))
    inicio = item["data_compra"] - timedelta(days=JANELA_DIAS)
    fim = item["data_compra"] + timedelta(days=JANELA_DIAS)
    consulta = Lancamento.objects.filter(
        tipo=Lancamento.DESPESA,
        valor=valor,
        forma__in=FORMAS_DESPESA_COMUM,
    ).exclude(status=Lancamento.CANCELADO).filter(
        data_vencimento__gte=inicio, data_vencimento__lte=fim,
    )
    achados = []
    for lancamento in consulta.order_by("-id")[:8]:
        if visao is not None and not combina(visao, lancamento.responsavel_usuario_id, lancamento.compartilhado):
            continue
        if semelhantes(item.get("descricao") or "", lancamento.descricao) or semelhantes(item.get("estabelecimento") or "", lancamento.descricao):
            achados.append(_apresentar_despesa(lancamento))
    return achados


def identificar(cartao: Cartao, item: dict, fatura, usados: set[int], visao=None) -> dict:
    identificacao = str(item.get("identificacao_externa") or "").strip()
    if identificacao:
        existente = (
            CompraCartao.objects.filter(cartao_id__in=ids_grupo(cartao), identificacao_externa=identificacao)
            .exclude(pk__in=usados)
            .select_related("cartao", "categoria")
            .first()
        )
        if existente:
            usados.add(existente.id)
            return {
                "situacao": "existente",
                "acao": "conciliar",
                "compra": existente,
                "candidatas": [_apresentar_compra(existente)],
                "despesas": [],
            }

    fortes = []
    fracas = []
    for compra, parcela in candidatas_parcela(cartao, item, fatura, usados):
        if nomes_parecidos(item, compra):
            fortes.append((compra, parcela))
        else:
            fracas.append((compra, parcela))

    if len(fortes) == 1:
        compra, parcela = fortes[0]
        usados.add(compra.id)
        return {
            "situacao": "existente",
            "acao": "conciliar",
            "compra": compra,
            "candidatas": [_apresentar_compra(compra, parcela)],
            "despesas": [],
        }
    if len(fortes) > 1:
        return {
            "situacao": "revisao_necessaria",
            "acao": "revisar",
            "compra": None,
            "candidatas": [_apresentar_compra(compra, parcela) for compra, parcela in fortes],
            "despesas": [],
        }

    outras = candidatas_valor_data(cartao, item, usados)
    candidatas = [_apresentar_compra(compra) for compra, _parcela in fracas]
    vistos = {linha["id"] for linha in candidatas}
    for compra in outras:
        if compra.id not in vistos:
            candidatas.append(_apresentar_compra(compra))
            vistos.add(compra.id)
    despesas = despesas_parecidas(item, visao)
    if candidatas or despesas:
        return {
            "situacao": "revisao_necessaria",
            "acao": "revisar",
            "compra": None,
            "candidatas": candidatas,
            "despesas": despesas,
        }
    return {
        "situacao": "nova",
        "acao": "criar",
        "compra": None,
        "candidatas": [],
        "despesas": [],
    }


def procurar_compras(dados: dict) -> list[dict]:
    cartao_id = dados.get("cartao_id") or dados.get("cartao")
    if not cartao_id:
        return []
    cartao = Cartao.objects.filter(pk=cartao_id, ativo=True).first()
    if cartao is None:
        return []
    valor = _valor_busca(dados.get("valor_total") or dados.get("valor") or 0)
    data_txt = str(dados.get("data_compra") or dados.get("data") or "")[:10]
    try:
        from datetime import date
        data_compra = date.fromisoformat(data_txt)
    except ValueError:
        data_compra = None
    identificacao = " ".join(str(dados.get("identificador_transacao") or dados.get("identificacao_externa") or "").split())[:80]
    hashes = []
    for anexo in dados.get("comprovantes") or []:
        if anexo.get("hash_arquivo"):
            hashes.append(str(anexo.get("hash_arquivo")))
            continue
        conteudo = anexo.get("conteudo")
        if conteudo:
            import base64
            from financeiro.ia_service import hash_arquivo
            try:
                hashes.append(hash_arquivo(base64.b64decode(str(conteudo), validate=True)))
            except (ValueError, TypeError):
                continue
    achados = []
    vistos = set()
    if identificacao:
        for compra in CompraCartao.objects.filter(cartao_id__in=ids_grupo(cartao), identificacao_externa=identificacao).select_related("cartao", "categoria"):
            achados.append(_apresentar_compra(compra))
            vistos.add(compra.id)
    if hashes:
        ids = Lancamento.objects.filter(comprovantes__hash_arquivo__in=hashes, forma="cartao_credito").values_list("parcelas_cartao__compra_id", flat=True)
        for compra in CompraCartao.objects.filter(pk__in=ids).select_related("cartao", "categoria"):
            if compra.id not in vistos:
                achados.append(_apresentar_compra(compra))
                vistos.add(compra.id)
    if data_compra and valor > 0:
        inicio = data_compra - timedelta(days=JANELA_DIAS)
        fim = data_compra + timedelta(days=JANELA_DIAS)
        parcelas = int(dados.get("parcelas") or dados.get("quantidade") or 1)
        for compra in CompraCartao.objects.filter(
            cartao_id__in=ids_grupo(cartao), data_compra__gte=inicio, data_compra__lte=fim,
        ).select_related("cartao", "categoria"):
            if compra.id in vistos:
                continue
            mesmo_valor = dinheiro(compra.valor_total) == valor or compra.parcelas.filter(valor=valor).exists()
            if not mesmo_valor:
                continue
            nomes = nomes_compra(compra)
            pedido = [str(dados.get("descricao") or ""), str(dados.get("estabelecimento") or "")]
            if any(semelhantes(a, b) for a in pedido for b in nomes) or compra.parcelas_qtd == parcelas:
                achados.append(_apresentar_compra(compra))
                vistos.add(compra.id)
    return achados[:8]


def compras_nao_encontradas(cartao: Cartao, fatura, usadas: set[int]) -> list[dict]:
    parcelas = (
        ParcelaCompra.objects.filter(fatura=fatura, compra__cartao_id__in=ids_grupo(cartao), compra__realizada=True)
        .exclude(compra_id__in=usadas)
        .select_related("compra", "compra__cartao", "compra__categoria")
    )
    return [_apresentar_compra(parcela.compra, parcela) for parcela in parcelas]
