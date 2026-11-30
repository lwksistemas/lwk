"""WhatsApp do agendamento online — respeita os toggles da config online."""
from __future__ import annotations

import logging
import threading

logger = logging.getLogger(__name__)


def _loja_e_wa(loja_id: int):
    from superadmin.models import Loja
    from whatsapp.models import WhatsAppConfig

    loja = (
        Loja.objects.using("default")
        .filter(pk=loja_id, is_active=True, database_created=True)
        .first()
    )
    if not loja:
        return None, None
    wa = WhatsAppConfig.objects.filter(loja_id=loja_id).first()
    if not wa or not getattr(wa, "whatsapp_ativo", False):
        return loja, None
    return loja, wa


def _telefone_paciente(appointment) -> str:
    patient = getattr(appointment, "patient", None)
    if not patient:
        return ""
    return (
        getattr(patient, "phone", None)
        or getattr(patient, "telefone", None)
        or ""
    ).strip()


def _telefone_secretaria(online_cfg, loja) -> str:
    return (
        (getattr(online_cfg, "whatsapp_secretaria", None) or "").strip()
        or (getattr(online_cfg, "telefone_publico", None) or "").strip()
        or (getattr(loja, "telefone", None) or "").strip()
    )


def _procedure_label(appointment) -> str:
    from .agenda_confirmacao_service import _procedure_label as label

    return label(appointment)


def _link_comprovante(loja, appointment) -> str:
    from .agenda_confirmacao_service import (
        gerar_token_confirmacao,
        url_comprovante_agendamento_online,
    )

    token = gerar_token_confirmacao(
        loja.id,
        appointment.id,
        generation=getattr(appointment, "confirmacao_generation", None),
    )
    return url_comprovante_agendamento_online(loja, token)


def _msg_criado(appointment, *, link: str, pendente: bool) -> str:
    from .agenda_display import format_agenda_data, format_agenda_hora

    nome = (
        getattr(appointment.patient, "name", None)
        or getattr(appointment.patient, "nome", None)
        or "Cliente"
    )
    prof = getattr(appointment.professional, "nome", "") if appointment.professional else ""
    titulo = "Solicitação de agendamento recebida" if pendente else "Agendamento confirmado"
    linhas = [
        f"📅 *{titulo}*",
        "",
        f"Olá *{nome}*!",
        "",
        f"📆 *Data:* {format_agenda_data(appointment)}",
        f"⏰ *Hora:* {format_agenda_hora(appointment)}",
        f"💆 *Atendimento:* {_procedure_label(appointment)}",
    ]
    if prof:
        linhas.append(f"👤 *Profissional:* {prof}")
    if pendente:
        linhas.extend(["", "A clínica vai analisar seu pedido e confirmar em breve."])
    if link:
        linhas.extend(["", "Consultar comprovante:", link])
    return "\n".join(linhas)


def _msg_cancelado(appointment) -> str:
    from .agenda_display import format_agenda_data, format_agenda_hora

    nome = (
        getattr(appointment.patient, "name", None)
        or getattr(appointment.patient, "nome", None)
        or "Cliente"
    )
    return "\n".join([
        "❌ *Agendamento cancelado*",
        "",
        f"Olá *{nome}*!",
        "",
        "Seu agendamento foi cancelado:",
        f"📆 {format_agenda_data(appointment)} às {format_agenda_hora(appointment)}",
        f"💆 {_procedure_label(appointment)}",
        "",
        "Se precisar, faça um novo agendamento pelo link da clínica.",
    ])


def _msg_reagendado(appointment, *, link: str) -> str:
    from .agenda_display import format_agenda_data, format_agenda_hora

    nome = (
        getattr(appointment.patient, "name", None)
        or getattr(appointment.patient, "nome", None)
        or "Cliente"
    )
    prof = getattr(appointment.professional, "nome", "") if appointment.professional else ""
    linhas = [
        "🔄 *Agendamento remarcado*",
        "",
        f"Olá *{nome}*!",
        "",
        "Seu horário foi *remarcado*. Desconsidere o horário anterior.",
        "",
        f"📆 *Nova data:* {format_agenda_data(appointment)}",
        f"⏰ *Novo horário:* {format_agenda_hora(appointment)}",
        f"💆 *Atendimento:* {_procedure_label(appointment)}",
    ]
    if prof:
        linhas.append(f"👤 *Profissional:* {prof}")
    if link:
        linhas.extend(["", "Consultar comprovante:", link])
    return "\n".join(linhas)


