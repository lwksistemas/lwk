"""Regras de negócio do Agendamento Online."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, time
from decimal import Decimal

from django.db.models import F, Value
from django.db.models.functions import Coalesce, Replace
from django.utils import timezone

from .estoque_service import tenant_atomic

logger = logging.getLogger(__name__)

from core.cpf_utils import normalizar_cpf, somente_digitos_documento
from core.validators import validate_cpf

from .agenda_service import (
    AgendaValidationError,
    agendamento_igual_no_minuto,
    atualizar_agendamento,
    validar_disponibilidade_janela,
)
from .duracao_consulta import calcular_duracao_novo_agendamento, tempo_consulta_base_minutos
from .models import (
    AgendamentoOnlineConfig,
    AgendamentoOnlineHorario,
    AgendamentoOnlineProcedimento,
    AgendamentoOnlineProfissional,
    Appointment,
    CategoriaProcedimento,
    HorarioTrabalhoProfissional,
    Patient,
    Procedure,
    Professional,
)

_PUNCT_TO_STRIP = (".", "-", "/", "(", ")", " ", "+")


class AgendamentoOnlineError(Exception):
    def __init__(self, message: str, code: str = "erro"):
        self.message = message
        self.code = code
        super().__init__(message)


def get_or_create_config(loja_id: int) -> AgendamentoOnlineConfig:
    cfg, _ = AgendamentoOnlineConfig.objects.get_or_create(loja_id=loja_id)
    return cfg


def config_publica_ativa(loja_id: int) -> AgendamentoOnlineConfig | None:
    from superadmin.plano_features import loja_plano_permite_agendamento_online

    ok, _ = loja_plano_permite_agendamento_online(loja_id)
    if not ok:
        return None
    cfg = AgendamentoOnlineConfig.objects.filter(loja_id=loja_id, ativo=True).first()
    return cfg


def _hm(t: time) -> str:
    return t.strftime("%H:%M")


def _parse_hm(value: str) -> time:
    h, m = (value or "00:00")[:5].split(":")
    return time(int(h), int(m))


def _digits_expr(field: str):
    expr = Coalesce(F(field), Value(""))
    for ch in _PUNCT_TO_STRIP:
        expr = Replace(expr, Value(ch), Value(""))
    return expr


def _cpf_digits_expr():
    return _digits_expr("cpf")


def _telefone_digits_expr():
    return _digits_expr("telefone")


def _serializar_paciente_publico(paciente: Patient | None, cpf_digits: str = "") -> dict:
    if paciente:
        cpf_out = somente_digitos_documento(getattr(paciente, "cpf", "") or "") or cpf_digits
        return {
            "found": True,
            "patient_id": paciente.id,
            "cpf": normalizar_cpf(cpf_out) if cpf_out else "",
            "nome": getattr(paciente, "nome", "") or "",
            "telefone": getattr(paciente, "telefone", "") or "",
            "email": getattr(paciente, "email", "") or "",
            "data_nascimento": (
                paciente.data_nascimento.isoformat()
                if getattr(paciente, "data_nascimento", None)
                else ""
            ),
        }
    return {
        "found": False,
        "cpf": normalizar_cpf(cpf_digits) if cpf_digits else "",
        "nome": "",
        "telefone": "",
        "email": "",
        "data_nascimento": "",
    }


def _validar_dados_paciente_obrigatorios(
    *,
    cpf: str,
    nome: str,
    telefone: str,
    email: str,
    data_nascimento,
) -> tuple[str, str, str, str]:
    cpf_digits = somente_digitos_documento(cpf)
    if len(cpf_digits) != 11:
        raise AgendamentoOnlineError("Informe um CPF válido.", "cpf")
    try:
        validate_cpf(cpf_digits)
    except Exception:
        raise AgendamentoOnlineError("Informe um CPF válido.", "cpf")

    nome_limpo = (nome or "").strip()
    if len([p for p in nome_limpo.split() if p]) < 2:
        raise AgendamentoOnlineError("Informe nome e sobrenome.", "nome")

    tel_digits = "".join(c for c in (telefone or "") if c.isdigit())
    if len(tel_digits) < 10:
        raise AgendamentoOnlineError("Informe um celular válido com DDD.", "telefone")

    email_limpo = (email or "").strip()
    if not email_limpo or "@" not in email_limpo or "." not in email_limpo.split("@")[-1]:
        raise AgendamentoOnlineError("Informe um e-mail válido.", "email")

    if not data_nascimento:
        raise AgendamentoOnlineError("Informe a data de nascimento.", "data_nascimento")

    return cpf_digits, nome_limpo, tel_digits, email_limpo


def _periodos_expediente_do_dia(professional: Professional, dia: datetime.date) -> list[tuple[time, time]]:
    """Janelas do expediente do profissional, já excluindo o intervalo configurado."""
    weekday = dia.weekday()  # 0=segunda
    ht = HorarioTrabalhoProfissional.objects.filter(
        professional=professional, dia_semana=weekday, ativo=True,
    ).first()
    if not ht:
        return []

    periodos = []
    if ht.intervalo_inicio and ht.intervalo_fim and ht.intervalo_fim > ht.intervalo_inicio:
        if ht.intervalo_inicio > ht.hora_entrada:
            periodos.append((ht.hora_entrada, ht.intervalo_inicio))
        if ht.hora_saida > ht.intervalo_fim:
            periodos.append((ht.intervalo_fim, ht.hora_saida))
    else:
        periodos.append((ht.hora_entrada, ht.hora_saida))
    return [(a, b) for a, b in periodos if b > a]


def _interseccao_periodos(
    base: list[tuple[time, time]],
    limites: list[tuple[time, time]],
) -> list[tuple[time, time]]:
    saida: list[tuple[time, time]] = []
    for ini_a, fim_a in base:
        for ini_b, fim_b in limites:
            ini = max(ini_a, ini_b)
            fim = min(fim_a, fim_b)
            if fim > ini:
                saida.append((ini, fim))
    return saida


def periodos_online_do_dia(professional: Professional, dia: datetime.date) -> list[tuple[time, time]]:
    """Janelas em que o cliente pode marcar.

    Se o profissional usar horários exclusivos no online, eles continuam
    limitados pelo expediente/intervalo do profissional quando esse expediente
    existir, para o online nunca abrir acima do cadastro principal.
    """
    vinculo = AgendamentoOnlineProfissional.objects.filter(
        professional=professional, liberado=True, bloqueado_temporariamente=False,
    ).first()
    if not vinculo:
        return []

    expediente = _periodos_expediente_do_dia(professional, dia)
    weekday = dia.weekday()  # 0=segunda
    if vinculo.usar_horarios_exclusivos:
        exclusivos = [
            (h.hora_inicio, h.hora_fim)
            for h in vinculo.horarios.filter(dia_semana=weekday, ativo=True).order_by("hora_inicio")
            if h.hora_fim > h.hora_inicio
        ]
        if not expediente:
            return exclusivos
        return _interseccao_periodos(exclusivos, expediente)
    return expediente


def duracao_slot(professional: Professional, procedure: Procedure | None) -> int:
    return calcular_duracao_novo_agendamento(
        professional=professional,
        procedure=procedure,
        procedures_list=[procedure] if procedure else None,
    )


def intervalo_slots_online(_professional: Professional, config: AgendamentoOnlineConfig) -> int:
    """Passo dos slots na página pública.

    Usa só o intervalo do agendamento online — independente do
    intervalo_agenda_minutos do cadastro do profissional (agenda interna).
    """
    intervalo_cfg = int(config.intervalo_slots_minutos or 30)
    return max(5, intervalo_cfg)


def gerar_slots_dia(
    *,
    professional: Professional,
    procedure: Procedure | None,
    dia: datetime.date,
    config: AgendamentoOnlineConfig,
    primeiro_disponivel_apenas: bool = False,
    excluir_appointment_id: int | None = None,
) -> list[str]:
    """Lista de HH:MM disponíveis no dia, considerando duração e conflitos.

    procedure=None = avaliação sem procedimento (só tempo base do profissional).
    excluir_appointment_id: ao reagendar, ignora o próprio horário atual.
    """
    tz = timezone.get_current_timezone()
    agora = timezone.localtime()
    periodos = periodos_online_do_dia(professional, dia)
    if not periodos:
        return []

    if not config.permitir_mesmo_dia and dia == agora.date():
        return []

    duracao = duracao_slot(professional, procedure)
    step = intervalo_slots_online(professional, config)
    minimo = agora + timedelta(hours=int(config.antecedencia_minima_horas or 0))
    slots = []

    for ini_t, fim_t in periodos:
        cursor = datetime.combine(dia, ini_t, tzinfo=tz)
        fim_periodo = datetime.combine(dia, fim_t, tzinfo=tz)
        while cursor + timedelta(minutes=duracao) <= fim_periodo:
            if cursor >= minimo:
                fim = cursor + timedelta(minutes=duracao)
                try:
                    validar_disponibilidade_janela(
                        professional,
                        cursor,
                        fim,
                        appointment_id=excluir_appointment_id,
                        evento="AGENDAMENTO_CRIADO",
                    )
                    slots.append(cursor.strftime("%H:%M"))
                    if primeiro_disponivel_apenas:
                        return slots
                except AgendaValidationError:
                    pass
            cursor += timedelta(minutes=step)
    return slots


def dias_com_vaga(
    *,
    professional: Professional,
    procedure: Procedure | None,
    config: AgendamentoOnlineConfig,
    excluir_appointment_id: int | None = None,
) -> list[str]:
    hoje = timezone.localtime().date()
    fim = hoje + timedelta(days=int(config.dias_futuros or 30))
    saida = []
    dia = hoje if config.permitir_mesmo_dia else hoje + timedelta(days=1)
    while dia <= fim:
        if gerar_slots_dia(
            professional=professional,
            procedure=procedure,
            dia=dia,
            config=config,
            primeiro_disponivel_apenas=True,
            excluir_appointment_id=excluir_appointment_id,
        ):
            saida.append(dia.isoformat())
        dia += timedelta(days=1)
    return saida


STATUS_CLIENTE_PODE_ALTERAR = frozenset({
    "SCHEDULED",
    "PENDING",
    "CLIENT_CONFIRMED",
    "PHONE_CONFIRMED",
})


def dentro_do_prazo_cliente(appointment: Appointment, config: AgendamentoOnlineConfig) -> bool:
    """True se ainda há pelo menos `prazo_cancelamento_horas` até o horário marcado."""
    if not appointment.date:
        return False
    prazo = int(getattr(config, "prazo_cancelamento_horas", 24) or 0)
    limite = timezone.localtime(appointment.date) - timedelta(hours=prazo)
    return timezone.localtime() <= limite


def acoes_cliente_online(appointment: Appointment, config: AgendamentoOnlineConfig | None) -> dict:
    """Flags e motivo para cancelar/reagendar no comprovante público."""
    prazo = int(getattr(config, "prazo_cancelamento_horas", 24) or 24) if config else 24
    base = {
        "pode_cancelar": False,
        "pode_reagendar": False,
        "prazo_horas": prazo,
        "motivo_bloqueio_acao": "",
    }
    if not config:
        base["motivo_bloqueio_acao"] = "Agendamento online indisponível."
        return base
    if appointment.status == "CANCELLED":
        base["motivo_bloqueio_acao"] = "Este agendamento já foi cancelado."
        return base
    if appointment.status in ("COMPLETED", "NO_SHOW", "IN_PROGRESS", "CONFIRMED"):
        base["motivo_bloqueio_acao"] = "Este agendamento não pode mais ser alterado pelo cliente."
        return base
    if appointment.status not in STATUS_CLIENTE_PODE_ALTERAR:
        base["motivo_bloqueio_acao"] = "Este agendamento não pode mais ser alterado pelo cliente."
        return base
    if not dentro_do_prazo_cliente(appointment, config):
        base["motivo_bloqueio_acao"] = (
            f"Alterações só são permitidas com pelo menos {prazo} hora(s) de antecedência."
        )
        return base
    base["pode_cancelar"] = bool(config.permitir_cancelamento_cliente)
    base["pode_reagendar"] = bool(config.permitir_reagendamento_cliente)
    if not base["pode_cancelar"] and not base["pode_reagendar"]:
        base["motivo_bloqueio_acao"] = "A clínica não permite cancelamento ou reagendamento pelo cliente."
    return base


def cancelar_agendamento_online(
    *,
    appointment: Appointment,
    config: AgendamentoOnlineConfig,
    loja_id: int | None = None,
) -> Appointment:
    acoes = acoes_cliente_online(appointment, config)
    if not acoes["pode_cancelar"]:
        raise AgendamentoOnlineError(
            acoes["motivo_bloqueio_acao"] or "Cancelamento não permitido.",
            code="cancelamento_bloqueado",
        )
    atualizar_agendamento(appointment, new_status="CANCELLED", user=None, request=None)
    appointment.refresh_from_db()
    lid = loja_id or getattr(appointment, "loja_id", None) or getattr(config, "loja_id", None)
    if lid:
        try:
            from .agendamento_online_whatsapp import agendar_whatsapp_cancelado

            agendar_whatsapp_cancelado(int(lid), appointment.id)
        except Exception:
            logger.exception(
                "Falha ao enfileirar WhatsApp de cancelamento online %s", appointment.id,
            )
    return appointment


def reagendar_agendamento_online(
    *,
    appointment: Appointment,
    config: AgendamentoOnlineConfig,
    date_start: datetime,
    loja_id: int | None = None,
) -> Appointment:
    acoes = acoes_cliente_online(appointment, config)
    if not acoes["pode_reagendar"]:
        raise AgendamentoOnlineError(
            acoes["motivo_bloqueio_acao"] or "Reagendamento não permitido.",
            code="reagendamento_bloqueado",
        )
    professional = appointment.professional
    if not professional or not professional.is_active:
        raise AgendamentoOnlineError("Profissional indisponível.")
    procedure = appointment.procedure if appointment.procedure_id else None
    dia = timezone.localtime(date_start).date()
    hm = timezone.localtime(date_start).strftime("%H:%M")
    slots = gerar_slots_dia(
        professional=professional,
        procedure=procedure,
        dia=dia,
        config=config,
        excluir_appointment_id=appointment.id,
    )
    if hm not in slots:
        raise AgendamentoOnlineError("Horário indisponível. Escolha outro horário.")
    atualizar_agendamento(appointment, new_date=date_start, user=None, request=None)
    appointment.refresh_from_db()
    lid = loja_id or getattr(appointment, "loja_id", None) or getattr(config, "loja_id", None)
    if lid:
        try:
            from .agendamento_online_whatsapp import agendar_whatsapp_reagendado

            agendar_whatsapp_reagendado(int(lid), appointment.id)
        except Exception:
            logger.exception(
                "Falha ao enfileirar WhatsApp de reagendamento online %s", appointment.id,
            )
    return appointment


def profissionais_para_consulta_avaliacao():
    """Profissionais liberados no online que aceitam avaliação sem procedimento."""
    return list(
        AgendamentoOnlineProfissional.objects.filter(
            liberado=True,
            bloqueado_temporariamente=False,
            permitir_avaliacao=True,
            professional__is_active=True,
        )
        .select_related("professional")
        .order_by("professional__nome")
    )


def loja_tem_avaliacao_online() -> bool:
    """True se existe ao menos um profissional liberado para Avaliação na página pública."""
    return AgendamentoOnlineProfissional.objects.filter(
        liberado=True,
        bloqueado_temporariamente=False,
        permitir_avaliacao=True,
        professional__is_active=True,
    ).exists()


def valor_consulta_avaliacao_loja(loja_id: int | None = None):
    """Taxa da página pública: tipo Avaliação, quando estiver configurado. Senão, o local."""
    from decimal import Decimal

    from .models import LocalAtendimento, NomeAgenda
    from .taxa_tipo import nome_eh_avaliacao

    tipos = NomeAgenda.objects.filter(is_active=True).order_by("id")
    if loja_id:
        tipos = tipos.filter(loja_id=loja_id)
    for nome in tipos:
        if not nome_eh_avaliacao(nome.nome) or nome.cobra_taxa is None:
            continue
        if not nome.cobra_taxa:
            return Decimal("0")
        return Decimal(str(nome.valor_taxa or 0))

    qs = LocalAtendimento.objects.filter(is_active=True).order_by("id")
    if loja_id:
        qs = qs.filter(loja_id=loja_id)
    local = qs.first()
    if local is None or local.valor_consulta is None:
        return None
    return local.valor_consulta


def dados_avaliacao_publica(config: AgendamentoOnlineConfig | None, loja_id: int | None = None) -> dict:
    """Campos públicos da opção Avaliação (sem procedimento)."""
    exibir = bool(config and getattr(config, "exibir_valor_avaliacao", True))
    preco = valor_consulta_avaliacao_loja(loja_id or (config.loja_id if config else None))
    if exibir and preco is not None:
        return {
            "exibir_valor": True,
            "preco": str(preco),
            "preco_rotulo": None,
        }
    return {
        "exibir_valor": False,
        "preco": None,
        "preco_rotulo": "Sob consulta",
    }


def procedimentos_liberados(loja_id: int):
    return (
        AgendamentoOnlineProcedimento.objects.filter(liberado=True, procedure__is_active=True)
        .select_related("procedure")
        .prefetch_related("profissionais")
        .order_by("ordem", "id")
    )


def categorias_com_procedimentos(loja_id: int) -> list[dict]:
    procs = list(procedimentos_liberados(loja_id))
    slugs = {p.procedure.categoria for p in procs if p.procedure.categoria}
    cats = {
        c.slug: c
        for c in CategoriaProcedimento.objects.filter(is_active=True, slug__in=slugs)
    }
    contagem: dict[str, int] = {}
    for p in procs:
        slug = p.procedure.categoria or "outro"
        contagem[slug] = contagem.get(slug, 0) + 1
    saida = []
    for slug, n in contagem.items():
        cat = cats.get(slug)
        saida.append({
            "slug": slug,
            "nome": cat.nome if cat else slug.replace("_", " ").title(),
            "cor": getattr(cat, "cor", None) or "#EC4899",
            "ordem": getattr(cat, "ordem", 999) if cat else 999,
            "quantidade": n,
            "descricao": "",
            "imagem_url": "",
        })
    saida.sort(key=lambda x: (x["ordem"], x["nome"]))
    return saida


def serializar_procedimento_publico(vinculo: AgendamentoOnlineProcedimento) -> dict:
    p = vinculo.procedure
    data = {
        "id": p.id,
        "nome": p.nome,
        "descricao": getattr(p, "descricao", "") or "",
        "categoria": p.categoria or "",
        "duracao_minutos": int(p.duracao_minutos or 0),
        "exibir_valor": bool(vinculo.exibir_valor),
    }
    if vinculo.exibir_valor:
        data["preco"] = str(p.preco) if p.preco is not None else None
    else:
        data["preco"] = None
        data["preco_rotulo"] = "Sob consulta"
    return data


def _profissional_atende_procedimento(
    vinculo_prof: AgendamentoOnlineProfissional,
    procedure_id: int,
) -> bool:
    """null = todos; [] = nenhum; lista = somente esses procedure_ids."""
    allowed = getattr(vinculo_prof, "procedimentos_ids", None)
    if allowed is None:
        return True
    if not isinstance(allowed, list):
        return True
    return int(procedure_id) in {int(x) for x in allowed if str(x).isdigit() or isinstance(x, int)}


def profissionais_para_procedimento(vinculo: AgendamentoOnlineProcedimento):
    qs = AgendamentoOnlineProfissional.objects.filter(
        liberado=True,
        bloqueado_temporariamente=False,
        professional__is_active=True,
        professional__is_profissional=True,
    ).select_related("professional")
    ids = list(vinculo.profissionais.values_list("id", flat=True))
    if ids:
        qs = qs.filter(professional_id__in=ids)
    return [
        v for v in qs
        if _profissional_atende_procedimento(v, vinculo.procedure_id)
    ]


def serializar_profissional_publico(vinculo: AgendamentoOnlineProfissional) -> dict:
    p = vinculo.professional
    return {
        "id": p.id,
        "nome": p.nome,
        "especialidade": p.especialidade or "",
        "foto_url": getattr(p, "foto_url", None) or "",
        "tempo_consulta_minutos": tempo_consulta_base_minutos(p),
    }


def buscar_ou_criar_paciente_seguro(
    *,
    loja_id: int,
    cpf: str,
    nome: str,
    telefone: str,
    email: str = "",
    data_nascimento=None,
) -> Patient:
    """Evita duplicata priorizando CPF e, como fallback, telefone/e-mail."""
    cpf_digits, nome_limpo, digits, email_limpo = _validar_dados_paciente_obrigatorios(
        cpf=cpf,
        nome=nome,
        telefone=telefone,
        email=email,
        data_nascimento=data_nascimento,
    )
    cpf_norm = normalizar_cpf(cpf_digits)
    telefone_limpo = (telefone or "").strip() or digits
    sufixo = digits[-9:]

    existente = (
        Patient.objects.filter(is_active=True)
        .annotate(_cpf_digits=_cpf_digits_expr())
        .filter(_cpf_digits=cpf_digits)
        .order_by("id")
        .first()
    )

    if existente is None:
        for candidato in (
            Patient.objects.filter(is_active=True)
            .annotate(_tel_digits=_telefone_digits_expr())
            .filter(_tel_digits__endswith=sufixo[-8:])
            .order_by("id")[:20]
        ):
            cand_digits = "".join(c for c in (candidato.telefone or "") if c.isdigit())
            cand_cpf = somente_digitos_documento(getattr(candidato, "cpf", ""))
            if cand_cpf and cand_cpf != cpf_digits:
                continue
            if cand_digits == digits or cand_digits[-9:] == digits[-9:]:
                existente = candidato
                break

    if existente is None and email_limpo:
        existente = (
            Patient.objects.filter(is_active=True, email__iexact=email_limpo)
            .order_by("id")
            .first()
        )
        if existente:
            cand_cpf = somente_digitos_documento(getattr(existente, "cpf", ""))
            if cand_cpf and cand_cpf != cpf_digits:
                existente = None

    if existente:
        mudou = False
        if cpf_norm and not getattr(existente, "cpf", None):
            existente.cpf = cpf_norm
            mudou = True
        if nome_limpo and not (existente.nome or "").strip():
            existente.nome = nome_limpo
            mudou = True
        if telefone_limpo and not (getattr(existente, "telefone", None) or "").strip():
            existente.telefone = telefone_limpo
            mudou = True
        if email_limpo and not (getattr(existente, "email", None) or "").strip():
            existente.email = email_limpo
            mudou = True
        if data_nascimento and not getattr(existente, "data_nascimento", None):
            existente.data_nascimento = data_nascimento
            mudou = True
        if mudou:
            existente.save()
        return existente
    return Patient.objects.create(
        cpf=cpf_norm,
        nome=nome_limpo,
        telefone=telefone_limpo,
        email=email_limpo,
        data_nascimento=data_nascimento,
        loja_id=loja_id,
        is_active=True,
    )


def buscar_paciente_publico_por_cpf(cpf: str, telefone: str = "") -> dict:
    """Compatibilidade: busca pública por CPF (telefone/e-mail são reforço)."""
    return buscar_paciente_publico(cpf=cpf, telefone=telefone)


def buscar_paciente_publico(
    *,
    cpf: str = "",
    nome: str = "",
    telefone: str = "",
    email: str = "",
) -> dict:
    """Localiza paciente por CPF; se não achar, tenta telefone e e-mail."""
    cpf_digits = somente_digitos_documento(cpf)
    if cpf_digits:
        if len(cpf_digits) != 11:
            raise AgendamentoOnlineError("Informe um CPF válido.", "cpf")
        try:
            validate_cpf(cpf_digits)
        except Exception:
            raise AgendamentoOnlineError("Informe um CPF válido.", "cpf")
        paciente = (
            Patient.objects.filter(is_active=True)
            .annotate(_cpf_digits=_cpf_digits_expr())
            .filter(_cpf_digits=cpf_digits)
            .order_by("id")
            .first()
        )
        if paciente:
            return _serializar_paciente_publico(paciente, cpf_digits)

    tel_digits = "".join(c for c in (telefone or "") if c.isdigit())
    if len(tel_digits) >= 10:
        sufixo = tel_digits[-9:]
        for candidato in (
            Patient.objects.filter(is_active=True)
            .annotate(_tel_digits=_telefone_digits_expr())
            .filter(_tel_digits__endswith=sufixo[-8:])
            .order_by("id")[:20]
        ):
            cand_digits = "".join(c for c in (candidato.telefone or "") if c.isdigit())
            if cand_digits == tel_digits or cand_digits[-9:] == tel_digits[-9:]:
                if cpf_digits:
                    cand_cpf = somente_digitos_documento(getattr(candidato, "cpf", ""))
                    if cand_cpf and cand_cpf != cpf_digits:
                        continue
                return _serializar_paciente_publico(candidato, cpf_digits)

    email_limpo = (email or "").strip()
    if email_limpo and "@" in email_limpo:
        paciente = (
            Patient.objects.filter(is_active=True, email__iexact=email_limpo)
            .order_by("id")
            .first()
        )
        if paciente:
            if cpf_digits:
                cand_cpf = somente_digitos_documento(getattr(paciente, "cpf", ""))
                if cand_cpf and cand_cpf != cpf_digits:
                    return _serializar_paciente_publico(None, cpf_digits)
            return _serializar_paciente_publico(paciente, cpf_digits)

    # Nome sozinho é ambíguo; não localiza cadastro.
    _ = (nome or "").strip()
    return _serializar_paciente_publico(None, cpf_digits)


def criar_agendamento_online(
    *,
    loja_id: int,
    config: AgendamentoOnlineConfig,
    professional_id: int,
    procedure_id: int | None,
    date_start: datetime,
    cpf: str,
    nome: str,
    telefone: str,
    email: str = "",
    observacoes: str = "",
    data_nascimento=None,
) -> Appointment:
    # atomic no alias do tenant: select_for_update falha se o atomic for só no default.
    with tenant_atomic():
        so_consulta = procedure_id is None

        vinculo_proc = None
        procedure = None
        if not so_consulta:
            vinculo_proc = (
                AgendamentoOnlineProcedimento.objects.filter(
                    procedure_id=procedure_id, liberado=True, procedure__is_active=True,
                )
                .select_related("procedure")
                .first()
            )
            if not vinculo_proc:
                raise AgendamentoOnlineError("Procedimento indisponível para agendamento online.")
            procedure = vinculo_proc.procedure

        vinculo_prof = (
            AgendamentoOnlineProfissional.objects.filter(
                professional_id=professional_id,
                liberado=True,
                bloqueado_temporariamente=False,
                professional__is_active=True,
            )
            .select_related("professional")
            .first()
        )
        if not vinculo_prof:
            raise AgendamentoOnlineError("Profissional indisponível para agendamento online.")

        if so_consulta:
            if not getattr(vinculo_prof, "permitir_avaliacao", False):
                raise AgendamentoOnlineError("Este profissional não realiza avaliação sem procedimento.")
        else:
            ids_ok = list(vinculo_proc.profissionais.values_list("id", flat=True))
            if ids_ok and professional_id not in ids_ok:
                raise AgendamentoOnlineError("Este profissional não realiza o procedimento escolhido.")
            if not _profissional_atende_procedimento(vinculo_prof, procedure_id):
                raise AgendamentoOnlineError("Este profissional não realiza o procedimento escolhido.")

        professional = (
            Professional.objects.select_for_update()
            .filter(pk=professional_id, is_active=True)
            .first()
        )
        if not professional:
            raise AgendamentoOnlineError("Profissional indisponível para agendamento online.")
        duracao = duracao_slot(professional, procedure)
        date_end = date_start + timedelta(minutes=duracao)

        patient = buscar_ou_criar_paciente_seguro(
            loja_id=loja_id,
            cpf=cpf,
            nome=nome,
            telefone=telefone,
            email=email,
            data_nascimento=data_nascimento,
        )

        existente = agendamento_igual_no_minuto(professional, patient, date_start)
        if existente is not None:
            return existente

        # Slot precisa estar na janela online do dia
        dia = timezone.localtime(date_start).date()
        hm = timezone.localtime(date_start).strftime("%H:%M")
        if hm not in gerar_slots_dia(
            professional=professional, procedure=procedure, dia=dia, config=config,
        ):
            raise AgendamentoOnlineError("Horário indisponível. Escolha outro horário.")

        try:
            validar_disponibilidade_janela(
                professional, date_start, date_end, appointment_id=None, evento="AGENDAMENTO_CRIADO",
            )
        except AgendaValidationError as exc:
            existente = agendamento_igual_no_minuto(professional, patient, date_start)
            if existente is not None:
                return existente
            raise exc

        status = "SCHEDULED"
        # Ambos começam como SCHEDULED; modo secretaria = pendente de aprovação operacional
        # (status legado PENDING ainda existe; usamos SCHEDULED + origem online).

        from .agenda_service import criar_agendamento
        from .convenio_service import criar_appointment_procedures

        notes = (observacoes or "").strip()
        if so_consulta and not notes:
            notes = "Avaliação (agendamento online)"

        appointment = criar_agendamento(
            {
                "date": date_start,
                "status": status,
                "patient": patient,
                "professional": professional,
                "procedure": procedure,
                "notes": notes or None,
                "duracao_minutos": duracao,
                "origem": Appointment.ORIGEM_ONLINE,
                "_procedures_list": [procedure] if procedure is not None else [],
            },
            user=None,
            request=None,
        )
        if appointment.origem != Appointment.ORIGEM_ONLINE:
            appointment.origem = Appointment.ORIGEM_ONLINE
            appointment.save(update_fields=["origem", "updated_at"])
        if procedure is not None and not appointment.appointment_procedures.exists():
            criar_appointment_procedures(appointment, [procedure])

        try:
            from .agendamento_online_whatsapp import agendar_whatsapp_criado

            agendar_whatsapp_criado(loja_id, appointment.id)
        except Exception:
            logger.exception("Falha ao enfileirar WhatsApp do agendamento online %s", appointment.id)

        return appointment
