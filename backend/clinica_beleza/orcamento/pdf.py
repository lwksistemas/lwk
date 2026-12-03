"""Geração de PDF de orçamento."""
import html
import io
import logging
import re
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from clinica_beleza.models import OrcamentoConsulta
from superadmin.models import Loja

logger = logging.getLogger(__name__)

_OBS_LABELS = (
    r"Dados do Cliente:",
    r"Dados da empresa:",
    r"(?<![Dd]a )Empresa:",
    r"CPF/CNPJ:",
    r"(?<!/)CNPJ",
    r"E-mail:",
    r"Email:",
    r"Telefone:",
    r"Endere[cç]o:",
    r"LGPD",
)
_OBS_SPLIT = re.compile(r"\s+(?=(?:" + "|".join(_OBS_LABELS) + r"))", re.IGNORECASE)

_OBS_PDF_LABELS = (
    "Dados do Cliente:",
    "Dados da empresa:",
    "Empresa:",
    "CPF/CNPJ:",
    "CNPJ",
    "E-mail:",
    "Email:",
    "Telefone:",
    "Endereço:",
    "Endereco:",
    "LGPD",
)

_CNPJ_E_RESTO = re.compile(
    r"^([\d./-]{14,18})\s+(.+)$",
)

PREFIXO_CONDICOES = "Condições: "


def _format_brl(valor) -> str:
    """R$ 3.580,00"""
    v = Decimal(str(valor))
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def observacoes_para_exibicao(texto: str) -> str:
    """Quebra bloco colado (cadastro/LGPD) em linhas para leitura na tela e no PDF."""
    t = (texto or "").strip()
    if not t or "\n" in t:
        return t
    return _OBS_SPLIT.sub("\n", t).strip()


def separar_condicoes_observacoes(texto: str) -> tuple[str, str]:
    """Separa bloco 'Condições: ...' das observações livres."""
    t = (texto or "").strip()
    if not t.startswith(PREFIXO_CONDICOES):
        return "", t
    resto = t[len(PREFIXO_CONDICOES):]
    if "\n\n" in resto:
        condicoes, obs = resto.split("\n\n", 1)
        return condicoes.strip(), obs.strip()
    return resto.strip(), ""


def valor_unitario_comercial(item) -> Decimal:
    """Preço negociado (antes do desconto global) para tabela/PDF/WhatsApp."""
    original = getattr(item, "valor_original", None)
    if original is not None and Decimal(str(original)) > 0:
        return Decimal(str(original)).quantize(Decimal("0.01"))
    return Decimal(str(getattr(item, "valor_customizado", 0) or 0)).quantize(Decimal("0.01"))


def subtotal_linha_comercial(item) -> Decimal:
    qtd = int(getattr(item, "quantidade", 1) or 1)
    return (valor_unitario_comercial(item) * qtd).quantize(Decimal("0.01"))


def totais_orcamento_exibicao(itens: list, valor_total) -> tuple[Decimal, Decimal, Decimal]:
    """Subtotal comercial, desconto implícito e total final — sem alterar valores gravados."""
    total = Decimal(str(valor_total or 0)).quantize(Decimal("0.01"))
    subtotal = sum((subtotal_linha_comercial(it) for it in itens), Decimal("0.00"))
    subtotal = Decimal(subtotal).quantize(Decimal("0.01"))
    if subtotal > total:
        return subtotal, (subtotal - total).quantize(Decimal("0.01")), total
    if subtotal > 0:
        return subtotal, Decimal("0.00"), total
    return total, Decimal("0.00"), total


def _observacoes_html_pdf(texto: str) -> str:
    """Observações com rótulos em negrito e quebra de linha."""
    linhas = observacoes_para_exibicao(texto).split("\n")
    saida = []
    for linha in linhas:
        linha = linha.strip()
        if not linha:
            continue
        marcada = False
        for rotulo in _OBS_PDF_LABELS:
            if linha.lower().startswith(rotulo.lower()):
                resto = linha[len(rotulo):].strip()
                if rotulo.upper() == "CNPJ":
                    extra = _CNPJ_E_RESTO.match(resto)
                    if extra:
                        saida.append(f"<b>CNPJ:</b> {html.escape(extra.group(1))}")
                        saida.append(f"<b>Endereço:</b> {html.escape(extra.group(2))}")
                        marcada = True
                        break
                    saida.append(f"<b>CNPJ:</b> {html.escape(resto)}")
                    marcada = True
                    break
                saida.append(f"<b>{html.escape(rotulo)}</b> {html.escape(resto)}")
                marcada = True
                break
        if not marcada:
            saida.append(html.escape(linha))
    return "<br/>".join(saida)


