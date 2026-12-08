"""Adicionar/remover procedimentos com a cliente presente. Finalizada não muda."""
from __future__ import annotations

from django.db.models import Max

from .consentimento_service import garantir_termos_procedimento, procedimentos_bloqueados_por_termo
from .consulta_service.payment import _sincronizar_recebimento_apos_procedimento
from .convenio_service import resolver_convenio, resolver_preco_procedimento
from .models import AppointmentProcedure, Consulta, ConsultaTermoProcedimento, Procedure


def _resolver_convenio_consulta(consulta) -> object | None:
    appointment = consulta.appointment
    convenio = getattr(appointment, "convenio", None) or getattr(consulta, "convenio", None)
    if convenio:
        return convenio
    patient = getattr(appointment, "patient", None) if appointment else None
    if patient and getattr(patient, "convenio_id", None):
        return resolver_convenio(patient.convenio_id, loja_id=consulta.loja_id)
    return None


def _sync_primary_procedure(appointment, consulta) -> None:
    first_ap = appointment.appointment_procedures.order_by("ordem", "id").first()
    new_proc = first_ap.procedure if first_ap else None
    new_id = new_proc.id if new_proc else None

    if appointment.procedure_id != new_id:
        appointment.procedure = new_proc
        appointment.save(update_fields=["procedure", "updated_at"])

    if consulta.procedure_id != new_id:
        consulta.procedure = new_proc
        consulta.save(update_fields=["procedure", "updated_at"])


def _garantir_procedimentos_legacy(appointment) -> None:
    """Migra procedimento único legado para appointment_procedures."""
    if appointment.appointment_procedures.exists():
        return
    if not appointment.procedure_id:
        return
    convenio = getattr(appointment, "convenio", None)
    valor = resolver_preco_procedimento(convenio, appointment.procedure)
    AppointmentProcedure.objects.create(
        appointment=appointment,
        procedure=appointment.procedure,
        ordem=0,
        valor=valor,
        loja_id=appointment.loja_id,
    )


def validar_procedimento_liberado_por_termo(consulta, procedure_id: int | None) -> None:
    """Impede realizar o procedimento enquanto o termo obrigatório (bloqueio na realização) não está assinado.

    Não é usado em finalizar_consulta — a finalização não bloqueia por termo.
    """
    if not procedure_id:
        return
    if int(procedure_id) not in procedimentos_bloqueados_por_termo(consulta):
        return
    nome = Procedure.objects.filter(pk=procedure_id).values_list("nome", flat=True).first() or "procedimento"
    raise ValueError(
        f"Não é possível realizar “{nome}”: o termo de consentimento obrigatório ainda não foi assinado. "
        "Abra a área de Termos de consentimento, envie e conclua as assinaturas.",
    )


def cliente_presente_para_procedimento(consulta) -> bool:
    """Presente na agenda ou já em recebimento. Finalizada e cancelada ficam de fora."""
    status = getattr(consulta, "status", "") or ""
    if status in ("COMPLETED", "CANCELLED"):
        return False
    appointment = getattr(consulta, "appointment", None)
    if getattr(appointment, "status", "") == "COMPLETED":
        return False
    if status in ("IN_PROGRESS", "RECEBER"):
        return True
    return getattr(appointment, "status", "") in ("CONFIRMED", "IN_PROGRESS")


def adicionar_procedimento_consulta(consulta: Consulta, procedure_id: int, equipamento_id=None) -> AppointmentProcedure:
    if not cliente_presente_para_procedimento(consulta):
        if getattr(consulta, "status", "") == "COMPLETED":
            raise ValueError("Não é possível incluir procedimentos com a consulta finalizada.")
        raise ValueError("Só é possível incluir procedimentos com a cliente presente ou em atendimento.")

    appointment = consulta.appointment
    _garantir_procedimentos_legacy(appointment)
    if appointment.appointment_procedures.filter(procedure_id=procedure_id).exists():
        raise ValueError("Este procedimento já está no atendimento.")

    try:
        procedure = Procedure.objects.get(pk=procedure_id, is_active=True)
    except Procedure.DoesNotExist as exc:
        raise ValueError("Procedimento não encontrado.") from exc

    convenio = _resolver_convenio_consulta(consulta)
    valor = resolver_preco_procedimento(convenio, procedure)
    max_ordem = appointment.appointment_procedures.aggregate(m=Max("ordem"))["m"] or 0

    from .locacao_equipamento_service import vincular_maquina_no_atendimento

    equipamento = vincular_maquina_no_atendimento(consulta, procedure, equipamento_id)
    ap = AppointmentProcedure.objects.create(
        appointment=appointment,
        procedure=procedure,
        ordem=max_ordem + 1,
        valor=valor,
        loja_id=consulta.loja_id,
        equipamento=equipamento,
    )
    _sync_primary_procedure(appointment, consulta)

    if procedure.termo_consentimento_ativo and (
        getattr(procedure, "termo_template_id", None) or (procedure.termo_consentimento or "").strip()
    ):
        garantir_termos_procedimento(consulta)

    _sincronizar_recebimento_apos_procedimento(consulta)

    return ap


def remover_procedimento_consulta(consulta: Consulta, appointment_procedure_id: int) -> None:
    if not cliente_presente_para_procedimento(consulta):
        if getattr(consulta, "status", "") == "COMPLETED":
            raise ValueError("Não é possível remover procedimentos após finalizar a consulta.")
        raise ValueError("Só é possível remover procedimentos com a cliente presente ou em atendimento.")

    appointment = consulta.appointment
    try:
        ap = AppointmentProcedure.objects.select_related("procedure").get(
            pk=appointment_procedure_id,
            appointment=appointment,
        )
    except AppointmentProcedure.DoesNotExist as exc:
        raise ValueError("Procedimento do atendimento não encontrado.") from exc

    procedure_id = ap.procedure_id
    equipamento_id = ap.equipamento_id
    ap.delete()
    if equipamento_id and not appointment.appointment_procedures.filter(equipamento_id=equipamento_id).exists():
        from .models import UsoEquipamento

        UsoEquipamento.objects.filter(consulta=consulta, equipamento_id=equipamento_id).delete()

    ConsultaTermoProcedimento.objects.filter(
        consulta=consulta,
        procedure_id=procedure_id,
        status_assinatura_termo__in=("rascunho", "aguardando_paciente"),
    ).delete()

    _sync_primary_procedure(appointment, consulta)
    garantir_termos_procedimento(consulta)
    _sincronizar_recebimento_apos_procedimento(consulta)
