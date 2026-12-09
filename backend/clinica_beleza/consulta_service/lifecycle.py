from datetime import datetime, timedelta
from decimal import Decimal

from django.utils.timezone import localdate, localtime, now

from .messages import MSG_AGENDAMENTO_OUTRO_DIA


def garantir_agendamento_no_dia_atual(appointment, *, acao: str) -> None:
    """Impede Cliente presente / iniciar em horário de outro dia (evita 2 cards no prontuário e 1 na agenda)."""
    raw = getattr(appointment, "date", None)
    if not isinstance(raw, datetime):
        return
    dia = localtime(raw).date() if raw.tzinfo is not None else raw.date()
    ref = now()
    hoje = localdate(ref) if getattr(ref, "tzinfo", None) is not None else ref.date()
    if dia != hoje:
        raise ValueError(
            MSG_AGENDAMENTO_OUTRO_DIA.format(acao=acao, data=dia.strftime("%d/%m/%Y")),
        )


def _resolver_local_convenio_avulso(local_atendimento_id, convenio_id, patient, loja_id):
    """Resolve LocalAtendimento e Convenio para criar_consulta_avulsa."""
    import contextlib

    from ..convenio_service import resolver_convenio
    from ..models import LocalAtendimento
    local_atendimento = None
    if local_atendimento_id:
        with contextlib.suppress(LocalAtendimento.DoesNotExist):
            local_atendimento = LocalAtendimento.objects.get(pk=local_atendimento_id, is_active=True)
    convenio = resolver_convenio(convenio_id, loja_id=loja_id)
    if convenio is None and getattr(patient, "convenio_id", None):
        convenio = resolver_convenio(patient.convenio_id, loja_id=loja_id)
    if convenio is None:
        from ..convenio_service import convenio_particular

        convenio = convenio_particular()
    return local_atendimento, convenio


def _resolver_valor_final_avulso(valor_consulta, local_atendimento, nome_agenda=None, loja_id=None) -> "Decimal":
    """Override explícito ou o valor do local. A taxa do tipo substitui isso depois, no agendamento novo."""
    if valor_consulta is not None and Decimal(str(valor_consulta)) > 0:
        return Decimal(str(valor_consulta))
    if local_atendimento:
        return Decimal(str(local_atendimento.valor_consulta or 0))
    return Decimal(0)


def _resolver_statuses_avulso(iniciar: bool) -> tuple[str, str]:
    """Retorna (appointment_status, consulta_status) conforme iniciar."""
    if iniciar:
        return "IN_PROGRESS", "IN_PROGRESS"
    return "CONFIRMED", "RECEBER"


def _bloquear_abertura_se_inadimplente(patient_id, *, bypass=False) -> None:
    """Impede abrir/iniciar consulta para paciente inadimplente (lança ValueError)."""
    from ..financeiro_service import recusar_paciente_inadimplente

    msg = recusar_paciente_inadimplente(patient_id, bypass=bypass)
    if msg:
        raise ValueError(msg)


