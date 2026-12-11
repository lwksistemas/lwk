"""Comprovante da locação para a empresa locadora. Sem dados de pacientes nem da clínica por dentro."""

import io
import logging

from django.http import HttpResponse
from django.utils import timezone

from .locacao_calculo import ROTULO_PERIODO, _moeda
from .models import FechamentoLocacao

logger = logging.getLogger(__name__)

MODALIDADE_ROTULO = {
    "valor_fixo": "Valor fixo",
    "por_disparo": "Por disparo",
    "disparo_isencao": "Por disparo com isenção do aluguel",
    "fixo_disparo": "Valor fixo + valor por disparo",
    "por_hora": "Por hora",
    "por_utilizacao": "Por atendimento ou utilização",
}


def mensagem_comprovante(fechamento: FechamentoLocacao) -> str:
    locacao = fechamento.locacao
    equipamento = locacao.equipamento
    clinica = _nome_clinica(locacao.loja_id)
    periodo = _periodo_texto(locacao)
    unidade = ROTULO_PERIODO.get(locacao.periodo or "diario", "período")
    linhas = [
        "Olá!",
        "",
        "Segue o comprovante de fechamento da locação do equipamento.",
        "",
        f"Equipamento: {equipamento.nome}",
        f"Número de série: {locacao.numero_serie or equipamento.numero_serie or '—'}",
        f"Data da locação: {periodo}",
        f"Quantidade de {_plural(unidade)} contratadas: {fechamento.quantidade}",
    ]
    if fechamento.total_disparos is not None:
        linhas.append(f"Total de disparos realizados: {fechamento.total_disparos}")
    linhas.extend([
        f"Valor total da locação: {_moeda(fechamento.valor_total)}",
        "",
        "Encaminhamos o demonstrativo em anexo para conferência.",
        "",
        "Atenciosamente,",
        f"{clinica}.",
    ])
    return "\n".join(linhas)


def gerar_pdf_comprovante(fechamento_id: int) -> bytes:
    fechamento = (
        FechamentoLocacao.objects.select_related("locacao__equipamento", "locacao__fornecedor")
        .prefetch_related("revisoes")
        .get(pk=fechamento_id)
    )
    from superadmin.models import Loja

    from .orcamento.pdf import _obter_timbrado
    from .recibo.loja_recibo import _dados_loja_recibo

    loja = Loja.objects.using("default").filter(id=fechamento.loja_id).first()
    dados = _dados_loja_recibo(loja)
    if loja is not None and isinstance(getattr(loja, "recibo_endereco", ""), str) and loja.recibo_endereco.strip():
        dados["loja_endereco"] = loja.recibo_endereco.strip()
    timbrado = _obter_timbrado(loja) if loja is not None else None
    pdf = _montar_pdf(fechamento, dados, com_timbrado=bool(timbrado))
    if timbrado:
        from .pdf_common.timbrado import merge_timbrado_fundo

        pdf = merge_timbrado_fundo(pdf, timbrado)
    return pdf


