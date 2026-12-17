"""Sinais — invalidação de cache do dashboard."""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Appointment, AppointmentProcedure, Consulta, Payment
from .utils import invalidate_dashboard_cache


def _invalidate_from_payment(payment):
    if not payment.loja_id:
        return
    mes, ano = None, None
    if payment.payment_date:
        d = payment.payment_date.date()
        mes, ano = d.month, d.year
    invalidate_dashboard_cache(payment.loja_id, mes=mes, ano=ano)


def _invalidate_from_appointment(appt):
    if not appt.loja_id:
        return
    d = appt.date.date() if appt.date else None
    invalidate_dashboard_cache(
        appt.loja_id,
        mes=d.month if d else None,
        ano=d.year if d else None,
        professional_id=appt.professional_id,
    )


@receiver(post_save, sender=Payment)
@receiver(post_delete, sender=Payment)
def payment_dashboard_cache(sender, instance, **kwargs):
    _invalidate_from_payment(instance)


@receiver(post_save, sender=Consulta)
def consulta_dashboard_cache(sender, instance, **kwargs):
    if not instance.loja_id:
        return
    ref = instance.data_fim or instance.updated_at or (
        instance.appointment.date if instance.appointment_id else None
    )
    mes, ano = None, None
    if ref:
        d = ref.date() if hasattr(ref, "date") else ref
        mes, ano = d.month, d.year
    invalidate_dashboard_cache(
        instance.loja_id,
        mes=mes,
        ano=ano,
        professional_id=instance.professional_id,
    )


@receiver(post_save, sender=Appointment)
@receiver(post_delete, sender=Appointment)
def appointment_dashboard_cache(sender, instance, **kwargs):
    _invalidate_from_appointment(instance)


@receiver(post_save, sender=AppointmentProcedure)
@receiver(post_delete, sender=AppointmentProcedure)
def appointment_procedure_dashboard_cache(sender, instance, **kwargs):
    if instance.appointment_id:
        try:
            appt = instance.appointment
        except Appointment.DoesNotExist:
            return
        _invalidate_from_appointment(appt)


def _conectar_bloqueio_unificado():
    """Cadastro unificado não recebe movimento novo. A transferência usa update() e não passa aqui."""
    from django.apps import apps
    from django.db.models.signals import pre_save
    from rest_framework.exceptions import ValidationError

    from .models import Appointment, Patient

    def bloquear(sender, instance, **kwargs):
        if sender is Patient:
            return
        for field in instance._meta.fields:
            if getattr(field, "related_model", None) is not Patient:
                continue
            paciente_id = getattr(instance, field.attname, None)
            if paciente_id and Patient.objects.filter(pk=paciente_id, unificado_em_id__isnull=False).exists():
                raise ValidationError("Este cadastro foi unificado e não recebe novas movimentações.")
        if sender.__name__ == "Payment" and getattr(instance, "appointment_id", None):
            paciente_id = (
                Appointment.objects.filter(pk=instance.appointment_id)
                .values_list("patient_id", flat=True)
                .first()
            )
            if paciente_id and Patient.objects.filter(pk=paciente_id, unificado_em_id__isnull=False).exists():
                raise ValidationError("Este cadastro foi unificado e não recebe novas movimentações.")

    for model in apps.get_models():
        if model is Patient:
            continue
        aponta = any(getattr(field, "related_model", None) is Patient for field in model._meta.fields)
        if aponta or model.__name__ == "Payment":
            pre_save.connect(bloquear, sender=model, dispatch_uid=f"cb-unif-{model._meta.label}")


_conectar_bloqueio_unificado()