def _msg_secretaria_novo(appointment, *, clinica: str) -> str:
    from .agenda_display import format_agenda_data, format_agenda_hora

    paciente = (
        getattr(appointment.patient, "name", None)
        or getattr(appointment.patient, "nome", None)
        or "Paciente"
    )
    tel = _telefone_paciente(appointment) or "—"
    prof = getattr(appointment.professional, "nome", "") if appointment.professional else "—"
    return "\n".join([
        f"🆕 *Novo agendamento online* — {clinica}",
        "",
        f"👤 Paciente: {paciente}",
        f"📱 Contato: {tel}",
        f"📆 {format_agenda_data(appointment)} às {format_agenda_hora(appointment)}",
        f"💆 {_procedure_label(appointment)}",
        f"👩‍⚕️ Profissional: {prof}",
        f"Protocolo nº {appointment.id}",
    ])


def _enviar(telefone: str, mensagem: str, wa_config) -> None:
    from whatsapp.services import send_whatsapp

    if not telefone or not mensagem:
        return
    ok, err = send_whatsapp(telefone=telefone, mensagem=mensagem, user=None, config=wa_config)
    if not ok:
        logger.info("WhatsApp online falhou: %s", err)


def _rodar_em_background(loja_id: int, appointment_id: int, acao: str) -> None:
    """Reabre o tenant e dispara a mensagem fora da request HTTP."""

    def _job():
        from django.db import connections

        from tenants.middleware import _configure_tenant_db_for_loja

        from .agendamento_online_service import get_or_create_config
        from .models import Appointment

        try:
            loja, wa = _loja_e_wa(loja_id)
            if not loja or not wa:
                return
            if not _configure_tenant_db_for_loja(loja):
                return
            online_cfg = get_or_create_config(loja_id)
            appointment = (
                Appointment.objects.select_related("patient", "professional", "procedure")
                .filter(pk=appointment_id)
                .first()
            )
            if not appointment:
                return

            if acao == "criado":
                if online_cfg.enviar_confirmacao:
                    tel = _telefone_paciente(appointment)
                    if tel and getattr(appointment.patient, "allow_whatsapp", True):
                        link = _link_comprovante(loja, appointment)
                        pendente = online_cfg.modo_confirmacao == online_cfg.MODO_SECRETARIA
                        _enviar(tel, _msg_criado(appointment, link=link, pendente=pendente), wa)
                if online_cfg.notificar_secretaria:
                    dest = _telefone_secretaria(online_cfg, loja)
                    if dest:
                        clinica = online_cfg.nome_publico or loja.nome or "Clínica"
                        _enviar(dest, _msg_secretaria_novo(appointment, clinica=clinica), wa)
                return

            if acao == "cancelado":
                if not online_cfg.enviar_cancelamento:
                    return
                tel = _telefone_paciente(appointment)
                if tel and getattr(appointment.patient, "allow_whatsapp", True):
                    _enviar(tel, _msg_cancelado(appointment), wa)
                return

            if acao == "reagendado":
                if not online_cfg.enviar_reagendamento:
                    return
                tel = _telefone_paciente(appointment)
                if tel and getattr(appointment.patient, "allow_whatsapp", True):
                    link = _link_comprovante(loja, appointment)
                    _enviar(tel, _msg_reagendado(appointment, link=link), wa)
        except Exception:
            logger.exception(
                "WhatsApp online (%s) falhou appointment=%s loja=%s",
                acao, appointment_id, loja_id,
            )
        finally:
            connections.close_all()

    threading.Thread(target=_job, daemon=True, name=f"ao-wa-{acao}-{appointment_id}").start()


def agendar_whatsapp_criado(loja_id: int, appointment_id: int) -> None:
    _rodar_em_background(loja_id, appointment_id, "criado")


def agendar_whatsapp_cancelado(loja_id: int, appointment_id: int) -> None:
    _rodar_em_background(loja_id, appointment_id, "cancelado")


def agendar_whatsapp_reagendado(loja_id: int, appointment_id: int) -> None:
    _rodar_em_background(loja_id, appointment_id, "reagendado")


def online_deve_receber_lembrete(loja_id: int, appointment) -> bool:
    """Lembrete 24h/2h: appointments online só se o toggle da config online estiver ligado."""
    if getattr(appointment, "origem", None) != "online":
        return True
    try:
        from .agendamento_online_service import get_or_create_config

        cfg = get_or_create_config(loja_id)
        return bool(getattr(cfg, "enviar_lembrete", True))
    except Exception:
        logger.exception("Falha ao ler enviar_lembrete online loja=%s", loja_id)
        return True
