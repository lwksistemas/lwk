"""PDF da aba aberta no painel: os mesmos números e os gráficos da tela."""
from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, PolyLine, Rect, String, Wedge
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .relatorios_pdf_common import _criar_cabecalho_relatorio, _obter_logo_loja

_VERDE = colors.HexColor("#16a34a")
_ROXO = colors.HexColor("#7c3aed")
_CINZA = colors.HexColor("#94a3b8")
_TITULOS = {
    "visao_geral": "Visão geral",
    "graficos": "Gráficos",
    "vendas": "Vendas",
    "comissoes": "Comissões",
    "vendedores": "Vendedores",
    "prestadoras": "Prestadoras",
    "notas_fiscais": "Notas fiscais",
    "qualidade": "Controle de qualidade",
}
_ROTULOS = {
    "total_vendas": "Total de vendas",
    "total_comissoes": "Comissões",
    "media_mensal_vendas": "Média de vendas (mensal)",
    "media_mensal_comissoes": "Média de comissão (mensal)",
    "media_mensal_quantidade": "Média mensal da quantidade",
    "ticket_medio": "Ticket médio",
    "quantidade_vendas": "Vendas ganhas",
    "quantidade": "Quantidade",
    "leads": "Leads",
    "vendedores_ativos": "Vendedores ativos",
    "taxa_conversao": "Taxa de conversão",
    "crescimento_vendas": "Crescimento",
    "crescimento": "Crescimento",
    "total_vendido": "Total vendido",
    "melhor_mes": "Melhor mês",
    "prestadoras": "Prestadoras",
    "adesao": "Adesão das vendas ganhas",
    "valor_mensal": "Valor mensal das vendas ganhas",
    "valor_trimestral": "Valor trimestral das vendas ganhas",
    "valor_semestral": "Valor semestral das vendas ganhas",
    "valor_anual": "Valor anual das vendas ganhas",
    "calculadas": "Comissões calculadas",
    "aguardando_relatorio": "Aguardando geração de relatório",
    "aguardando_aprovacao": "Aguardando aprovação",
    "aguardando_pagamento": "Aguardando pagamento",
    "recebidas": "Comissões recebidas",
    "meta": "Meta",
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


def _nome(item: dict) -> str:
    return str(item.get("nome") or item.get("vendedor") or item.get("prestadora") or "—")


def _serie_barras(pontos: list, chave: str, largura: float, altura: float, cor) -> Drawing:
    desenho = Drawing(largura, altura)
    pontos = pontos or []
    valores = [float(ponto.get(chave) or 0) for ponto in pontos]
    maximo = max(valores, default=0) or 1
    base, topo = 16, altura - 6
    area = max(topo - base, 1)
    quantidade = max(len(pontos), 1)
    slot = (largura - 8) / quantidade
    largura_barra = max(2, slot * 0.62)
    for indice, ponto in enumerate(pontos):
        valor = float(ponto.get(chave) or 0)
        altura_barra = area * valor / maximo if valor else 0
        x = 4 + indice * slot + (slot - largura_barra) / 2
        desenho.add(Rect(x, base, largura_barra, max(altura_barra, 0.4), fillColor=cor, strokeColor=cor))
        if quantidade <= 16:
            desenho.add(String(
                x + largura_barra / 2, 4, str(ponto.get("rotulo") or "")[:7],
                fontName="Helvetica", fontSize=6, fillColor=colors.HexColor("#374151"), textAnchor="middle",
            ))
    return desenho


def _serie_linha(pontos: list, chave: str, largura: float, altura: float, cor) -> Drawing:
    desenho = Drawing(largura, altura)
    pontos = [ponto for ponto in (pontos or []) if ponto.get(chave) is not None]
    if len(pontos) < 2:
        return _serie_barras(pontos, chave, largura, altura, cor)
    valores = [float(ponto.get(chave) or 0) for ponto in pontos]
    maximo = max(valores) or 1
    base, topo = 16, altura - 6
    area = max(topo - base, 1)
    quantidade = max(len(pontos) - 1, 1)
    coords = []
    for indice, valor in enumerate(valores):
        x = 8 + (largura - 16) * indice / quantidade
        y = base + area * valor / maximo
        coords.extend([x, y])
        desenho.add(Circle(x, y, 2.2, fillColor=cor, strokeColor=cor))
        if len(pontos) <= 16:
            desenho.add(String(
                x, 4, str(pontos[indice].get("rotulo") or "")[:7],
                fontName="Helvetica", fontSize=6, fillColor=colors.HexColor("#374151"), textAnchor="middle",
            ))
    desenho.add(PolyLine(coords, strokeColor=cor, strokeWidth=1.6))
    return desenho


def _pizza(itens: list, largura: float, altura: float) -> Drawing:
    desenho = Drawing(largura, altura)
    itens = [item for item in (itens or []) if float(item.get("valor") or 0) > 0]
    total = sum(float(item.get("valor") or 0) for item in itens) or 1
    cx, cy, raio = 70, altura / 2, min(58, altura / 2 - 8)
    paleta = ("#16a34a", "#0284c7", "#7c3aed", "#d97706", "#db2777", "#0f766e")
    if len(itens) <= 1 and itens:
        desenho.add(Circle(cx, cy, raio, fillColor=colors.HexColor(paleta[0]), strokeColor=colors.white))
    else:
        angulo = 90
        for indice, item in enumerate(itens):
            fatia = 360 * float(item.get("valor") or 0) / total
            if fatia <= 0:
                continue
            fim = angulo - fatia
            cor = colors.HexColor(paleta[indice % len(paleta)])
            desenho.add(Wedge(cx, cy, raio, fim, angulo, fillColor=cor, strokeColor=colors.white, strokeWidth=0.6))
            angulo = fim
    desenho.add(Circle(cx, cy, raio * 0.58, fillColor=colors.white, strokeColor=colors.white))
    desenho.add(String(cx, cy + 3, _brl(total if itens else 0), fontName="Helvetica-Bold", fontSize=7, fillColor=colors.HexColor("#111827"), textAnchor="middle"))
    desenho.add(String(cx, cy - 8, "Total", fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#6b7280"), textAnchor="middle"))
    y = altura - 16
    for indice, item in enumerate(itens[:8]):
        if y < 6:
            break
        cor = colors.HexColor(paleta[indice % len(paleta)])
        desenho.add(Rect(150, y - 1, 8, 8, fillColor=cor, strokeColor=cor))
        nome = _nome(item)
        if len(nome) > 26:
            nome = nome[:25] + "…"
        valor = float(item.get("valor") or 0)
        desenho.add(String(164, y, f"{nome}  {_brl(valor)} ({round(valor / total * 100)}%)", fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#111827")))
        y -= 13
    return desenho


def _barras(itens: list, chave: str, largura: float, altura: float, cor) -> Drawing:
    desenho = Drawing(largura, altura)
    itens = [item for item in (itens or []) if item.get(chave) is not None][:8]
    maximo = max((float(item.get(chave) or 0) for item in itens), default=0) or 1
    topo = altura - 4
    for indice, item in enumerate(itens):
        y = topo - (indice + 1) * 18
        if y < 2:
            break
        nome = _nome(item)
        if len(nome) > 22:
            nome = nome[:21] + "…"
        desenho.add(String(0, y + 4, nome, fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#374151")))
        largura_barra = max(2, (largura - 130) * float(item.get(chave) or 0) / maximo)
        desenho.add(Rect(112, y, largura_barra, 9, fillColor=cor, strokeColor=cor))
        desenho.add(String(118 + largura_barra, y + 1, _brl(item.get(chave)), fontName="Helvetica", fontSize=6.5, fillColor=colors.HexColor("#111827")))
    if not itens:
        desenho.add(String(8, altura / 2, "Sem dados", fontName="Helvetica", fontSize=8, fillColor=colors.HexColor("#6b7280")))
    return desenho


def _funil(faixas: list, largura: float, altura: float) -> Drawing:
    desenho = Drawing(largura, altura)
    faixas = faixas or []
    topo = altura - 4
    for indice, faixa in enumerate(faixas[:8]):
        y = topo - (indice + 1) * 18
        if y < 2:
            break
        nome = str(faixa.get("nome") or "")
        if len(nome) > 28:
            nome = nome[:27] + "…"
        percentual = float(faixa.get("percentual") or 0)
        desenho.add(String(0, y + 4, nome, fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#374151")))
        desenho.add(Rect(150, y, max(2, (largura - 210) * min(percentual, 100) / 100), 9, fillColor=_VERDE, strokeColor=_VERDE))
        desenho.add(String(largura - 52, y + 1, f"{faixa.get('quantidade') or 0} ({percentual:.0f}%)", fontName="Helvetica", fontSize=7))
    return desenho


def _comparacao(comparacao: dict, largura: float, altura: float) -> Drawing:
    desenho = Drawing(largura, altura)
    grupos = [
        ("Vendas", comparacao.get("vendas_anterior"), comparacao.get("vendas_atual")),
        ("Comissões", comparacao.get("comissao_anterior"), comparacao.get("comissao_atual")),
    ]
    valores = [float(valor or 0) for grupo in grupos for valor in grupo[1:]]
    maximo = max(valores, default=0) or 1
    for indice, (nome, anterior, atual) in enumerate(grupos):
        y = altura - 36 - indice * 48
        desenho.add(String(0, y + 22, nome, fontName="Helvetica", fontSize=8, fillColor=colors.HexColor("#111827")))
        for deslocamento, valor, cor in ((0, anterior, _CINZA), (16, atual, _VERDE)):
            if valor is None:
                continue
            largura_barra = max(2, (largura - 120) * float(valor or 0) / maximo)
            desenho.add(Rect(70, y + deslocamento, largura_barra, 12, fillColor=cor, strokeColor=cor))
            desenho.add(String(76 + largura_barra, y + deslocamento + 2, _brl(valor), fontName="Helvetica", fontSize=7))
    desenho.add(Rect(0, 6, 8, 8, fillColor=_CINZA, strokeColor=_CINZA))
    desenho.add(String(12, 6, "Período anterior", fontName="Helvetica", fontSize=7))
    desenho.add(Rect(110, 6, 8, 8, fillColor=_VERDE, strokeColor=_VERDE))
    desenho.add(String(122, 6, "Período atual", fontName="Helvetica", fontSize=7))
    return desenho


def _graficos(aba: str, payload: dict, largura: float) -> list[tuple[str, Drawing]]:
    meia = largura / 2 - 8
    altura = 150
    serie = payload.get("serie") or []
    comissao = payload.get("serie_comissao") or []
    prestadoras = payload.get("por_prestadora") or []
    vendedores = payload.get("por_vendedor") or payload.get("ranking") or []
    saida: list[tuple[str, Drawing]] = []
    if aba in ("visao_geral", "graficos", "vendas", "notas_fiscais") and serie:
        titulo = "Evolução das notas fiscais emitidas" if aba == "notas_fiscais" else "Evolução de vendas"
        saida.append((titulo, _serie_barras(serie, "vendas", meia, altura, _VERDE)))
    if aba in ("visao_geral", "graficos", "comissoes") and comissao:
        saida.append(("Evolução de comissões", _serie_linha(comissao, "comissao", meia, altura, _ROXO)))
    if aba in ("visao_geral", "graficos", "vendas", "prestadoras", "notas_fiscais") and prestadoras:
        saida.append(("Vendas por prestadora" if aba != "notas_fiscais" else "Notas por prestadora", _pizza(prestadoras, meia, altura)))
    if aba == "graficos":
        saida.append(("Vendas por vendedor", _barras(vendedores, "valor", meia, altura, _VERDE)))
        if payload.get("tickets"):
            saida.append(("Ticket médio", _serie_linha(payload.get("tickets"), "ticket", meia, altura, _VERDE)))
        if payload.get("serie_conversao"):
            saida.append(("Evolução da conversão", _serie_linha(payload.get("serie_conversao"), "conversao", meia, altura, _VERDE)))
        if payload.get("comparacao"):
            saida.append(("Comparação com o período anterior", _comparacao(payload["comparacao"], meia, altura)))
    if aba == "comissoes":
        saida.append(("Comissões por prestadora", _barras(prestadoras, "comissao", meia, altura, _ROXO)))
        saida.append(("Comissões por vendedor", _barras(payload.get("por_vendedor") or [], "comissao", meia, altura, _ROXO)))
        saida.append(("Distribuição por situação", _barras(payload.get("distribuicao") or [], "valor", meia, altura, _ROXO)))
    if aba == "vendedores":
        saida.append(("Vendas por vendedor", _barras(payload.get("ranking") or [], "valor", meia, altura, _VERDE)))
        saida.append(("Comissões por vendedor", _barras(payload.get("ranking") or [], "comissao", meia, altura, _ROXO)))
    if aba == "prestadoras":
        saida.append(("Comissões por prestadora", _barras(prestadoras, "comissao", meia, altura, _ROXO)))
    if aba in ("graficos", "qualidade") and payload.get("funil"):
        saida.append(("Conversão das oportunidades", _funil(payload.get("funil"), meia, altura)))
    if aba == "qualidade" and payload.get("serie_conversao"):
        saida.append(("Evolução da conversão", _serie_linha(payload.get("serie_conversao"), "conversao", meia, altura, _VERDE)))
    return saida


def gerar_pdf_painel(loja_id: int, payload: dict) -> BytesIO:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(A4),
        leftMargin=1.2 * cm, rightMargin=1.2 * cm, topMargin=1.1 * cm, bottomMargin=1.2 * cm,
    )
    styles = getSampleStyleSheet()
    normal = ParagraphStyle("N", parent=styles["Normal"], fontSize=8, leading=10)
    right = ParagraphStyle("R", parent=normal, alignment=TA_RIGHT)
    pequeno = ParagraphStyle("S", parent=normal, fontSize=7.5, textColor=colors.HexColor("#64748b"), leading=10)
    titulo = ParagraphStyle("T", parent=normal, fontName="Helvetica-Bold", fontSize=9)
    aba = payload.get("aba") or "visao_geral"
    nome = _TITULOS.get(aba, "Relatório")
    periodo = payload.get("periodo") or {}
    inicio = str(periodo.get("inicio") or "")
    fim = str(periodo.get("fim") or "")
    if len(inicio) >= 10 and len(fim) >= 10:
        periodo_txt = f"{inicio[8:10]}/{inicio[5:7]}/{inicio[:4]} a {fim[8:10]}/{fim[5:7]}/{fim[:4]}"
    else:
        periodo_txt = "Período selecionado"

    story = [
        _criar_cabecalho_relatorio(_obter_logo_loja(loja_id), nome, largura=doc.width),
        Spacer(1, 0.2 * cm),
        Paragraph(periodo_txt, normal),
    ]
    if periodo.get("comparacao"):
        story.append(Paragraph(_texto(periodo.get("comparacao")), pequeno))
    story.append(Spacer(1, 0.25 * cm))

    cartoes = []
    for chave, item in (payload.get("indicadores") or {}).items():
        cartoes.append(Paragraph(f"<b>{_texto(_ROTULOS.get(chave, chave))}</b><br/>{_texto(_indicador_texto(item))}", normal))
    if cartoes:
        colunas = 4
        while len(cartoes) % colunas:
            cartoes.append("")
        grade = Table(
            [cartoes[i:i + colunas] for i in range(0, len(cartoes), colunas)],
            colWidths=[doc.width / colunas] * colunas,
        )
        grade.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
            ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f0")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(grade)
        story.append(Spacer(1, 0.3 * cm))

    blocos = []
    for titulo_grafico, desenho in _graficos(aba, payload, doc.width):
        blocos.append([Paragraph(titulo_grafico, titulo), Spacer(1, 0.1 * cm), desenho])
    if blocos:
        if len(blocos) % 2:
            blocos.append([Paragraph("", normal)])
        linhas = [[blocos[i], blocos[i + 1]] for i in range(0, len(blocos), 2)]
        grade = Table(linhas, colWidths=[doc.width / 2, doc.width / 2])
        grade.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 2),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(grade)

    tabela = payload.get("tabela") or {}
    colunas = tabela.get("colunas") or []
    linhas = tabela.get("linhas") or []
    if colunas and linhas:
        story.append(Spacer(1, 0.2 * cm))
        cabecalho = [Paragraph(f"<b>{_texto(coluna.get('titulo') or '')}</b>", normal) for coluna in colunas]
        corpo = [cabecalho]
        for linha in linhas:
            corpo.append([
                Paragraph(
                    _texto(linha.get(coluna.get("chave"))),
                    right if "(R$)" in (coluna.get("titulo") or "") else normal,
                )
                for coluna in colunas
            ])
        grade = Table(corpo, colWidths=[doc.width / len(colunas)] * len(colunas), repeatRows=1)
        grade.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(grade)

    def _rodape(canvas, documento):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#6b7280"))
        canvas.drawString(1.2 * cm, 0.7 * cm, f"CRM Vendas · {nome}")
        canvas.drawRightString(documento.pagesize[0] - 1.2 * cm, 0.7 * cm, f"Página {documento.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_rodape, onLaterPages=_rodape)
    buf.seek(0)
    return buf


def gerar_relatorio_do_painel(request, params: dict) -> BytesIO:
    from tenants.middleware import get_current_loja_id

    from .relatorios_painel import montar_painel

    aba = (params.get("aba") or "visao_geral").strip()
    if aba == "prestadoras":
        from .relatorios_prestadoras_pdf import gerar_relatorio_prestadoras

        return gerar_relatorio_prestadoras(request, params)
    payload = montar_painel(request, {
        "aba": aba,
        "periodo": params.get("periodo") or "mes_atual",
        "data_inicio": params.get("data_inicio") or "",
        "data_fim": params.get("data_fim") or "",
        "vendedor_id": params.get("vendedor_id"),
        "empresa_prestadora_id": params.get("empresa_prestadora_id"),
        "produto_id": params.get("produto_id"),
        "situacao": params.get("situacao") or "",
        "recorte": params.get("recorte") or "",
    }, para_excel=True)
    return gerar_pdf_painel(get_current_loja_id(), payload)
