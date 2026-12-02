"""Dúvida, esclarecimento e recusa no termo de consentimento (Fase C).

O paciente pode responder CONSINTO / TENHO DÚVIDAS / NÃO CONSINTO. Só CONSINTO segue o
fluxo normal de assinatura; as outras duas respostas viram uma interação gravada e mudam o
status do termo para `duvidas` ou `recusado` (nunca `concluido`).
"""
from __future__ import annotations

import logging
from contextlib import suppress

from django.utils import timezone

from .consentimento_service import sincronizar_status_consulta
from .models import ConsultaTermoInteracao, ConsultaTermoProcedimento
from .termos_consentimento_service import (
    ACAO_DUVIDAS,
    ACAO_RECUSA,
    DUVIDAS_MAX_LEN,
)

logger = logging.getLogger(__name__)

STATUS_DUVIDAS = "duvidas"
STATUS_ESCLARECIDO = "esclarecido"
STATUS_RECUSADO = "recusado"
STATUS_AGUARDANDO_PACIENTE = "aguardando_paciente"

# Status em que o profissional pode registrar esclarecimento / reabrir o link do paciente.
STATUS_REABRIVEIS = (STATUS_DUVIDAS, STATUS_ESCLARECIDO, STATUS_RECUSADO)

TEXTO_RECUSA_PADRAO = "Paciente não consente com o termo."


def limpar_texto(texto, limite: int = DUVIDAS_MAX_LEN) -> str:
    return str(texto or "").strip()[:limite]


def definir_status_termo(termo_proc, novo_status: str) -> None:
    """Grava o status no termo, no documento e nas demais linhas do mesmo documento."""
    agora = timezone.now()
    documento = getattr(termo_proc, "documento", None)
    if documento is not None:
        documento.status_assinatura_termo = novo_status
        documento.save(update_fields=["status_assinatura_termo", "updated_at"])
        ConsultaTermoProcedimento.objects.filter(documento_id=documento.pk).update(
            status_assinatura_termo=novo_status, updated_at=agora,
        )
    termo_proc.status_assinatura_termo = novo_status
    termo_proc.save(update_fields=["status_assinatura_termo", "updated_at"])
    sincronizar_status_consulta(termo_proc.consulta)


def registrar_interacao(termo_proc, tipo: str, texto: str, autor_nome: str, loja_id: int):
    documento = getattr(termo_proc, "documento", None)
    return ConsultaTermoInteracao.objects.create(
        loja_id=loja_id,
        documento=documento,
        termo_procedimento=termo_proc,
        tipo=tipo,
        texto=limpar_texto(texto),
        autor_nome=(autor_nome or "")[:200],
    )


def registrar_duvida_paciente(termo_proc, texto: str, autor_nome: str, loja_id: int, *, notificar: bool = True):
    """TENHO DÚVIDAS: grava a dúvida, status `duvidas`, avisa a profissional. Não é consentimento."""
    texto = limpar_texto(texto)
    if not texto:
        raise ValueError("Descreva a sua dúvida para a clínica.")
    interacao = registrar_interacao(
        termo_proc, ConsultaTermoInteracao.TIPO_DUVIDA_PACIENTE, texto, autor_nome, loja_id,
    )
    definir_status_termo(termo_proc, STATUS_DUVIDAS)
    if notificar:
        with suppress(Exception):
            notificar_profissional_duvida(termo_proc, texto, loja_id)
    return interacao


def registrar_recusa_paciente(termo_proc, texto: str, autor_nome: str, loja_id: int):
    """NÃO CONSINTO: grava a recusa (com data/hora em created_at) e status `recusado`."""
    interacao = registrar_interacao(
        termo_proc,
        ConsultaTermoInteracao.TIPO_RECUSA,
        limpar_texto(texto) or TEXTO_RECUSA_PADRAO,
        autor_nome,
        loja_id,
    )
    definir_status_termo(termo_proc, STATUS_RECUSADO)
    return interacao


def registrar_esclarecimento_profissional(termo_proc, texto: str, autor_nome: str, loja_id: int):
    """Resposta do profissional: grava e muda para `esclarecido`."""
    texto = limpar_texto(texto)
    if not texto:
        raise ValueError("Informe o esclarecimento para o paciente.")
    if (termo_proc.status_assinatura_termo or "") not in STATUS_REABRIVEIS:
        raise ValueError("Este termo não está com dúvida ou recusa em aberto.")
    interacao = registrar_interacao(
        termo_proc, ConsultaTermoInteracao.TIPO_ESCLARECIMENTO, texto, autor_nome, loja_id,
    )
    definir_status_termo(termo_proc, STATUS_ESCLARECIDO)
    return interacao