def criar_consulta_avulsa(
    *,
    patient,
    professional,
    procedure=None,
    procedures=None,
    loja_id=None,
    iniciar=False,
    local_atendimento_id=None,
    valor_consulta=None,
    convenio_id=None,
    nome_agenda_id=None,
    appointment_date=None,
    notes=None,
    retorno_procedure_id=None,
    bypass_inadimplencia=False,
    usuario=None,
    request=None,
):
    """Cria uma consulta "avulsa" (sem agendamento prévio na agenda), a partir do
    cadastro do cliente. Gera o Appointment correspondente e a Consulta vinculada.

    Suporta múltiplos procedimentos via `procedures` (lista de Procedure).
    Se `procedures` não for passado, usa `procedure` (retrocompatível).

    Se `local_atendimento_id` for informado, associa o local à consulta e usa
    seu valor_consulta como padrão (caso `valor_consulta` não seja fornecido).
    Se `valor_consulta` for fornecido explicitamente (override), usa esse valor.

    Retorna a Consulta criada.
    """
    from clinica_beleza import consulta_service

    from ..convenio_service import criar_appointment_procedures
    from ..models import NomeAgenda, Procedure

    ts = appointment_date or now()
    loja_id = loja_id or getattr(patient, "loja_id", None)

    proc_list = procedures or ([procedure] if procedure else [])
    primary_procedure = proc_list[0] if proc_list else None

    if not professional:
        from .messages import MSG_PROFISSIONAL_OBRIGATORIO

        raise ValueError(MSG_PROFISSIONAL_OBRIGATORIO)

    local_atendimento, convenio = _resolver_local_convenio_avulso(local_atendimento_id, convenio_id, patient, loja_id)

    if iniciar:
        _bloquear_abertura_se_inadimplente(
            getattr(patient, "id", None), bypass=bypass_inadimplencia,
        )
        consulta_service.validar_paciente_sem_consulta_em_andamento(patient.id)
        consulta_service.validar_profissional_livre_no_local(
            getattr(professional, "id", None) or professional,
            getattr(local_atendimento, "id", None) if local_atendimento else local_atendimento_id,
        )

    nome_agenda = None
    if nome_agenda_id:
        nome_agenda = NomeAgenda.objects.filter(pk=nome_agenda_id, is_active=True).first()

    retorno_procedure = None
    if retorno_procedure_id:
        retorno_procedure = Procedure.objects.filter(pk=retorno_procedure_id, is_active=True).first()

    valor_final = _resolver_valor_final_avulso(
        valor_consulta, local_atendimento, nome_agenda=nome_agenda, loja_id=loja_id,
    )
    appointment_status, consulta_status = _resolver_statuses_avulso(iniciar)

    from ..agenda_service import registrar_criacao_agendamento, validar_disponibilidade_janela
    from ..duracao_consulta import calcular_duracao_novo_agendamento

    total_duration = calcular_duracao_novo_agendamento(
        professional=professional,
        procedures_list=proc_list or None,
        procedure=primary_procedure,
        local_atendimento=local_atendimento,
    )
    date_end = ts + timedelta(minutes=total_duration)
    validar_disponibilidade_janela(
        professional, ts, date_end, appointment_id=None, evento="AGENDAMENTO_CRIADO",
    )

    appointment = consulta_service.Appointment.objects.create(
        date=ts, status=appointment_status, patient=patient, professional=professional,
        procedure=primary_procedure, convenio=convenio, local_atendimento=local_atendimento,
        nome_agenda=nome_agenda, retorno_procedure=retorno_procedure,
        notes=(notes or "").strip() or None, loja_id=loja_id,
    )

    registrar_criacao_agendamento(appointment, usuario, request=request)
    if proc_list:
        criar_appointment_procedures(appointment, proc_list, convenio=convenio)
    if not (valor_consulta is not None and Decimal(str(valor_consulta)) > 0) and appointment.taxa_tipo_aplicada:
        from ..taxa_tipo import taxa_snapshot_efetiva

        valor_final = taxa_snapshot_efetiva(appointment)

    consulta = consulta_service.Consulta.objects.create(
        appointment=appointment, patient=patient, professional=professional,
        procedure=primary_procedure, status=consulta_status,
        data_inicio=ts if iniciar else None, valor_consulta=valor_final,
        local_atendimento=local_atendimento, convenio=convenio, loja_id=loja_id,
    )
    from ..retorno_service import aplicar_retorno_em_consulta
    aplicar_retorno_em_consulta(consulta, appointment)
    consulta.refresh_from_db()
    if not iniciar:
        total = consulta_service._valor_pagamento_padrao(appointment, consulta)
        if total <= 0:
            consulta.status = "SCHEDULED"
            consulta.save(update_fields=["status", "updated_at"])
    if consulta.status == "RECEBER":
        from .payment import garantir_conta_pendente_consulta
        garantir_conta_pendente_consulta(consulta)
    return consulta


