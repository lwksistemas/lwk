"""PDF de Relatório de comparação fotográfica com timbrado da clínica."""
from __future__ import annotations

import logging
from datetime import date, datetime
from io import BytesIO
from xml.sax.saxutils import escape as xml_escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from core.pdf_logo import baixar_logo
from ..pdf_common import finalize_pdf_com_timbrado
from .constants import MARGIN
from .generators import _NumberedCanvas
from .header import _build_header_elements, _resolver_cabecalho, get_top_margin
from .styles import _get_styles

logger = logging.getLogger(__name__)

_MAX_FOTOS = 3
_MIN_FOTOS = 2


class ComparacaoFotosPdfError(ValueError):
    """Erro de validação na geração do PDF de comparação."""


def _idade_anos(nasc: date | None, ref: date | None = None) -> int | None:
    if nasc is None:
        return None
    hoje = ref or timezone.localdate()
    return hoje.year - nasc.year - ((hoje.month, hoje.day) < (nasc.month, nasc.day))


def _foto_ordenacao_dt(foto) -> datetime:
    if foto.created_at:
        return timezone.localtime(foto.created_at)
    consulta = getattr(foto, "consulta", None)
    if consulta and consulta.data_inicio:
        return timezone.localtime(consulta.data_inicio)
    if consulta and consulta.created_at:
        return timezone.localtime(consulta.created_at)
    return timezone.make_aware(datetime(1970, 1, 1))


def _data_calendario(foto) -> date | None:
    """Dia civil: prioriza data do atendimento (alinha com a UI)."""
    consulta = getattr(foto, "consulta", None)
    if consulta and getattr(consulta, "data_inicio", None):
        return timezone.localtime(consulta.data_inicio).date()
    if foto.created_at:
        return timezone.localtime(foto.created_at).date()
    return None


def _dias_calendario(a, b) -> int | None:
    da = _data_calendario(a)
    db = _data_calendario(b)
    if not da or not db:
        return None
    return abs((db - da).days)


def rotulo_posicao_cronologica(index: int, total: int, invertido: bool) -> str:
    if total <= 1:
        return "Registro"
    primeiro = "Posterior" if invertido else "Anterior"
    ultimo = "Anterior" if invertido else "Posterior"
    if index == 0:
        return primeiro
    if index == total - 1:
        return ultimo
    return "Intermediária"


def _format_dt_br(dt: datetime | None) -> str:
    if not dt:
        return "—"
    return timezone.localtime(dt).strftime("%d/%m/%Y %H:%M")


def _legenda_foto(foto, index: int, total: int, invertido: bool) -> str:
    pos = rotulo_posicao_cronologica(index, total, invertido)
    consulta = getattr(foto, "consulta", None)
    data = "—"
    if consulta and getattr(consulta, "data_inicio", None):
        data = _format_dt_br(consulta.data_inicio)
    elif foto.created_at:
        data = _format_dt_br(foto.created_at)
    prof = ""
    proc = ""
    if consulta is not None:
        profissional = getattr(consulta, "professional", None)
        if profissional is not None:
            prof = (getattr(profissional, "nome", None) or "").strip()
        procedimento = getattr(consulta, "procedure", None)
        if procedimento is not None:
            proc = (getattr(procedimento, "nome", None) or "").strip()
    partes = [pos, data]
    if prof:
        partes.append(prof)
    if proc:
        partes.append(proc)
    return " · ".join(partes)


def _imagem_proporcional(url: str, max_w, max_h):
    """Carrega imagem da mídia preservando proporção (sem crop)."""
    from reportlab.platypus import Image as RLImage
    from PIL import Image as PILImage

    conteudo = baixar_logo(url, timeout=12)
    if not conteudo:
        return None
    buf = BytesIO(conteudo)
    try:
        pil = PILImage.open(buf)
        iw, ih = pil.size
        if iw <= 0 or ih <= 0:
            return None
        aspect = ih / float(iw)
        width = float(max_w)
        height = width * aspect
        if height > max_h:
            height = float(max_h)
            width = height / aspect
        buf.seek(0)
        img = RLImage(buf, width=width, height=height)
        img.hAlign = "CENTER"
        return img
    except Exception:
        logger.exception("Falha ao montar imagem da comparação fotográfica")
        return None


