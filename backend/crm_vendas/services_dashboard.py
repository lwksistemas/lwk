"""Service layer para o Dashboard do CRM Vendas.
Extraído de views.dashboard_data (refatoração #4 — SRP).
"""
import logging
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from .periodo import (
    PERIODOS_PIPELINE_CRIACAO_ESTRITA,
    calcular_intervalo_datas,
)
from .periodo import (
    filtro_fechamento_no_periodo as _filtro_fechamento_no_periodo,
)
from .utils import get_vendedor_destino_merge_loja

logger = logging.getLogger(__name__)

ETAPAS_EM_ANDAMENTO = ["prospecting", "qualification", "proposal", "negotiation"]
ETAPAS_PIPELINE = ["prospecting", "qualification", "proposal", "negotiation", "closed_won", "closed_lost"]


def _filtro_oportunidades_abertas_periodo(periodo, data_inicio, data_fim):
    """Etapas abertas no dashboard conforme o tipo de período."""
    base = Q(etapa__in=ETAPAS_EM_ANDAMENTO)
    if periodo in PERIODOS_PIPELINE_CRIACAO_ESTRITA:
        return base & Q(created_at__date__gte=data_inicio, created_at__date__lte=data_fim)
    return base

_ATIVIDADE_VALUES = (
    "id", "titulo", "tipo", "data", "concluido", "observacoes", "lead__nome",
)


def _filtro_atividades_vendedor(vendedor_id):
    """Mesma visibilidade do calendário: oportunidade, lead ou tarefa atribuída ao vendedor."""
    return (
        Q(oportunidade__vendedor_id=vendedor_id)
        | Q(lead__oportunidades__vendedor_id=vendedor_id)
        | Q(lead__vendedor_id=vendedor_id)
        | Q(criado_por_vendedor_id=vendedor_id)
    )


def _serializar_atividades_dashboard(rows):
    out = []
    for a in rows:
        item = dict(a)
        item["lead_nome"] = (item.pop("lead__nome", None) or "").strip()
        if item.get("data"):
            data_val = item["data"]
            item["data"] = data_val.isoformat() if hasattr(data_val, "isoformat") else str(data_val)
        out.append(item)
    return out


def _fetch_proximas_atividades(atividades_qs, limit=10):
    """Próximas tarefas pendentes a partir de hoje (mesma lógica do calendário).
    Não inclui tarefas antigas nem fallback sem filtro de data.
    """
    agora = timezone.now()
    inicio_hoje = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    fim_janela = inicio_hoje + timedelta(days=60)

    proximas = list(
        atividades_qs.filter(
            concluido=False,
            data__gte=inicio_hoje,
            data__lte=fim_janela,
        )
        .order_by("data")
        .values(*_ATIVIDADE_VALUES)[:limit],
    )
    return _serializar_atividades_dashboard(proximas)


def empty_dashboard_response():
    return {
        "leads": 0,
        "oportunidades": 0,
        "receita": 0,
        "qtd_vendas_ganhas": 0,
        "pipeline_aberto": 0,
        "oportunidades_em_andamento": 0,
        "valor_perdido": 0,
        "meta_vendas": 0,
        "taxa_conversao": 0,
        "pipeline_por_etapa": [],
        "atividades_hoje": [],
        "performance_vendedores": [],
        "comissao_total_mes": 0,
        "serie_mes": [],
        "serie_agrupamento": "dia",
        "serie_periodo": None,
    }


def _dia_fechamento_ganho(row) -> str | None:
    """Data de referência da venda ganha (YYYY-MM-DD)."""
    dia = row.get("data_fechamento_ganho") or row.get("data_fechamento")
    if dia is None:
        created = row.get("created_at")
        if created is None:
            return None
        dia = created.date() if hasattr(created, "date") else created
    if hasattr(dia, "isoformat"):
        return dia.isoformat()
    return str(dia)[:10]


def _resolver_agrupamento_serie(periodo, data_inicio, data_fim, agrupamento_param=None):
    """dia | mes | trimestre | semestre | ano — default conforme o período."""
    raw = (agrupamento_param or "").strip().lower()
    if raw in ("dia", "mes", "trimestre", "semestre", "ano"):
        return raw
    if periodo in ("mes_atual", "mes_passado", "hoje", "ontem", "semana_atual", "semana_passada"):
        return "dia"
    if periodo in ("trimestre_atual", "semestre_atual"):
        return "mes"
    if periodo in ("ano_atual", "este_ano"):
        return "mes"
    # personalizado / outros: escolhe pela duração
    dias = max(0, (data_fim - data_inicio).days) + 1
    if dias <= 62:
        return "dia"
    if dias <= 800:
        return "mes"
    return "ano"


