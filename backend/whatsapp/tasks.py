"""Tarefas agendadas para lembretes WhatsApp (ETAPA 4).
Executar no contexto de cada loja (tenant) para acessar Appointment/Patient.
"""
import logging
from datetime import timedelta

from django.utils import timezone

logger = logging.getLogger(__name__)

# Janela do lembrete 2h: precisa ser maior que o intervalo do job (15 min).
_JANELA_2H_ANTES = timedelta(hours=1, minutes=40)
_JANELA_2H_DEPOIS = timedelta(hours=2, minutes=20)
_CACHE_LEMBRETE_2H = 4 * 3600
_CACHE_LEMBRETE_24H = 26 * 3600
STATUS_LEMBRETE_CLINICA = (
    "SCHEDULED",
    "PENDING",
    "CONFIRMED",
    "CLIENT_CONFIRMED",
    "PHONE_CONFIRMED",
)


def _telefone_paciente(patient) -> str:
    """Paciente da clínica usa `telefone`; adapters/legado podem expor `phone`."""
    if patient is None:
        return ""
    return str(
        getattr(patient, "phone", None)
        or getattr(patient, "telefone", None)
        or ""
    ).strip()


def _paciente_aceita_whatsapp(patient) -> bool:
    if patient is None:
        return False
    if not getattr(patient, "allow_whatsapp", True):
        return False
    return bool(_telefone_paciente(patient))


def _reservar_lembrete(tipo: str, loja_id, appointment_id, timeout: int) -> str | None:
    """Evita reenvio no mesmo ciclo. Retorna a chave se esta chamada deve enviar."""
    from django.core.cache import cache

    key = f"wa_lembrete:{tipo}:{loja_id}:{appointment_id}"
    if cache.add(key, 1, timeout=timeout):
        return key
    return None


def _enviar_lembrete_unico(tipo, loja_id, appointment_id, agendamento, config, timeout: int) -> bool:
    from django.core.cache import cache

    from clinica_beleza.confirmacao_whatsapp import enviar_lembrete_agendamento

    key = _reservar_lembrete(tipo, loja_id, appointment_id, timeout)
    if not key:
        return False
    ok, _ = enviar_lembrete_agendamento(agendamento, user=None, config=config)
    if not ok:
        cache.delete(key)
        return False
    return True


def _ensure_loja_db(loja):
    """Garante que o banco da loja está em DATABASES (para workers sem request)."""
    from core.db_config import ensure_loja_database_config
    db_name = getattr(loja, "database_name", None) or f'loja_{getattr(loja, "slug", loja.id)}'.replace("-", "_")
    ensure_loja_database_config(db_name, conn_max_age=0)
    return db_name


def _get_whatsapp_config(loja):
    """Retorna WhatsAppConfig da loja ou None. Chamar com contexto tenant já setado (tabela isolada por loja)."""
    from whatsapp.models import WhatsAppConfig
    try:
        return WhatsAppConfig.objects.filter(loja=loja).first()
    except Exception:
        return None


def _lojas_clinica_beleza_whatsapp():
    from superadmin.models import Loja
    from whatsapp.confirmacao_agenda_service import SLUGS_CONFIRMACAO_AGENDA

    return Loja.objects.filter(
        database_created=True,
        is_active=True,
        tipo_loja__slug__in=SLUGS_CONFIRMACAO_AGENDA,
    )



def send_lembretes_24h_whatsapp():
    """Envia lembrete por WhatsApp 24h antes do agendamento.
    Itera sobre lojas com database_created e configuração habilitada.
    """
    from clinica_beleza.models import Appointment
    from tenants.middleware import set_current_loja_id, set_current_tenant_db

    amanha = timezone.localdate() + timedelta(days=1)
    lojas = _lojas_clinica_beleza_whatsapp()
    enviados = 0
    for loja in lojas:
        try:
            db_name = _ensure_loja_db(loja)
            set_current_loja_id(loja.id)
            set_current_tenant_db(db_name)
            config = _get_whatsapp_config(loja)
            if not config or not config.whatsapp_ativo or not config.enviar_lembrete_24h:
                continue
            qs = Appointment.objects.filter(
                date__date=amanha,
                status__in=STATUS_LEMBRETE_CLINICA,
            ).select_related("patient", "procedure")
            for ag in qs:
                if not _paciente_aceita_whatsapp(ag.patient):
                    continue
                try:
                    from clinica_beleza.agendamento_online_whatsapp import online_deve_receber_lembrete

                    if not online_deve_receber_lembrete(loja.id, ag):
                        continue
                except Exception:
                    pass
                if _enviar_lembrete_unico("24h", loja.id, ag.id, ag, config, _CACHE_LEMBRETE_24H):
                    enviados += 1
        except Exception as e:
            logger.exception("WhatsApp lembrete 24h loja %s: %s", getattr(loja, "slug", loja.id), e)
        finally:
            set_current_loja_id(None)
            set_current_tenant_db("default")
    logger.info("WhatsApp lembretes 24h: %d enviados", enviados)
    return enviados