def trocar_profissional_consulta(consulta, professional):
    """Troca o profissional da agenda antes do início. Não inicia a consulta."""
    if consulta.status not in ("SCHEDULED", "RECEBER"):
        raise ValueError("Só é possível trocar o profissional antes de iniciar a consulta.")
    appointment = consulta.appointment
    if appointment is None:
        raise ValueError("Consulta sem agendamento vinculado.")
    if getattr(professional, "is_profissional", True) is False:
        raise ValueError("Este cadastro não está habilitado como profissional para atendimento.")
    if professional.loja_id != consulta.loja_id:
        raise ValueError("Profissional não pertence a esta loja.")
    appointment.professional = professional
    appointment.save(update_fields=["professional", "updated_at"])
    consulta.professional = professional
    consulta.save(update_fields=["professional", "updated_at"])
    return consulta


def iniciar_consulta(consulta, *, bypass_inadimplencia=False):
    """Profissional vinculado na agenda inicia o atendimento.
    """
    from clinica_beleza import consulta_service

    appointment = consulta.appointment
    if consulta.status not in ("SCHEDULED", "RECEBER"):
        raise ValueError("A consulta precisa estar aguardando início ou recebimento para ser iniciada.")
    if appointment.status != "CONFIRMED":
        raise ValueError("Registre a chegada do cliente na agenda (status Cliente presente) antes de iniciar a consulta.")
    garantir_agendamento_no_dia_atual(appointment, acao="iniciar o atendimento")

    _bloquear_abertura_se_inadimplente(consulta.patient_id, bypass=bypass_inadimplencia)

    consulta_service.validar_paciente_sem_consulta_em_andamento(
        consulta.patient_id, exclude_consulta_id=consulta.id,
    )
    professional_id = consulta.professional_id or getattr(appointment, "professional_id", None)
    consulta_service.validar_profissional_livre_no_local(
        professional_id,
        consulta_service.local_id_efetivo_consulta(consulta),
        exclude_consulta_id=consulta.id,
    )

    old_status = appointment.status
    ts = now()

    appointment.status = "IN_PROGRESS"
    # Mantém o horário agendado na agenda. O início real fica em consulta.data_inicio.
    # Sobrescrever appointment.date movia o card para outro dia (ex.: marcado no 25, inicia no 26).
    appointment.version = (appointment.version or 1) + 1
    appointment.save(update_fields=["status", "version", "updated_at"])

    consulta.status = "IN_PROGRESS"
    consulta.data_inicio = ts
    consulta.save(update_fields=["status", "data_inicio", "updated_at"])

    consulta_service.sync_consulta_from_appointment_status(appointment, "IN_PROGRESS", old_status)
    consulta.refresh_from_db()
    from ..locacao_equipamento_service import marcar_em_uso_no_inicio

    marcar_em_uso_no_inicio(consulta)
    return consulta


def _publicar_ou_garantir_pagamento_ao_finalizar(
    consulta,
    appointment,
    *,
    payment_method=None,
    mark_as_paid=False,
    amount=None,
    usuario=None,
):
    """Publica DRAFT no Financeiro ou cria lançamento se ainda não houver PAID."""
    from clinica_beleza import consulta_service

    from ..models import Payment

    payment = Payment.objects.filter(appointment=appointment).first()
    if payment and payment.status == "DRAFT":
        consulta_service.publicar_pagamento_financeiro(consulta, usuario=usuario)
    elif not Payment.objects.filter(appointment=appointment, status="PAID").exists():
        consulta_service._ensure_payment_for_appointment(
            appointment, consulta,
            payment_method=payment_method, mark_as_paid=mark_as_paid, amount=amount,
            usuario=usuario,
        )


