"""Texto e envio da confirmação, do lembrete e da cobrança da clínica.

O WhatsApp da plataforma só transporta a mensagem. Paciente, horário e procedimento ficam aqui.
"""
import logging
import re

logger = logging.getLogger(__name__)


def _procedure_label(agendamento):
    if hasattr(agendamento, "procedures") and agendamento.procedures.exists():
        return ", ".join(agendamento.procedures.values_list("nome", flat=True))
    proc = getattr(agendamento, "procedure", None)
    if proc:
        return getattr(proc, "nome", None) or getattr(proc, "name", None) or "Atendimento"
    return "Atendimento"


def _render_mensagem_template(template: str, context: dict) -> str:
    linhas = []
    for linha in (template or "").splitlines():
        vazia = False
        for key, value in context.items():
            if f"{{{key}}}" in linha and not str(value or "").strip():
                vazia = True
                break
        if vazia:
            continue
        for key, value in context.items():
            linha = linha.replace(f"{{{key}}}", str(value or ""))
        linha = re.sub(r"\{[a-zA-Z0-9_]+\}", "", linha)
        if linha.strip() and not re.search(r"[A-Za-zÀ-ÿ0-9]", linha):
            continue
        linhas.append(linha.rstrip())
    return "\n".join(linhas).strip()


def _texto_atributo(obj, campo: str) -> str:
    valor = getattr(obj, campo, None) if obj is not None else None
    return valor if isinstance(valor, str) else ""


def _nome_clinica(agendamento) -> str:
    loja_id = getattr(agendamento, "loja_id", None)
    if not isinstance(loja_id, int):
        return ""
    try:
        from superadmin.models import Loja

        return Loja.objects.filter(pk=loja_id).values_list("nome", flat=True).first() or ""
    except Exception:
        return ""


def _contexto_confirmacao_agenda(agendamento, *, link_confirmacao=None) -> dict:
    from clinica_beleza.agenda_display import format_agenda_data, format_agenda_hora

    prof = _texto_atributo(getattr(agendamento, "professional", None), "nome")
    sessao = getattr(agendamento, "sessao_numero", None)
    return {
        "nome": getattr(agendamento.patient, "name", "") or "Cliente",
        "data": format_agenda_data(agendamento),
        "hora": format_agenda_hora(agendamento),
        "procedimento": _procedure_label(agendamento),
        "profissional": prof,
        "link": (link_confirmacao or "").strip(),
        "clinica": _nome_clinica(agendamento),
        "tipo": _texto_atributo(getattr(agendamento, "nome_agenda", None), "nome"),
        "local": _texto_atributo(getattr(agendamento, "local_atendimento", None), "nome"),
        "sessao": str(sessao) if isinstance(sessao, int) and sessao > 0 else "",
    }


def msg_confirmacao(agendamento, *, link_confirmacao=None, config=None, reagendado=False):
    """Solicitação de confirmação de agendamento."""
    from clinica_beleza.agenda_display import format_agenda_data, format_agenda_hora
    from whatsapp.message_templates import msg_confirmacao_agendamento, msg_reagendamento

    custom = ""
    if config is not None:
        custom = (getattr(config, "mensagem_confirmacao_agenda", None) or "").strip()
    if custom and not reagendado:
        ctx = _contexto_confirmacao_agenda(agendamento, link_confirmacao=link_confirmacao)
        return _render_mensagem_template(custom, ctx)

    nome = getattr(agendamento.patient, "name", "") or getattr(agendamento.patient, "nome", "") or "Cliente"
    prof = getattr(agendamento.professional, "nome", "") if agendamento.professional else ""

    if reagendado:
        return msg_reagendamento(
            nome=nome,
            data=format_agenda_data(agendamento),
            hora=format_agenda_hora(agendamento),
            procedimento=_procedure_label(agendamento),
            profissional=prof or None,
            link=link_confirmacao,
        )

    return msg_confirmacao_agendamento(
        nome=nome,
        data=format_agenda_data(agendamento),
        hora=format_agenda_hora(agendamento),
        procedimento=_procedure_label(agendamento),
        profissional=prof or None,
        link=link_confirmacao,
    )


