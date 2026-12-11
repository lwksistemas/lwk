"""Retorno gratuito — isenção da taxa de consulta (valor do local de atendimento).

Modos (configuráveis pelo administrador):
- Por procedimento: paciente concluiu procedimento X; dentro de N dias retorna para
  acompanhamento → não paga taxa de consulta (procedimentos cobram normalmente).
- Por consulta: paciente teve qualquer consulta concluída; dentro de N dias → não paga taxa.
"""
from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from django.utils import timezone

logger = logging.getLogger(__name__)


@dataclass
class RetornoElegibilidade:
    elegivel: bool
    tipo: str | None = None  # 'procedimento' | 'consulta'
    procedure_id: int | None = None
    procedure_nome: str | None = None
    dias_retorno: int | None = None
    dias_restantes: int | None = None
    consulta_origem_id: int | None = None
    mensagem: str | None = None

    def to_dict(self):
        return {
            "elegivel": self.elegivel,
            "tipo": self.tipo,
            "procedure_id": self.procedure_id,
            "procedure_nome": self.procedure_nome,
            "dias_retorno": self.dias_retorno,
            "dias_restantes": self.dias_restantes,
            "consulta_origem_id": self.consulta_origem_id,
            "mensagem": self.mensagem,
        }


def nome_agenda_eh_avaliacao(nome: str) -> bool:
    """Tipo Avaliação, com ou sem acento. Não trata outros nomes da clínica."""
    import unicodedata

    base = "".join(
        char for char in unicodedata.normalize("NFD", nome or "")
        if unicodedata.category(char) != "Mn"
    )
    return base.strip().casefold() == "avaliacao"


def resolver_taxa_atendimento(local, nome_agenda, taxa_configurada):
    """Avaliação usa a taxa configurada. Os outros tipos continuam no valor do local."""
    from decimal import Decimal

    nome = getattr(nome_agenda, "nome", nome_agenda)
    if nome_agenda_eh_avaliacao(str(nome or "")) and taxa_configurada is not None:
        return Decimal(str(taxa_configurada))
    if local is not None:
        return Decimal(str(getattr(local, "valor_consulta", 0) or 0))
    return Decimal(0)


def taxa_avaliacao_configurada(loja_id):
    """None enquanto a clínica não gravar a taxa. Não cria valor sozinho."""
    from decimal import Decimal

    from .models import AgendaRetornoConfig

    if not loja_id:
        return None
    try:
        config = AgendaRetornoConfig.objects.filter(loja_id=loja_id).only("taxa_avaliacao").first()
    except Exception:
        logger.exception("Erro ao ler a taxa de avaliação")
        return None
    if config is None:
        return None
    valor = getattr(config, "taxa_avaliacao", None)
    if valor is None:
        return None
    return Decimal(str(valor))


def get_agenda_retorno_config(loja_id):
    from tenants.middleware import get_current_loja_id

    from .models import AgendaRetornoConfig

    loja_id = loja_id or get_current_loja_id()
    if not loja_id:
        raise ValueError("loja_id é obrigatório para configuração de retorno")

    config = AgendaRetornoConfig.objects.filter(loja_id=loja_id).first()
    if config:
        return config
    return AgendaRetornoConfig.objects.create(
        loja_id=loja_id,
        retorno_procedimento_ativo=False,
        retorno_consulta_ativo=False,
        dias_retorno_consulta=30,
        cobrar_taxa_com_procedimento=True,
    )


def cobrar_taxa_com_procedimento(loja_id) -> bool:
    """True cobra a taxa do local mesmo quando o atendimento tem procedimento.

    Sem configuração, ou se a leitura falhar, permanece o comportamento atual.
    """
    if not loja_id:
        return True
    try:
        config = get_agenda_retorno_config(loja_id)
    except Exception:
        logger.exception("Erro ao ler cobrança da taxa com procedimento")
        return True
    return bool(getattr(config, "cobrar_taxa_com_procedimento", True))


def _aware_dt(dt):
    if dt is None:
        return None
    if timezone.is_naive(dt):
        return timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _data_referencia_consulta(consulta):
    for attr in ("data_fim", "data_inicio"):
        val = getattr(consulta, attr, None)
        if val:
            return _aware_dt(val)
    appointment = getattr(consulta, "appointment", None)
    if appointment and getattr(appointment, "date", None):
        return _aware_dt(appointment.date)
    return None


