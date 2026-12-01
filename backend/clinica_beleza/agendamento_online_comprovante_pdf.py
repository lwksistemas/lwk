"""Comprovante de Agendamento (PDF) — não é comprovante de pagamento.

Usa o papel timbrado da clínica (MemedTimbrado) e segue o visual da
tela de confirmação do agendamento online (cards, cor primária, data PT-BR).
"""
from __future__ import annotations

import logging
import re
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

logger = logging.getLogger(__name__)

_DIAS_PT = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
_MESES_PT = (
    "",
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def _texto(valor) -> str:
    return (str(valor or "")).strip()


def _hex_valido(cor: str) -> str:
    texto = _texto(cor)
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", texto):
        return texto.upper()
    if re.fullmatch(r"[0-9A-Fa-f]{6}", texto):
        return f"#{texto.upper()}"
    return "#EC4899"


def _mistura_branco(cor: str, fator: float = 0.92) -> str:
    """Mistura a cor da clínica com branco para fundos suaves."""
    base = _hex_valido(cor)
    canais = [int(base[i : i + 2], 16) for i in (1, 3, 5)]
    mistos = [int(round(c + (255 - c) * fator)) for c in canais]
    return "#{:02X}{:02X}{:02X}".format(*mistos)


def _data_extenso_pt(dt) -> str:
    """Ex.: Sexta-feira, 11 de dezembro de 2026."""
    if not dt:
        return ""
    dia_semana = _DIAS_PT[dt.weekday()]
    texto = f"{dia_semana}, {dt.day} de {_MESES_PT[dt.month]} de {dt.year}"
    return texto[:1].upper() + texto[1:]


def _obter_timbrado_bytes(loja_id: int | None) -> bytes | None:
    """PDF de papel timbrado cadastrado na clínica (se houver)."""
    if not loja_id:
        return None
    try:
        from tenants.middleware import get_current_loja_id, get_current_tenant_db, set_current_loja_id

        from .models import MemedTimbrado

        anterior = get_current_loja_id()
        try:
            set_current_loja_id(loja_id)
            qs = MemedTimbrado.objects.filter(loja_id=loja_id)
            tenant_db = get_current_tenant_db()
            if tenant_db and tenant_db != "default":
                qs = qs.using(tenant_db)
            timbrado = qs.first()
        finally:
            set_current_loja_id(anterior)
        if timbrado and timbrado.pdf:
            return bytes(timbrado.pdf)
    except Exception as e:
        logger.debug("Timbrado indisponível para loja %s: %s", loja_id, e)
    return None


class _CardArredondado(Flowable):
    """Quadro com borda suave e cantos arredondados (padrão da confirmação)."""

    def __init__(
        self,
        inner,
        width: float,
        *,
        fill_hex: str,
        stroke_hex: str,
        stroke_width: float = 0.8,
        radius: float = 10,
        padding: float = 9,
        min_height: float = 0,
    ):
        super().__init__()
        self.inner = inner
        self.box_width = width
        self.fill = colors.HexColor(fill_hex)
        self.stroke = colors.HexColor(stroke_hex)
        self.stroke_width = stroke_width
        self.radius = radius
        self.padding = padding
        self.min_height = min_height
        self._inner_w = max(10, width - 2 * padding)
        self._inner_h = 0
        self.height = 0
        self.width = width

    def wrap(self, availWidth, availHeight):
        self.width = self.box_width
        w, h = self.inner.wrap(self._inner_w, availHeight)
        self._inner_h = h
        self.height = max(self.min_height, h + 2 * self.padding)
        return self.width, self.height

    def draw(self):
        self.canv.saveState()
        self.canv.setFillColor(self.fill)
        self.canv.setStrokeColor(self.stroke)
        self.canv.setLineWidth(self.stroke_width)
        self.canv.roundRect(
            0,
            0,
            self.width,
            self.height,
            self.radius,
            stroke=1,
            fill=1,
        )
        self.canv.restoreState()
        self.inner.drawOn(
            self.canv,
            self.padding,
            self.height - self.padding - self._inner_h,
        )


def _icone(nome: str, cor_hex: str, lado: float = 16):
    from .recibo.pdf import _icone_pdf

    return _icone_pdf(nome, colors.HexColor(_hex_valido(cor_hex)), lado=lado)


def _card_campo(
    rotulo: str,
    valor: str,
    width: float,
    styles: dict,
    *,
    fill_hex: str,
    stroke_hex: str,
) -> Flowable:
    bloco = [
        Paragraph(_esc(rotulo), styles["label"]),
        Paragraph(_esc(valor or "—"), styles["valor"]),
    ]
    inner = Table([[b] for b in bloco], colWidths=[width - 18])
    inner.setStyle(
        TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ])
    )
    return _CardArredondado(
        inner,
        width,
        fill_hex=fill_hex,
        stroke_hex=stroke_hex,
        radius=10,
        padding=9,
    )