def _fmt_hora_orcamento(dt) -> str:
    if not dt:
        return "—"
    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    return dt.strftime("%d/%m/%Y %H:%M")


def _fmt_data(dt) -> str:
    if not dt:
        return "—"
    if hasattr(dt, "strftime"):
        return dt.strftime("%d/%m/%Y")
    return str(dt)


def _linha_orcamento(story, rotulo: str, valor: str, style) -> None:
    from reportlab.platypus import Paragraph

    valor = (valor or "").strip()
    if not valor:
        return
    story.append(Paragraph(f"<b>{html.escape(rotulo)}:</b> {html.escape(valor)}", style))


def gerar_pdf_orcamento(orcamento_id: int) -> bytes:
    """Gera PDF do orçamento com papel timbrado."""
    orcamento = OrcamentoConsulta.objects.select_related(
        "patient", "professional", "consulta",
    ).prefetch_related("itens").get(id=orcamento_id)

    loja = Loja.objects.using("default").get(id=orcamento.loja_id)
    itens = list(orcamento.itens.all())

    from clinica_beleza.recibo.context import _dados_loja_recibo
    ctx_loja = _dados_loja_recibo(loja)

    timbrado_bytes = _obter_timbrado(loja)
    logo_url = (loja.logo or "").strip() or (getattr(loja, "login_logo", "") or "").strip()
    pdf_bytes = _build_pdf(
        ctx_loja,
        orcamento,
        itens,
        com_timbrado=bool(timbrado_bytes),
        logo_url=logo_url,
    )

    if timbrado_bytes:
        from clinica_beleza.pdf_common.timbrado import merge_timbrado_fundo
        pdf_bytes = merge_timbrado_fundo(pdf_bytes, timbrado_bytes)

    return pdf_bytes


def _obter_timbrado(loja) -> bytes | None:
    """Busca PDF de timbrado da loja (MemedTimbrado)."""
    try:
        from clinica_beleza.models import MemedTimbrado
        timbrado = MemedTimbrado.objects.filter(loja_id=loja.id).first()
        if timbrado and timbrado.pdf:
            return bytes(timbrado.pdf)
    except Exception as e:
        logger.debug("Timbrado não encontrado para loja %s: %s", getattr(loja, "id", "?"), e)
    return None