def _chave_periodo(dia, agrupamento: str) -> tuple[str, str]:
    """Retorna (chave_ordenacao, rotulo) para o bucket da série."""
    from datetime import date

    if isinstance(dia, str):
        y, m, d = (int(x) for x in dia[:10].split("-"))
        dia = date(y, m, d)
    if agrupamento == "dia":
        return dia.isoformat(), f"{dia.day:02d}/{dia.month:02d}"
    if agrupamento == "mes":
        return f"{dia.year}-{dia.month:02d}", f"{dia.month:02d}/{dia.year}"
    if agrupamento == "trimestre":
        tri = (dia.month - 1) // 3 + 1
        return f"{dia.year}-T{tri}", f"T{tri}/{dia.year}"
    if agrupamento == "semestre":
        sem = 1 if dia.month <= 6 else 2
        return f"{dia.year}-S{sem}", f"S{sem}/{dia.year}"
    return f"{dia.year}", str(dia.year)


def _buckets_serie(data_inicio, data_fim, agrupamento: str) -> list[tuple[str, str]]:
    """Lista ordenada de (chave, rótulo) cobrindo o intervalo."""
    from datetime import date

    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    if agrupamento == "dia":
        cursor = data_inicio
        while cursor <= data_fim:
            k, rotulo = _chave_periodo(cursor, "dia")
            out.append((k, rotulo))
            cursor += timedelta(days=1)
        return out

    if agrupamento == "mes":
        y, m = data_inicio.year, data_inicio.month
        while date(y, m, 1) <= data_fim:
            k, rotulo = _chave_periodo(date(y, m, 1), "mes")
            if k not in seen:
                seen.add(k)
                out.append((k, rotulo))
            if m == 12:
                y, m = y + 1, 1
            else:
                m += 1
        return out

    if agrupamento == "trimestre":
        y = data_inicio.year
        tri = (data_inicio.month - 1) // 3 + 1
        while True:
            mes_ini = (tri - 1) * 3 + 1
            ref = date(y, mes_ini, 1)
            if ref > data_fim:
                break
            k, rotulo = _chave_periodo(ref, "trimestre")
            if k not in seen:
                seen.add(k)
                out.append((k, rotulo))
            tri += 1
            if tri > 4:
                tri = 1
                y += 1
        return out

    if agrupamento == "semestre":
        y = data_inicio.year
        sem = 1 if data_inicio.month <= 6 else 2
        while True:
            mes_ini = 1 if sem == 1 else 7
            ref = date(y, mes_ini, 1)
            if ref > data_fim:
                break
            k, rotulo = _chave_periodo(ref, "semestre")
            if k not in seen:
                seen.add(k)
                out.append((k, rotulo))
            sem += 1
            if sem > 2:
                sem = 1
                y += 1
        return out

    # ano
    for y in range(data_inicio.year, data_fim.year + 1):
        k, rotulo = _chave_periodo(date(y, 1, 1), "ano")
        out.append((k, rotulo))
    return out


