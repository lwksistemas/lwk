"""Service layer para Agenda — Clínica da Beleza.

Extrai a lógica de negócio que antes ficava diretamente nas views de agenda
(validação de bloqueios, detecção de conflitos, regras, side-effects).
"""
import logging
import threading
from dataclasses import dataclass
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils.dateparse import parse_datetime
from django.utils.timezone import get_current_timezone, is_naive, make_aware, now

from .bloqueio_utils import bloqueio_datetime_range, intervalos_sobrepoem
from .models import Appointment, BloqueioHorario, Consulta, Professional

logger = logging.getLogger(__name__)


class AgendaConflictError(Exception):
    """Erro de conflito de sincronização offline (version mismatch)."""

    def __init__(self, server_data, local_payload, resolution_hint=None):
        self.server_data = server_data
        self.local_payload = local_payload
        self.resolution_hint = resolution_hint
        super().__init__("Conflito de sincronização")


class AgendaValidationError(Exception):
    """Erro de validação de regras de negócio da agenda."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


# ---------------------------------------------------------------------------
# Validações compartilhadas
# ---------------------------------------------------------------------------

def bloqueio_impede_agendamento(data_inicio, data_fim, professional_id):
    """Verifica se algum bloqueio ativo impede o agendamento no intervalo.
    Retorna True se houver sobreposição.
    """
    from django.utils import timezone

    if timezone.is_naive(data_inicio):
        data_inicio = timezone.make_aware(data_inicio, timezone.get_current_timezone())
    if timezone.is_naive(data_fim):
        data_fim = timezone.make_aware(data_fim, timezone.get_current_timezone())

    data_inicio_date = data_inicio.date()
    data_fim_date = data_fim.date()

    bloqueios = BloqueioHorario.objects.filter(
        Q(professional_id=professional_id) | Q(professional_id__isnull=True),
        data_inicio__lte=data_fim_date,
        data_fim__gte=data_inicio_date,
    )
    for b in bloqueios:
        if b.professional_id is not None and b.professional_id != professional_id:
            continue
        b_inicio, b_fim = bloqueio_datetime_range(b)
        if intervalos_sobrepoem(data_inicio, data_fim, b_inicio, b_fim):
            return True
    return False


def agendamento_igual_no_minuto(professional, patient, date_start):
    """O mesmo paciente, profissional e minuto já está na agenda.

    A fila offline reenvia a criação quando a resposta se perde. Nesse caso
    o horário "ocupado" é o próprio agendamento, não um conflito novo.
    """
    if not professional or not patient or not date_start:
        return None
    inicio = date_start.replace(second=0, microsecond=0)
    return (
        Appointment.objects.filter(
            professional=professional,
            patient=patient,
            date__gte=inicio,
            date__lt=inicio + timedelta(minutes=1),
        )
        .exclude(status__in=("CANCELLED", "NO_SHOW"))
        .order_by("-id")
        .first()
    )


def validar_regras_agendamento(evento: str, professional, date_start, date_end, appointment_id=None):
    """Executa o motor de regras para o evento (AGENDAMENTO_CRIADO ou AGENDAMENTO_ATUALIZADO).
    Lança AgendaValidationError se alguma regra falhar.
    """
    from rules.base import MotorRegras
    try:
        MotorRegras().executar(evento, {
            "profissional": professional,
            "date": date_start,
            "date_end": date_end,
            "appointment_id": appointment_id,
        })
    except ValidationError as e:
        raise AgendaValidationError(e.messages[0] if e.messages else str(e))


def _format_hm(value) -> str:
    if value is None:
        return "00:00"
    if hasattr(value, "strftime"):
        return value.strftime("%H:%M")
    return str(value)[:5]


def validar_expediente_profissional(professional, date_start, date_end):
    """Garante que [date_start, date_end] cabe no expediente (inclui intervalo/almoço).

    Sem horários cadastrados, não restringe (compatível com a agenda atual).
    """
    from django.utils import timezone

    from .models import HorarioTrabalhoProfissional
    from .protocolo_comercial import intervalos_fora_do_expediente

    if not professional:
        return
    horarios = list(
        HorarioTrabalhoProfissional.objects.filter(professional_id=professional.id, ativo=True)
    )
    if not horarios:
        return

    local_start = timezone.localtime(date_start) if timezone.is_aware(date_start) else date_start
    dia = local_start.weekday()
    horario_dia = next((h for h in horarios if h.dia_semana == dia), None)
    if horario_dia is None:
        raise AgendaValidationError("Profissional não trabalha neste dia da semana.")

    for ini, fim in intervalos_fora_do_expediente(horarios, date_start, date_end):
        if date_start < fim and date_end > ini:
            entrada = _format_hm(horario_dia.hora_entrada)
            saida = _format_hm(horario_dia.hora_saida)
            if horario_dia.intervalo_inicio and horario_dia.intervalo_fim:
                ini_i = _format_hm(horario_dia.intervalo_inicio)
                fim_i = _format_hm(horario_dia.intervalo_fim)
                raise AgendaValidationError(
                    f"Horário fora do expediente ({entrada}–{saida}, intervalo {ini_i}–{fim_i})."
                )
            raise AgendaValidationError(
                f"Horário fora do expediente do profissional ({entrada}–{saida})."
            )


def validar_disponibilidade_janela(
    professional,
    date_start,
    date_end,
    *,
    appointment_id=None,
    evento="AGENDAMENTO_CRIADO",
):
    """Valida bloqueios, conflitos do profissional e expediente na janela completa.

    Lança AgendaValidationError com mensagem clara para a secretária.
    """
    if not professional:
        return
    prof_id = getattr(professional, "id", professional)
    if bloqueio_impede_agendamento(date_start, date_end, prof_id):
        raise AgendaValidationError("Horário bloqueado. Escolha outro horário ou profissional.")
    validar_regras_agendamento(evento, professional, date_start, date_end, appointment_id=appointment_id)
    validar_expediente_profissional(professional, date_start, date_end)


# ---------------------------------------------------------------------------
# Detecção de conflito offline
# ---------------------------------------------------------------------------

def versao_int(value):
    """Normaliza version do client (JSON number ou string) para int."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def detectar_conflito(appointment, local_version, request_data, serializer_class):
    """Detecta conflito de versão entre o servidor e o client.
    Lança AgendaConflictError se houver conflito.
    """
    local_version = versao_int(local_version)
    if local_version is None:
        return
    if versao_int(appointment.version) == local_version:
        return

    server_data = serializer_class(appointment).data
    local_payload = {
        "id": appointment.id,
        "version": local_version,
        "date": request_data.get("date"),
        "status": request_data.get("status"),
        "updated_at": request_data.get("updated_at"),
    }
    resolution_hint = None
    if appointment.status == "CANCELLED":
        resolution_hint = "server_cancelled"
    elif appointment.updated_at and request_data.get("updated_at"):
        try:
            local_ts = parse_datetime(request_data.get("updated_at"))
            if local_ts and local_ts > appointment.updated_at:
                resolution_hint = "local_newer"
        except Exception:
            pass
    raise AgendaConflictError(server_data, local_payload, resolution_hint)


