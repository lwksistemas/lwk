"""Serviços de pacientes — resumo, filtros e arquivamento seguro."""
from __future__ import annotations

from django.db.models import F, Q, QuerySet
from django.utils import timezone


def q_cadastro_incompleto() -> Q:
    """Cadastro incompleto: ativo sem telefone e sem CPF.

    Nome já é obrigatório. E-mail, endereço, sexo, foto, convênio e
    data de nascimento não entram no critério.
    """
    telefone_vazio = Q(telefone__isnull=True) | Q(telefone="")
    cpf_vazio = Q(cpf__isnull=True) | Q(cpf="")
    return Q(is_active=True) & telefone_vazio & cpf_vazio


def aplicar_filtros_extras_pacientes(queryset: QuerySet, params) -> QuerySet:
    """Filtros avançados: convenio, aniversariantes, incompletos, novos_mes."""
    incompletos = (params.get("incompletos") or "").strip().lower()
    if incompletos in ("1", "true", "sim", "yes"):
        queryset = queryset.filter(q_cadastro_incompleto())

    aniversariantes = (params.get("aniversariantes") or "").strip().lower()
    if aniversariantes in ("1", "true", "sim", "yes"):
        from django.db.models.functions import ExtractDay

        mes = timezone.localdate().month
        queryset = (
            queryset.filter(data_nascimento__isnull=False, data_nascimento__month=mes)
            .annotate(_dia_aniversario=ExtractDay("data_nascimento"))
            .order_by("_dia_aniversario", "nome")
        )

    novos_mes = (params.get("novos_mes") or "").strip().lower()
    if novos_mes in ("1", "true", "sim", "yes"):
        from datetime import datetime, time

        hoje = timezone.localdate()
        tz = timezone.get_current_timezone()
        inicio_mes = timezone.make_aware(datetime.combine(hoje.replace(day=1), time.min), tz)
        if hoje.month == 12:
            proximo = hoje.replace(year=hoje.year + 1, month=1, day=1)
        else:
            proximo = hoje.replace(month=hoje.month + 1, day=1)
        fim_mes = timezone.make_aware(datetime.combine(proximo, time.min), tz)
        queryset = queryset.filter(created_at__gte=inicio_mes, created_at__lt=fim_mes)

    convenio_raw = (params.get("convenio") or "").strip().lower()
    if convenio_raw in ("particular", "null", "none", "0"):
        queryset = queryset.filter(Q(convenio__isnull=True) | Q(convenio__is_active=False))
    elif convenio_raw.isdigit():
        queryset = queryset.filter(convenio_id=int(convenio_raw), convenio__is_active=True)

    return queryset


def resumo_pacientes() -> dict:
    """Indicadores da carteira de clientes (dados reais da loja)."""
    from datetime import datetime, time

    from .models import Patient

    hoje = timezone.localdate()
    tz = timezone.get_current_timezone()
    inicio_mes = timezone.make_aware(datetime.combine(hoje.replace(day=1), time.min), tz)
    if hoje.month == 12:
        proximo = hoje.replace(year=hoje.year + 1, month=1, day=1)
    else:
        proximo = hoje.replace(month=hoje.month + 1, day=1)
    fim_mes = timezone.make_aware(datetime.combine(proximo, time.min), tz)

    ativos = Patient.objects.filter(is_active=True, unificado_em__isnull=True)
    novos_mes = ativos.filter(created_at__gte=inicio_mes, created_at__lt=fim_mes)
    aniversariantes = ativos.filter(
        data_nascimento__isnull=False,
        data_nascimento__month=hoje.month,
    )
    incompletos = Patient.objects.filter(q_cadastro_incompleto())
    return {
        "total": ativos.count(),
        "novos_mes": novos_mes.count(),
        "aniversariantes_mes": aniversariantes.count(),
        "incompletos": incompletos.count(),
    }


def arquivar_paciente(obj) -> dict:
    """Sempre soft-delete: preserva histórico e cancela agendamentos futuros em aberto."""
    from .models import Appointment
    from .models.appointments import APPOINTMENT_STATUSES_EM_ABERTO

    agora = timezone.now()
    canceladas = 0
    if obj.is_active:
        canceladas = Appointment.objects.filter(
            patient=obj,
            date__gte=agora,
            status__in=APPOINTMENT_STATUSES_EM_ABERTO,
        ).update(status="CANCELLED", updated_at=agora, version=F("version") + 1)
        obj.is_active = False
        obj.save()
    return {
        "message": (
            f"Cliente arquivado. {canceladas} agendamento(s) futuro(s) cancelado(s)."
            if canceladas
            else "Cliente arquivado."
        ),
        "is_active": False,
        "canceladas": canceladas,
    }


def reativar_paciente(obj) -> dict:
    """Reativa cliente arquivado. Cadastro unificado permanece apontando para o principal."""
    if obj.unificado_em_id:
        from .codigo_cliente import formatar_codigo_cliente

        raise ValueError(
            f"Este cadastro foi unificado ao {formatar_codigo_cliente(obj.unificado_em_id)}."
        )
    if not obj.is_active:
        obj.is_active = True
        obj.save()
    return {"message": "Cliente reativado.", "is_active": True}