def _calcular_serie_mes(leads_qs, opp_qs, data_inicio, data_fim, filtro_opp_mes, agrupamento="dia"):
    """Série de vendas ganhas + leads, agregada por dia/mês/trimestre/semestre/ano."""
    from django.db.models.functions import TruncDate

    vendas_por_chave: dict[str, dict] = {}
    ganhos = (
        opp_qs.filter(etapa="closed_won")
        .filter(filtro_opp_mes)
        .values("valor", "data_fechamento_ganho", "data_fechamento", "created_at")
    )
    for row in ganhos:
        key_dia = _dia_fechamento_ganho(row)
        if not key_dia or key_dia < data_inicio.isoformat() or key_dia > data_fim.isoformat():
            continue
        chave, _rotulo = _chave_periodo(key_dia, agrupamento)
        bucket = vendas_por_chave.setdefault(chave, {"vendas": 0.0, "qtd_vendas": 0})
        bucket["vendas"] += float(row.get("valor") or 0)
        bucket["qtd_vendas"] += 1

    leads_por_chave: dict[str, int] = {}
    for r in (
        leads_qs.filter(created_at__date__gte=data_inicio, created_at__date__lte=data_fim)
        .annotate(dia=TruncDate("created_at"))
        .values("dia")
        .annotate(qtd=Count("id"))
    ):
        if not r.get("dia"):
            continue
        dia_s = r["dia"].isoformat() if hasattr(r["dia"], "isoformat") else str(r["dia"])[:10]
        chave, _ = _chave_periodo(dia_s, agrupamento)
        leads_por_chave[chave] = leads_por_chave.get(chave, 0) + int(r["qtd"] or 0)

    serie = []
    for chave, rotulo in _buckets_serie(data_inicio, data_fim, agrupamento):
        bucket = vendas_por_chave.get(chave, {"vendas": 0.0, "qtd_vendas": 0})
        serie.append({
            "data": chave,
            "rotulo": rotulo,
            "vendas": round(float(bucket["vendas"]), 2),
            "qtd_vendas": int(bucket["qtd_vendas"]),
            "leads": int(leads_por_chave.get(chave, 0)),
        })
    return serie


def _filtrar_querysets_por_vendedor(leads_qs, opp_qs, atividades_qs, vendedores_qs, vendedor_id, request_or_is_owner):
    """Aplica filtro de vendedor nas querysets. request_or_is_owner pode ser o vendedor_id apenas."""
    if vendedor_id is not None:
        leads_qs = leads_qs.filter(
            Q(oportunidades__vendedor_id=vendedor_id) | Q(vendedor_id=vendedor_id),
        ).distinct()
        opp_qs = opp_qs.filter(vendedor_id=vendedor_id)
        atividades_qs = atividades_qs.filter(_filtro_atividades_vendedor(vendedor_id)).distinct()
        vendedores_qs = vendedores_qs.filter(id=vendedor_id)
    return leads_qs, opp_qs, atividades_qs, vendedores_qs


def _calcular_performance_vendedores(vendedores_qs, opp_qs, data_inicio, data_fim, loja_id):
    """Calcula performance por vendedor + comissão total e faz merge de vendas sem vendedor.
    Retorna (performance_list, comissao_total_mes).
    """
    filtro_perf = _filtro_fechamento_no_periodo(data_inicio, data_fim, prefix="oportunidades")
    perf_qs = vendedores_qs.annotate(
        receita_mes=Sum("oportunidades__valor", filter=Q(oportunidades__etapa="closed_won") & filtro_perf),
        comissao_mes=Sum("oportunidades__valor_comissao", filter=Q(oportunidades__etapa="closed_won") & filtro_perf),
    )
    performance = [
        {"id": v.id, "nome": v.nome, "receita_mes": float(v.receita_mes or 0), "comissao_mes": float(v.comissao_mes or 0)}
        for v in perf_qs
    ]
    filtro_mes = _filtro_fechamento_no_periodo(data_inicio, data_fim)
    comissao_total_mes = opp_qs.filter(etapa="closed_won").filter(filtro_mes).aggregate(total=Sum("valor_comissao"))["total"] or 0
    _merge_vendas_sem_vendedor(performance, opp_qs, filtro_mes, loja_id)
    _aplicar_comissao_do_cadastro(performance, vendedores_qs, opp_qs, filtro_mes)
    performance.sort(key=lambda x: -x["receita_mes"])
    return performance, comissao_total_mes


def _aplicar_comissao_do_cadastro(performance, vendedores_qs, opp_qs, filtro_mes):
    """A comissão de cada vendedor segue a regra do cadastro, não o valor pago pela prestadora."""
    if not performance:
        return
    from .comissao_prestadora_service import comissao_exibida_vendedor

    ganhos = opp_qs.filter(etapa="closed_won").filter(filtro_mes)
    por_id = {vendedor.id: vendedor for vendedor in vendedores_qs.prefetch_related("comissoes_categoria")}
    for row in performance:
        vendedor = por_id.get(row["id"])
        if vendedor is None:
            continue
        row["comissao_mes"] = float(
            comissao_exibida_vendedor(ganhos.filter(vendedor_id=vendedor.id), vendedor)
        )


