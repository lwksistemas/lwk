"""Helpers de listagem/paginação/filtro de produtos de estoque."""
import re
from collections import defaultdict
from datetime import date, timedelta

from .estoque_categorias import normalizar_slug_categoria
from .estoque_lotes import resumo_saldos
from .pagination import paginate_queryset

# Campos para listagem via .values() (inclui numero_nota desde migration 0034).
_PRODUTO_VALUES_FIELDS = (
    "id", "nome", "categoria_id", "categoria__slug", "categoria__nome", "categoria__cor",
    "marca", "unidade_medida",
    "quantidade_atual", "quantidade_minima", "preco_custo", "preco_venda", "vende_ao_cliente",
    "tipo_item", "uso_em_procedimentos", "uso_interno", "finalidade_revisada",
    "validade", "lote", "numero_nota", "dias_alerta_validade", "exige_lote", "ncm",
    "observacoes", "is_active", "created_at", "updated_at",
)


def _digitos_doc(valor: str | None) -> str:
    return re.sub(r"\D", "", valor or "")[:20]


def _produto_values_row(row: dict) -> dict:
    item = dict(row)
    item.setdefault("numero_nota", "")
    item["categoria"] = row.get("categoria_id")
    item["categoria_slug"] = row.get("categoria__slug") or "outro"
    item["categoria_display"] = row.get("categoria__nome") or "Outro"
    item["categoria_cor"] = row.get("categoria__cor") or "#8B3D52"
    item.pop("categoria__slug", None)
    item.pop("categoria__nome", None)
    item.pop("categoria__cor", None)
    item["estoque_baixo"] = row.get("quantidade_atual", 0) <= row.get("quantidade_minima", 0)
    validade = row.get("validade")
    dias_alerta = row.get("dias_alerta_validade") or 90
    if validade:
        limite = date.today() + timedelta(days=dias_alerta)
        item["validade_proxima"] = validade <= limite
    else:
        item["validade_proxima"] = False
    # Exige rastreio e falta lote ou validade no cadastro — alerta, não “vencido”.
    exige = bool(row.get("exige_lote"))
    lote = (row.get("lote") or "").strip()
    item["rastreabilidade_pendente"] = bool(exige and (not lote or not validade))
    item.setdefault("ultimo_fornecedor", "")
    return item


def _enrich_quantidade_utilizavel(results: list[dict]) -> list[dict]:
    """Anexa quantidade_utilizavel com um único fetch de lotes da página."""
    if not results:
        return results
    from .models import LoteProdutoEstoque

    ids = [row["id"] for row in results if row.get("id")]
    lotes_por_produto: dict[int, list] = defaultdict(list)
    hoje = date.today()
    for lote in LoteProdutoEstoque.objects.filter(produto_id__in=ids, quantidade__gt=0).values(
        "produto_id", "quantidade", "validade",
    ):
        lotes_por_produto[lote["produto_id"]].append({
            "quantidade": lote["quantidade"],
            "validade": lote["validade"],
        })
    for row in results:
        pid = row.get("id")
        ativo = bool(row.get("is_active", True))
        qtd = row.get("quantidade_atual") or 0
        resumo = resumo_saldos(qtd, lotes_por_produto.get(pid, []), ativo=ativo, hoje=hoje)
        row["quantidade_utilizavel"] = float(resumo["utilizavel"])
    return results


