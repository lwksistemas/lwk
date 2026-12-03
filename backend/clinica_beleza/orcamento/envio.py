"""Envio de orçamento por e-mail e WhatsApp."""
import logging
from decimal import Decimal
from typing import Any

from django.utils import timezone

from clinica_beleza.models import OrcamentoConsulta
from clinica_beleza.orcamento.pdf import (
    _format_brl,
    gerar_pdf_orcamento,
    separar_condicoes_observacoes,
    subtotal_linha_comercial,
    totais_orcamento_exibicao,
)
from clinica_beleza.recibo.imagem import jpeg_de_pdf
from superadmin.models import Loja

logger = logging.getLogger(__name__)


def _formatar_percentual_desconto(subtotal: Decimal, desconto: Decimal) -> str:
    """Percentual comercial do desconto (ex.: '20%'), vazio se não aplicável."""
    if subtotal <= 0 or desconto <= 0:
        return ""
    pct = (desconto / subtotal * Decimal("100")).quantize(Decimal("0.01"))
    if pct <= 0:
        return ""
    if pct == pct.to_integral_value():
        return f"{int(pct)}%"
    texto = f"{pct:.2f}".rstrip("0").rstrip(".")
    return f"{texto.replace('.', ',')}%"


def _nome_exibicao_clinica(loja_id, fallback: str = "Clínica") -> str:
    """Nome fantasia (público) com fallback para o nome cadastrado da loja."""
    fantasia = ""
    razao = ""
    try:
        from clinica_beleza.models import AgendamentoOnlineConfig

        cfg = AgendamentoOnlineConfig.objects.filter(loja_id=loja_id).first()
        if cfg:
            fantasia = (getattr(cfg, "nome_publico", "") or "").strip()
    except Exception:
        pass
    try:
        loja = Loja.objects.using("default").filter(id=loja_id).first()
        if loja:
            razao = (getattr(loja, "nome", "") or "").strip()
    except Exception:
        pass
    return fantasia or razao or (fallback or "").strip() or "Clínica"


def montar_mensagem_whatsapp_orcamento(orcamento: OrcamentoConsulta, loja_nome: str = "") -> str:
    """Resumo comercial para WhatsApp — sem observações/cadastro (vão no PDF)."""
    from clinica_beleza.orcamento.lista_service import data_validade_orcamento
    from whatsapp.message_templates import msg_orcamento

    itens_qs = list(orcamento.itens.all())
    linhas_itens = [
        f"• {item.nome_procedimento} ({item.quantidade}x) — {_format_brl(subtotal_linha_comercial(item))}"
        for item in itens_qs
    ]
    subtotal, desconto, total = totais_orcamento_exibicao(itens_qs, orcamento.valor_total)
    condicoes, _obs = separar_condicoes_observacoes(orcamento.observacoes or "")
    validade = data_validade_orcamento(orcamento.created_at, orcamento.validade_dias or 30)
    data_validade = validade.strftime("%d/%m/%Y")

    nome = orcamento.patient.nome if orcamento.patient else "Paciente"
    profissional = orcamento.professional.nome if orcamento.professional else ""
    clinica = (loja_nome or "").strip() or profissional or "Clínica"

    return msg_orcamento(
        nome=nome,
        loja_nome=clinica,
        linhas_itens=linhas_itens,
        total=_format_brl(total),
        numero=orcamento.id,
        profissional=profissional,
        subtotal=_format_brl(subtotal),
        desconto=_format_brl(desconto) if desconto > 0 else "",
        desconto_percentual=_formatar_percentual_desconto(subtotal, desconto),
        data_validade=data_validade,
        validade_dias=orcamento.validade_dias or 30,
        condicoes=condicoes,
    )


