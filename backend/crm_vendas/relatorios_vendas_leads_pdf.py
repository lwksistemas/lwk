"""PDF do gráfico/relatório de vendas ganhas + leads do período."""
from __future__ import annotations

import logging
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .periodo import calcular_intervalo_datas, filtro_fechamento_no_periodo
from .relatorios_pdf_common import _criar_cabecalho_relatorio, _obter_logo_loja
from .services_dashboard import (
    _calcular_serie_mes,
    _resolver_agrupamento_serie,
)

logger = logging.getLogger(__name__)

_AGRUP_LABEL = {
    "dia": "Diário",
    "mes": "Mensal",
    "trimestre": "Trimestral",
    "semestre": "Semestral",
    "ano": "Anual",
}


def _brl(valor) -> str:
    try:
        n = float(valor or 0)
    except (TypeError, ValueError):
        n = 0.0
    return f"R$ {n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _periodo_titulo(periodo: str, inicio, fim) -> str:
    nomes = {
        "mes_atual": "Este mês",
        "mes_passado": "Mês passado",
        "trimestre_atual": "Este trimestre",
        "semestre_atual": "Este semestre",
        "ano_atual": "Este ano",
        "este_ano": "Este ano",
        "personalizado": "Período personalizado",
    }
    base = nomes.get(periodo, periodo)
    return f"{base} ({inicio.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')})"


def gerar_pdf_vendas_leads(
    loja_id: int,
    *,
    periodo: str = "mes_atual",
    data_inicio_custom=None,
    data_fim_custom=None,
    serie_agrupamento=None,
    vendedor_id=None,
) -> BytesIO:
    from .models import Lead, Oportunidade

    data_inicio, data_fim = calcular_intervalo_datas(periodo, data_inicio_custom, data_fim_custom)
    agrupamento = _resolver_agrupamento_serie(periodo, data_inicio, data_fim, serie_agrupamento)

    leads_qs = Lead.objects.all()
    opp_qs = Oportunidade.objects.all()
    if vendedor_id is not None:
        from django.db.models import Q

        leads_qs = leads_qs.filter(
            Q(oportunidades__vendedor_id=vendedor_id) | Q(vendedor_id=vendedor_id),
        ).distinct()
        opp_qs = opp_qs.filter(vendedor_id=vendedor_id)

    filtro = filtro_fechamento_no_periodo(data_inicio, data_fim)
    serie = _calcular_serie_mes(leads_qs, opp_qs, data_inicio, data_fim, filtro, agrupamento=agrupamento)

    total_vendas = sum(float(r.get("vendas") or 0) for r in serie)
    total_qtd = sum(int(r.get("qtd_vendas") or 0) for r in serie)
    total_leads = sum(int(r.get("leads") or 0) for r in serie)

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=1.4 * cm,
        rightMargin=1.4 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.2 * cm,
    )
    styles = getSampleStyleSheet()
    normal = ParagraphStyle("N", parent=styles["Normal"], fontSize=9, leading=12)
    right = ParagraphStyle("R", parent=normal, alignment=TA_RIGHT)
    center = ParagraphStyle("C", parent=normal, alignment=TA_CENTER)
    small = ParagraphStyle("S", parent=normal, fontSize=8, textColor=colors.HexColor("#64748b"))

    story = []
    logo = _obter_logo_loja(loja_id)
    story.append(_criar_cabecalho_relatorio(logo, "Vendas e leads", largura=doc.width))
    story.append(Spacer(1, 0.35 * cm))
    story.append(Paragraph(_periodo_titulo(periodo, data_inicio, data_fim), normal))
    story.append(Paragraph(
        f"Agrupamento: {_AGRUP_LABEL.get(agrupamento, agrupamento)}",
        small,
    ))
    story.append(Spacer(1, 0.45 * cm))

    resumo = Table(
        [[
            Paragraph(f"<b>Vendas</b><br/>{_brl(total_vendas)}", center),
            Paragraph(f"<b>Qtd. vendas</b><br/>{total_qtd}", center),
            Paragraph(f"<b>Leads</b><br/>{total_leads}", center),
        ]],
        colWidths=[doc.width / 3.0] * 3,
    )
    resumo.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#e3f3ff")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#0176d3")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bfdbfe")),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(resumo)
    story.append(Spacer(1, 0.5 * cm))

    header = [
        Paragraph("<b>Período</b>", normal),
        Paragraph("<b>Vendas (R$)</b>", right),
        Paragraph("<b>Qtd. vendas</b>", right),
        Paragraph("<b>Leads</b>", right),
    ]
    rows = [header]
    for item in serie:
        rows.append([
            Paragraph(str(item.get("rotulo") or item.get("data") or "—"), normal),
            Paragraph(_brl(item.get("vendas")), right),
            Paragraph(str(int(item.get("qtd_vendas") or 0)), right),
            Paragraph(str(int(item.get("leads") or 0)), right),
        ])
    rows.append([
        Paragraph("<b>Total</b>", normal),
        Paragraph(f"<b>{_brl(total_vendas)}</b>", right),
        Paragraph(f"<b>{total_qtd}</b>", right),
        Paragraph(f"<b>{total_leads}</b>", right),
    ])

    col_w = [doc.width * 0.34, doc.width * 0.28, doc.width * 0.19, doc.width * 0.19]
    tabela = Table(rows, colWidths=col_w, repeatRows=1)
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0176d3")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f1f5f9")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f8fafc")]),
    ]))
    story.append(tabela)

    def _rodape(canvas, documento):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#6b7280"))
        canvas.drawString(1.4 * cm, 0.8 * cm, "CRM Vendas · Vendas e leads")
        canvas.drawRightString(documento.pagesize[0] - 1.4 * cm, 0.8 * cm, f"Página {documento.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_rodape, onLaterPages=_rodape)
    buf.seek(0)
    return buf


def gerar_relatorio_vendas_leads(
    loja_id: int,
    periodo: str = "mes_atual",
    *,
    data_inicio_custom=None,
    data_fim_custom=None,
    serie_agrupamento=None,
    vendedor_id=None,
) -> BytesIO:
    return gerar_pdf_vendas_leads(
        loja_id,
        periodo=periodo,
        data_inicio_custom=data_inicio_custom,
        data_fim_custom=data_fim_custom,
        serie_agrupamento=serie_agrupamento,
        vendedor_id=vendedor_id,
    )
