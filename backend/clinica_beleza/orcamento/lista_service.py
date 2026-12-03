"""Lista global e resumo de orçamentos (módulo Orçamentos)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import Count, DateField, Q, Sum, Value
from django.db.models.expressions import RawSQL
from django.db.models.functions import Coalesce
from django.utils.dateparse import parse_date

from clinica_beleza.models.orcamento import OrcamentoConsulta
from clinica_beleza.patient_search import digits_only, sanitize_search_term

TZ_CLINICA = ZoneInfo("America/Sao_Paulo")
TZ_CLINICA_NAME = "America/Sao_Paulo"

STATUS_PENDENTES = ("RASCUNHO", "ENVIADO")


def data_validade_orcamento(created_at, validade_dias: int) -> date:
    """Data limite do orçamento (created_at + validade_dias)."""
    base = created_at
    if isinstance(base, datetime):
        base = base.astimezone(TZ_CLINICA).date()
    elif not isinstance(base, date):
        base = date.today()
    dias = max(1, int(validade_dias or 30))
    return base + timedelta(days=dias)


def _hoje_clinica() -> date:
    return datetime.now(TZ_CLINICA).date()


def annotate_data_validade(qs):
    """Data de validade calculada no banco (fuso da clínica).

    Colunas qualificadas com a tabela do orçamento — select_related em
    patient/professional também tem created_at e deixaria o SQL ambíguo.
    """
    tabela = OrcamentoConsulta._meta.db_table
    return qs.annotate(
        _data_validade=RawSQL(
            f"(timezone(%s, {tabela}.created_at))::date"
            f" + GREATEST(COALESCE({tabela}.validade_dias, 30), 1)",
            [TZ_CLINICA_NAME],
            output_field=DateField(),
        ),
    )


def filtrar_nao_vencidos(qs, *, hoje: date | None = None):
    """Mantém só orçamentos ainda dentro da validade."""
    ref = hoje or _hoje_clinica()
    return annotate_data_validade(qs).filter(_data_validade__gte=ref)


def _serializar_orcamento_lista(orc: OrcamentoConsulta, *, hoje: date | None = None) -> dict:
    ref = hoje or _hoje_clinica()
    validade = data_validade_orcamento(orc.created_at, orc.validade_dias)
    vencido = validade < ref
    return {
        "id": orc.id,
        "consulta_id": orc.consulta_id,
        "patient_id": orc.patient_id,
        "patient_name": orc.patient.nome if orc.patient else "",
        "patient_foto_url": getattr(orc.patient, "foto_url", None) or None,
        "professional_id": orc.professional_id,
        "professional_name": orc.professional.nome if orc.professional else "",
        "observacoes": orc.observacoes,
        "valor_total": str(orc.valor_total),
        "validade_dias": orc.validade_dias,
        "data_validade": validade.isoformat(),
        "vencido": vencido and orc.status in STATUS_PENDENTES,
        "status": orc.status,
        "enviado_email": orc.enviado_email,
        "enviado_whatsapp": orc.enviado_whatsapp,
        "data_envio": orc.data_envio.isoformat() if orc.data_envio else None,
        "decisao_em": orc.decisao_em.isoformat() if getattr(orc, "decisao_em", None) else None,
        "decisao_por": getattr(orc, "decisao_por", "") or "",
        "decisao_origem": getattr(orc, "decisao_origem", "") or "",
        "created_at": orc.created_at.isoformat() if orc.created_at else None,
    }


def aplicar_busca_orcamentos(qs, search: str):
    """Busca por cliente (nome/CPF/telefone) ou número do orçamento."""
    search = sanitize_search_term(search)
    if not search:
        return qs
    digits = digits_only(search)
    q = Q(patient__nome__icontains=search)
    if search.isdigit():
        q |= Q(id=int(search))
    elif digits.isdigit() and 1 <= len(digits) <= 8:
        try:
            q |= Q(id=int(digits))
        except (TypeError, ValueError):
            pass
    if len(digits) >= 3:
        q |= (
            Q(patient__cpf__icontains=search)
            | Q(patient__telefone__icontains=search)
            | Q(patient__cpf__icontains=digits)
            | Q(patient__telefone__icontains=digits)
        )
    return qs.filter(q).distinct()


def filtrar_orcamentos_lista(qs, params):
    """Filtros da listagem global: busca, status/vista, profissional e período."""
    qs = aplicar_busca_orcamentos(qs, params.get("search") or "")

    vista = (params.get("vista") or "").strip().lower()
    status = (params.get("status") or "").strip().upper()
    if vista == "pendentes":
        # Pendentes = rascunho/enviado ainda dentro da validade (vencidos saem do indicador).
        qs = filtrar_nao_vencidos(qs.filter(status__in=STATUS_PENDENTES))
    elif vista == "aceitos" or status == "ACEITO":
        qs = qs.filter(status="ACEITO")
    elif vista == "recusados" or status == "RECUSADO":
        qs = qs.filter(status="RECUSADO")
    elif status in ("RASCUNHO", "ENVIADO", "ACEITO", "RECUSADO"):
        qs = qs.filter(status=status)

    if professional_id := params.get("professional") or params.get("professional_id"):
        try:
            qs = qs.filter(professional_id=int(professional_id))
        except (TypeError, ValueError):
            pass

    inicio = parse_date(str(params.get("data_inicio") or "")) if params.get("data_inicio") else None
    fim = parse_date(str(params.get("data_fim") or "")) if params.get("data_fim") else None
    if inicio:
        qs = qs.filter(created_at__date__gte=inicio)
    if fim:
        qs = qs.filter(created_at__date__lte=fim)

    return qs.select_related("patient", "professional").order_by("-created_at", "-id")


def resumo_orcamentos(params) -> dict:
    """Indicadores: pendentes/aceitos/recusados + totais (ignoram vista/status da lista).

    Pendentes e total em aberto consideram só orçamentos ainda válidos
    (vencidos não entram no indicador).
    """
    params_base = {}
    for key in params.keys():
        if key in ("vista", "status", "page", "page_size", "lista"):
            continue
        params_base[key] = params.get(key)
    qs = filtrar_orcamentos_lista(OrcamentoConsulta.objects.all(), params_base)
    pendentes_qs = filtrar_nao_vencidos(qs.filter(status__in=STATUS_PENDENTES))
    pendentes_ids = list(pendentes_qs.values_list("id", flat=True))
    agg = qs.aggregate(
        aceitos=Count("id", filter=Q(status="ACEITO")),
        recusados=Count("id", filter=Q(status="RECUSADO")),
        total_aceito=Coalesce(
            Sum("valor_total", filter=Q(status="ACEITO")),
            Value(Decimal("0")),
        ),
    )
    total_em_aberto = (
        qs.filter(id__in=pendentes_ids).aggregate(
            total=Coalesce(Sum("valor_total"), Value(Decimal("0"))),
        )["total"]
        if pendentes_ids
        else Decimal("0")
    )
    return {
        "pendentes": len(pendentes_ids),
        "aceitos": int(agg["aceitos"] or 0),
        "recusados": int(agg["recusados"] or 0),
        "total_em_aberto": float(total_em_aberto or 0),
        "total_aceito": float(agg["total_aceito"] or 0),
    }
