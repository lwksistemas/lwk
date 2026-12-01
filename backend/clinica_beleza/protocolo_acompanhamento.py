"""Acompanhamento derivado do contrato de protocolo (sem campo status no banco)."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from django.utils import timezone

_STATUS_IGNORADO = ("CANCELLED", "NO_SHOW")
_STATUS_CONCLUIDO = "COMPLETED"
_STATUS_ABERTO = (
    "SCHEDULED",
    "PENDING",
    "CLIENT_CONFIRMED",
    "PHONE_CONFIRMED",
    "CONFIRMED",
    "IN_PROGRESS",
)


def agendamentos_vivos(contrato) -> list:
    return [
        item for item in contrato.agendamentos.all()
        if item.status not in _STATUS_IGNORADO
    ]


def contrato_tem_agendamento_vivo(contrato) -> bool:
    return any(item.status not in _STATUS_IGNORADO for item in contrato.agendamentos.all())


def derivar_situacao_contrato(*, sessoes: int, status_lista: list[str]) -> str:
    """Situação do pacote a partir dos status das sessões (sem migration)."""
    if not status_lista:
        return "aguardando_inicio"
    vivos = [s for s in status_lista if s not in _STATUS_IGNORADO]
    concluidos = sum(1 for s in status_lista if s == _STATUS_CONCLUIDO)
    contratadas = max(1, int(sessoes or 1))
    if not vivos:
        return "cancelado"
    if concluidos >= contratadas:
        return "concluido"
    if concluidos > 0:
        return "em_andamento"
    return "aguardando_inicio"


def _decimal(valor) -> Decimal:
    try:
        return Decimal(str(valor or 0))
    except Exception:
        return Decimal("0.00")


def _somar_recebido_payments(payments) -> Decimal:
    total = Decimal("0.00")
    for payment in payments:
        try:
            total += _decimal(payment.valor_pago_parcelas)
        except Exception:
            total += _decimal(getattr(payment, "amount", 0))
    return total.quantize(Decimal("0.01"))


def _proxima_sessao(vivos: list, *, agora: datetime | None = None) -> dict | None:
    agora = agora or timezone.now()
    futuros = [
        item for item in vivos
        if item.status in _STATUS_ABERTO and getattr(item, "date", None) and item.date >= agora
    ]
    futuros.sort(key=lambda item: (item.date, item.id))
    if not futuros:
        abertos = [item for item in vivos if item.status in _STATUS_ABERTO]
        abertos.sort(key=lambda item: (getattr(item, "date", None) or agora, item.id))
        if not abertos:
            return None
        item = abertos[0]
    else:
        item = futuros[0]
    return {
        "appointment_id": item.id,
        "sessao_numero": getattr(item, "sessao_numero", None),
        "data": item.date.isoformat() if item.date else None,
        "status": item.status,
    }


def montar_acompanhamento_contrato(contrato, *, payments=None, agora: datetime | None = None) -> dict:
    """Contagens, progresso, situação, recebido e saldo para cartões / financeiro."""
    status_lista = [item.status for item in contrato.agendamentos.all()]
    vivos = [item for item in contrato.agendamentos.all() if item.status not in _STATUS_IGNORADO]
    concluidas = sum(1 for item in contrato.agendamentos.all() if item.status == _STATUS_CONCLUIDO)
    agendadas = sum(1 for item in vivos if item.status in _STATUS_ABERTO)
    contratadas = max(1, int(contrato.sessoes or 1))
    restantes = max(0, contratadas - concluidas)
    situacao = derivar_situacao_contrato(sessoes=contratadas, status_lista=status_lista)
    progresso = min(100, round((concluidas / contratadas) * 100)) if contratadas else 0

    if payments is None:
        from .financeiro_service import payments_visiveis_financeiro
        from .models import Payment

        appt_ids = [item.id for item in vivos]
        payments = list(
            payments_visiveis_financeiro(
                Payment.objects.filter(appointment_id__in=appt_ids),
            ).prefetch_related("parcelas"),
        ) if appt_ids else []

    recebido = _somar_recebido_payments(payments)
    valor_total = _decimal(contrato.valor_total).quantize(Decimal("0.01"))
    saldo = max(Decimal("0.00"), (valor_total - recebido)).quantize(Decimal("0.01"))
    profissional = getattr(contrato, "professional", None)

    return {
        "sessoes_contratadas": contratadas,
        "sessoes_realizadas": concluidas,
        "sessoes_agendadas": agendadas,
        "sessoes_restantes": restantes,
        "sessoes_agenda": len(vivos),
        "progresso_percentual": progresso,
        "situacao": situacao,
        "valor_total": str(valor_total),
        "valor_recebido": str(recebido),
        "saldo": str(saldo),
        "proxima_sessao": _proxima_sessao(vivos, agora=agora),
        "forma_cobranca": (contrato.forma_cobranca or "").strip(),
        "created_at": contrato.created_at.isoformat() if getattr(contrato, "created_at", None) else None,
        "data_inicio": contrato.data_inicio.isoformat() if contrato.data_inicio else None,
        "profissional_id": getattr(profissional, "id", None),
        "profissional_nome": getattr(profissional, "nome", "") or "",
        "pode_reagendar": len(vivos) == 0,
    }