def send_lembretes_2h_whatsapp():
    """Envia lembrete por WhatsApp ~2h antes do horário do agendamento.
    Janela: entre 1h40 e 2h20 a partir de agora (maior que o intervalo do job).
    """
    from clinica_beleza.models import Appointment
    from tenants.middleware import set_current_loja_id, set_current_tenant_db

    now = timezone.now()
    inicio = now + _JANELA_2H_ANTES
    fim = now + _JANELA_2H_DEPOIS
    lojas = _lojas_clinica_beleza_whatsapp()
    enviados = 0
    for loja in lojas:
        try:
            db_name = _ensure_loja_db(loja)
            set_current_loja_id(loja.id)
            set_current_tenant_db(db_name)
            config = _get_whatsapp_config(loja)
            if not config or not config.whatsapp_ativo or not config.enviar_lembrete_2h:
                continue
            qs = Appointment.objects.filter(
                date__gte=inicio,
                date__lte=fim,
                status__in=STATUS_LEMBRETE_CLINICA,
            ).select_related("patient", "procedure")
            for ag in qs:
                if not _paciente_aceita_whatsapp(ag.patient):
                    continue
                try:
                    from clinica_beleza.agendamento_online_whatsapp import online_deve_receber_lembrete

                    if not online_deve_receber_lembrete(loja.id, ag):
                        continue
                except Exception:
                    pass
                if _enviar_lembrete_unico("2h", loja.id, ag.id, ag, config, _CACHE_LEMBRETE_2H):
                    enviados += 1
        except Exception as e:
            logger.exception("WhatsApp lembrete 2h loja %s: %s", getattr(loja, "slug", loja.id), e)
        finally:
            set_current_loja_id(None)
            set_current_tenant_db("default")
    logger.info("WhatsApp lembretes 2h: %d enviados", enviados)
    return enviados


def _paciente_pode_receber_confirmacao(agendamento) -> bool:
    return _paciente_aceita_whatsapp(getattr(agendamento, "patient", None))


def _send_confirmacoes_clinica(config, hoje, inicio, fim):
    from clinica_beleza.agenda_confirmacao_service import STATUS_ACIONAVEIS
    from clinica_beleza.models import Appointment
    from whatsapp.confirmacao_agenda_service import processar_agendamento_hoje

    enviados = 0
    qs = Appointment.objects.filter(
        date__date__gte=inicio,
        date__date__lte=fim,
        status__in=list(STATUS_ACIONAVEIS),
    ).select_related("patient", "procedure", "professional")
    for ag in qs:
        if not _paciente_pode_receber_confirmacao(ag):
            continue
        enviados += processar_agendamento_hoje(ag, config=config, hoje=hoje)
    return enviados



def send_confirmacoes_agendadas_whatsapp():
    """Envia o link de confirmação nos dias configurados (nunca no próprio dia da consulta)."""
    from tenants.middleware import set_current_loja_id, set_current_tenant_db
    from whatsapp.confirmacao_agenda_service import (
        antecedencias_da_config,
        janela_datas,
    )

    hoje = timezone.localtime(timezone.now()).date()
    enviados = 0
    lojas = _lojas_clinica_beleza_whatsapp()
    vistos = set()
    for loja in lojas:
        if loja.id in vistos:
            continue
        vistos.add(loja.id)
        try:
            db_name = _ensure_loja_db(loja)
            set_current_loja_id(loja.id)
            set_current_tenant_db(db_name)
            config = _get_whatsapp_config(loja)
            if not config or not config.whatsapp_ativo or not config.enviar_confirmacao:
                continue
            antecedencias = antecedencias_da_config(config)
            janela = janela_datas(antecedencias, hoje=hoje)
            if not janela:
                continue
            inicio, fim = janela
            enviados += _send_confirmacoes_clinica(config, hoje, inicio, fim)
        except Exception as e:
            logger.exception(
                "WhatsApp confirmação agendada loja %s: %s",
                getattr(loja, "slug", loja.id), e,
            )
        finally:
            set_current_loja_id(None)
            set_current_tenant_db("default")
    logger.info("WhatsApp confirmações agendadas: %d enviados", enviados)
    return enviados


