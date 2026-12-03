"""Filtros e totais da lista de consultas (controle financeiro da secretaria)."""
from __future__ import annotations

from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import DecimalField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils.dateparse import parse_date

from .models.financeiro import Payment, PaymentParcela
from .patient_search import digits_only, sanitize_search_term

TZ_CLINICA = ZoneInfo("America/Sao_Paulo")


def _params_sem_vista(params) -> dict:
    """Indicadores/totais ignoram fila/status da listagem (só período, profissional, busca…)."""
    out = {}
    for key in params.keys():
        if key in ("fila", "status"):
            continue
        out[key] = params.get(key)
    return out


def aplicar_busca_consultas(qs, search: str):
    """Busca por cliente (nome/CPF/telefone) ou procedimento — em todos os registros filtrados."""
    search = sanitize_search_term(search)
    if not search:
        return qs
    digits = digits_only(search)
    q = (
        Q(patient__nome__icontains=search)
        | Q(procedure__nome__icontains=search)
        | Q(appointment__appointment_procedures__procedure__nome__icontains=search)
    )
    if len(digits) >= 3:
        q |= (
            Q(patient__cpf__icontains=search)
            | Q(patient__telefone__icontains=search)
            | Q(patient__cpf__icontains=digits)
            | Q(patient__telefone__icontains=digits)
        )
    return qs.filter(q).distinct()


def filtrar_consultas_lista(qs, params):
    """Aplica paciente, profissional, status, fila, busca e período (data do agendamento)."""
    from .views_consultas.helpers import (
        aplicar_ordem_fila_iniciar,
        aplicar_ordem_finalizados,
        q_consultas_aguardando_inicio,
    )

    if patient_id := params.get("patient"):
        qs = qs.filter(patient_id=patient_id)
    if professional_id := params.get("professional"):
        qs = qs.filter(professional_id=professional_id)
    if st := params.get("status"):
        qs = qs.filter(status=st)
    if appointment_id := params.get("appointment"):
        qs = qs.filter(appointment_id=appointment_id)

    qs = aplicar_busca_consultas(qs, params.get("search") or "")

    inicio = parse_date(str(params.get("data_inicio") or "")) if params.get("data_inicio") else None
    fim = parse_date(str(params.get("data_fim") or "")) if params.get("data_fim") else None
    if inicio or fim:
        qs = qs.annotate(
            data_lista=TruncDate(
                Coalesce("appointment__date", "data_inicio"),
                tzinfo=TZ_CLINICA,
            ),
        )
        if inicio:
            qs = qs.filter(data_lista__gte=inicio)
        if fim:
            qs = qs.filter(data_lista__lte=fim)

    if (params.get("fila") or "").strip().lower() == "iniciar":
        qs = aplicar_ordem_fila_iniciar(qs.filter(q_consultas_aguardando_inicio()))
    elif (params.get("status") or "").strip().upper() == "COMPLETED":
        qs = aplicar_ordem_finalizados(qs)
    elif (params.get("ordem") or "").strip().lower() == "nome":
        qs = qs.order_by("patient__nome", "patient_id", "-data_inicio", "-id")
    return qs


def resumo_financeiro_consultas(qs) -> dict:
    """Soma o que já entrou e o saldo em aberto das consultas filtradas."""
    pago_sq = (
        PaymentParcela.objects.filter(payment_id=OuterRef("pk"), status="PAID")
        .values("payment_id")
        .annotate(total=Sum("valor"))
        .values("total")[:1]
    )
    payments = (
        Payment.objects.filter(appointment_id__in=qs.values("appointment_id"))
        .exclude(status="CANCELLED")
        .annotate(
            pago_parcelas=Coalesce(
                Subquery(pago_sq, output_field=DecimalField(max_digits=12, decimal_places=2)),
                Value(Decimal("0")),
            ),
        )
    )
    total_pago = Decimal("0")
    a_receber = Decimal("0")
    vendas_produtos = Decimal("0")
    for payment in payments.iterator(chunk_size=500):
        pago = Decimal(str(payment.pago_parcelas or 0))
        if pago <= 0 and payment.status in ("PAID", "PARTIAL", "DRAFT"):
            pago = Decimal(str(payment.amount or 0))
        total = payment.valor_total if payment.valor_total is not None else Decimal(str(payment.amount or 0))
        total_pago += pago
        vendas_produtos += Decimal(str(getattr(payment, "valor_produtos", 0) or 0))
        saldo = total - pago
        if saldo > 0:
            a_receber += saldo
    return {
        "total_pago": float(total_pago),
        "a_receber": float(a_receber),
        "vendas_produtos": float(vendas_produtos),
    }


def resumo_indicadores_consultas(qs) -> dict:
    """Totais financeiros + contagens dos indicadores (independentes da vista da lista)."""
    from .views_consultas.helpers import q_consultas_aguardando_inicio

    dados = resumo_financeiro_consultas(qs)
    dados["para_iniciar"] = qs.filter(q_consultas_aguardando_inicio()).count()
    dados["finalizados"] = qs.filter(status="COMPLETED").count()
    return dados