def _calcular_agregacoes_opp(opp_qs, filtro_opp_mes, filtro_abertas_periodo, data_inicio, data_fim):
    """Agrega métricas principais de oportunidades em uma única query."""
    agg = opp_qs.aggregate(
        total_oportunidades=Count("id"),
        receita=Sum("valor", filter=Q(etapa="closed_won") & filtro_opp_mes),
        pipeline_aberto=Sum("valor", filter=filtro_abertas_periodo),
        oportunidades_em_andamento=Count("id", filter=filtro_abertas_periodo),
        total_fechados=Count("id", filter=Q(etapa__in=["closed_won", "closed_lost"]) & (filtro_opp_mes | Q(etapa="closed_lost", data_fechamento_perdido__gte=data_inicio, data_fechamento_perdido__lte=data_fim))),
        total_ganhos=Count("id", filter=Q(etapa="closed_won") & filtro_opp_mes),
        valor_perdido=Sum("valor", filter=Q(etapa="closed_lost") & Q(data_fechamento_perdido__gte=data_inicio, data_fechamento_perdido__lte=data_fim)),
    )
    total_fechados = agg["total_fechados"] or 0
    total_ganhos = agg["total_ganhos"] or 0
    taxa_conversao = round((total_ganhos / total_fechados * 100), 1) if total_fechados else 0
    return agg, taxa_conversao


def _calcular_pipeline_por_etapa(opp_qs, filtro_abertas_periodo, data_inicio, data_fim):
    """Calcula pipeline por etapa (abertas + fechadas) para o período selecionado."""
    pipeline_aberto_map = {
        row["etapa"]: {"valor": float(row["valor"] or 0), "quantidade": row["qtd"] or 0}
        for row in opp_qs.filter(filtro_abertas_periodo).values("etapa").annotate(valor=Sum("valor"), qtd=Count("id"))
    }
    _filtro_fechado_periodo = (
        Q(data_fechamento_ganho__gte=data_inicio, data_fechamento_ganho__lte=data_fim)
        | Q(data_fechamento_perdido__gte=data_inicio, data_fechamento_perdido__lte=data_fim)
        | (Q(data_fechamento_ganho__isnull=True, data_fechamento_perdido__isnull=True) & Q(data_fechamento__gte=data_inicio, data_fechamento__lte=data_fim))
    )
    pipeline_fechado_map = {
        row["etapa"]: {"valor": float(row["valor"] or 0), "quantidade": row["qtd"] or 0}
        for row in opp_qs.filter(etapa__in=["closed_won", "closed_lost"]).filter(_filtro_fechado_periodo).values("etapa").annotate(valor=Sum("valor"), qtd=Count("id"))
    }
    pipeline_map = {**pipeline_aberto_map, **pipeline_fechado_map}
    return [
        {"etapa": e, **(pipeline_map.get(e, {"valor": 0, "quantidade": 0}))}
        for e in ETAPAS_PIPELINE
    ]


def _merge_vendas_sem_vendedor(performance_vendedores, opp_qs, filtro_opp_mes_direto, loja_id):
    """Agrega vendas sem vendedor ou de vendedor inativo ao entry do administrador."""
    base_fechadas = opp_qs.filter(etapa="closed_won").filter(filtro_opp_mes_direto)
    extras_agg = base_fechadas.filter(
        Q(vendedor_id__isnull=True) | Q(vendedor__is_active=False),
    ).aggregate(receita=Sum("valor"), comissao=Sum("valor_comissao"))
    rec_sem = float(extras_agg["receita"] or 0)
    com_sem = float(extras_agg["comissao"] or 0)
    if rec_sem <= 0 and com_sem <= 0:
        return
    admin_v = get_vendedor_destino_merge_loja(loja_id)
    if admin_v:
        for row in performance_vendedores:
            if row["id"] == admin_v.id:
                row["receita_mes"] += rec_sem
                row["comissao_mes"] += com_sem
                return
        performance_vendedores.append({"id": admin_v.id, "nome": admin_v.nome, "receita_mes": rec_sem, "comissao_mes": com_sem})
    else:
        performance_vendedores.append({"id": None, "nome": "Sem vendedor", "receita_mes": rec_sem, "comissao_mes": com_sem})