def _card_data_hora(
    data_extenso: str,
    hora: str,
    width: float,
    styles: dict,
    cor_primaria: str,
) -> Flowable:
    fill = _mistura_branco(cor_primaria, 0.92)
    stroke = _mistura_branco(cor_primaria, 0.55)
    icone = _icone("calendario", cor_primaria, lado=22)
    texto = Table(
        [
            [Paragraph("DATA E HORÁRIO", styles["label_destaque"])],
            [Paragraph(_esc(data_extenso or "—"), styles["data_extenso"])],
            [Paragraph(_esc(hora or "—"), styles["hora"])],
        ],
        colWidths=[width - 18 - 28],
    )
    texto.setStyle(
        TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ])
    )
    row = Table([[icone, texto]], colWidths=[28, width - 18 - 28])
    row.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (0, 0), "MIDDLE"),
            ("VALIGN", (1, 0), (1, 0), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("LEFTPADDING", (1, 0), (1, 0), 8),
        ])
    )
    return _CardArredondado(
        row,
        width,
        fill_hex=fill,
        stroke_hex=stroke,
        stroke_width=1.4,
        radius=12,
        padding=11,
    )


def _card_local(
    *,
    clinica_nome: str,
    endereco: str,
    telefone: str,
    whatsapp: str,
    email: str,
    width: float,
    styles: dict,
    fill_hex: str,
    stroke_hex: str,
) -> Flowable | None:
    linhas = []
    if clinica_nome:
        linhas.append(("Clínica", clinica_nome))
    if endereco:
        linhas.append(("Endereço", endereco))
    if telefone:
        linhas.append(("Telefone", telefone))
    if whatsapp:
        linhas.append(("WhatsApp", whatsapp))
    if email:
        linhas.append(("E-mail", email))
    if not linhas:
        return None

    cells = [[Paragraph("LOCAL DO ATENDIMENTO", styles["label_destaque"])]]
    for rotulo, valor in linhas:
        cells.append([Paragraph(_esc(rotulo), styles["label_mini"])])
        cells.append([Paragraph(_esc(valor), styles["valor_local"])])

    inner = Table(cells, colWidths=[width - 18])
    inner.setStyle(
        TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ])
    )
    return _CardArredondado(
        inner,
        width,
        fill_hex=fill_hex,
        stroke_hex=stroke_hex,
        radius=10,
        padding=9,
    )