def _build_pdf(
    ctx_loja: dict,
    orcamento: OrcamentoConsulta,
    itens: list,
    com_timbrado: bool = False,
    logo_url: str = "",
) -> bytes:
    """PDF comercial do orçamento (timbrado preservado; sem marca-d'água no quadro de validade)."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm, mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from clinica_beleza.pdf_common import logo_image
    from core.phone_utils import telefone_exibicao_brasileiro

    vinho = colors.HexColor("#8B3D52")
    fundo = colors.HexColor("#f8eef1")
    borda = colors.HexColor("#e5e7eb")

    buffer = io.BytesIO()
    top_margin = 3.2 * cm if com_timbrado else 1.2 * cm
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=top_margin,
        bottomMargin=1.6 * cm,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
    )
    story = []
    base = getSampleStyleSheet()
    s_title = ParagraphStyle(
        "OrcTitle", parent=base["Heading1"], fontSize=18, textColor=vinho,
        alignment=TA_LEFT, spaceBefore=0, spaceAfter=2, leading=22, fontName="Helvetica-Bold",
    )
    s_section = ParagraphStyle(
        "OrcSection", parent=base["Normal"], fontSize=10, fontName="Helvetica-Bold",
        textColor=vinho, spaceBefore=2, spaceAfter=2, leading=13,
    )
    s_line = ParagraphStyle(
        "OrcLine", parent=base["Normal"], fontSize=9, spaceBefore=0, spaceAfter=1, leading=12,
    )
    s_cell = ParagraphStyle(
        "OrcCell", parent=base["Normal"], fontSize=8, leading=10,
        spaceBefore=0, spaceAfter=0, splitLongWords=True,
    )
    s_cell_r = ParagraphStyle(
        "OrcCellR", parent=base["Normal"], fontSize=8, leading=10,
        alignment=TA_RIGHT, spaceBefore=0, spaceAfter=0,
    )
    s_head = ParagraphStyle(
        "OrcHead", parent=base["Normal"], fontSize=8, leading=10,
        textColor=vinho, fontName="Helvetica-Bold", spaceBefore=0, spaceAfter=0,
    )
    s_head_r = ParagraphStyle(
        "OrcHeadR", parent=base["Normal"], fontSize=8, leading=10,
        textColor=vinho, fontName="Helvetica-Bold", alignment=TA_RIGHT,
        spaceBefore=0, spaceAfter=0,
    )
    s_obs = ParagraphStyle(
        "OrcObs", parent=base["Normal"], fontSize=8, leading=11, spaceBefore=1, spaceAfter=1,
    )
    s_box = ParagraphStyle(
        "OrcBox", parent=base["Normal"], fontSize=9, leading=12, spaceBefore=0, spaceAfter=1,
    )
    s_box_destaque = ParagraphStyle(
        "OrcBoxDest", parent=base["Normal"], fontSize=10, leading=13,
        fontName="Helvetica-Bold", textColor=vinho, spaceBefore=0, spaceAfter=2,
    )
    s_disc = ParagraphStyle(
        "OrcDisc", parent=base["Normal"], fontSize=7, leading=9,
        textColor=colors.HexColor("#666666"), spaceBefore=2, spaceAfter=0,
    )
    s_total_label = ParagraphStyle(
        "OrcTotalL", parent=base["Normal"], fontSize=11, fontName="Helvetica-Bold",
        textColor=vinho, leading=14,
    )
    s_total_valor = ParagraphStyle(
        "OrcTotalV", parent=base["Normal"], fontSize=12, fontName="Helvetica-Bold",
        textColor=vinho, alignment=TA_RIGHT, leading=14,
    )

    titulo_txt = f"ORÇAMENTO Nº {orcamento.id:02d}"
    if com_timbrado:
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(html.escape(titulo_txt), s_title))
    else:
        logo = logo_image(logo_url, max_w=6 * cm, max_h=3 * cm) if logo_url else None
        titulo = Paragraph(html.escape(titulo_txt), s_title)
        if logo:
            cab = Table([[logo, titulo]], colWidths=[6.5 * cm, 10.5 * cm])
            cab.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]))
            story.append(cab)
        else:
            s_title.alignment = TA_CENTER
            story.append(titulo)
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph("<b>Dados da Clínica</b>", s_section))
        if ctx_loja.get("loja_nome"):
            _linha_orcamento(story, "Nome", ctx_loja["loja_nome"], s_line)
        if ctx_loja.get("loja_documento"):
            _linha_orcamento(
                story,
                ctx_loja.get("loja_documento_label", "CNPJ"),
                ctx_loja["loja_documento"],
                s_line,
            )
        if ctx_loja.get("loja_endereco"):
            _linha_orcamento(story, "Endereço", ctx_loja["loja_endereco"], s_line)
        if ctx_loja.get("loja_telefone"):
            _linha_orcamento(story, "Telefone", ctx_loja["loja_telefone"], s_line)
        if ctx_loja.get("loja_email"):
            _linha_orcamento(story, "E-mail", ctx_loja["loja_email"], s_line)

    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("<b>Cliente</b>", s_section))
    paciente = orcamento.patient
    _linha_orcamento(story, "Nome", getattr(paciente, "nome", "") or "", s_line)
    _linha_orcamento(
        story, "Telefone",
        telefone_exibicao_brasileiro(getattr(paciente, "telefone", "") or ""),
        s_line,
    )
    _linha_orcamento(story, "E-mail", getattr(paciente, "email", "") or "", s_line)
    cpf = getattr(paciente, "cpf", "") or ""
    if cpf:
        _linha_orcamento(story, "CPF", cpf, s_line)

    if orcamento.professional:
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph("<b>Profissional responsável</b>", s_section))
        _linha_orcamento(story, "Nome", orcamento.professional.nome or "", s_line)

    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("<b>Procedimentos</b>", s_section))
    rows = [[
        Paragraph("Procedimento", s_head),
        Paragraph("Qtd", s_head_r),
        Paragraph("Valor unit.", s_head_r),
        Paragraph("Subtotal", s_head_r),
    ]]
    for item in itens:
        rows.append([
            Paragraph(html.escape(item.nome_procedimento or ""), s_cell),
            Paragraph(str(item.quantidade), s_cell_r),
            Paragraph(_format_brl(valor_unitario_comercial(item)), s_cell_r),
            Paragraph(_format_brl(subtotal_linha_comercial(item)), s_cell_r),
        ])
    tabela = Table(rows, colWidths=[8.2 * cm, 1.6 * cm, 3.6 * cm, 3.6 * cm])
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), fundo),
        ("TEXTCOLOR", (0, 0), (-1, 0), vinho),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    tabela.hAlign = "LEFT"
    story.append(tabela)

    subtotal, desconto, total = totais_orcamento_exibicao(itens, orcamento.valor_total)
    resumo_rows = [
        ["Subtotal", _format_brl(subtotal)],
    ]
    if desconto > 0:
        resumo_rows.append(["Desconto", f"- {_format_brl(desconto)}"])
    resumo_rows.append([
        Paragraph("Valor total", s_total_label),
        Paragraph(_format_brl(total), s_total_valor),
    ])
    resumo = Table(resumo_rows, colWidths=[5 * cm, 5 * cm])
    last = len(resumo_rows) - 1
    style_resumo = [
        ("FONTSIZE", (0, 0), (-1, max(0, last - 1)), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("BACKGROUND", (0, last), (-1, last), fundo),
        ("BOX", (0, last), (-1, last), 1, vinho),
        ("TOPPADDING", (0, last), (-1, last), 8),
        ("BOTTOMPADDING", (0, last), (-1, last), 8),
    ]
    resumo.setStyle(TableStyle(style_resumo))
    resumo.hAlign = "LEFT"
    story.append(Spacer(1, 3 * mm))
    story.append(resumo)

    condicoes, observacoes = separar_condicoes_observacoes(orcamento.observacoes or "")
    if condicoes:
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph("<b>Condições de pagamento</b>", s_section))
        story.append(Paragraph(html.escape(condicoes).replace("\n", "<br/>"), s_obs))

    if observacoes:
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph("<b>Observações</b>", s_section))
        story.append(Paragraph(_observacoes_html_pdf(observacoes), s_obs))

    data_validade = orcamento.created_at + timedelta(days=orcamento.validade_dias or 30)
    box_linhas = [
        Paragraph("Validade e emissão", s_box_destaque),
        Paragraph(f"<b>Válido até:</b> {_fmt_data(data_validade)}", s_box),
        Paragraph(f"<b>Emitido em:</b> {_fmt_hora_orcamento(orcamento.created_at)}", s_box),
    ]
    if orcamento.professional and orcamento.professional.nome:
        box_linhas.append(Paragraph(
            f"<b>Profissional:</b> {html.escape(orcamento.professional.nome)}",
            s_box,
        ))
    box_linhas.append(Paragraph(
        "Este orçamento é meramente informativo e não constitui contrato de prestação de serviço.",
        s_disc,
    ))
    # Sem marca-d'água: o quadro de validade precisa ficar legível.
    quadro = Table([[linha] for linha in box_linhas], colWidths=[17 * cm])
    quadro.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 12),
        ("TOPPADDING", (0, 1), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -2), 2),
        ("BOX", (0, 0), (-1, -1), 1, vinho),
        ("BACKGROUND", (0, 0), (-1, -1), fundo),
    ]))
    story.append(Spacer(1, 6 * mm))
    story.append(quadro)

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()