def _montar_pdf(fechamento: FechamentoLocacao, loja: dict, *, com_timbrado: bool) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    locacao = fechamento.locacao
    equipamento = locacao.equipamento
    cor = colors.HexColor(loja.get("cor_primaria") or "#8B3D52")
    base = getSampleStyleSheet()
    titulo = ParagraphStyle("LocTitulo", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=14, alignment=TA_CENTER, textColor=cor, spaceAfter=6)
    normal = ParagraphStyle("LocNormal", parent=base["Normal"], fontName="Helvetica", fontSize=10, leading=14, alignment=TA_LEFT)
    miudo = ParagraphStyle("LocMiudo", parent=normal, fontSize=8, textColor=colors.HexColor("#4b5563"))
    destaque = ParagraphStyle("LocTotal", parent=normal, fontName="Helvetica-Bold", fontSize=12, textColor=cor)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=3.2 * cm if com_timbrado else 1.6 * cm,
        bottomMargin=1.6 * cm,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
    )
    cabecalho = [loja.get("loja_nome") or ""]
    if loja.get("loja_documento"):
        cabecalho.append(f"{loja.get('loja_documento_label') or 'CNPJ'}: {loja['loja_documento']}")
    if loja.get("loja_endereco"):
        cabecalho.append(loja["loja_endereco"])
    contato = " · ".join(parte for parte in (loja.get("loja_telefone"), loja.get("loja_email")) if parte)
    if contato:
        cabecalho.append(contato)

    identificacao = [
        ["Equipamento", equipamento.nome],
        ["Marca e modelo", " ".join(parte for parte in (equipamento.marca, equipamento.modelo) if parte) or "—"],
        ["Número de série", locacao.numero_serie or equipamento.numero_serie or "—"],
        ["Empresa locadora", _nome_locadora(locacao)],
        ["CPF/CNPJ da locadora", (locacao.fornecedor.cnpj if locacao.fornecedor_id and locacao.fornecedor else locacao.proprietario_documento) or "—"],
        ["Data da locação", _periodo_texto(locacao)],
        ["Quantidade contratada", _quantidade_texto(locacao, fechamento.quantidade)],
        ["Modalidade de cobrança", MODALIDADE_ROTULO.get(locacao.modalidade, locacao.modalidade or "—")],
    ]
    demonstrativo = _linhas_demonstrativo(fechamento)
    quando = timezone.localtime(fechamento.confirmado_em).strftime("%d/%m/%Y %H:%M") if fechamento.confirmado_em else ""
    revisao = f" · revisão {fechamento.revisao}" if fechamento.revisao > 1 else ""

    # Paragraph interpreta marcação; texto digitado pela clínica entra escapado.
    story = [
        Paragraph("<br/>".join(_pdf_texto(linha) for linha in cabecalho), normal),
        Spacer(1, 12),
        Paragraph("COMPROVANTE DE FECHAMENTO DE LOCAÇÃO", titulo),
        Paragraph(
            f"Comprovante {_pdf_texto(fechamento.numero_comprovante)}{_pdf_texto(revisao)}"
            f" · emissão {_pdf_texto(quando)}",
            miudo,
        ),
        Spacer(1, 10),
        _tabela(identificacao, cor),
        Spacer(1, 12),
        _tabela(demonstrativo, cor),
        Spacer(1, 8),
        Paragraph(f"Valor total da locação: {_pdf_texto(_moeda(fechamento.valor_total))}", destaque),
        Spacer(1, 12),
        Paragraph(f"Responsável pelo fechamento: {_pdf_texto(fechamento.responsavel_nome or '—')}", normal),
        Paragraph(f"Data e hora: {_pdf_texto(quando)}", normal),
    ]
    if (fechamento.observacoes or "").strip():
        observacoes = _pdf_texto(fechamento.observacoes.strip()).replace("\n", "<br/>")
        story.append(Paragraph(f"Observações: {observacoes}", normal))
    story.extend([
        Spacer(1, 28),
        Paragraph("Conferência da locadora", normal),
        Spacer(1, 22),
        Paragraph("Assinatura do representante: ________________________________", normal),
        Spacer(1, 16),
        Paragraph("Documento para conferência de locação. Não comprova pagamento.", miudo),
    ])
    doc.build(story)
    return buffer.getvalue()


def _linhas_demonstrativo(fechamento: FechamentoLocacao) -> list[list[str]]:
    locacao = fechamento.locacao
    unidade = ROTULO_PERIODO.get(locacao.periodo or "diario", "período")
    linhas = []
    if fechamento.total_disparos is not None:
        linhas.append(["Total de disparos", str(fechamento.total_disparos)])
        if locacao.modalidade in ("disparo_isencao", "por_disparo", "fixo_disparo"):
            linhas.append(["Valor unitário por disparo", _moeda(fechamento.valor_unitario_disparo)])
    if locacao.modalidade in ("valor_fixo", "disparo_isencao", "fixo_disparo", "por_hora", "por_utilizacao"):
        linhas.append([f"Valor da {unidade} contratada", _moeda(locacao.valor_fixo or locacao.valor_hora or locacao.valor_utilizacao)])
    if locacao.modalidade == "disparo_isencao":
        linhas.append([unidade.capitalize(), "Isenta" if fechamento.diaria_isenta else _moeda(fechamento.valor_periodo)])
        linhas.append(["Custo dos disparos", _moeda(fechamento.valor_disparos)])
    elif fechamento.total_disparos is not None and locacao.modalidade != "valor_fixo":
        linhas.append(["Custo dos disparos", _moeda(fechamento.valor_disparos)])
    else:
        linhas.append([f"Quantidade de {unidade}s", str(fechamento.quantidade)])
    linhas.append(["Valor total da locação", _moeda(fechamento.valor_total)])
    return linhas


def _pdf_texto(valor) -> str:
    """Escapa & < > para o Paragraph do ReportLab não ler o texto como marcação."""
    from xml.sax.saxutils import escape

    return escape(str(valor or ""))


def _tabela(linhas, cor):
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    tabela = Table(linhas, colWidths=[220, 280])
    tabela.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 0), (0, -1), cor),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor("#e5e7eb")),
    ]))
    return tabela


def _periodo_texto(locacao) -> str:
    inicio = locacao.data_inicio
    fim = locacao.data_fim
    if fim is None and inicio is not None and locacao.periodo not in ("personalizado", "por_utilizacao"):
        from .locacao_calculo import calcular_data_fim
        from .locacao_equipamento_service import sugerir_quantidade

        fim = calcular_data_fim(inicio, locacao.periodo, sugerir_quantidade(locacao), locacao.horario_inicio)
    inicio_txt = inicio.strftime("%d/%m/%Y") if inicio else ""
    fim_txt = fim.strftime("%d/%m/%Y") if fim else ""
    if inicio_txt and fim_txt and inicio_txt != fim_txt:
        return f"{inicio_txt} a {fim_txt}"
    return inicio_txt or fim_txt or "—"