def send_cobrancas_pendentes_whatsapp():
    """Envia cobrança por WhatsApp para pacientes com pagamento PENDING.
    Uma mensagem por paciente/dia (agrupa débitos). Só lojas Clínica da Beleza.
    """
    from clinica_beleza.models import Payment
    from superadmin.models import Loja
    from tenants.middleware import set_current_loja_id, set_current_tenant_db
    from whatsapp.models import WhatsAppLog
    from clinica_beleza.confirmacao_whatsapp import enviar_cobranca_whatsapp

    hoje = timezone.localtime(timezone.now()).date()
    lojas = Loja.objects.filter(
        database_created=True,
        is_active=True,
        tipo_loja__slug="clinica-beleza",
    )
    enviados = 0
    for loja in lojas:
        try:
            db_name = _ensure_loja_db(loja)
            set_current_loja_id(loja.id)
            set_current_tenant_db(db_name)
            config = _get_whatsapp_config(loja)
            if not config or not config.whatsapp_ativo or not config.enviar_cobranca:
                continue

            pendentes = (
                Payment.objects.filter(status="PENDING")
                .select_related("appointment__patient")
                .order_by("-created_at")
            )
            por_paciente = {}
            for pay in pendentes:
                patient = getattr(pay.appointment, "patient", None)
                if not patient or not getattr(patient, "allow_whatsapp", True):
                    continue
                phone = (getattr(patient, "phone", None) or "").strip()
                if not phone:
                    continue
                pid = patient.id
                if pid not in por_paciente:
                    por_paciente[pid] = {"patient": patient, "total": 0}
                por_paciente[pid]["total"] += float(pay.amount or 0)

            for item in por_paciente.values():
                patient = item["patient"]
                phone = (getattr(patient, "phone", None) or "").strip()
                from whatsapp.numero_recusado import pular_numero_recusado

                if pular_numero_recusado(patient, loja.id, db=db_name):
                    continue
                ja_enviou = WhatsAppLog.objects.using(db_name).filter(
                    loja_id=loja.id,
                    telefone__icontains=phone[-8:],
                    created_at__date=hoje,
                    mensagem__icontains="pagamento pendente",
                ).exists()
                if ja_enviou:
                    continue
                ok, _ = enviar_cobranca_whatsapp(
                    patient, item["total"], user=None, config=config,
                )
                if ok:
                    enviados += 1
        except Exception as e:
            logger.exception(
                "WhatsApp cobrança loja %s: %s", getattr(loja, "slug", loja.id), e,
            )
        finally:
            set_current_loja_id(None)
            set_current_tenant_db("default")
    logger.info("WhatsApp cobranças pendentes: %d enviados", enviados)
    return enviados


def proxima_limpeza_logs_whatsapp(agora=None):
    """Próximo domingo às 3:00 em America/Sao_Paulo."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("America/Sao_Paulo")
    agora = agora or datetime.now(tz)
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=tz)
    else:
        agora = agora.astimezone(tz)
    dias = (6 - agora.weekday()) % 7
    proxima = (agora + timedelta(days=dias)).replace(hour=3, minute=0, second=0, microsecond=0)
    if proxima <= agora:
        proxima += timedelta(days=7)
    return proxima


def limpar_logs_whatsapp_agendado():
    """Apaga logs de WhatsApp com mais de 30 dias. O worker chama isto no domingo às 3h."""
    from django.core.management import call_command

    call_command("limpar_logs_whatsapp", dias=30, verbosity=1)
    return "ok"


def agendar_limpeza_logs_whatsapp():
    """Garante o agendamento semanal no django-q. Não altera os outros schedules."""
    from django.utils import timezone
    from django_q.models import Schedule

    proxima = proxima_limpeza_logs_whatsapp()
    schedule, created = Schedule.objects.get_or_create(
        name="limpar_logs_whatsapp",
        defaults={
            "func": "whatsapp.tasks.limpar_logs_whatsapp_agendado",
            "schedule_type": Schedule.WEEKLY,
            "repeats": -1,
            "next_run": proxima,
        },
    )
    if not created:
        schedule.func = "whatsapp.tasks.limpar_logs_whatsapp_agendado"
        schedule.schedule_type = Schedule.WEEKLY
        schedule.repeats = -1
        atual = schedule.next_run
        if atual is not None and timezone.is_naive(atual):
            atual = timezone.make_aware(atual, timezone.get_current_timezone())
        if atual is None or atual <= timezone.now():
            schedule.next_run = proxima
        schedule.save(update_fields=["func", "schedule_type", "repeats", "next_run"])
    return schedule, created