def _enrich_ultimo_fornecedor(results: list[dict]) -> list[dict]:
    """Último fornecedor da compra/vínculo — nunca usa marca/fabricante."""
    if not results:
        return results
    from .models import CompraFornecedorEstoque, Fornecedor, VinculoProdutoFornecedor

    ids = [row["id"] for row in results if row.get("id")]
    if not ids:
        return results

    latest: dict[int, dict] = {}
    for compra in (
        CompraFornecedorEstoque.objects.filter(produto_id__in=ids)
        .order_by("-data_compra", "-id")
        .values("produto_id", "fornecedor_nome", "documento")
    ):
        pid = compra["produto_id"]
        if pid not in latest:
            latest[pid] = compra

    docs_faltantes: set[str] = set()
    docs_brutos: set[str] = set()
    for compra in latest.values():
        raw = (compra.get("documento") or "").strip()
        if raw:
            docs_brutos.add(raw)
        if not (compra.get("fornecedor_nome") or "").strip():
            dig = _digitos_doc(raw)
            if dig:
                docs_faltantes.add(dig)

    vinculo_doc: dict[int, str] = {}
    sem_compra = [pid for pid in ids if pid not in latest]
    if sem_compra:
        for vinculo in (
            VinculoProdutoFornecedor.objects.filter(produto_id__in=sem_compra)
            .exclude(documento="")
            .order_by("-updated_at", "-id")
            .values("produto_id", "documento")
        ):
            pid = vinculo["produto_id"]
            if pid in vinculo_doc:
                continue
            raw = (vinculo.get("documento") or "").strip()
            dig = _digitos_doc(raw)
            if dig:
                vinculo_doc[pid] = dig
                docs_faltantes.add(dig)
                docs_brutos.add(raw)

    nome_por_cnpj: dict[str, str] = {}
    if docs_faltantes:
        for forn in Fornecedor.objects.values("cnpj", "nome_fantasia", "razao_social"):
            dig = _digitos_doc(forn.get("cnpj"))
            if dig not in docs_faltantes:
                continue
            nome = (forn.get("nome_fantasia") or forn.get("razao_social") or "").strip()
            if nome:
                nome_por_cnpj[dig] = nome

    # Nome também pode vir de outra compra com o mesmo documento (valor bruto da NF).
    if docs_brutos and docs_faltantes:
        for compra in (
            CompraFornecedorEstoque.objects.filter(documento__in=list(docs_brutos))
            .exclude(fornecedor_nome="")
            .order_by("-data_compra", "-id")
            .values("documento", "fornecedor_nome")
        ):
            dig = _digitos_doc(compra.get("documento"))
            if dig in docs_faltantes and dig not in nome_por_cnpj:
                nome = (compra.get("fornecedor_nome") or "").strip()
                if nome:
                    nome_por_cnpj[dig] = nome

    for row in results:
        pid = row.get("id")
        nome = ""
        compra = latest.get(pid)
        if compra:
            nome = (compra.get("fornecedor_nome") or "").strip()
            if not nome:
                nome = nome_por_cnpj.get(_digitos_doc(compra.get("documento")), "")
        if not nome and pid in vinculo_doc:
            nome = nome_por_cnpj.get(vinculo_doc[pid], "")
        row["ultimo_fornecedor"] = nome
    return results


def _enrich_disponibilidade_equipamento(results: list[dict]) -> list[dict]:
    from .estoque_equipamento_service import disponibilidade_por_situacoes
    from .models import EquipamentoClinica

    ids = [row.get("id") for row in results if row.get("tipo_item") == "equipamento" and row.get("id")]
    por_produto: dict[int, list[str]] = defaultdict(list)
    if ids:
        for produto_id, situacao in EquipamentoClinica.objects.filter(produto_id__in=ids).values_list(
            "produto_id", "situacao"
        ):
            por_produto[produto_id].append(situacao)
    for row in results:
        if row.get("tipo_item") != "equipamento":
            row["disponivel_atendimento"] = True
        else:
            row["disponivel_atendimento"] = disponibilidade_por_situacoes(por_produto.get(row.get("id"), []))
    return results


def _enrich_listagem(results: list[dict]) -> list[dict]:
    return _enrich_disponibilidade_equipamento(_enrich_ultimo_fornecedor(_enrich_quantidade_utilizavel(results)))


def _paginate_produtos_values(queryset, request):
    """Lista produtos via .values() usando paginação padrão."""
    response = paginate_queryset(
        queryset.values(*_PRODUTO_VALUES_FIELDS),
        request,
        to_representation=_produto_values_row,
    )
    data = response.data
    if isinstance(data, list):
        response.data = _enrich_listagem(data)
    elif isinstance(data, dict) and isinstance(data.get("results"), list):
        data["results"] = _enrich_listagem(data["results"])
    return response


def _filtrar_validade_proxima(qs, request):
    """Filtra produtos com validade dentro do alerta configurado (ou padrão 90 dias)."""
    flag = (request.query_params.get("validade_proxima") or "").strip().lower()
    if flag not in ("1", "true", "yes"):
        return qs
    return qs.filter(validade__isnull=False).extra(
        where=["validade <= (CURRENT_DATE + COALESCE(dias_alerta_validade, 90) * INTERVAL '1 day')"],
    )


def _filtrar_por_categoria(qs, request):
    categoria_id = request.query_params.get("categoria_id")
    categoria = request.query_params.get("categoria")
    if categoria_id:
        try:
            return qs.filter(categoria_id=int(categoria_id))
        except (TypeError, ValueError):
            return qs.none()
    if not categoria:
        return qs
    cat = str(categoria).strip()
    if cat.isdigit():
        return qs.filter(categoria_id=int(cat))
    return qs.filter(categoria__slug=normalizar_slug_categoria(cat))
