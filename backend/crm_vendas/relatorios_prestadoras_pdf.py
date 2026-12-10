"""PDF da aba Prestadoras: indicadores, gráficos e a tabela das vendas ganhas."""
from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, Rect, String, Wedge
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .relatorios_pdf_common import _criar_cabecalho_relatorio, _obter_logo_loja

_CORES = (
    "#16a34a",
    "#0284c7",
    "#7c3aed",
    "#d97706",
    "#db2777",
    "#0f766e",
    "#4f46e5",
    "#b45309",
)
_ROTULOS = {
    "total_vendas": "Total de vendas",
    "adesao": "Adesão das vendas ganhas",
    "valor_mensal": "Valor mensal das vendas ganhas",
    "valor_trimestral": "Valor trimestral das vendas ganhas",
    "valor_semestral": "Valor semestral das vendas ganhas",
    "valor_anual": "Valor anual das vendas ganhas",
    "quantidade": "Quantidade",
    "prestadoras": "Prestadoras",
    "calculadas": "Comissões calculadas",
    "aguardando_relatorio": "Aguardando geração de relatório",
    "aguardando_aprovacao": "Aguardando aprovação",
    "aguardando_pagamento": "Aguardando pagamento",
    "recebidas": "Comissões recebidas",
}


def _brl(valor) -> str:
    try:
        numero = float(valor or 0)
    except (TypeError, ValueError):
        numero = 0.0
    return f"R$ {numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _texto(valor) -> str:
    return escape(str(valor if valor is not None else ""))


def _indicador_texto(item) -> str:
    if not isinstance(item, dict) or not item.get("disponivel") or item.get("valor") is None:
        rotulo = item.get("rotulo") if isinstance(item, dict) else None
        return rotulo or "Não disponível"
    if item.get("tipo") == "dinheiro":
        return _brl(item.get("valor"))
    if item.get("tipo") == "percentual":
        return f"{item.get('valor')}%"
    return str(item.get("valor"))


def _celula(titulo: str, valor) -> str:
    if valor is None or valor == "":
        if "comiss" in titulo.lower():
            return "Não disponível"
        return "—"
    if isinstance(valor, (int, float)) and "(R$)" in titulo:
        return _brl(valor)
    return str(valor)


def _cor(indice: int):
    return colors.HexColor(_CORES[indice % len(_CORES)])