def _quadro_foto(foto, index: int, total: int, invertido: bool, col_w, styles):
    """Quadro de dimensão uniforme com imagem centrada (object-contain)."""
    max_h = 95 * mm
    inner_pad = 2 * mm
    img = _imagem_proporcional(foto.url, col_w - 2 * inner_pad, max_h - 2 * inner_pad)
    if img is None:
        corpo = Paragraph(
            "<i>Fotografia indisponível para exportação.</i>",
            styles["DocFooter"],
        )
    else:
        corpo = img

    # Célula interna com altura fixa (object-contain visual)
    box = Table([[corpo]], colWidths=[col_w - 1 * mm], rowHeights=[max_h])
    box.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#666666")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7F7F7")),
            ]
        )
    )
    legenda = Paragraph(xml_escape(_legenda_foto(foto, index, total, invertido)), styles["FotoLegenda"])
    coluna = Table([[box], [legenda]], colWidths=[col_w])
    coluna.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2 * mm),
                ("BOTTOMPADDING", (0, 1), (0, 1), 0),
            ]
        )
    )
    return coluna


def gerar_pdf_comparacao_fotos(*, patient, fotos: list, invertido: bool = False) -> BytesIO:
    """Gera PDF A4 com timbrado/logo da loja e fotos lado a lado."""
    if not patient:
        raise ComparacaoFotosPdfError("Paciente não encontrado.")
    n = len(fotos)
    if n < _MIN_FOTOS or n > _MAX_FOTOS:
        raise ComparacaoFotosPdfError("Selecione 2 ou 3 fotografias para o relatório.")

    ordenadas = sorted(fotos, key=_foto_ordenacao_dt)
    exibicao = list(reversed(ordenadas)) if invertido else list(ordenadas)

    loja_id = patient.loja_id
    styles = _get_styles()

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=get_top_margin(loja_id),
        bottomMargin=MARGIN + 10 * mm,
    )

    elements: list = []
    elements.extend(_build_header_elements(loja_id, styles))
    elements.append(Paragraph("Relatório de comparação fotográfica", styles["SectionTitle"]))

    # Identificação do paciente
    idade = _idade_anos(getattr(patient, "data_nascimento", None))
    emitido = timezone.localtime(timezone.now()).strftime("%d/%m/%Y %H:%M")
    dias = _dias_calendario(ordenadas[0], ordenadas[-1])
    meta_linhas = [
        f"<b>Paciente:</b> {xml_escape(patient.nome or '')}",
    ]
    if idade is not None:
        meta_linhas.append(f"<b>Idade:</b> {idade} {'ano' if idade == 1 else 'anos'}")
    meta_linhas.append(f"<b>Data de emissão:</b> {emitido}")
    if dias is not None:
        if dias == 0:
            meta_linhas.append("<b>Intervalo entre fotografias:</b> mesmo dia")
        elif dias == 1:
            meta_linhas.append("<b>Intervalo entre fotografias:</b> 1 dia")
        else:
            meta_linhas.append(f"<b>Intervalo entre fotografias:</b> {dias} dias")
    for linha in meta_linhas:
        elements.append(Paragraph(linha, styles["DocMeta"]))
    elements.append(Spacer(1, 4 * mm))

    usable = A4[0] - 2 * MARGIN
    gap = 4 * mm
    col_w = (usable - gap * (n - 1)) / n
    row = [_quadro_foto(foto, i, n, invertido, col_w, styles) for i, foto in enumerate(exibicao)]
    grid = Table([row], colWidths=[col_w] * n)
    grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), gap / 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), gap / 2),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    elements.append(grid)
    elements.append(Spacer(1, 6 * mm))
    elements.append(
        Paragraph(
            "A comparação fotográfica é um recurso de acompanhamento visual e "
            "não substitui a avaliação clínica do profissional.",
            styles["DocConfidencial"],
        )
    )
    elements.append(
        Paragraph(
            "Documento confidencial — uso exclusivo da clínica e do paciente. "
            "Protegido pela LGPD.",
            styles["DocConfidencial"],
        )
    )

    doc.build(elements, canvasmaker=_NumberedCanvas)
    buffer.seek(0)
    tipo_cab, dados_cab = _resolver_cabecalho(loja_id)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)