def _procedure_ids_from_appointment(appointment) -> set[int]:
    ids: set[int] = set()
    if not appointment:
        return ids
    retorno_proc = getattr(appointment, "retorno_procedure_id", None)
    if retorno_proc:
        ids.add(int(retorno_proc))
    if getattr(appointment, "procedure_id", None):
        ids.add(int(appointment.procedure_id))
    try:
        # Só o procedure_id importa; .all() puro aproveita o prefetch da listagem
        # (select_related aqui criava uma query nova por agendamento).
        for ap in appointment.appointment_procedures.all():
            ids.add(int(ap.procedure_id))
    except Exception:
        logger.exception("Erro ao ler procedimentos do agendamento %s", appointment.id)
    return ids


def _procedure_ids_from_consulta(consulta) -> set[int]:
    return _procedure_ids_from_appointment(getattr(consulta, "appointment", None))


def _consultas_concluidas(patient_id, loja_id, exclude_appointment_id=None):
    from .models import Consulta

    qs = (
        Consulta.objects.filter(
            patient_id=patient_id,
            loja_id=loja_id,
            status="COMPLETED",
        )
        .select_related("appointment")
        .prefetch_related("appointment__appointment_procedures")
        .order_by("-data_fim", "-data_inicio", "-id")
    )
    if exclude_appointment_id:
        qs = qs.exclude(appointment_id=exclude_appointment_id)
    return qs


def _dias_entre(ref, dt):
    ref_local = timezone.localtime(ref)
    dt_local = timezone.localtime(dt)
    return (ref_local.date() - dt_local.date()).days


def verificar_retorno_procedimento(
    patient_id,
    procedure_ids: Iterable[int],
    loja_id,
    *,
    reference_date=None,
    exclude_appointment_id=None,
) -> RetornoElegibilidade | None:
    from .models import RetornoProcedimentoRegra

    config = get_agenda_retorno_config(loja_id)
    if not config.retorno_procedimento_ativo:
        return None

    proc_ids = {int(p) for p in (procedure_ids or []) if p}
    if not proc_ids:
        return None

    regras = list(
        RetornoProcedimentoRegra.objects.filter(
            loja_id=loja_id,
            is_active=True,
            procedure_id__in=proc_ids,
        ).select_related("procedure"),
    )
    if not regras:
        return None

    ref = _aware_dt(reference_date) or timezone.now()
    regra_por_proc = {r.procedure_id: r for r in regras}

    for consulta in _consultas_concluidas(patient_id, loja_id, exclude_appointment_id):
        hist_procs = _procedure_ids_from_consulta(consulta)
        dt = _data_referencia_consulta(consulta)
        if not dt:
            continue
        for proc_id in hist_procs & proc_ids:
            regra = regra_por_proc.get(proc_id)
            if not regra:
                continue
            dias_passados = _dias_entre(ref, dt)
            if dias_passados <= regra.dias_retorno:
                restantes = regra.dias_retorno - dias_passados
                return RetornoElegibilidade(
                    elegivel=True,
                    tipo="procedimento",
                    procedure_id=proc_id,
                    procedure_nome=regra.procedure.nome,
                    dias_retorno=regra.dias_retorno,
                    dias_restantes=max(0, restantes),
                    consulta_origem_id=consulta.id,
                    mensagem=(
                        f"Retorno de acompanhamento — {regra.procedure.nome} "
                        f"({restantes} dia(s) restantes no prazo de {regra.dias_retorno}). "
                        f"Taxa de avaliação isenta."
                    ),
                )
    return None


def verificar_retorno_consulta(
    patient_id,
    loja_id,
    *,
    reference_date=None,
    exclude_appointment_id=None,
) -> RetornoElegibilidade | None:
    config = get_agenda_retorno_config(loja_id)
    if not config.retorno_consulta_ativo or config.dias_retorno_consulta <= 0:
        return None

    ref = _aware_dt(reference_date) or timezone.now()
    dias_limite = int(config.dias_retorno_consulta)

    for consulta in _consultas_concluidas(patient_id, loja_id, exclude_appointment_id):
        dt = _data_referencia_consulta(consulta)
        if not dt:
            continue
        dias_passados = _dias_entre(ref, dt)
        if dias_passados <= dias_limite:
            restantes = dias_limite - dias_passados
            return RetornoElegibilidade(
                elegivel=True,
                tipo="consulta",
                dias_retorno=dias_limite,
                dias_restantes=max(0, restantes),
                consulta_origem_id=consulta.id,
                mensagem=(
                    f"Retorno da avaliação ({restantes} dia(s) restantes no prazo de {dias_limite}). "
                    f"Taxa de avaliação isenta."
                ),
            )
    return None