def _grafico_pizza(itens: list, largura: float, altura: float) -> Drawing:
    desenho = Drawing(largura, altura)
    total = sum(float(item.get("valor") or 0) for item in itens) or 1
    cx, cy, raio = 78, altura / 2, 62
    if len(itens) == 1:
        desenho.add(Circle(cx, cy, raio, fillColor=_cor(0), strokeColor=colors.white, strokeWidth=1))
    else:
        angulo = 90
        for indice, item in enumerate(itens):
            fatia = 360 * float(item.get("valor") or 0) / total
            if fatia <= 0:
                continue
            fim = angulo - fatia
            desenho.add(Wedge(cx, cy, raio, fim, angulo, fillColor=_cor(indice), strokeColor=colors.white, strokeWidth=0.6))
            angulo = fim
    desenho.add(Circle(cx, cy, raio * 0.58, fillColor=colors.white, strokeColor=colors.white))
    desenho.add(String(cx, cy + 4, _brl(sum(float(item.get("valor") or 0) for item in itens)), fontName="Helvetica-Bold", fontSize=7, fillColor=colors.HexColor("#111827"), textAnchor="middle"))
    desenho.add(String(cx, cy - 8, "Total", fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#6b7280"), textAnchor="middle"))
    y = altura - 18
    for indice, item in enumerate(itens):
        if y < 8:
            break
        desenho.add(Rect(168, y - 2, 8, 8, fillColor=_cor(indice), strokeColor=_cor(indice)))
        nome = str(item.get("nome") or "Sem prestadora")
        if len(nome) > 28:
            nome = nome[:27] + "…"
        valor = float(item.get("valor") or 0)
        percentual = round(valor / total * 100)
        desenho.add(String(182, y, f"{nome}  {_brl(valor)} ({percentual}%)", fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#111827")))
        y -= 14
    return desenho


def _grafico_barras(itens: list, largura: float, altura: float) -> Drawing:
    desenho = Drawing(largura, altura)
    maximo = max((float(item.get("comissao") or 0) for item in itens), default=0) or 1
    topo = altura - 8
    for indice, item in enumerate(itens[:8]):
        y = topo - (indice + 1) * 22
        if y < 4:
            break
        nome = str(item.get("nome") or "Sem prestadora")
        if len(nome) > 22:
            nome = nome[:21] + "…"
        desenho.add(String(0, y + 8, nome, fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#374151")))
        largura_barra = max(2, (largura - 118) * float(item.get("comissao") or 0) / maximo)
        desenho.add(Rect(108, y, largura_barra, 10, fillColor=colors.HexColor("#7c3aed"), strokeColor=colors.HexColor("#7c3aed")))
        desenho.add(String(114 + largura_barra, y + 1, _brl(item.get("comissao")), fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#111827")))
    return desenho


def gerar_pdf_prestadoras(loja_id: int, payload: dict) -> BytesIO:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=1.2 * cm,
        rightMargin=1.2 * cm,
        topMargin=1.1 * cm,
        bottomMargin=1.2 * cm,
    )
    styles = getSampleStyleSheet()
    normal = ParagraphStyle("N", parent=styles["Normal"], fontSize=8, leading=10)
    right = ParagraphStyle("R", parent=normal, alignment=TA_RIGHT)
    pequeno = ParagraphStyle("S", parent=normal, fontSize=7.5, textColor=colors.HexColor("#64748b"), leading=10)
    titulo = ParagraphStyle("T", parent=normal, fontName="Helvetica-Bold", fontSize=9, textColor=colors.HexColor("#111827"))

    periodo = payload.get("periodo") or {}
    inicio = str(periodo.get("inicio") or "")
    fim = str(periodo.get("fim") or "")
    if len(inicio) >= 10 and len(fim) >= 10:
        periodo_txt = f"{inicio[8:10]}/{inicio[5:7]}/{inicio[:4]} a {fim[8:10]}/{fim[5:7]}/{fim[:4]}"
    else:
        periodo_txt = "Período selecionado"

    story = []
    story.append(_criar_cabecalho_relatorio(_obter_logo_loja(loja_id), "Prestadoras", largura=doc.width))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph(f"Vendas ganhas · {periodo_txt}", normal))
    story.append(Paragraph(
        "Adesão é a comissão, o repasse ou a cobrança única da empresa. Valor mensal, trimestral, semestral e anual são da prestadora.",
        pequeno,
    ))
    story.append(Spacer(1, 0.3 * cm))

    indicadores = payload.get("indicadores") or {}
    cartoes = []
    for chave, item in indicadores.items():
        cartoes.append(Paragraph(f"<b>{_texto(_ROTULOS.get(chave, chave))}</b><br/>{_texto(_indicador_texto(item))}", normal))
    if cartoes:
        colunas = 4
        while len(cartoes) % colunas:
            cartoes.append("")
        linhas = [cartoes[i:i + colunas] for i in range(0, len(cartoes), colunas)]
        grade = Table(linhas, colWidths=[doc.width / colunas] * colunas)
        grade.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
            ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f0")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(grade)
        story.append(Spacer(1, 0.4 * cm))

    prestadoras = [item for item in (payload.get("por_prestadora") or []) if float(item.get("valor") or 0) > 0]
    tem_comissao = any(item.get("comissao") is not None for item in prestadoras)
    if prestadoras:
        vendas = [
            Paragraph("Vendas por prestadora", titulo),
            Spacer(1, 0.15 * cm),
            _grafico_pizza(prestadoras, doc.width / 2 - 8, 150),
        ]
        if tem_comissao:
            comissoes = [
                Paragraph("Comissões por prestadora", titulo),
                Spacer(1, 0.15 * cm),
                _grafico_barras(prestadoras, doc.width / 2 - 8, 150),
            ]
        else:
            comissoes = [Paragraph("Comissões não disponíveis para este usuário.", pequeno)]
        graficos = Table([[vendas, comissoes]], colWidths=[doc.width / 2, doc.width / 2])
        graficos.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(graficos)
        story.append(Spacer(1, 0.35 * cm))

    tabela = payload.get("tabela") or {}
    colunas = tabela.get("colunas") or []
    linhas = tabela.get("linhas") or []
    if colunas:
        cabecalho = [Paragraph(f"<b>{_texto(coluna.get('titulo') or '')}</b>", normal) for coluna in colunas]
        corpo = [cabecalho]
        for linha in linhas:
            corpo.append([
                Paragraph(_texto(_celula(coluna.get("titulo") or "", linha.get(coluna.get("chave")))), right if "(R$)" in (coluna.get("titulo") or "") else normal)
                for coluna in colunas
            ])
        largura = doc.width / max(len(colunas), 1)
        grade = Table(corpo, colWidths=[largura] * len(colunas), repeatRows=1)
        grade.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0176d3")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ]))
        story.append(grade)

    def _rodape(canvas, documento):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#6b7280"))
        canvas.drawString(1.2 * cm, 0.7 * cm, "CRM Vendas · Prestadoras")
        canvas.drawRightString(documento.pagesize[0] - 1.2 * cm, 0.7 * cm, f"Página {documento.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_rodape, onLaterPages=_rodape)
    buf.seek(0)
    return buf


def gerar_relatorio_prestadoras(request, params: dict) -> BytesIO:
    from tenants.middleware import get_current_loja_id

    from .relatorios_painel import montar_painel

    consulta = {
        "aba": "prestadoras",
        "periodo": params.get("periodo") or "mes_atual",
        "data_inicio": params.get("data_inicio") or "",
        "data_fim": params.get("data_fim") or "",
        "vendedor_id": params.get("vendedor_id"),
        "empresa_prestadora_id": params.get("empresa_prestadora_id"),
    }
    payload = montar_painel(request, consulta, para_excel=True)
    return gerar_pdf_prestadoras(get_current_loja_id(), payload)
