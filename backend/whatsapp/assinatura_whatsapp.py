"""Envio de links de assinatura digital por WhatsApp."""
import logging

from core.assinatura_service import TOKEN_EXPIRACAO_DIAS, AssinaturaAdapter, _build_link_assinatura, _get_loja_nome

logger = logging.getLogger(__name__)


def _get_whatsapp_config(loja_id):
    from .models import WhatsAppConfig

    if not loja_id:
        return None
    return WhatsAppConfig.objects.filter(loja_id=loja_id).first()


def whatsapp_envio_permitido(config, *, proposta=False, contrato=False, termo=False) -> tuple[bool, str | None]:
    if not config:
        return False, "WhatsApp não configurado para esta loja."
    if not config.whatsapp_ativo:
        return False, "WhatsApp não está ativo. Ative em Configurações → WhatsApp."
    if proposta and not getattr(config, "enviar_proposta_whatsapp", True):
        return False, "Envio de proposta por WhatsApp está desativado nas configurações."
    if contrato and not getattr(config, "enviar_contrato_whatsapp", True):
        return False, "Envio de contrato por WhatsApp está desativado nas configurações."
    if termo and not getattr(config, "enviar_termo_consentimento_whatsapp", True):
        return False, "Envio de termo de consentimento por WhatsApp está desativado nas configurações."
    return True, None


def _prazo_link_documento(documento, label_tipo: str) -> str | None:
    if (label_tipo or "").casefold() != "proposta":
        return None
    from crm_vendas.proposta_identificacao import texto_prazo_link

    return texto_prazo_link(documento)


def _extras_mensagem_proposta(documento, label_tipo: str) -> dict:
    """Número, serviços e empresas da proposta. O prazo do link continua separado."""
    if (label_tipo or "").casefold() != "proposta":
        return {}
    from crm_vendas.proposta_identificacao import numero_proposta_exibicao, servicos_da_proposta

    oportunidade = getattr(documento, "oportunidade", None)
    lead = getattr(oportunidade, "lead", None) if oportunidade is not None else None
    empresa_cliente = ""
    if lead is not None:
        empresa_cliente = (getattr(lead, "empresa", "") or "").strip()
        if not empresa_cliente and getattr(lead, "conta_id", None):
            empresa_cliente = (getattr(getattr(lead, "conta", None), "nome", "") or "").strip()
    prestadora = getattr(oportunidade, "empresa_prestadora", None) if oportunidade is not None else None
    return {
        "numero_proposta": numero_proposta_exibicao(documento),
        "empresa_cliente": empresa_cliente,
        "prestadora_nome": (getattr(prestadora, "nome", "") or "").strip(),
        "servicos": servicos_da_proposta(documento),
    }


def enviar_whatsapp_link_assinatura(
    adapter: AssinaturaAdapter,
    documento,
    assinatura,
    loja_id: int,
    *,
    telefone: str,
    user=None,
) -> tuple[bool, str | None]:
    from .message_templates import msg_assinatura_cliente, msg_assinatura_recibo, msg_termo_consentimento
    from .services import send_whatsapp
    from .sync_context import whatsapp_sync_only

    telefone = (telefone or "").strip()
    if not telefone:
        return False, "Destinatário não possui telefone cadastrado."

    config = _get_whatsapp_config(loja_id)
    modulo = adapter.get_modulo()
    ok_cfg, err_cfg = whatsapp_envio_permitido(config, termo=(modulo == "clinica_beleza"))
    if not ok_cfg:
        return False, err_cfg

    nome, _ = adapter.get_destinatario_parte1(documento)
    loja_nome = _get_loja_nome(loja_id)
    link = _build_link_assinatura(assinatura.token, adapter.get_pagina_assinatura_path(), loja_id=loja_id)
    tipo_doc = adapter.get_titulo(documento)
    label_tipo = adapter.get_tipo_documento_label(documento)

    # Template de mensagem profissional por tipo de documento
    is_recibo = adapter.get_pagina_assinatura_path() == "/assinar-recibo/"
    if is_recibo:
        mensagem = msg_assinatura_recibo(
            nome=nome or "cliente",
            titulo=tipo_doc,
            loja_nome=loja_nome,
            link=link,
            procedimentos=adapter.get_itens_titulo(documento),
        )
    elif modulo == "clinica_beleza":
        procedimento = getattr(documento, "procedure", None)
        proc_nome = getattr(procedimento, "nome", None) if procedimento else None
        mensagem = msg_termo_consentimento(
            nome=nome or "cliente",
            procedimento=proc_nome or tipo_doc,
            loja_nome=loja_nome,
            link=link,
        )
    else:
        vendedor_nome = ""
        parte2 = getattr(adapter, "get_destinatario_parte2", None)
        if callable(parte2):
            try:
                nome_parte2, _email_parte2 = parte2(documento, loja_id)
            except NotImplementedError:
                nome_parte2 = ""
            if isinstance(nome_parte2, str):
                vendedor_nome = nome_parte2.strip()
        mensagem = msg_assinatura_cliente(
            nome=nome or "cliente",
            tipo_doc=label_tipo,
            titulo=tipo_doc,
            loja_nome=loja_nome,
            link=link,
            dias=TOKEN_EXPIRACAO_DIAS,
            vendedor_nome=vendedor_nome,
            prazo_texto=_prazo_link_documento(documento, label_tipo),
            **_extras_mensagem_proposta(documento, label_tipo),
        )

    # Texto com link (mesmo caminho do recibo). Botões URL da Evolution/Baileys
    # frequentemente retornam sucesso na API sem entregar a mensagem.
    token = whatsapp_sync_only.set(True)
    try:
        ok, err = send_whatsapp(telefone=telefone, mensagem=mensagem, user=user, config=config)
    finally:
        whatsapp_sync_only.reset(token)

    if ok:
        logger.info(
            "WhatsApp assinatura (texto) enviado: modulo=%s doc=%s telefone=***",
            modulo, tipo_doc,
        )
    return ok, err