def finalizar_consulta(
    consulta,
    *,
    payment_method=None,
    mark_as_paid=False,
    amount=None,
    local_atendimento_id=None,
    skip_estoque=False,
    usuario=None,
    permitir_sem_iniciar=False,
    data_inicio_forcada=None,
    data_fim_forcada=None,
):
    """Finaliza consulta clínica: agenda → COMPLETED, consulta concluída e lançamento financeiro.
    Baixa produtos do estoque registrados na consulta.

    permitir_sem_iniciar: auto-finalização de Cliente presente sem a profissional ter iniciado.
    data_inicio_forcada / data_fim_forcada: usam o horário agendado (não o momento do job).
    """
    from clinica_beleza import consulta_service
    from rules.base import MotorRegras

    from ..estoque_service import baixar_produtos_consulta, produtos_estoque_insuficiente, tenant_atomic
    from ._deps import logger

    appointment = consulta.appointment
    old_status = appointment.status
    consulta_service._aplicar_local_na_consulta(consulta, local_atendimento_id)

    if consulta.status == "COMPLETED":
        if appointment.status != "COMPLETED":
            appointment.status = "COMPLETED"
            appointment.version = (appointment.version or 1) + 1
            appointment.save(update_fields=["status", "version", "updated_at"])
            consulta_service.sync_consulta_from_appointment_status(appointment, "COMPLETED", old_status)
            from ..locacao_equipamento_service import registrar_equipamento_do_atendimento

            registrar_equipamento_do_atendimento(consulta)
        if not consulta.data_fim:
            consulta.data_fim = data_fim_forcada or now()
            consulta.save(update_fields=["data_fim", "updated_at"])
        try:
            MotorRegras().executar("AGENDAMENTO_FINALIZADO", {"appointment": appointment})
        except Exception:
            logger.exception("Erro ao executar regra financeira (consulta %s)", consulta.id)
        _publicar_ou_garantir_pagamento_ao_finalizar(
            consulta, appointment,
            payment_method=payment_method, mark_as_paid=mark_as_paid, amount=amount,
            usuario=usuario,
        )
        consulta.refresh_from_db()
        return consulta

    status_ok = ("IN_PROGRESS", "RECEBER")
    if permitir_sem_iniciar:
        status_ok = ("IN_PROGRESS", "RECEBER", "SCHEDULED")
    if consulta.status not in status_ok:
        raise ValueError("Inicie a consulta antes de finalizar.")
    if consulta.status == "RECEBER" and not consulta.data_inicio and not permitir_sem_iniciar:
        raise ValueError("Inicie a consulta antes de finalizar.")
    if consulta.status == "SCHEDULED" and not permitir_sem_iniciar:
        raise ValueError("Inicie a consulta antes de finalizar.")

    if not skip_estoque:
        insuficientes = produtos_estoque_insuficiente(consulta)
        if insuficientes:
            linhas = "\n".join(f"• {msg}" for msg in insuficientes)
            raise ValueError(
                f"Estoque insuficiente para finalizar a consulta. Regularize o estoque ou "
                f"remova/ajuste os produtos registrados:\n{linhas}",
            )

    # Termo de consentimento: não bloqueia finalizar (fluxo de assinatura permanece opcional).

    ts = now()
    inicio = data_inicio_forcada or consulta.data_inicio or ts
    fim = data_fim_forcada or ts

    with tenant_atomic():
        baixar_produtos_consulta(consulta)

    appointment.status = "COMPLETED"
    appointment.version = (appointment.version or 1) + 1
    appointment.save(update_fields=["status", "version", "updated_at"])

    consulta.status = "COMPLETED"
    consulta.data_inicio = inicio
    consulta.data_fim = fim
    consulta.save(update_fields=["status", "data_inicio", "data_fim", "updated_at"])

    consulta_service.sync_consulta_from_appointment_status(appointment, "COMPLETED", old_status)
    from ..locacao_equipamento_service import registrar_equipamento_do_atendimento

    registrar_equipamento_do_atendimento(consulta)

    try:
        MotorRegras().executar("AGENDAMENTO_FINALIZADO", {"appointment": appointment})
    except Exception:
        logger.exception("Erro ao executar regra financeira (consulta %s)", consulta.id)

    _publicar_ou_garantir_pagamento_ao_finalizar(
        consulta, appointment,
        payment_method=payment_method, mark_as_paid=mark_as_paid, amount=amount,
        usuario=usuario,
    )
    consulta.refresh_from_db()
    return consulta