def build_dashboard_payload(loja_id, vendedor_id, periodo, data_inicio_param,
                            data_fim_param, vendedor_id_filtro, status_filtro, is_owner,
                            serie_agrupamento=None):
    """Constrói o payload do dashboard. Lógica pura sem HTTP.
    Raises em caso de erro de banco (ProgrammingError, OperationalError).
    """
    from .models import Atividade, Lead, Oportunidade, Vendedor

    leads_qs = Lead.objects.all()
    opp_qs = Oportunidade.objects.all()
    atividades_qs = Atividade.objects.all()
    vendedores_qs = Vendedor.objects.filter(is_active=True)

    leads_qs, opp_qs, atividades_qs, vendedores_qs = _filtrar_querysets_por_vendedor(
        leads_qs, opp_qs, atividades_qs, vendedores_qs, vendedor_id, None,
    )
    if is_owner and vendedor_id_filtro and vendedor_id_filtro != "todos":
        try:
            vid = int(vendedor_id_filtro)
            leads_qs, opp_qs, atividades_qs, vendedores_qs = _filtrar_querysets_por_vendedor(
                leads_qs, opp_qs, atividades_qs, vendedores_qs, vid, None,
            )
        except (ValueError, TypeError):
            pass

    data_inicio, data_fim = calcular_intervalo_datas(periodo, data_inicio_param, data_fim_param)
    agrupamento = _resolver_agrupamento_serie(periodo, data_inicio, data_fim, serie_agrupamento)

    # Filtro de status
    if status_filtro == "abertas":
        opp_qs = opp_qs.filter(etapa__in=ETAPAS_EM_ANDAMENTO)
    elif status_filtro == "fechadas":
        opp_qs = opp_qs.filter(etapa__in=["closed_won", "closed_lost"])

    filtro_opp_mes = _filtro_fechamento_no_periodo(data_inicio, data_fim)
    filtro_abertas_periodo = _filtro_oportunidades_abertas_periodo(periodo, data_inicio, data_fim)

    agg, taxa_conversao = _calcular_agregacoes_opp(opp_qs, filtro_opp_mes, filtro_abertas_periodo, data_inicio, data_fim)

    pipeline_por_etapa = _calcular_pipeline_por_etapa(opp_qs, filtro_abertas_periodo, data_inicio, data_fim)

    atividades_data = _fetch_proximas_atividades(atividades_qs, limit=10)
    performance_vendedores, comissao_total_mes = _calcular_performance_vendedores(
        vendedores_qs, opp_qs, data_inicio, data_fim, loja_id,
    )
    if vendedor_id is not None:
        from .comissao_prestadora_service import comissao_exibida_vendedor

        vendedor = (
            Vendedor.objects.filter(pk=vendedor_id)
            .prefetch_related("comissoes_categoria")
            .first()
        )
        comissao_total_mes = comissao_exibida_vendedor(
            opp_qs.filter(etapa="closed_won").filter(filtro_opp_mes),
            vendedor,
        )
        for row in performance_vendedores:
            if row["id"] == vendedor_id:
                row["comissao_mes"] = float(comissao_total_mes)

    leads_periodo = leads_qs.filter(
        created_at__date__gte=data_inicio, created_at__date__lte=data_fim,
    ).count()
    qtd_vendas_ganhas = int(agg.get("total_ganhos") or 0)
    serie_mes = _calcular_serie_mes(
        leads_qs, opp_qs, data_inicio, data_fim, filtro_opp_mes, agrupamento=agrupamento,
    )

    return {
        "leads": leads_periodo,
        "oportunidades": agg["total_oportunidades"] or 0,
        "receita": float(agg["receita"] or 0),
        "qtd_vendas_ganhas": qtd_vendas_ganhas,
        "pipeline_aberto": float(agg["pipeline_aberto"] or 0),
        "oportunidades_em_andamento": agg["oportunidades_em_andamento"] or 0,
        "valor_perdido": float(agg.get("valor_perdido") or 0),
        "meta_vendas": 0,
        "taxa_conversao": taxa_conversao,
        "pipeline_por_etapa": pipeline_por_etapa,
        "atividades_hoje": atividades_data,
        "performance_vendedores": performance_vendedores,
        "comissao_total_mes": float(comissao_total_mes),
        "serie_mes": serie_mes,
        "serie_agrupamento": agrupamento,
        "serie_periodo": {
            "inicio": data_inicio.isoformat(),
            "fim": data_fim.isoformat(),
        },
    }