def enviar_orcamento(orcamento_id: int, canais: list[str]) -> dict[str, Any]:
    """Envia orçamento por email e/ou WhatsApp e salva PDF no servidor de mídia."""
    orcamento = OrcamentoConsulta.objects.select_related("patient", "professional").get(id=orcamento_id)
    pdf_bytes = gerar_pdf_orcamento(orcamento_id)
    resultado: dict[str, Any] = {}

    if "email" in canais:
        resultado["email"] = _enviar_email(orcamento, pdf_bytes)

    if "whatsapp" in canais:
        resultado["whatsapp"] = _enviar_whatsapp(orcamento, pdf_bytes)

    try:
        from clinica_beleza.media_docs_service import salvar_orcamento_no_servidor_midia
        salvar_orcamento_no_servidor_midia(orcamento, pdf_bytes)
    except Exception as e:
        logger.warning("Falha ao salvar orçamento no servidor de mídia: %s", e)

    algum_sucesso = any(r.get("sucesso") for r in resultado.values())
    campos: list[str] = []
    if algum_sucesso:
        # Reenvio não reabre decisão: ACEITO/RECUSADO e o histórico permanecem.
        if orcamento.status == "RASCUNHO":
            orcamento.status = "ENVIADO"
            campos.append("status")
        orcamento.data_envio = timezone.now()
        campos.append("data_envio")
    if resultado.get("email", {}).get("sucesso"):
        orcamento.enviado_email = True
        campos.append("enviado_email")
    if resultado.get("whatsapp", {}).get("sucesso"):
        orcamento.enviado_whatsapp = True
        campos.append("enviado_whatsapp")
    if campos:
        campos.append("updated_at")
        orcamento.save(update_fields=list(dict.fromkeys(campos)))

    return resultado


def _enviar_email(orcamento: OrcamentoConsulta, pdf_bytes: bytes) -> dict:
    """Envia orçamento por email com a foto no corpo."""
    email = (getattr(orcamento.patient, "email", "") or "").strip()
    if not email:
        return {"sucesso": False, "erro": "Paciente sem e-mail cadastrado."}

    try:
        from core.email_delivery import attach_inline_jpeg, create_email_multipart, send_prepared

        profissional = orcamento.professional.nome if orcamento.professional else "Clínica"
        assunto = f"Orçamento — {profissional}"
        corpo = (
            f"Olá {orcamento.patient.nome},\n\n"
            f"Segue a foto do orçamento dos procedimentos conversados.\n"
            f"Valor total: {_format_brl(orcamento.valor_total)}\n\n"
            f"Qualquer dúvida, estamos à disposição.\n\n"
            f"Atenciosamente,\n{profissional}"
        )
        jpeg_bytes = jpeg_de_pdf(pdf_bytes, contexto="orçamento")
        html = (
            f"<p>Olá <strong>{orcamento.patient.nome}</strong>,</p>"
            f"<p>Segue a foto do orçamento dos procedimentos conversados.</p>"
            f"<p><strong>Valor total:</strong> {_format_brl(orcamento.valor_total)}</p>"
        )
        if jpeg_bytes:
            html += '<p style="text-align:center;"><img src="cid:orcamento" alt="Orçamento" style="max-width:100%;height:auto;" /></p>'
        html += f"<p>Atenciosamente,<br><strong>{profissional}</strong></p>"

        msg = create_email_multipart(subject=assunto, body=corpo, to=[email], html=html)
        if jpeg_bytes:
            attach_inline_jpeg(msg, jpeg_bytes, cid="orcamento", filename=f"orcamento_{orcamento.id}.jpg")
        else:
            msg.attach(f"orcamento_{orcamento.id}.pdf", pdf_bytes, "application/pdf")
        send_prepared(msg, fail_silently=False)

        logger.info("Orçamento %d enviado por email para %s", orcamento.id, email)
        return {"sucesso": True}
    except Exception as e:
        from nfse_integration.mensagens_erro import ERR_EMAIL_ENVIO

        logger.warning("Erro ao enviar orçamento por email: %s", e)
        return {"sucesso": False, "erro": ERR_EMAIL_ENVIO}