def verificar_retorno(
    patient_id,
    procedure_ids,
    loja_id,
    *,
    reference_date=None,
    exclude_appointment_id=None,
) -> RetornoElegibilidade:
    """Verifica retorno por procedimento (prioridade) e depois por consulta."""
    proc = verificar_retorno_procedimento(
        patient_id,
        procedure_ids,
        loja_id,
        reference_date=reference_date,
        exclude_appointment_id=exclude_appointment_id,
    )
    if proc and proc.elegivel:
        return proc

    cons = verificar_retorno_consulta(
        patient_id,
        loja_id,
        reference_date=reference_date,
        exclude_appointment_id=exclude_appointment_id,
    )
    if cons and cons.elegivel:
        return cons

    return RetornoElegibilidade(elegivel=False)


def verificar_retorno_appointment(appointment, reference_date=None) -> RetornoElegibilidade:
    procedure_ids = _procedure_ids_from_appointment(appointment)
    return verificar_retorno(
        appointment.patient_id,
        procedure_ids,
        appointment.loja_id,
        reference_date=reference_date or getattr(appointment, "date", None),
        exclude_appointment_id=appointment.id,
    )


def _partition_appointments(appointments):
    """Separa agendamentos que já têm retorno gratuito marcado dos demais."""
    out: dict[int, RetornoElegibilidade] = {}
    need = []
    for appt in appointments:
        consulta = getattr(appt, "consulta", None)
        if consulta is not None and getattr(consulta, "retorno_gratuito", False):
            out[appt.id] = RetornoElegibilidade(
                elegivel=True,
                tipo=getattr(consulta, "retorno_tipo", None) or None,
            )
            continue
        need.append(appt)
    return out, need


def _buscar_historico_por_paciente(loja_id, patient_ids, *, exclude_appointment_ids=None):
    from collections import defaultdict

    from .models import Consulta

    by_patient: dict[int, list] = defaultdict(list)
    if not patient_ids:
        return by_patient

    qs = (
        Consulta.objects.filter(
            patient_id__in=patient_ids,
            loja_id=loja_id,
            status="COMPLETED",
        )
        .select_related("appointment")
        .prefetch_related("appointment__appointment_procedures")
        .order_by("-data_fim", "-data_inicio", "-id")
    )
    if exclude_appointment_ids:
        qs = qs.exclude(appointment_id__in=exclude_appointment_ids)

    for consulta in qs:
        by_patient[consulta.patient_id].append(consulta)
    return by_patient


def _buscar_regras_por_procedimento(loja_id):
    from .models import RetornoProcedimentoRegra

    return {
        r.procedure_id: r
        for r in RetornoProcedimentoRegra.objects.filter(
            loja_id=loja_id,
            is_active=True,
        ).select_related("procedure")
    }


def _match_retorno_procedimento(appt, hist, regra_por_proc, ref):
    if not regra_por_proc or not appt.patient_id:
        return None
    proc_ids = _procedure_ids_from_appointment(appt)
    if not proc_ids:
        return None

    for consulta in hist:
        hist_procs = _procedure_ids_from_consulta(consulta)
        dt = _data_referencia_consulta(consulta)
        if not dt:
            continue
        for proc_id in hist_procs & proc_ids:
            regra = regra_por_proc.get(proc_id)
            if not regra:
                continue
            dias_passados = _dias_entre(ref, dt)
            if dias_passados <= regra.dias_retorno:
                restantes = regra.dias_retorno - dias_passados
                return RetornoElegibilidade(
                    elegivel=True,
                    tipo="procedimento",
                    procedure_id=proc_id,
                    procedure_nome=regra.procedure.nome,
                    dias_retorno=regra.dias_retorno,
                    dias_restantes=max(0, restantes),
                    consulta_origem_id=consulta.id,
                    mensagem=(
                        f"Retorno de acompanhamento — {regra.procedure.nome} "
                        f"({restantes} dia(s) restantes no prazo de {regra.dias_retorno}). "
                        f"Taxa de avaliação isenta."
                    ),
                )
    return None