def _quantidade_texto(locacao, quantidade: int) -> str:
    unidade = ROTULO_PERIODO.get(locacao.periodo or "diario", "período")
    rotulo = unidade if quantidade == 1 else _plural(unidade)
    return f"{quantidade} {rotulo}"


def _plural(unidade: str) -> str:
    return {
        "diária": "diárias",
        "semana": "semanas",
        "quinzena": "quinzenas",
        "mês": "meses",
        "hora": "horas",
        "utilização": "utilizações",
        "período": "períodos",
    }.get(unidade, f"{unidade}s")


def _nome_locadora(locacao) -> str:
    from .locacao_equipamento_service import nome_locadora

    return nome_locadora(locacao) or "—"


def _nome_clinica(loja_id: int) -> str:
    from .orcamento.envio import _nome_exibicao_clinica

    return _nome_exibicao_clinica(loja_id)


def resposta_pdf(fechamento: FechamentoLocacao, *, baixar: bool) -> HttpResponse:
    pdf = gerar_pdf_comprovante(fechamento.id)
    response = HttpResponse(pdf, content_type="application/pdf")
    disposicao = "attachment" if baixar else "inline"
    nome = f"comprovante-locacao-{fechamento.numero_comprovante or fechamento.id}.pdf"
    response["Content-Disposition"] = f'{disposicao}; filename="{nome}"'
    return response


def enviar_comprovante(fechamento: FechamentoLocacao, *, canal: str, destinatario: str, responsavel_id=None, responsavel_nome="") -> dict:
    from .locacao_equipamento_service import registrar_envio

    canal = (canal or "").strip().lower()
    destinatario = (destinatario or "").strip()
    if canal not in ("email", "whatsapp"):
        raise ValueError("O envio pode ser por e-mail ou WhatsApp.")
    if not destinatario:
        raise ValueError("Informe o destinatário.")
    pdf = gerar_pdf_comprovante(fechamento.id)
    mensagem = mensagem_comprovante(fechamento)
    if canal == "email":
        ok, detalhe = _email(destinatario, mensagem, pdf, fechamento, _nome_clinica(fechamento.loja_id))
    else:
        ok, detalhe = _whatsapp(destinatario, mensagem, pdf, fechamento)
    registrar_envio(
        fechamento,
        canal=canal,
        destinatario=destinatario,
        situacao="enviado" if ok else "falha",
        detalhe=detalhe,
        responsavel_id=responsavel_id,
        responsavel_nome=responsavel_nome,
    )
    if not ok:
        raise ValueError(detalhe or "Não foi possível enviar o comprovante.")
    return {"enviado": True, "canal": canal, "destinatario": destinatario}


def _email(destinatario, mensagem, pdf, fechamento, clinica) -> tuple[bool, str]:
    try:
        from core.email_delivery import create_email_multipart, send_prepared

        msg = create_email_multipart(
            subject=f"Comprovante de fechamento de locação — {fechamento.locacao.equipamento.nome}",
            body=mensagem,
            to=[destinatario],
        )
        nome = f"comprovante-locacao-{fechamento.numero_comprovante or fechamento.id}.pdf"
        msg.attach(nome, pdf, "application/pdf")
        send_prepared(msg, fail_silently=False)
        return True, ""
    except Exception as exc:
        logger.warning("Falha ao enviar comprovante de locação por e-mail: %s", exc)
        return False, "Não foi possível enviar o e-mail."


def _whatsapp(telefone, mensagem, pdf, fechamento) -> tuple[bool, str]:
    try:
        from django.conf import settings

        from clinica_beleza.public_pdf import gravar_pdf_publico
        from whatsapp.models import WhatsAppConfig
        from whatsapp.services import _send_whatsapp_document_evolution, send_whatsapp

        config = WhatsAppConfig.objects.filter(loja_id=fechamento.loja_id).first()
        if not config or not getattr(config, "whatsapp_ativo", False):
            return False, "WhatsApp não está ativo para esta clínica."
        ok, err = send_whatsapp(telefone=telefone, mensagem=mensagem, config=config)
        if not ok:
            return False, err or "Não foi possível enviar o WhatsApp."
        token = gravar_pdf_publico("locacao_pdf", {"fechamento_id": fechamento.id, "pdf": pdf})
        api_base = getattr(settings, "API_BASE_URL", "") or "https://api.lwksistemas.com.br"
        url = f"{api_base}/api/clinica-beleza/estoque/equipamentos/fechamentos/{fechamento.id}/pdf-public/{token}/"
        nome = f"comprovante-locacao-{fechamento.numero_comprovante or fechamento.id}.pdf"
        ok_doc, err_doc = _send_whatsapp_document_evolution(telefone, url, nome, caption="Comprovante de locação", config=config)
        if not ok_doc:
            return False, err_doc or "A mensagem saiu, mas o PDF não foi anexado."
        return True, ""
    except Exception as exc:
        logger.warning("Falha ao enviar comprovante de locação por WhatsApp: %s", exc)
        return False, "Não foi possível enviar o WhatsApp."
