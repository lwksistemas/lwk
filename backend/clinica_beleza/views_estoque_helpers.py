"""Helpers de listagem/paginação/filtro de produtos de estoque."""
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
    "validade", "lote", "numero_nota", "dias_alerta_validade", "exige_lote", "ncm",
    "observacoes", "is_active", "created_at", "updated_at",
)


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


def _paginate_produtos_values(queryset, request):
    """Lista produtos via .values() usando paginação padrão."""
    response = paginate_queryset(
        queryset.values(*_PRODUTO_VALUES_FIELDS),
        request,
        to_representation=_produto_values_row,
    )
    data = response.data
    if isinstance(data, list):
        response.data = _enrich_quantidade_utilizavel(data)
    elif isinstance(data, dict) and isinstance(data.get("results"), list):
        data["results"] = _enrich_quantidade_utilizavel(data["results"])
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