def reabrir_consulta(consulta):
    """Reabre uma consulta finalizada (COMPLETED → IN_PROGRESS) para permitir
    incluir procedimentos ou correções. Só o profissional que realizou a consulta (garantido na view).

    Preserva estado financeiro e fiscal — NÃO estorna pagamento, NÃO reverte estoque
    e NÃO cancela NFS-e. Apenas volta o status da consulta e do agendamento para
    "em atendimento", limpando a data de fim. Ao finalizar novamente, o fluxo normal
    de finalização republica o pagamento e baixa apenas o que houver de novo.
    """
    from clinica_beleza import consulta_service

    from ..estoque_service import tenant_atomic
    from ..models import Consulta
    from ._deps import logger

    with tenant_atomic():
        consulta = (
            Consulta.objects.select_for_update(of=("self",))
            .select_related("appointment")
            .get(pk=consulta.pk)
        )

        if consulta.status != "COMPLETED":
            raise ValueError("Apenas consultas finalizadas podem ser reabertas.")

        appointment = consulta.appointment
        if appointment is None:
            raise ValueError("Consulta sem agendamento vinculado.")

        old_status = appointment.status

        appointment.status = "IN_PROGRESS"
        appointment.version = (appointment.version or 1) + 1
        appointment.save(update_fields=["status", "version", "updated_at"])

        consulta.status = "IN_PROGRESS"
        if not consulta.data_inicio:
            consulta.data_inicio = now()
        consulta.data_fim = None
        consulta.save(update_fields=["status", "data_inicio", "data_fim", "updated_at"])

        consulta_service.sync_consulta_from_appointment_status(appointment, "IN_PROGRESS", old_status)

    logger.info("Consulta %s reaberta (COMPLETED → IN_PROGRESS)", consulta.pk)
    consulta.refresh_from_db()
    return consulta


def cancelar_consulta(consulta, *, usuario=None):
    """Cancela atendimento ainda não finalizado, inclusive em andamento.

    O registro permanece. Se já houve recebimento, o valor é estornado antes,
    porque a consulta não foi concluída. O agendamento vinculado é cancelado.
    """
    from decimal import Decimal

    from ..estoque_service import tenant_atomic
    from ..models import Consulta, Payment
    from ..venda_produto_service import estornar_vendas_da_consulta
    from .messages import (
        MSG_CONSULTA_CONCLUIDA_NAO_EXCLUI,
        consulta_esta_concluida,
        consulta_tem_movimentacao_financeira,
    )
    from .payment.estorno import estornar_recebimento_consulta

    if consulta_esta_concluida(consulta):
        raise ValueError(MSG_CONSULTA_CONCLUIDA_NAO_EXCLUI)

    with tenant_atomic():
        consulta = (
            Consulta.objects.select_for_update(of=("self",))
            .select_related("appointment")
            .get(pk=consulta.pk)
        )
        if consulta.status == "CANCELLED":
            return consulta
        if consulta_esta_concluida(consulta):
            raise ValueError(MSG_CONSULTA_CONCLUIDA_NAO_EXCLUI)

        appointment = consulta.appointment
        payment = None
        if appointment is not None:
            payment = Payment.objects.filter(appointment=appointment).order_by("-id").first()
        if payment is not None and consulta_tem_movimentacao_financeira(consulta):
            try:
                pago = Decimal(str(payment.valor_pago_parcelas or 0))
            except (TypeError, ArithmeticError, ValueError):
                pago = Decimal(str(payment.amount or 0))
            if pago > Decimal("0.009") or payment.status in ("PAID", "PARTIAL", "DRAFT"):
                try:
                    estornar_recebimento_consulta(consulta, usuario=usuario)
                except ValueError as exc:
                    if "Não há valor pago" not in str(exc):
                        raise
            consulta.refresh_from_db()
            payment.refresh_from_db()
            if consulta_tem_movimentacao_financeira(consulta) and payment.status != "CANCELLED":
                payment.status = "CANCELLED"
                payment.amount = Decimal(0)
                payment.save(update_fields=["status", "amount", "updated_at"])

        estornar_vendas_da_consulta(consulta)

        if appointment is not None and appointment.status != "CANCELLED":
            appointment.status = "CANCELLED"
            appointment.version = (appointment.version or 1) + 1
            appointment.save(update_fields=["status", "version", "updated_at"])

        consulta.status = "CANCELLED"
        consulta.save(update_fields=["status", "updated_at"])

    consulta.refresh_from_db()
    return consulta