def _esc(texto: str) -> str:
    return (
        _texto(texto)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def gerar_comprovante_agendamento_pdf(
    *,
    clinica_nome: str,
    clinica_endereco: str = "",
    clinica_telefone: str = "",
    clinica_whatsapp: str = "",
    clinica_email: str = "",
    cliente_nome: str = "",
    protocolo: int | str = "",
    procedimento: str = "",
    profissional: str = "",
    profissional_especialidade: str = "",
    data_extenso: str = "",
    hora: str = "",
    data_hora: str = "",
    orientacoes: str = "",
    cor_primaria: str = "#EC4899",
    loja_id: int | None = None,
    logo_url: str = "",
) -> bytes:
    """Gera PDF A4 de Comprovante de Agendamento, com papel timbrado quando cadastrado."""
    timbrado_bytes = _obter_timbrado_bytes(loja_id)
    com_timbrado = bool(timbrado_bytes)
    cor = _hex_valido(cor_primaria)
    fill_card = "#FFFAFB"
    stroke_card = _mistura_branco(cor, 0.78)

    buffer = BytesIO()
    # Margens maiores no topo/rodapé para respeitar cabeçalho e rodapé do timbrado.
    top_margin = 3.4 * cm if com_timbrado else 16 * mm
    bottom_margin = 2.6 * cm if com_timbrado else 16 * mm
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=top_margin,
        bottomMargin=bottom_margin,
        title="Comprovante de Agendamento",
    )
    base = getSampleStyleSheet()
    styles = {
        "titulo": ParagraphStyle(
            "TituloComp",
            parent=base["Heading1"],
            fontSize=16,
            leading=20,
            textColor=colors.HexColor("#111827"),
            spaceBefore=4,
            spaceAfter=2,
            alignment=TA_CENTER,
        ),
        "sub": ParagraphStyle(
            "SubComp",
            parent=base["Normal"],
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#6B7280"),
            alignment=TA_CENTER,
            spaceAfter=6,
        ),
        "protocolo": ParagraphStyle(
            "ProtComp",
            parent=base["Normal"],
            fontSize=11,
            leading=14,
            textColor=colors.HexColor(cor),
            alignment=TA_CENTER,
            fontName="Helvetica-Bold",
            spaceAfter=10,
        ),
        "label": ParagraphStyle(
            "LabelComp",
            parent=base["Normal"],
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#9CA3AF"),
            fontName="Helvetica-Bold",
            spaceAfter=1,
        ),
        "label_mini": ParagraphStyle(
            "LabelMiniComp",
            parent=base["Normal"],
            fontSize=7.5,
            leading=9,
            textColor=colors.HexColor("#9CA3AF"),
            fontName="Helvetica-Bold",
            spaceBefore=3,
            spaceAfter=0,
        ),
        "label_destaque": ParagraphStyle(
            "LabelDestComp",
            parent=base["Normal"],
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#6B7280"),
            fontName="Helvetica-Bold",
            spaceAfter=2,
        ),
        "valor": ParagraphStyle(
            "ValorComp",
            parent=base["Normal"],
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#111827"),
            alignment=TA_LEFT,
        ),
        "valor_local": ParagraphStyle(
            "ValorLocalComp",
            parent=base["Normal"],
            fontSize=10,
            leading=13,
            textColor=colors.HexColor("#374151"),
        ),
        "data_extenso": ParagraphStyle(
            "DataExtComp",
            parent=base["Normal"],
            fontSize=12,
            leading=15,
            textColor=colors.HexColor("#111827"),
            fontName="Helvetica-Bold",
            spaceAfter=2,
        ),
        "hora": ParagraphStyle(
            "HoraComp",
            parent=base["Normal"],
            fontSize=18,
            leading=22,
            textColor=colors.HexColor(cor),
            fontName="Helvetica-Bold",
        ),
        "corpo": ParagraphStyle(
            "CorpoComp",
            parent=base["Normal"],
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#374151"),
        ),
        "rodape": ParagraphStyle(
            "RodapeComp",
            parent=base["Normal"],
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#6B7280"),
            alignment=TA_CENTER,
        ),
    }

    story = []
    if com_timbrado:
        story.append(Spacer(1, 2 * mm))
    else:
        logo_url = _texto(logo_url)
        if logo_url:
            try:
                from .pdf_common import logo_image

                img = logo_image(logo_url, max_w=4 * cm, max_h=2.2 * cm)
                if img:
                    story.append(img)
                    story.append(Spacer(1, 3 * mm))
            except Exception:
                logger.debug("Logo do comprovante não carregou", exc_info=True)

        clinica = _texto(clinica_nome) or "Clínica"
        story.append(
            Paragraph(
                _esc(clinica),
                ParagraphStyle(
                    "ClinicaNome",
                    parent=styles["valor"],
                    alignment=TA_CENTER,
                    fontSize=12,
                    spaceAfter=4,
                ),
            )
        )

    # Ícone de confirmação + título + protocolo em destaque.
    icone_ok = _icone("ok", cor, lado=28)
    cab = Table([[icone_ok]], colWidths=[doc.width])
    cab.setStyle(
        TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ])
    )
    story.append(cab)
    story.append(Paragraph("Comprovante de Agendamento", styles["titulo"]))
    story.append(
        Paragraph(
            "Este documento confirma o horário reservado. Não é comprovante de pagamento.",
            styles["sub"],
        )
    )
    if _texto(protocolo):
        story.append(Paragraph(f"Protocolo nº {_esc(str(protocolo))}", styles["protocolo"]))

    # Fallback legado se data_extenso/hora não vierem.
    if not _texto(data_extenso) and _texto(data_hora):
        data_extenso = _texto(data_hora)
        hora = ""

    cards = [
        _card_campo(
            "Cliente",
            _texto(cliente_nome),
            doc.width,
            styles,
            fill_hex=fill_card,
            stroke_hex=stroke_card,
        ),
        Spacer(1, 5),
        _card_campo(
            "Procedimento",
            _texto(procedimento),
            doc.width,
            styles,
            fill_hex=fill_card,
            stroke_hex=stroke_card,
        ),
        Spacer(1, 5),
        _card_campo(
            "Profissional",
            _texto(profissional),
            doc.width,
            styles,
            fill_hex=fill_card,
            stroke_hex=stroke_card,
        ),
        Spacer(1, 5),
        _card_campo(
            "Especialidade",
            _texto(profissional_especialidade) or "—",
            doc.width,
            styles,
            fill_hex=fill_card,
            stroke_hex=stroke_card,
        ),
        Spacer(1, 7),
        _card_data_hora(
            _texto(data_extenso),
            _texto(hora),
            doc.width,
            styles,
            cor,
        ),
    ]
    story.extend(cards)

    local = _card_local(
        clinica_nome=_texto(clinica_nome),
        endereco=_texto(clinica_endereco),
        telefone=_texto(clinica_telefone),
        whatsapp=_texto(clinica_whatsapp),
        email=_texto(clinica_email),
        width=doc.width,
        styles=styles,
        fill_hex=fill_card,
        stroke_hex=stroke_card,
    )
    if local:
        story.append(Spacer(1, 7))
        story.append(local)

    if _texto(orientacoes):
        story.append(Spacer(1, 7))
        story.append(
            _card_campo(
                "Orientações da clínica",
                _texto(orientacoes),
                doc.width,
                styles,
                fill_hex=fill_card,
                stroke_hex=stroke_card,
            )
        )

    story.append(Spacer(1, 10))
    rodape = _CardArredondado(
        Paragraph(
            "Documento gerado pelo Agendamento Online. Guarde este comprovante.",
            styles["rodape"],
        ),
        doc.width,
        fill_hex=_mistura_branco(cor, 0.94),
        stroke_hex=_mistura_branco(cor, 0.72),
        radius=8,
        padding=8,
    )
    story.append(KeepTogether([rodape]))

    doc.build(story)
    pdf_bytes = buffer.getvalue()

    if com_timbrado and timbrado_bytes:
        from .pdf_common import finalize_pdf_com_timbrado

        return finalize_pdf_com_timbrado(BytesIO(pdf_bytes), "timbrado", timbrado_bytes).getvalue()
    return pdf_bytes


