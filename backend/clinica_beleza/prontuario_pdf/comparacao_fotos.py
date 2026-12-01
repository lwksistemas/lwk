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
from .generators import make_numbered_canvas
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
    """Ordenação: data/hora do atendimento; created_at só como fallback/desempate."""
    consulta = getattr(foto, "consulta", None)
    if consulta and getattr(consulta, "data_inicio", None):
        return timezone.localtime(consulta.data_inicio)
    if foto.created_at:
        return timezone.localtime(foto.created_at)
    if consulta and getattr(consulta, "created_at", None):
        return timezone.localtime(consulta.created_at)
    return timezone.make_aware(datetime(1970, 1, 1))


def _foto_ordenacao_chave(foto) -> tuple:
    """Atendimento primeiro; id da foto desempata fotos do mesmo atendimento."""
    return (_foto_ordenacao_dt(foto), getattr(foto, "id", 0) or 0)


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


def _chave_momento(foto) -> tuple:
    """Identifica o atendimento/momento da foto (consulta, senão dia civil)."""
    consulta = getattr(foto, "consulta", None)
    if consulta is not None:
        cid = getattr(consulta, "id", None) or getattr(foto, "consulta_id", None)
        if cid is not None:
            return ("consulta", cid)
    dia = _data_calendario(foto)
    if dia is not None:
        return ("dia", dia.isoformat())
    return ("foto", getattr(foto, "id", id(foto)))


def momentos_cronologicos_distintos(fotos: list) -> bool:
    """True se cada foto pertence a um atendimento/momento diferente."""
    if len(fotos) <= 1:
        return True
    return len({_chave_momento(f) for f in fotos}) == len(fotos)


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


def rotulo_identificacao_foto(
    index: int,
    total: int,
    invertido: bool,
    *,
    momentos_distintos: bool,
) -> str:
    """Anterior/Intermediária/Posterior só com momentos distintos; senão Foto 1..N."""
    if not momentos_distintos:
        return f"Foto {index + 1}"
    return rotulo_posicao_cronologica(index, total, invertido)


def _format_dt_br(dt: datetime | None) -> str:
    if not dt:
        return "—"
    return timezone.localtime(dt).strftime("%d/%m/%Y %H:%M")


def _datetime_legenda(foto) -> str:
    """Data/hora do atendimento vinculado; fallback para inclusão da foto."""
    consulta = getattr(foto, "consulta", None)
    if consulta and getattr(consulta, "data_inicio", None):
        return _format_dt_br(consulta.data_inicio)
    if foto.created_at:
        return _format_dt_br(foto.created_at)
    return "—"


def _linhas_legenda_foto(
    foto,
    index: int,
    total: int,
    invertido: bool,
    *,
    momentos_distintos: bool,
) -> list[str]:
    """Linhas: identificação, data/hora, profissional, procedimento."""
    linhas = [
        rotulo_identificacao_foto(
            index, total, invertido, momentos_distintos=momentos_distintos,
        ),
        _datetime_legenda(foto),
    ]
    consulta = getattr(foto, "consulta", None)
    if consulta is not None:
        profissional = getattr(consulta, "professional", None)
        if profissional is not None:
            prof = (getattr(profissional, "nome", None) or "").strip()
            if prof:
                linhas.append(prof)
        procedimento = getattr(consulta, "procedure", None)
        if procedimento is not None:
            proc = (getattr(procedimento, "nome", None) or "").strip()
            if proc:
                linhas.append(proc)
    return linhas


def _imagem_proporcional(url: str, max_w, max_h):
    """Carrega bytes originais e escala só no ReportLab (sem crop/distorção)."""
    from reportlab.platypus import Image as RLImage
    from PIL import Image as PILImage

    conteudo = baixar_logo(url, timeout=20)
    if not conteudo:
        return None
    try:
        with PILImage.open(BytesIO(conteudo)) as pil:
            iw, ih = pil.size
        if iw <= 0 or ih <= 0:
            return None
        aspect = ih / float(iw)
        width = float(max_w)
        height = width * aspect
        if height > max_h:
            height = float(max_h)
            width = height / aspect
        # Novo buffer com os bytes originais (sem reencode PIL)
        img = RLImage(BytesIO(conteudo), width=width, height=height)
        img.hAlign = "CENTER"
        return img
    except Exception:
        logger.exception("Falha ao montar imagem da comparação fotográfica")
        return None


def _quadro_foto(
    foto,
    index: int,
    total: int,
    invertido: bool,
    col_w,
    styles,
    *,
    momentos_distintos: bool,
):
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
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
            ]
        )
    )
    linhas = _linhas_legenda_foto(
        foto, index, total, invertido, momentos_distintos=momentos_distintos,
    )
    # Primeira linha em negrito (identificação); demais em linhas separadas
    html_linhas = []
    for i, linha in enumerate(linhas):
        esc = xml_escape(linha)
        html_linhas.append(f"<b>{esc}</b>" if i == 0 else esc)
    legenda = Paragraph("<br/>".join(html_linhas), styles["FotoLegenda"])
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

    ordenadas = sorted(fotos, key=_foto_ordenacao_chave)
    exibicao = list(reversed(ordenadas)) if invertido else list(ordenadas)
    distintos = momentos_cronologicos_distintos(ordenadas)

    loja_id = patient.loja_id
    styles = _get_styles()
    top = get_top_margin(loja_id)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=top,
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
    row = [
        _quadro_foto(
            foto, i, n, invertido, col_w, styles, momentos_distintos=distintos,
        )
        for i, foto in enumerate(exibicao)
    ]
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
    # Aviso clínico no corpo; confidencialidade fica só no rodapé (_NumberedCanvas).
    elements.append(
        Paragraph(
            "A comparação fotográfica é um recurso de acompanhamento visual e "
            "não substitui a avaliação clínica do profissional.",
            styles["DocConfidencial"],
        )
    )

    doc.build(
        elements,
        canvasmaker=make_numbered_canvas(
            getattr(patient, "nome", "") or "",
            top_margin=top,
        ),
    )
    buffer.seek(0)
    tipo_cab, dados_cab = _resolver_cabecalho(loja_id)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)