# ---------------------------------------------------------------------------
# Criar agendamento
# ---------------------------------------------------------------------------

def _bloquear_se_paciente_inadimplente(patient, *, request=None) -> None:
    """Impede agendar para paciente com pagamento a prazo vencido. Admin fura o bloqueio."""
    from .financeiro_service import recusar_paciente_inadimplente

    msg = recusar_paciente_inadimplente(patient, request=request)
    if msg:
        raise AgendaValidationError(msg)


def id_usuario_autenticado(user):
    """ID do login no schema public. Anônimo ou sistema não contam."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return getattr(user, "pk", None)


def registrar_criacao_agendamento(appointment, user, request=None):
    """Grava quem criou e deixa o registro no log de auditoria.

    Agendamentos antigos ficam sem autor: o login não era guardado na criação.
    """
    usuario_id = id_usuario_autenticado(user)
    if usuario_id and not appointment.created_by_id:
        appointment.created_by_id = usuario_id
        appointment.save(update_fields=["created_by_id"])

    nome = ""
    if usuario_id:
        nome = (
            (user.get_full_name() if hasattr(user, "get_full_name") else "")
            or getattr(user, "username", "")
            or ""
        ).strip()
    slot = appointment.date.isoformat() if getattr(appointment, "date", None) else ""
    logger.info(
        "Agendamento criado appointment=%s paciente_id=%s profissional_id=%s slot=%s usuario_id=%s usuario=%s",
        appointment.id,
        appointment.patient_id,
        appointment.professional_id,
        slot,
        usuario_id,
        nome or "-",
    )
    if request is None:
        return
    from core.audit import registrar_audit_manual

    registrar_audit_manual(
        request,
        "agendamento_criado",
        f"Agendamento {appointment.id} criado",
        sucesso=True,
        detalhes={
            "appointment_id": appointment.id,
            "patient_id": appointment.patient_id,
            "professional_id": appointment.professional_id,
            "slot": slot,
            "usuario_id": usuario_id,
            "usuario": nome,
        },
    )


def criar_agendamento(validated_data, *, user=None, request=None, serializer=None):
    """Cria um agendamento com todas as validações de negócio.
    Retorna o Appointment criado.
    Lança AgendaValidationError se bloqueio ou regra impedir.

    Se `serializer` for passado, usa serializer.save() (suporta múltiplos procedimentos).
    """
    date_start = validated_data["date"]
    professional = validated_data.get("professional")
    if not professional:
        from .consulta_service.messages import MSG_PROFISSIONAL_OBRIGATORIO

        raise AgendaValidationError(MSG_PROFISSIONAL_OBRIGATORIO)
    local_atendimento = validated_data.get("local_atendimento")

    # Bloqueio de inadimplência: recepção não agenda para paciente em atraso; admin fura.
    _bloquear_se_paciente_inadimplente(validated_data.get("patient"), request=request)
    from .unificacao_service import mensagem_bloqueio_lancamento

    bloqueio = mensagem_bloqueio_lancamento(validated_data.get("patient"))
    if bloqueio:
        raise AgendaValidationError(bloqueio)

    from .duracao_consulta import calcular_duracao_novo_agendamento
    procedures_list = validated_data.get("_procedures_list")
    total_duration = calcular_duracao_novo_agendamento(
        professional=professional,
        procedures_list=procedures_list,
        procedure=validated_data.get("procedure"),
        local_atendimento=local_atendimento,
    )

    date_end = date_start + timedelta(minutes=total_duration)

    if professional:
        validar_disponibilidade_janela(
            professional, date_start, date_end, appointment_id=None, evento="AGENDAMENTO_CRIADO",
        )

    # Criar via serializer (lida com AppointmentProcedure) ou direto
    if serializer:
        appointment = serializer.save()
    else:
        clean_data = {k: v for k, v in validated_data.items() if not k.startswith("_")}
        appointment = Appointment.objects.create(**clean_data)

    registrar_criacao_agendamento(appointment, user, request=request)

    # Regras pós-criação (best-effort)
    try:
        from rules.base import MotorRegras
        MotorRegras().executar("AGENDAMENTO_CRIADO", {
            "profissional": appointment.professional,
            "date": appointment.date,
            "date_end": appointment.date + timedelta(minutes=appointment.get_duracao_efetiva()),
            "appointment_id": appointment.id,
            "appointment": appointment,
        })
    except Exception:
        logger.exception("Erro ao executar regras pós-criação do agendamento %s", appointment.id)

    # Link de confirmação: o worker envia no dia da regra (ex.: 1 dia antes).
    # Não dispara na criação — a secretaria ainda pode corrigir o horário.

    return appointment


# ---------------------------------------------------------------------------
# Atualizar agendamento
# ---------------------------------------------------------------------------

@dataclass
class UpdateResult:
    appointment: Appointment
    consulta_id: int | None = None
    consulta_error: str | None = None
    confirmacao_reiniciada: bool = False


STATUS_EDICAO_MATERIAL_BLOQUEADA = frozenset({"IN_PROGRESS", "CANCELLED"})
# Finalizada: só a data pode mudar, e apenas dentro da janela de 2 dias.
STATUS_PERMITE_SO_DATA = frozenset({"COMPLETED"})
# Depois do horário ainda dá para corrigir ou excluir por 2 dias.
JANELA_EDICAO_APOS_HORARIO = timedelta(days=2)
MSG_HISTORICO = (
    "O horário passou há mais de 2 dias. "
    "O agendamento fica no histórico e só o status pode ser alterado."
)
MSG_FINALIZADA_SO_DATA = (
    "Consulta finalizada: dentro de 2 dias só é possível alterar a data/hora do agendamento."
)
STATUS_INVALIDA_CONFIRMACAO = frozenset({
    "SCHEDULED", "PENDING", "CLIENT_CONFIRMED", "PHONE_CONFIRMED",
})
STATUS_RESET_CONFIRMACAO = frozenset({"CLIENT_CONFIRMED", "PHONE_CONFIRMED"})


def _int_geracao(appointment) -> int:
    try:
        return max(1, int(getattr(appointment, "confirmacao_generation", 1) or 1))
    except (TypeError, ValueError):
        return 1


def _ids_procedimentos_atuais(appointment) -> list[int]:
    ids = list(
        appointment.appointment_procedures.order_by("ordem").values_list("procedure_id", flat=True)
    )
    if ids:
        return ids
    if appointment.procedure_id:
        return [appointment.procedure_id]
    return []


def _aplicar_procedimentos(appointment, procedures_ids) -> bool:
    if procedures_ids is None:
        return False
    if not isinstance(procedures_ids, (list, tuple)):
        raise AgendaValidationError("Procedimentos inválidos.")
    try:
        ids = [int(x) for x in procedures_ids]
    except (TypeError, ValueError):
        raise AgendaValidationError("Procedimentos inválidos.")
    atuais = _ids_procedimentos_atuais(appointment)
    if ids == atuais:
        return False
    if not ids:
        appointment.appointment_procedures.all().delete()
        appointment.procedure = None
        appointment.duracao_minutos = None
        return True

    from .convenio_service import criar_appointment_procedures
    from .models import Procedure

    encontrados = {
        p.id: p for p in Procedure.objects.filter(id__in=ids, is_active=True)
    }
    if len(encontrados) != len(set(ids)):
        raise AgendaValidationError("Um ou mais procedimentos não encontrados.")
    ordered = [encontrados[i] for i in ids]
    appointment.appointment_procedures.all().delete()
    criar_appointment_procedures(
        appointment, ordered, convenio=getattr(appointment, "convenio", None),
    )
    appointment.procedure = ordered[0]
    appointment.duracao_minutos = None
    return True


def _datas_iguais_minuto(a, b) -> bool:
    if a is None or b is None:
        return False
    from django.utils import timezone as tz

    if tz.is_naive(a):
        a = tz.make_aware(a, tz.get_current_timezone())
    if tz.is_naive(b):
        b = tz.make_aware(b, tz.get_current_timezone())
    return abs((a - b).total_seconds()) < 60


def horario_agendamento_passou(appointment) -> bool:
    """True quando o início passou há mais de 2 dias.

    Dentro dessa janela o agendamento ainda pode ser editado ou excluído.
    """
    inicio = getattr(appointment, "date", None)
    if inicio is None:
        return False
    if is_naive(inicio):
        inicio = make_aware(inicio, get_current_timezone())
    return inicio < now() - JANELA_EDICAO_APOS_HORARIO


def _pedindo_alteracao_material(appointment, new_date, new_professional, new_procedures_ids, new_duracao=None) -> bool:
    if new_date is not None:
        date_start_preview = (
            parse_datetime(new_date) if isinstance(new_date, str) else new_date
        ) or now()
        if not _datas_iguais_minuto(date_start_preview, appointment.date):
            return True
    if new_professional is not None and new_professional != "":
        try:
            if int(new_professional) != appointment.professional_id:
                return True
        except (TypeError, ValueError):
            return True
    if new_procedures_ids is not None:
        try:
            ids_preview = [int(x) for x in new_procedures_ids]
        except (TypeError, ValueError):
            ids_preview = []
        if ids_preview != _ids_procedimentos_atuais(appointment):
            return True
    if new_duracao is not None:
        try:
            if int(new_duracao) != int(getattr(appointment, "duracao_minutos", 0) or 0):
                return True
        except (TypeError, ValueError):
            return True
    return False


def _profissional_ativo(new_professional):
    try:
        pid = int(new_professional)
    except (TypeError, ValueError):
        raise AgendaValidationError("Profissional inválido.")
    prof = Professional.objects.filter(pk=pid, is_active=True).first()
    if not prof:
        raise AgendaValidationError("Profissional não encontrado.")
    return prof


def _sync_consulta_profissional(appointment, prof):
    try:
        consulta = appointment.consulta
    except Consulta.DoesNotExist:
        return
    if consulta.professional_id == prof.id:
        return
    consulta.professional = prof
    consulta.save(update_fields=["professional", "updated_at"])


def _sincronizar_horario_consulta_finalizada(appointment, old_date, new_date) -> None:
    """Mantém data_inicio/data_fim da consulta alinhados ao novo slot da agenda."""
    try:
        consulta = appointment.consulta
    except Consulta.DoesNotExist:
        return
    if consulta.status != "COMPLETED":
        return
    duracao = appointment.get_duracao_efetiva()
    try:
        duracao = max(1, int(duracao or 30))
    except (TypeError, ValueError):
        duracao = 30
    consulta.data_inicio = new_date
    consulta.data_fim = new_date + timedelta(minutes=duracao)
    consulta.save(update_fields=["data_inicio", "data_fim", "updated_at"])


def atualizar_agendamento(appointment, *, new_date=None, new_status=None,
                          new_duracao=None, new_professional=None,
                          new_procedures_ids=None, user=None, request=None) -> UpdateResult:
    """Atualiza um agendamento com validações de negócio.
    Retorna UpdateResult com dados do resultado.
    Lança AgendaValidationError se alguma validação falhar.
    """
    date_changed = new_date is not None
    duracao_changed = new_duracao is not None
    professional_changed = False
    old_status = appointment.status
    old_date = appointment.date

    pedindo_campos = _pedindo_alteracao_material(
        appointment, new_date, new_professional, new_procedures_ids,
    )
    if old_status in STATUS_EDICAO_MATERIAL_BLOQUEADA and pedindo_campos:
        raise AgendaValidationError(
            "Não é possível alterar data, profissional ou procedimento neste status. "
            "Ajuste em Consultas se o atendimento já começou.",
        )
    if old_status in STATUS_PERMITE_SO_DATA and pedindo_campos:
        mudando_outro = False
        if new_professional is not None and new_professional != "":
            try:
                mudando_outro = int(new_professional) != appointment.professional_id
            except (TypeError, ValueError):
                mudando_outro = True
        if not mudando_outro and new_procedures_ids is not None:
            try:
                ids_preview = [int(x) for x in new_procedures_ids]
            except (TypeError, ValueError):
                ids_preview = []
            mudando_outro = ids_preview != _ids_procedimentos_atuais(appointment)
        if not mudando_outro and new_duracao is not None:
            try:
                mudando_outro = int(new_duracao) != int(getattr(appointment, "duracao_minutos", 0) or 0)
            except (TypeError, ValueError):
                mudando_outro = True
        if mudando_outro or new_date is None:
            raise AgendaValidationError(MSG_FINALIZADA_SO_DATA)
    if horario_agendamento_passou(appointment) and _pedindo_alteracao_material(
        appointment, new_date, new_professional, new_procedures_ids, new_duracao,
    ):
        raise AgendaValidationError(MSG_HISTORICO)

    procedures_changed = _aplicar_procedimentos(appointment, new_procedures_ids)

    # Duração
    if new_duracao is not None:
        try:
            new_duracao = int(new_duracao)
        except (TypeError, ValueError):
            raise AgendaValidationError("Duração inválida.")
        if new_duracao < 5:
            raise AgendaValidationError("Duração mínima de 5 minutos.")
        appointment.duracao_minutos = new_duracao

    # Profissional
    if new_professional is not None and new_professional != "":
        prof = _profissional_ativo(new_professional)
        if appointment.professional_id != prof.id:
            appointment.professional = prof
            professional_changed = True
            _sync_consulta_profissional(appointment, prof)

    # Data
    if date_changed:
        date_start = (parse_datetime(new_date) if isinstance(new_date, str) else new_date) or now()
        if _datas_iguais_minuto(date_start, appointment.date):
            date_changed = False
        else:
            appointment.date = date_start
    else:
        date_start = appointment.date

    mudanca_material = date_changed or professional_changed or procedures_changed

    # Validar bloqueios, conflitos e expediente se data, duração ou profissional mudou
    if date_changed or duracao_changed or professional_changed or procedures_changed:
        date_end = date_start + timedelta(minutes=appointment.get_duracao_efetiva())
        validar_disponibilidade_janela(
            appointment.professional,
            date_start,
            date_end,
            appointment_id=appointment.id,
            evento="AGENDAMENTO_ATUALIZADO",
        )

    # Status
    if new_status is not None:
        valid = dict(Appointment.STATUS_CHOICES).keys()
        if new_status not in valid:
            raise AgendaValidationError(f'Status inválido. Use: {", ".join(valid)}')
        if new_status in ("IN_PROGRESS", "COMPLETED"):
            raise AgendaValidationError(
                "Em atendimento e concluído são alterados em Consultas "
                "(iniciar / finalizar consulta).",
            )
        if new_status == "CONFIRMED":
            from types import SimpleNamespace

            from .consulta_service.lifecycle import garantir_agendamento_no_dia_atual

            # date_start já reflete remarcação no mesmo PATCH (se houver).
            try:
                garantir_agendamento_no_dia_atual(
                    SimpleNamespace(date=date_start),
                    acao="marcar Cliente presente",
                )
            except ValueError as exc:
                raise AgendaValidationError(str(exc)) from exc
        appointment.status = new_status

    confirmacao_reiniciada = False
    if mudanca_material and old_status in STATUS_INVALIDA_CONFIRMACAO:
        appointment.confirmacao_generation = _int_geracao(appointment) + 1
        if new_status is None and old_status in STATUS_RESET_CONFIRMACAO:
            appointment.status = "SCHEDULED"
        confirmacao_reiniciada = True

    # Salvar
    appointment.version = (appointment.version or 1) + 1
    appointment.updated_by_id = getattr(user, "id", None) if user else None
    appointment.save()

    if date_changed and old_status == "COMPLETED" and old_date is not None and date_start is not None:
        _sincronizar_horario_consulta_finalizada(appointment, old_date, date_start)

    # Side effects
    result = UpdateResult(appointment=appointment, confirmacao_reiniciada=confirmacao_reiniciada)

    if new_status is not None:
        result.consulta_id, result.consulta_error = _sync_consulta(appointment, new_status, old_status)
    elif confirmacao_reiniciada and old_status in STATUS_RESET_CONFIRMACAO:
        result.consulta_id, result.consulta_error = _sync_consulta(
            appointment, appointment.status, old_status,
        )

    # Data/profissional/procedimento gravados; WhatsApp de remarcação vai em segundo plano.
    if confirmacao_reiniciada:
        _redisparar_confirmacao_por_mudanca_data(appointment)

    return result


# ---------------------------------------------------------------------------
# Side effects (internos)
# ---------------------------------------------------------------------------

def _sync_consulta(appointment, new_status, old_status):
    """Sincroniza consulta com o novo status. Retorna (consulta_id, error_msg)."""
    from .consulta_service import sync_consulta_from_appointment_status
    try:
        consulta = sync_consulta_from_appointment_status(appointment, new_status, old_status)
        return (consulta.id if consulta else None), None
    except Exception as e:
        logger.exception("Erro ao sincronizar consulta agendamento %s status %s: %s",
                         appointment.id, new_status, e)
        return None, "Consulta não criada. Execute a atualização do sistema ou contate o suporte."


def enviar_confirmacao_reagendamento(appointment_id: int, loja_id: int) -> None:
    """Avisa mudança de horário só quando o cliente já tinha o link e a consulta é hoje."""
    from django.db import connections

    from superadmin.models import Loja
    from tenants.middleware import _configure_tenant_db_for_loja
    from whatsapp.models import WhatsAppConfig
    from clinica_beleza.confirmacao_whatsapp import enviar_confirmacao_agendamento

    try:
        loja = Loja.objects.using("default").filter(pk=loja_id).first()
        if not loja:
            logger.warning("Reagendamento WhatsApp: loja %s não encontrada", loja_id)
            return
        _configure_tenant_db_for_loja(loja)
        appointment = (
            Appointment.objects.select_related("patient", "professional", "procedure")
            .filter(pk=appointment_id)
            .first()
        )
        if not appointment:
            return
        config = WhatsAppConfig.objects.filter(loja_id=loja_id).first()
        if not config or not getattr(config, "whatsapp_ativo", False):
            return
        if not getattr(config, "enviar_confirmacao", False):
            return
        ok, err = enviar_confirmacao_agendamento(appointment, config=config, reagendado=True, origem="reagendamento")
        if not ok:
            logger.warning(
                "Re-envio confirmação após mudança de data agendamento %s falhou: %s",
                appointment_id, err,
            )
    except Exception:
        logger.exception(
            "Erro ao enviar confirmação de reagendamento do agendamento %s",
            appointment_id,
        )
    finally:
        connections.close_all()


def _agendar_confirmacao_reagendamento(appointment_id: int, loja_id: int) -> None:
    """Enfileira ou dispara em thread — nunca bloqueia o PATCH da agenda."""
    from core.task_queue import task_queue_enabled

    task_name = f"agenda-reagend-{appointment_id}"
    func_path = "clinica_beleza.agenda_service.enviar_confirmacao_reagendamento"
    if task_queue_enabled():
        try:
            from django_q.tasks import async_task

            async_task(func_path, appointment_id, loja_id, task_name=task_name)
            return
        except Exception as exc:
            logger.warning("Fila indisponível para reagendamento WhatsApp: %s", exc)
    threading.Thread(
        target=enviar_confirmacao_reagendamento,
        args=(appointment_id, loja_id),
        daemon=True,
        name=task_name,
    ).start()


def _redisparar_confirmacao_por_mudanca_data(appointment):
    """Invalida o link antigo. Não manda WhatsApp na hora da correção.

    O worker envia no dia da regra (ex.: 1 dia antes) com o horário certo.
    Só avisa agora se o cliente já tinha recebido o link e a consulta já é hoje.
    """
    try:
        from tenants.middleware import get_current_loja_id
        from whatsapp.confirmacao_agenda_service import (
            antecedencias_da_config,
            dias_ate_consulta,
        )
        from whatsapp.models import WhatsAppConfig, WhatsAppConfirmacaoEnvio

        ja_enviou = WhatsAppConfirmacaoEnvio.objects.filter(
            appointment_id=appointment.id,
        ).exists()
        WhatsAppConfirmacaoEnvio.objects.filter(
            appointment_id=appointment.id,
        ).delete()

        loja_id = getattr(appointment, "loja_id", None) or get_current_loja_id()
        if not loja_id:
            return
        config = WhatsAppConfig.objects.filter(loja_id=loja_id).first()
        if not config or not getattr(config, "whatsapp_ativo", False):
            return
        if not getattr(config, "enviar_confirmacao", False):
            return

        regras = antecedencias_da_config(config)
        dias = dias_ate_consulta(appointment)
        if ja_enviou and dias is not None and regras and 0 <= dias < min(regras):
            _agendar_confirmacao_reagendamento(appointment.id, loja_id)
    except Exception:
        logger.exception(
            "Erro ao re-disparar confirmação após mudança de data do agendamento %s",
            appointment.id,
        )