def _match_retorno_consulta(appt, hist, dias_limite, ref):
    if not appt.patient_id or dias_limite <= 0:
        return None

    for consulta in hist:
        dt = _data_referencia_consulta(consulta)
        if not dt:
            continue
        dias_passados = _dias_entre(ref, dt)
        if dias_passados <= dias_limite:
            restantes = dias_limite - dias_passados
            return RetornoElegibilidade(
                elegivel=True,
                tipo="consulta",
                dias_retorno=dias_limite,
                dias_restantes=max(0, restantes),
                consulta_origem_id=consulta.id,
                mensagem=(
                    f"Retorno da avaliação ({restantes} dia(s) restantes no prazo de {dias_limite}). "
                    f"Taxa de avaliação isenta."
                ),
            )
    return None


def verificar_retorno_appointments_batch(appointments) -> dict[int, RetornoElegibilidade]:
    """Calcula elegibilidade de retorno para muitos agendamentos com poucas queries.

    Usado pelo list da agenda (evita N+1 de config + histórico por evento).
    """
    from collections import defaultdict

    appointments = list(appointments)
    out, need = _partition_appointments(appointments)
    if not need:
        return out

    by_loja: dict = defaultdict(list)
    for appt in need:
        by_loja[appt.loja_id].append(appt)

    for loja_id, appts in by_loja.items():
        config = get_agenda_retorno_config(loja_id)
        patient_ids = {a.patient_id for a in appts if a.patient_id}
        by_patient = _buscar_historico_por_paciente(
            loja_id,
            patient_ids,
            exclude_appointment_ids={a.id for a in appts},
        )

        regra_por_proc = _buscar_regras_por_procedimento(loja_id) if config.retorno_procedimento_ativo else {}
        dias_limite_consulta = int(config.dias_retorno_consulta or 0) if config.retorno_consulta_ativo else 0

        for appt in appts:
            hist = by_patient.get(appt.patient_id, [])
            ref = _aware_dt(getattr(appt, "date", None)) or timezone.now()

            found = None
            if config.retorno_procedimento_ativo:
                found = _match_retorno_procedimento(appt, hist, regra_por_proc, ref)

            if not found and dias_limite_consulta > 0:
                found = _match_retorno_consulta(appt, hist, dias_limite_consulta, ref)

            out[appt.id] = found or RetornoElegibilidade(elegivel=False)

    return out


def aplicar_retorno_em_consulta(consulta, appointment=None) -> RetornoElegibilidade:
    """Zera valor_consulta quando elegível; persiste flags na consulta e sincroniza Payment."""
    appointment = appointment or consulta.appointment
    resultado = verificar_retorno_appointment(appointment)
    update_fields = ["updated_at"]

    if resultado.elegivel:
        if Decimal(str(consulta.valor_consulta or 0)) > 0 or not consulta.retorno_gratuito:
            consulta.valor_consulta = Decimal(0)
            update_fields.append("valor_consulta")
        if not consulta.retorno_gratuito:
            consulta.retorno_gratuito = True
            update_fields.append("retorno_gratuito")
        if consulta.retorno_tipo != (resultado.tipo or ""):
            consulta.retorno_tipo = resultado.tipo or ""
            update_fields.append("retorno_tipo")
        if len(update_fields) > 1:
            consulta.save(update_fields=update_fields)
            # Sincronizar Payment.valor_total para refletir o novo valor (taxa zerada)
            try:
                from .consulta_service.payment import _sincronizar_recebimento_apos_procedimento
                _sincronizar_recebimento_apos_procedimento(consulta)
            except Exception:
                logger.exception("Erro ao sincronizar Payment após retorno (consulta %s)", consulta.id)

    return resultado


def valor_consulta_com_retorno(appointment, valor_base: Decimal) -> tuple[Decimal, RetornoElegibilidade]:
    """Retorna (valor_consulta_ajustado, elegibilidade)."""
    resultado = verificar_retorno_appointment(appointment)
    if resultado.elegivel:
        return Decimal(0), resultado
    return valor_base, resultado