def _enviar_whatsapp(orcamento: OrcamentoConsulta, pdf_bytes: bytes) -> dict:
    """Envia orçamento por WhatsApp: mensagem de texto + foto do PDF."""
    patient = orcamento.patient
    if patient is None:
        return {"sucesso": False, "erro": "Orçamento sem paciente."}
    if not getattr(patient, "allow_whatsapp", True):
        return {
            "sucesso": False,
            "erro": "Paciente optou por não receber mensagens no WhatsApp.",
        }

    telefone = (getattr(patient, "telefone", "") or "").strip()
    if not telefone:
        return {"sucesso": False, "erro": "Paciente sem telefone cadastrado."}

    try:
        from django.conf import settings

        from whatsapp.models import WhatsAppConfig
        from whatsapp.services import (
            _send_whatsapp_document_evolution,
            _send_whatsapp_image_evolution,
            send_whatsapp,
        )

        config = WhatsAppConfig.objects.filter(loja_id=orcamento.loja_id).first()
        if not config or not getattr(config, "whatsapp_ativo", False):
            return {"sucesso": False, "erro": "WhatsApp não está ativo. Configure em Configurações → WhatsApp."}

        fallback = orcamento.professional.nome if orcamento.professional else "Clínica"
        loja_nome = _nome_exibicao_clinica(orcamento.loja_id, fallback=fallback)
        mensagem = montar_mensagem_whatsapp_orcamento(orcamento, loja_nome)

        ok, err = send_whatsapp(telefone=telefone, mensagem=mensagem, config=config)
        if not ok:
            return {"sucesso": False, "erro": err or "Erro ao enviar WhatsApp."}

        try:
            from clinica_beleza.public_pdf import PREFIX_ORCAMENTO, gravar_pdf_publico

            jpeg_bytes = jpeg_de_pdf(pdf_bytes, contexto="orçamento")
            payload = {"orcamento_id": orcamento.id, "pdf": pdf_bytes}
            if jpeg_bytes:
                payload["imagem"] = jpeg_bytes
            token = gravar_pdf_publico(PREFIX_ORCAMENTO, payload)

            api_base = getattr(settings, "API_BASE_URL", "") or "https://api.lwksistemas.com.br"
            if jpeg_bytes:
                img_url = f"{api_base}/api/clinica-beleza/orcamentos/{orcamento.id}/img-public/{token}/"
                ok_img, err_img = _send_whatsapp_image_evolution(
                    telefone, img_url, f"orcamento_{orcamento.id}.jpg",
                    caption="Orçamento", config=config,
                )
                if not ok_img:
                    logger.warning("Foto do orçamento via WhatsApp falhou, tentando PDF: %s", err_img)
                    pdf_url = f"{api_base}/api/clinica-beleza/orcamentos/{orcamento.id}/pdf-public/{token}/"
                    _send_whatsapp_document_evolution(
                        telefone, pdf_url, f"orcamento_{orcamento.id}.pdf",
                        caption="Orçamento", config=config,
                    )
            else:
                pdf_url = f"{api_base}/api/clinica-beleza/orcamentos/{orcamento.id}/pdf-public/{token}/"
                _send_whatsapp_document_evolution(
                    telefone, pdf_url, f"orcamento_{orcamento.id}.pdf",
                    caption="Orçamento", config=config,
                )
        except Exception as pdf_err:
            logger.warning("PDF via WhatsApp falhou (texto já enviado): %s", pdf_err)

        logger.info("Orçamento %d enviado por WhatsApp para %s", orcamento.id, telefone)
        return {"sucesso": True, "erro": ""}
    except ImportError:
        return {"sucesso": False, "erro": "WhatsApp não configurado."}
    except Exception as e:
        from nfse_integration.mensagens_erro import ERR_WHATSAPP_ENVIO

        logger.warning("Erro ao enviar orçamento por WhatsApp: %s", e)
        return {"sucesso": False, "erro": ERR_WHATSAPP_ENVIO}