def retomar_aguardando_paciente(termo_proc) -> None:
    """Volta o termo para `aguardando_paciente` (o paciente pode assinar de novo)."""
    definir_status_termo(termo_proc, STATUS_AGUARDANDO_PACIENTE)


def listar_interacoes(termo_proc) -> list[dict]:
    """Histórico do termo (do documento, ou do termo legado sem documento)."""
    documento_id = getattr(termo_proc, "documento_id", None)
    qs = ConsultaTermoInteracao.objects.all()
    qs = qs.filter(documento_id=documento_id) if documento_id else qs.filter(termo_procedimento_id=termo_proc.pk)
    return [serializar_interacao(i) for i in qs.order_by("created_at", "id")]


def serializar_interacao(interacao) -> dict:
    return {
        "id": interacao.id,
        "tipo": interacao.tipo,
        "tipo_display": interacao.get_tipo_display(),
        "texto": interacao.texto,
        "autor_nome": interacao.autor_nome,
        "created_at": interacao.created_at.isoformat() if interacao.created_at else None,
    }


def notificar_profissional_duvida(termo_proc, texto: str, loja_id: int) -> None:
    """Avisa a profissional por e-mail e WhatsApp (melhor esforço — a dúvida já está gravada)."""
    from core.assinatura_service import _enviar_email, _get_loja_nome, _render_email_html
    from whatsapp.assinatura_whatsapp import whatsapp_envio_permitido
    from whatsapp.message_templates import msg_termo_duvida_paciente
    from whatsapp.models import WhatsAppConfig
    from whatsapp.services import send_whatsapp
    from whatsapp.sync_context import whatsapp_sync_only

    from .consentimento_assinatura_adapter import ConsultaTermoAssinaturaAdapter

    adapter = ConsultaTermoAssinaturaAdapter()
    consulta = termo_proc.consulta
    paciente = (getattr(getattr(consulta, "patient", None), "nome", "") or "Paciente").strip()
    procedimento = (adapter.get_titulo(termo_proc) or "procedimento").strip()
    loja_nome = _get_loja_nome(loja_id)
    nome_prof, email_prof = adapter.get_destinatario_parte2(termo_proc, loja_id)

    if email_prof:
        from html import escape

        corpo = (
            f'<p style="color:#333;font-size:16px;">Olá <strong>{escape(nome_prof or "")}</strong>,</p>'
            f'<p style="color:#555;font-size:15px;"><strong>{escape(paciente)}</strong> tem dúvidas '
            f"sobre o termo de <strong>{escape(procedimento)}</strong>:</p>"
            f'<blockquote style="border-left:4px solid #f59e0b;margin:12px 0;padding:8px 12px;color:#333;">'
            f"{escape(texto)}</blockquote>"
            '<p style="color:#555;font-size:14px;">Responda na área de Termos de consentimento da consulta.</p>'
        )
        html = _render_email_html("❓ Dúvida no termo", "#f59e0b 0%, #d97706 100%", corpo, loja_nome)
        _enviar_email(
            f"❓ Dúvida no termo — {procedimento} ({paciente})",
            html,
            f"{paciente} tem dúvidas sobre o termo de {procedimento}: {texto}",
            email_prof,
            loja_nome,
        )

    profissional = getattr(consulta, "professional", None)
    telefone = (getattr(profissional, "telefone", "") or "").strip()
    if not telefone:
        return
    config = WhatsAppConfig.objects.filter(loja_id=loja_id).first()
    ok_cfg, _err = whatsapp_envio_permitido(config, termo=True)
    if not ok_cfg:
        return
    mensagem = msg_termo_duvida_paciente(
        nome=nome_prof or "profissional",
        paciente=paciente,
        procedimento=procedimento,
        duvida=texto,
        loja_nome=loja_nome,
    )
    token = whatsapp_sync_only.set(True)
    try:
        ok, err = send_whatsapp(telefone=telefone, mensagem=mensagem, user=None, config=config)
    finally:
        whatsapp_sync_only.reset(token)
    if not ok:
        logger.warning("WhatsApp da dúvida do termo falhou: %s", err)


def acao_para_status(acao: str) -> str:
    return STATUS_DUVIDAS if acao == ACAO_DUVIDAS else STATUS_RECUSADO if acao == ACAO_RECUSA else ""