def msg_lembrete(agendamento):
    """Lembrete de atendimento (ex.: dia do atendimento)."""
    from clinica_beleza.agenda_display import format_agenda_hora
    from whatsapp.message_templates import msg_lembrete_agendamento

    nome = getattr(agendamento.patient, "name", "") or getattr(agendamento.patient, "nome", "") or "Cliente"
    return msg_lembrete_agendamento(
        nome=nome,
        hora=format_agenda_hora(agendamento),
        procedimento=_procedure_label(agendamento),
    )


def msg_cobranca(paciente, valor):
    """Cobrança / pagamento pendente."""
    nome = getattr(paciente, "name", "") or "Cliente"
    valor_str = f"{float(valor):.2f}".replace(".", ",")
    return (
        f"Olá {nome} 💳\n\n"
        f"Identificamos um pagamento pendente no valor de R$ {valor_str}.\n"
        f"Qualquer dúvida, fale conosco."
    )


def enviar_confirmacao_agendamento(agendamento, user=None, config=None, reagendado=False, origem="manual"):
    """Envia a confirmação e pede à plataforma para guardar o pedido da resposta."""
    from whatsapp.services import ultima_resposta_evolution

    marca = ultima_resposta_evolution.set(None)
    try:
        ok, err = _enviar_confirmacao_agendamento(agendamento, user=user, config=config, reagendado=reagendado)
        if ok:
            from whatsapp.services import _registrar_pedido_confirmacao

            _registrar_pedido_confirmacao(agendamento, config, origem, ultima_resposta_evolution.get())
        return ok, err
    finally:
        ultima_resposta_evolution.reset(marca)


def _enviar_confirmacao_agendamento(agendamento, user=None, config=None, reagendado=False):
    phone = getattr(agendamento.patient, "phone", None) or getattr(agendamento.patient, "telefone", None)
    if not phone:
        return False, "Paciente sem telefone cadastrado."

    from clinica_beleza.agenda_confirmacao_service import gerar_token_confirmacao, url_confirmacao_frontend
    from whatsapp.models import WhatsAppConfig
    from whatsapp.services import _config_loja_id, _get_provider, _send_confirmacao_evolution, send_whatsapp
    from whatsapp.sync_context import whatsapp_sync_only

    loja_id = getattr(agendamento, "loja_id", None) or _config_loja_id(config)
    link = None
    if loja_id and agendamento.id:
        modulo = getattr(agendamento, "whatsapp_modulo", None) or "clinica_beleza"
        token = gerar_token_confirmacao(
            loja_id,
            agendamento.id,
            modulo=modulo,
            generation=getattr(agendamento, "confirmacao_generation", None),
        )
        link = url_confirmacao_frontend(token, loja_id=loja_id)

    msg = msg_confirmacao(agendamento, link_confirmacao=link, config=config, reagendado=reagendado)

    if config and _get_provider(config) == WhatsAppConfig.PROVIDER_EVOLUTION:
        sync_token = whatsapp_sync_only.set(True)
        try:
            return _send_confirmacao_evolution(phone, msg, agendamento, user=user, config=config)
        finally:
            whatsapp_sync_only.reset(sync_token)

    sync_token = whatsapp_sync_only.set(True)
    try:
        return send_whatsapp(telefone=phone, mensagem=msg, user=user, config=config)
    finally:
        whatsapp_sync_only.reset(sync_token)


def enviar_lembrete_agendamento(agendamento, user=None, config=None):
    """Envia lembrete por WhatsApp. Passar config da loja. Retorna (ok, erro)."""
    from whatsapp.services import send_whatsapp

    patient = getattr(agendamento, "patient", None)
    phone = getattr(patient, "phone", None) or getattr(patient, "telefone", None) if patient else None
    if not phone:
        return False, "Paciente sem telefone cadastrado."
    msg = msg_lembrete(agendamento)
    return send_whatsapp(telefone=phone, mensagem=msg, user=user, config=config)


def enviar_cobranca_whatsapp(paciente, valor, user=None, config=None):
    """Envia a cobrança da clínica. Passar config da loja. Retorna (ok, erro)."""
    from whatsapp.services import send_whatsapp

    phone = getattr(paciente, "phone", None)
    if not phone:
        return False, "Paciente sem telefone cadastrado."
    msg = msg_cobranca(paciente, valor)
    return send_whatsapp(telefone=phone, mensagem=msg, user=user, config=config)