def _endereco_clinica(loja, cfg) -> str:
    end = ""
    if cfg and getattr(cfg, "endereco_publico", None):
        end = _texto(cfg.endereco_publico)
    if not end:
        end = _texto(getattr(loja, "recibo_endereco", ""))
    if end:
        return end
    try:
        from .recibo.loja_recibo import _formatar_endereco_loja

        return _formatar_endereco_loja(loja, incluir_cep=True)
    except Exception:
        return ""


def dados_comprovante_de_appointment(loja, appointment, cfg) -> dict:
    """Monta o dicionário de campos do PDF a partir do agendamento."""
    from django.utils.timezone import localtime

    from core.phone_utils import telefone_exibicao_brasileiro

    dt = localtime(appointment.date) if appointment.date else None
    procedure_nome = ""
    if appointment.procedure_id and appointment.procedure:
        procedure_nome = appointment.procedure.nome or ""
    elif not appointment.procedure_id:
        procedure_nome = "Avaliação"

    patient = getattr(appointment, "patient", None)
    logo_url = ""
    if cfg and getattr(cfg, "logo_url", None):
        logo_url = (cfg.logo_url or "").strip()
    if not logo_url:
        logo_url = (getattr(loja, "logo", "") or getattr(loja, "login_logo", "") or "").strip()

    tel_raw = ""
    if cfg:
        tel_raw = _texto(cfg.telefone_publico)
    if not tel_raw:
        tel_raw = _texto(getattr(loja, "telefone_contato", "")) or _texto(
            getattr(loja, "telefone", "")
        )

    wa_raw = ""
    if cfg:
        wa_raw = _texto(cfg.whatsapp_secretaria) or _texto(cfg.telefone_publico)
    if not wa_raw:
        wa_raw = tel_raw

    email = _texto(getattr(loja, "email_contato", ""))
    cor = ""
    if cfg:
        cor = _texto(cfg.cor_primaria)
    if not cor:
        cor = _texto(getattr(loja, "cor_primaria", "")) or "#EC4899"

    return {
        "loja_id": getattr(loja, "id", None) or getattr(loja, "pk", None),
        "logo_url": logo_url,
        "cor_primaria": cor,
        "clinica_nome": (cfg.nome_publico if cfg and cfg.nome_publico else None) or loja.nome,
        "clinica_endereco": _endereco_clinica(loja, cfg),
        "clinica_telefone": telefone_exibicao_brasileiro(tel_raw) if tel_raw else "",
        "clinica_whatsapp": telefone_exibicao_brasileiro(wa_raw) if wa_raw else "",
        "clinica_email": email,
        "cliente_nome": getattr(patient, "nome", "") if patient else "",
        "protocolo": appointment.id,
        "procedimento": procedure_nome,
        "profissional": getattr(appointment.professional, "nome", "") or "",
        "profissional_especialidade": getattr(appointment.professional, "especialidade", "") or "",
        "data_extenso": _data_extenso_pt(dt) if dt else "",
        "hora": dt.strftime("%H:%M") if dt else "",
        "data_hora": (
            f"{dt.strftime('%d/%m/%Y')} às {dt.strftime('%H:%M')}" if dt else ""
        ),
        # Campo dedicado de orientações ainda não existe; evita reutilizar textos de marketing.
        "orientacoes": "",
    }
