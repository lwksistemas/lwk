"""Helpers compartilhados das views de consulta."""
from django.db.models import Q
from django.db.models.functions import Coalesce
from rest_framework import status
from rest_framework.response import Response

from ..models import Consulta, Patient


def q_consultas_aguardando_inicio():
    """Fila da recepção: cliente presente ainda não iniciado, ou em atendimento.

    Inclui RECEBER/SCHEDULED com agenda IN_PROGRESS para não perder consulta
    cujo pagamento foi corrigido no meio do atendimento.
    """
    return (
        Q(
            status__in=("SCHEDULED", "RECEBER"),
            appointment__status__in=("CONFIRMED", "IN_PROGRESS"),
        )
        | Q(status="IN_PROGRESS")
    )


# Ordem cronológica crescente (data/hora completos). Status não fura a fila.
ORDEM_FILA_INICIAR = ("fila_quando", "numero", "created_at")


def aplicar_ordem_fila_iniciar(qs):
    return qs.annotate(
        fila_quando=Coalesce("appointment__date", "data_inicio", "created_at"),
    ).order_by(*ORDEM_FILA_INICIAR)


def aplicar_ordem_finalizados(qs):
    """Finalizados: do mais recente para o mais antigo (data/hora completos)."""
    return qs.annotate(
        ordem_quando=Coalesce("appointment__date", "data_fim", "data_inicio", "created_at"),
    ).order_by("-ordem_quando", "-id")

_DEFAULT_SELECT = (
    "patient",
    "professional",
    "procedure",
    "protocol",
    "appointment",
    "appointment__nome_agenda",
    "local_atendimento",
    "convenio",
)
_DEFAULT_PREFETCH = (
    "appointment__appointment_procedures__procedure__termo_template",
    "appointment__payment_set",
)


def get_consulta_or_404(pk, select_related=None, prefetch_related=None):
    """Busca consulta com select/prefetch padrão ou retorna (None, Response 404)."""
    if select_related is None:
        select_related = _DEFAULT_SELECT
    if prefetch_related is None:
        prefetch_related = _DEFAULT_PREFETCH
    try:
        consulta = (
            Consulta.objects.select_related(*select_related)
            .prefetch_related(*prefetch_related)
            .get(pk=pk)
        )
        return consulta, None
    except Consulta.DoesNotExist:
        return None, Response({"error": "Consulta não encontrada"}, status=status.HTTP_404_NOT_FOUND)


def get_patient_or_404(patient_id):
    """Busca paciente ou retorna (None, Response 404)."""
    try:
        return Patient.objects.get(pk=patient_id), None
    except Patient.DoesNotExist:
        return None, Response({"error": "Cliente não encontrado"}, status=status.HTTP_404_NOT_FOUND)
