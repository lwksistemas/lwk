"""PDFs tabulares de relatórios (lançamentos, faturamento, comissões agrupadas)."""
from __future__ import annotations

from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String, Wedge
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .comissao_relatorio_pdf import (
    _CINZA,
    _COR_PRIMARIA,
    _fmt_brl,
    _fmt_data_br,
    _is_linha_consulta,
    _logo_image,
    _make_data_table,
)
from .pdf_common import finalize_pdf_com_timbrado
from .prontuario_pdf import _resolver_cabecalho_relatorio
from .prontuario_pdf.constants import MARGIN as _MARGEM_PRONTUARIO
from .prontuario_pdf.generators import make_numbered_canvas
from .prontuario_pdf.header import _build_header_elements, _resolver_cabecalho, get_top_margin
from .prontuario_pdf.styles import _get_styles

_MARGEM = 1.5 * cm


def _fmt_iso_br(iso: str | None) -> str:
    if not iso:
        return "—"
    parts = str(iso).split("-")
    if len(parts) != 3:
        return str(iso)
    y, m, d = parts
    return f"{d}/{m}/{y}"


def _cell_style(align=TA_LEFT, bold: bool = False, size: int = 7):
    return ParagraphStyle(
        f"RelCell_{align}_{bold}_{size}",
        fontSize=size,
        leading=size + 2,
        fontName="Helvetica-Bold" if bold else "Helvetica",
        alignment=align,
        textColor=colors.HexColor("#111827"),
    )


_CELL_L = _cell_style(TA_LEFT)
_CELL_R = _cell_style(TA_RIGHT)
_CELL_LB = _cell_style(TA_LEFT, bold=True)
_CELL_RB = _cell_style(TA_RIGHT, bold=True)
_HEAD = _cell_style(TA_LEFT, bold=True, size=6)
_HEAD_R = _cell_style(TA_RIGHT, bold=True, size=6)


def _p(texto, style=None) -> Paragraph:
    raw = texto if texto not in (None, "") else "—"
    return Paragraph(xml_escape(str(raw)), style or _CELL_L)


def _styles_relatorio(styles):
    titulo_style = ParagraphStyle(
        "RelTitulo",
        parent=styles["Heading1"],
        fontSize=13,
        textColor=_COR_PRIMARIA,
        alignment=TA_CENTER,
        spaceAfter=3,
    )
    subtitulo_style = ParagraphStyle(
        "RelSub",
        parent=styles["Normal"],
        fontSize=9,
        alignment=TA_CENTER,
        textColor=_CINZA,
        spaceAfter=1,
    )
    secao_style = ParagraphStyle(
        "RelSecao",
        parent=styles["Heading2"],
        fontSize=10,
        fontName="Helvetica-Bold",
        textColor=_COR_PRIMARIA,
        spaceBefore=3 * mm,
        spaceAfter=1.5 * mm,
    )
    return titulo_style, subtitulo_style, secao_style


def _cabecalho_elements(tipo_cab, dados_cab, titulo_style):
    elements = []
    if tipo_cab == "logo":
        img = _logo_image(dados_cab)
        if img:
            elements.append(img)
            elements.append(Spacer(1, 2 * mm))
    elif tipo_cab == "texto" and dados_cab:
        elements.append(Paragraph(getattr(dados_cab, "nome", "") or "Clínica", titulo_style))
        elements.append(Spacer(1, 1 * mm))
    return elements


def _periodo_elements(titulo, titulo_style, subtitulo_style, data_inicio, data_fim, extra=None):
    elements = [
        Paragraph(titulo, titulo_style),
        Paragraph(
            f"Período: {_fmt_data_br(data_inicio)} a {_fmt_data_br(data_fim)}",
            subtitulo_style,
        ),
    ]
    if extra:
        elements.append(Paragraph(extra, subtitulo_style))
    elements.append(Spacer(1, 2 * mm))
    elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#e5e7eb")))
    elements.append(Spacer(1, 2 * mm))
    return elements


def _iniciar_pdf(loja, *, usar_paisagem: bool):
    tipo_cab, dados_cab = _resolver_cabecalho_relatorio(loja.id)
    page = landscape(A4) if usar_paisagem else A4
    top_margin = 3.2 * cm if tipo_cab == "timbrado" else 1.8 * cm
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    titulo_style, subtitulo_style, secao_style = _styles_relatorio(styles)
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page,
        leftMargin=_MARGEM,
        rightMargin=_MARGEM,
        topMargin=top_margin,
        bottomMargin=1.4 * cm,
    )
    largura = page[0] - (2 * _MARGEM)
    return buffer, doc, styles, titulo_style, subtitulo_style, secao_style, tipo_cab, dados_cab, largura


def _tabela_mista(headers, rows, footer, col_widths, n_texto: int) -> Table:
    """n_texto primeiras colunas alinhadas à esquerda; o restante à direita."""
    head = [
        _p(h, _HEAD if i < n_texto else _HEAD_R)
        for i, h in enumerate(headers)
    ]
    body = []
    for row in rows:
        body.append([
            _p(cell, _CELL_L if i < n_texto else _CELL_R)
            for i, cell in enumerate(row)
        ])
    data = [head] + body
    if footer:
        data.append([
            _p(cell, _CELL_LB if i < n_texto else _CELL_RB)
            for i, cell in enumerate(footer)
        ])
    table = Table(data, colWidths=col_widths, repeatRows=1)
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e5e7eb")),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    if footer:
        fr = len(data) - 1
        cmds.append(("BACKGROUND", (0, fr), (-1, fr), colors.HexColor("#fafafa")))
    table.setStyle(TableStyle(cmds))
    return table


def agrupar_comissoes_para_pdf(resultado: dict, chave: str) -> dict:
    """Consolida detalhes de comissão por local ou convênio (mesmo critério da tela)."""
    grupos: dict[str, dict] = {}
    for p in resultado.get("profissionais") or []:
        for d in p.get("detalhes") or []:
            if chave == "local":
                nome = (d.get("local_nome") or "").strip() or "Sem local"
            else:
                nome = (d.get("convenio_nome") or "").strip()
                if not nome:
                    nome = "Particular / sem convênio" if _is_linha_consulta(d) else "Sem convênio"
            g = grupos.setdefault(nome, {
                "nome": nome,
                "total_atendimentos": 0,
                "valor_consulta": 0.0,
                "valor_procedimento": 0.0,
                "valor_total": 0.0,
                "comissao_consulta": 0.0,
                "comissao_procedimento": 0.0,
                "comissao_total": 0.0,
            })
            if _is_linha_consulta(d):
                g["total_atendimentos"] += int(d.get("qtd") or 0)
                g["valor_consulta"] += float(d.get("valor_consulta") or 0)
                g["comissao_consulta"] += float(d.get("comissao_consulta") or 0)
            else:
                g["valor_procedimento"] += float(d.get("valor_procedimento") or 0)
                g["comissao_procedimento"] += float(d.get("comissao_procedimento") or 0)
            g["valor_total"] = g["valor_consulta"] + g["valor_procedimento"]
            g["comissao_total"] = g["comissao_consulta"] + g["comissao_procedimento"]
    linhas = sorted(grupos.values(), key=lambda x: (x["nome"] or "").lower())
    return {"linhas": linhas, "totais": resultado.get("totais") or {}, "agrupamento": chave}


def gerar_pdf_lancamentos(
    *,
    resultado: dict,
    loja,
    data_inicio: date | None,
    data_fim: date | None,
    forma_label: str | None = None,
) -> BytesIO:
    buffer, doc, styles, titulo_style, subtitulo_style, secao_style, tipo_cab, dados_cab, largura = (
        _iniciar_pdf(loja, usar_paisagem=True)
    )
    extra = f"Forma de pagamento: {forma_label}" if forma_label else None
    elements = []
    elements.extend(_cabecalho_elements(tipo_cab, dados_cab, titulo_style))
    elements.extend(_periodo_elements(
        "Lançamentos por profissional", titulo_style, subtitulo_style, data_inicio, data_fim, extra,
    ))

    totais = resultado.get("totais") or {}
    elements.append(Paragraph(
        f'{totais.get("total_atendimentos", 0)} atendimentos · '
        f'Total {_fmt_brl(totais.get("valor_total"))} · '
        f'Comissão {_fmt_brl(totais.get("comissao_total"))}',
        subtitulo_style,
    ))
    elements.append(Spacer(1, 2 * mm))

    profissionais = resultado.get("profissionais") or []
    if not profissionais:
        elements.append(Paragraph("Nenhum lançamento no período.", styles["Normal"]))
    else:
        col_w = [
            largura * 0.09,
            largura * 0.20,
            largura * 0.27,
            largura * 0.14,
            largura * 0.10,
            largura * 0.10,
            largura * 0.10,
        ]
        headers = ["Data", "Paciente", "Procedimentos", "Convênio", "Forma", "Valor", "Comissão"]
        for p in profissionais:
            n = p.get("total_atendimentos") or 0
            elements.append(Paragraph(
                f'{p.get("nome") or "—"} — {n} paciente{"s" if n != 1 else ""} · {_fmt_brl(p.get("valor_total"))}',
                secao_style,
            ))
            rows = [
                [
                    _fmt_iso_br(lancamento.get("data")),
                    lancamento.get("paciente") or "—",
                    lancamento.get("procedimentos") or "—",
                    lancamento.get("convenio") or "—",
                    lancamento.get("forma_pagamento_label") or lancamento.get("forma_pagamento") or "—",
                    _fmt_brl(lancamento.get("valor")),
                    _fmt_brl(lancamento.get("comissao")),
                ]
                for lancamento in (p.get("lancamentos") or [])
            ]
            footer = [
                "Total",
                "",
                "",
                "",
                "",
                _fmt_brl(p.get("valor_total")),
                _fmt_brl(p.get("comissao_total")),
            ]
            elements.append(_tabela_mista(headers, rows, footer, col_w, n_texto=5))

    doc.build(elements)
    buffer.seek(0)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)


def gerar_pdf_descontos(
    *,
    resultado: dict,
    loja,
    data_inicio: date | None,
    data_fim: date | None,
) -> BytesIO:
    buffer, doc, styles, titulo_style, subtitulo_style, secao_style, tipo_cab, dados_cab, largura = (
        _iniciar_pdf(loja, usar_paisagem=True)
    )
    elements = []
    elements.extend(_cabecalho_elements(tipo_cab, dados_cab, titulo_style))
    elements.extend(_periodo_elements(
        "Descontos concedidos", titulo_style, subtitulo_style, data_inicio, data_fim, None,
    ))

    totais = resultado.get("totais") or {}
    elements.append(Paragraph(
        f'{totais.get("total_atendimentos", 0)} atendimentos com desconto · '
        f'Desconto {_fmt_brl(totais.get("desconto_total"))} · '
        f'Bruto {_fmt_brl(totais.get("valor_bruto"))} · '
        f'Líquido {_fmt_brl(totais.get("valor_liquido"))}',
        subtitulo_style,
    ))
    elements.append(Spacer(1, 2 * mm))

    profissionais = resultado.get("profissionais") or []
    if not profissionais:
        elements.append(Paragraph("Nenhum desconto no período.", styles["Normal"]))
    else:
        col_w = [
            largura * 0.10,
            largura * 0.22,
            largura * 0.26,
            largura * 0.12,
            largura * 0.10,
            largura * 0.10,
            largura * 0.10,
        ]
        headers = ["Data", "Paciente", "Procedimentos", "Convênio", "Bruto", "Desconto", "Líquido"]
        for p in profissionais:
            n = p.get("total_atendimentos") or 0
            elements.append(Paragraph(
                f'{p.get("nome") or "—"} — {n} cliente{"s" if n != 1 else ""} · '
                f'desconto {_fmt_brl(p.get("desconto_total"))}',
                secao_style,
            ))
            rows = [
                [
                    _fmt_iso_br(lancamento.get("data")),
                    lancamento.get("paciente") or "—",
                    lancamento.get("procedimentos") or "—",
                    lancamento.get("convenio") or "—",
                    _fmt_brl(lancamento.get("valor_bruto")),
                    _fmt_brl(lancamento.get("desconto")),
                    _fmt_brl(lancamento.get("valor_liquido")),
                ]
                for lancamento in (p.get("lancamentos") or [])
            ]
            footer = [
                "Total",
                "",
                "",
                "",
                _fmt_brl(p.get("valor_bruto")),
                _fmt_brl(p.get("desconto_total")),
                _fmt_brl(p.get("valor_liquido")),
            ]
            elements.append(_tabela_mista(headers, rows, footer, col_w, n_texto=4))

    doc.build(elements)
    buffer.seek(0)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)


_FATURAMENTO_TITULO = {
    "profissional": "Faturamento por Profissional",
    "procedimento": "Faturamento por Procedimento",
    "local": "Faturamento por Local de Atendimento",
    "convenio": "Faturamento por Convênio",
}

_FATURAMENTO_COLUNA = {
    "profissional": "Profissional",
    "procedimento": "Procedimento",
    "local": "Local de Atendimento",
    "convenio": "Convênio",
}

_COMISSAO_AGRUPADO_TITULO = {
    "local": "Comissão por Local de Atendimento",
    "convenio": "Comissão por Convênio",
}


def gerar_pdf_faturamento(
    *,
    resultado: dict,
    loja,
    data_inicio: date | None,
    data_fim: date | None,
    agrupar: str = "profissional",
) -> BytesIO:
    buffer, doc, styles, titulo_style, subtitulo_style, secao_style, tipo_cab, dados_cab, largura = (
        _iniciar_pdf(loja, usar_paisagem=False)
    )
    titulo = _FATURAMENTO_TITULO.get(agrupar, "Faturamento")
    col_nome = _FATURAMENTO_COLUNA.get(agrupar, "Nome")
    elements = []
    elements.extend(_cabecalho_elements(tipo_cab, dados_cab, titulo_style))
    elements.extend(_periodo_elements(titulo, titulo_style, subtitulo_style, data_inicio, data_fim))

    linhas = resultado.get("linhas") or []
    totais = resultado.get("totais") or {}
    if not linhas:
        elements.append(Paragraph("Nenhum dado no período selecionado.", styles["Normal"]))
    else:
        headers = [col_nome, "Atendimentos", "Avaliação", "Procedimentos", "Total"]
        rows = [
            [
                (ln.get("nome") or "—")[:80],
                str(ln.get("total_atendimentos") or 0),
                _fmt_brl(ln.get("valor_consulta")),
                _fmt_brl(ln.get("valor_procedimento")),
                _fmt_brl(ln.get("valor_total")),
            ]
            for ln in linhas
        ]
        footer = [
            "Total",
            str(totais.get("total_atendimentos") or 0),
            _fmt_brl(totais.get("valor_consulta")),
            _fmt_brl(totais.get("valor_procedimento")),
            _fmt_brl(totais.get("valor_total")),
        ]
        col_w = [largura * 0.36, largura * 0.14, largura * 0.16, largura * 0.17, largura * 0.17]
        elements.append(_make_data_table(headers, rows, footer, col_widths=col_w, font_size=8))

    doc.build(elements)
    buffer.seek(0)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)


def gerar_pdf_comissoes_agrupado(
    *,
    resultado: dict,
    loja,
    data_inicio: date | None,
    data_fim: date | None,
    agrupar: str,
) -> BytesIO:
    agrupado = agrupar_comissoes_para_pdf(resultado, agrupar)
    buffer, doc, styles, titulo_style, subtitulo_style, secao_style, tipo_cab, dados_cab, largura = (
        _iniciar_pdf(loja, usar_paisagem=True)
    )
    titulo = _COMISSAO_AGRUPADO_TITULO.get(agrupar, "Comissões")
    col_nome = "Local" if agrupar == "local" else "Convênio"
    elements = []
    elements.extend(_cabecalho_elements(tipo_cab, dados_cab, titulo_style))
    elements.extend(_periodo_elements(titulo, titulo_style, subtitulo_style, data_inicio, data_fim))

    linhas = agrupado.get("linhas") or []
    totais = agrupado.get("totais") or {}
    if not linhas:
        elements.append(Paragraph("Nenhum dado no período selecionado.", styles["Normal"]))
    else:
        headers = [
            col_nome, "Consultas", "Valor cons.", "Com. cons.",
            "Valor proc.", "Com. proc.", "Valor total", "Com. total",
        ]
        rows = [
            [
                (ln.get("nome") or "—")[:60],
                str(ln.get("total_atendimentos") or 0),
                _fmt_brl(ln.get("valor_consulta")),
                _fmt_brl(ln.get("comissao_consulta")),
                _fmt_brl(ln.get("valor_procedimento")),
                _fmt_brl(ln.get("comissao_procedimento")),
                _fmt_brl(ln.get("valor_total")),
                _fmt_brl(ln.get("comissao_total")),
            ]
            for ln in linhas
        ]
        footer = [
            "Total",
            str(totais.get("total_atendimentos") or 0),
            _fmt_brl(totais.get("valor_consulta")),
            _fmt_brl(totais.get("comissao_consulta")),
            _fmt_brl(totais.get("valor_procedimento")),
            _fmt_brl(totais.get("comissao_procedimento")),
            _fmt_brl(totais.get("valor_total")),
            _fmt_brl(totais.get("comissao_total")),
        ]
        col_w = [
            largura * 0.22,
            largura * 0.08,
            largura * 0.12,
            largura * 0.11,
            largura * 0.12,
            largura * 0.11,
            largura * 0.12,
            largura * 0.12,
        ]
        elements.append(_make_data_table(headers, rows, footer, col_widths=col_w, font_size=7))

    doc.build(elements)
    buffer.seek(0)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)


def gerar_pdf_venda_prazo(
    *,
    resultado: dict,
    loja,
    data_inicio: date | None,
    data_fim: date | None,
    profissional_nome: str | None = None,
    agrupar: str = "profissional",
) -> BytesIO:
    buffer, doc, styles, titulo_style, subtitulo_style, secao_style, tipo_cab, dados_cab, largura = (
        _iniciar_pdf(loja, usar_paisagem=True)
    )
    extra = f"Profissional: {profissional_nome}" if profissional_nome else None
    titulo = "Venda a prazo por cliente" if agrupar == "cliente" else "Venda a prazo"
    elements = []
    elements.extend(_cabecalho_elements(tipo_cab, dados_cab, titulo_style))
    elements.extend(_periodo_elements(
        titulo, titulo_style, subtitulo_style, data_inicio, data_fim, extra,
    ))

    totais = resultado.get("totais") or {}
    n = totais.get("total_vendas", 0)
    elements.append(Paragraph(
        f'{n} venda{"s" if n != 1 else ""} · '
        f'Total {_fmt_brl(totais.get("valor_total"))} · '
        f'Recebido {_fmt_brl(totais.get("valor_pago"))} · '
        f'Em aberto {_fmt_brl(totais.get("valor_aberto"))}',
        subtitulo_style,
    ))
    elements.append(Spacer(1, 2 * mm))

    profissionais = resultado.get("profissionais") or []
    clientes = resultado.get("clientes") or []
    if agrupar == "cliente":
        if not clientes:
            elements.append(Paragraph("Nenhuma venda a prazo no período.", styles["Normal"]))
        else:
            col_w = [
                largura * 0.09,
                largura * 0.07,
                largura * 0.16,
                largura * 0.20,
                largura * 0.11,
                largura * 0.11,
                largura * 0.09,
                largura * 0.08,
                largura * 0.09,
            ]
            headers = [
                "Data", "Consulta", "Profissional", "Procedimentos",
                "Vencimento", "Situação", "Valor", "Recebido", "Em aberto",
            ]
            for c in clientes:
                qtd = c.get("total_consultas") or 0
                elements.append(Paragraph(
                    f'{c.get("nome") or "—"} — {qtd} consulta{"s" if qtd != 1 else ""} · '
                    f'em aberto {_fmt_brl(c.get("valor_aberto"))}',
                    secao_style,
                ))
                rows = [
                    [
                        _fmt_iso_br(v.get("data")),
                        f'nº {v.get("consulta_numero")}' if v.get("consulta_numero") else "—",
                        v.get("profissional") or "—",
                        v.get("procedimentos") or "—",
                        _fmt_iso_br(v.get("vencimento")),
                        v.get("situacao_label") or "—",
                        _fmt_brl(v.get("valor")),
                        _fmt_brl(v.get("valor_pago")),
                        _fmt_brl(v.get("valor_aberto")),
                    ]
                    for v in (c.get("consultas") or [])
                ]
                footer = [
                    "Total", "", "", "", "", "",
                    _fmt_brl(c.get("valor_total")),
                    _fmt_brl(c.get("valor_pago")),
                    _fmt_brl(c.get("valor_aberto")),
                ]
                elements.append(_tabela_mista(headers, rows, footer, col_w, n_texto=6))
    elif not profissionais:
        elements.append(Paragraph("Nenhuma venda a prazo no período.", styles["Normal"]))
    else:
        col_w = [
            largura * 0.09,
            largura * 0.20,
            largura * 0.22,
            largura * 0.11,
            largura * 0.12,
            largura * 0.09,
            largura * 0.08,
            largura * 0.09,
        ]
        headers = ["Data", "Paciente", "Procedimentos", "Vencimento", "Situação", "Valor", "Recebido", "Em aberto"]
        for p in profissionais:
            qtd = p.get("total_vendas") or 0
            elements.append(Paragraph(
                f'{p.get("nome") or "—"} — {qtd} venda{"s" if qtd != 1 else ""} · '
                f'em aberto {_fmt_brl(p.get("valor_aberto"))}',
                secao_style,
            ))
            rows = [
                [
                    _fmt_iso_br(v.get("data")),
                    v.get("paciente") or "—",
                    v.get("procedimentos") or "—",
                    _fmt_iso_br(v.get("vencimento")),
                    v.get("situacao_label") or "—",
                    _fmt_brl(v.get("valor")),
                    _fmt_brl(v.get("valor_pago")),
                    _fmt_brl(v.get("valor_aberto")),
                ]
                for v in (p.get("vendas") or [])
            ]
            footer = [
                "Total",
                "",
                "",
                "",
                "",
                _fmt_brl(p.get("valor_total")),
                _fmt_brl(p.get("valor_pago")),
                _fmt_brl(p.get("valor_aberto")),
            ]
            elements.append(_tabela_mista(headers, rows, footer, col_w, n_texto=5))

    doc.build(elements)
    buffer.seek(0)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)


def gerar_pdf_inadimplentes(*, resultado: dict, loja) -> BytesIO:
    """PDF do relatório de inadimplentes (pagamentos a prazo vencidos)."""
    buffer, doc, styles, titulo_style, subtitulo_style, secao_style, tipo_cab, dados_cab, largura = (
        _iniciar_pdf(loja, usar_paisagem=True)
    )
    elements = []
    elements.extend(_cabecalho_elements(tipo_cab, dados_cab, titulo_style))
    elements.extend(_periodo_elements(
        "Inadimplentes", titulo_style, subtitulo_style, None, None, None,
    ))

    totais = resultado.get("totais") or {}
    n = totais.get("total_inadimplentes", 0)
    elements.append(Paragraph(
        f'{n} inadimplente{"s" if n != 1 else ""} · '
        f'Total em aberto {_fmt_brl(totais.get("valor_total"))}',
        subtitulo_style,
    ))
    elements.append(Spacer(1, 2 * mm))

    linhas = resultado.get("linhas") or []
    if not linhas:
        elements.append(Paragraph("Nenhum pagamento vencido em aberto.", styles["Normal"]))
    else:
        col_w = [
            largura * 0.30,
            largura * 0.22,
            largura * 0.16,
            largura * 0.16,
            largura * 0.16,
        ]
        headers = ["Paciente", "Telefone", "Vencimento", "Atraso", "Valor em aberto"]
        rows = [
            [
                linha.get("paciente_nome") or "—",
                linha.get("telefone") or "—",
                _fmt_iso_br(linha.get("vencimento")),
                f'{linha.get("dias_atraso", 0)} dia(s)',
                _fmt_brl(linha.get("valor_aberto")),
            ]
            for linha in linhas
        ]
        footer = ["Total", "", "", "", _fmt_brl(totais.get("valor_total"))]
        elements.append(_tabela_mista(headers, rows, footer, col_w, n_texto=2))

    doc.build(elements)
    buffer.seek(0)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)


def gerar_pdf_folgas_bloqueios(
    *,
    resultado: dict,
    loja,
    data_inicio: date | None,
    data_fim: date | None,
) -> BytesIO:
    """PDF: folgas, bloqueios e dias trabalhados por profissional."""
    buffer, doc, styles, titulo_style, subtitulo_style, secao_style, tipo_cab, dados_cab, largura = (
        _iniciar_pdf(loja, usar_paisagem=True)
    )
    elements = []
    elements.extend(_cabecalho_elements(tipo_cab, dados_cab, titulo_style))
    elements.extend(_periodo_elements(
        "Folgas, bloqueios e dias trabalhados",
        titulo_style,
        subtitulo_style,
        data_inicio,
        data_fim,
    ))

    totais = resultado.get("totais") or {}
    elements.append(Paragraph(
        f'{totais.get("profissionais", 0)} profissional(is) · '
        f'Escala {totais.get("dias_escala", 0)} · '
        f'Trabalhados {totais.get("dias_trabalhados", 0)} · '
        f'Folga {totais.get("dias_folga", 0)} · '
        f'Bloqueio {totais.get("dias_bloqueio", 0)}',
        subtitulo_style,
    ))
    elements.append(Spacer(1, 2 * mm))

    profissionais = resultado.get("profissionais") or []
    if not profissionais and not (resultado.get("bloqueios_gerais") or []):
        elements.append(Paragraph("Nenhum dado no período selecionado.", styles["Normal"]))
    else:
        headers = ["Profissional", "Escala", "Trabalhados", "Folga", "Bloqueio", "Dias da semana"]
        rows = [
            [
                (p.get("nome") or "—")[:50],
                str(p.get("dias_escala") or 0),
                str(p.get("dias_trabalhados") or 0),
                str(p.get("dias_folga") or 0),
                str(p.get("dias_bloqueio") or 0),
                ", ".join(p.get("dias_semana_trabalho") or []) or "—",
            ]
            for p in profissionais
        ]
        footer = [
            "Total",
            str(totais.get("dias_escala") or 0),
            str(totais.get("dias_trabalhados") or 0),
            str(totais.get("dias_folga") or 0),
            str(totais.get("dias_bloqueio") or 0),
            "",
        ]
        col_w = [
            largura * 0.28,
            largura * 0.10,
            largura * 0.12,
            largura * 0.10,
            largura * 0.12,
            largura * 0.28,
        ]
        elements.append(_make_data_table(headers, rows, footer, col_widths=col_w, font_size=8))
        elements.append(Spacer(1, 4 * mm))

        # Detalhe dos eventos
        eventos = []
        for p in profissionais:
            for ev in p.get("eventos") or []:
                eventos.append({**ev, "profissional_nome": p.get("nome") or "—"})
        for ev in resultado.get("bloqueios_gerais") or []:
            eventos.append({**ev, "profissional_nome": "Todos"})

        if eventos:
            elements.append(Paragraph("Detalhe de folgas e bloqueios", secao_style))
            headers_e = ["Profissional", "Tipo", "Título", "Início", "Fim", "Horário", "Dias"]
            rows_e = []
            for ev in eventos:
                horario = "Dia inteiro"
                if ev.get("horario_inicio"):
                    horario = f"{ev.get('horario_inicio')}–{ev.get('horario_fim') or ''}"
                rows_e.append([
                    (ev.get("profissional_nome") or "—")[:40],
                    ev.get("tipo_label") or ev.get("tipo") or "—",
                    (ev.get("titulo") or "—")[:40],
                    _fmt_iso_br(ev.get("data_inicio")),
                    _fmt_iso_br(ev.get("data_fim")),
                    horario,
                    str(ev.get("dias_no_periodo") or 0),
                ])
            col_e = [
                largura * 0.20,
                largura * 0.10,
                largura * 0.22,
                largura * 0.12,
                largura * 0.12,
                largura * 0.14,
                largura * 0.10,
            ]
            elements.append(_make_data_table(headers_e, rows_e, None, col_widths=col_e, font_size=7))

    doc.build(elements)
    buffer.seek(0)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)


_VERDE_PDF = colors.HexColor("#047857")
_VERMELHO_PDF = colors.HexColor("#dc2626")
_ROSA_BARRA = colors.HexColor("#f9a8d4")
_VERDE_BARRA = colors.HexColor("#34d399")
_ROXO_BARRA = colors.HexColor("#c084fc")
_VERMELHO_BARRA = colors.HexColor("#ef4444")
_RODAPE_RESULTADO = "Documento de uso interno — Informações financeiras confidenciais"


def _numero(valor):
    if valor in (None, ""):
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _fmt_moeda(valor) -> str:
    """R$ 1.500,00 ou -R$ 4.500,00. Não altera o formatador dos outros relatórios."""
    numero = _numero(valor)
    if numero is None:
        return "—"
    texto = _fmt_brl(abs(numero))
    return f"-{texto}" if numero < 0 else texto


def _cor_numero(valor):
    numero = _numero(valor)
    if numero is None:
        return colors.HexColor("#6b7280")
    return _VERMELHO_PDF if numero < 0 else _VERDE_PDF


def _fundo_numero(valor):
    numero = _numero(valor)
    if numero is None:
        return colors.HexColor("#f9fafb")
    return colors.HexColor("#fef2f2") if numero < 0 else colors.HexColor("#ecfdf5")


def _fmt_pct(valor) -> str:
    numero = _numero(valor)
    if numero is None:
        return "Não aplicável"
    texto = f"{numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{texto}%"


def _paragrafo(texto, *, tamanho=7, negrito=False, cor=None, direita=False) -> Paragraph:
    return Paragraph(
        xml_escape("" if texto is None else str(texto)),
        ParagraphStyle(
            "ResEqCel",
            fontName="Helvetica-Bold" if negrito else "Helvetica",
            fontSize=tamanho,
            leading=tamanho + 2,
            textColor=cor or colors.HexColor("#111827"),
            alignment=TA_RIGHT if direita else TA_LEFT,
        ),
    )


def _quebrar_nome(nome: str, limite: int) -> list[str]:
    palavras = str(nome or "—").split()
    linhas: list[str] = []
    atual = ""
    for palavra in palavras:
        proxima = f"{atual} {palavra}".strip()
        if atual and len(proxima) > limite:
            linhas.append(atual)
            atual = palavra
        else:
            atual = proxima
    if atual:
        linhas.append(atual)
    return linhas or ["—"]


def _desenho_barras(itens: list, largura: float, altura: float) -> Drawing:
    desenho = Drawing(largura, altura)
    if not itens:
        desenho.add(String(4, altura / 2, "Nenhum faturamento de equipamento no período.", fontSize=8, fillColor=colors.HexColor("#6b7280")))
        return desenho
    valores = []
    for item in itens:
        for chave in ("faturamento", "custo", "resultado"):
            if item.get(chave) is not None:
                valores.append(float(item[chave]))
    topo = max(valores + [0])
    piso = min(valores + [0])
    if topo == piso:
        topo = piso + 1
    margem_esq, margem_inf, margem_sup, margem_dir = 78, 52, 10, 6
    plot_w = largura - margem_esq - margem_dir
    plot_h = altura - margem_inf - margem_sup

    def y_de(valor: float) -> float:
        return margem_inf + (valor - piso) / (topo - piso) * plot_h

    for passo in range(5):
        valor = piso + (topo - piso) * passo / 4
        y = y_de(valor)
        desenho.add(Line(margem_esq, y, largura - margem_dir, y, strokeColor=colors.HexColor("#e5e7eb"), strokeWidth=0.4))
        desenho.add(String(margem_esq - 3, y - 3, _fmt_moeda(valor), fontSize=7, fillColor=colors.HexColor("#374151"), textAnchor="end"))
    grupo = plot_w / len(itens)
    largura_barra = min(14, max(4, (grupo - 12) / 3.4))
    series = ("faturamento", "custo", "resultado")
    for indice, item in enumerate(itens):
        x0 = margem_esq + indice * grupo + (grupo - 3 * largura_barra - 4) / 2
        for serie_i, chave in enumerate(series):
            if item.get(chave) is None:
                continue
            valor = float(item[chave])
            if chave == "faturamento":
                cor = _VERDE_BARRA
            elif chave == "custo":
                cor = _ROSA_BARRA
            else:
                cor = _VERMELHO_BARRA if valor < 0 else _ROXO_BARRA
            y0 = y_de(min(0, valor))
            y1 = y_de(max(0, valor))
            desenho.add(Rect(x0 + serie_i * (largura_barra + 2), y0, largura_barra, max(y1 - y0, 0.8), fillColor=cor, strokeColor=cor, strokeWidth=0))
        for linha_i, linha in enumerate(_quebrar_nome(item["nome"], 16)[:3]):
            desenho.add(String(
                margem_esq + indice * grupo + grupo / 2,
                margem_inf - 14 - linha_i * 10,
                linha,
                fontSize=8,
                textAnchor="middle",
                fillColor=colors.HexColor("#374151"),
            ))
    return desenho


def _desenho_composicao(composicao: dict, largura: float, altura: float) -> Drawing:
    desenho = Drawing(largura, altura)
    faturamento = float(composicao.get("faturamento") or 0)
    custo = float(composicao.get("custo") or 0)
    resultado = float(composicao.get("resultado") or 0)
    if composicao.get("modo") == "percentual":
        raio = 42
        cx, cy = 56, altura / 2
        positivo = max(resultado, 0)
        custo_positivo = max(custo, 0)
        total = positivo + custo_positivo
        if total > 0 and (positivo <= 0 or custo_positivo <= 0):
            desenho.add(Circle(cx, cy, raio, fillColor=_VERDE_BARRA if positivo > 0 else _ROSA_BARRA, strokeColor=colors.white, strokeWidth=0))
        else:
            angulo = 90
            for valor, cor in ((positivo, _VERDE_BARRA), (custo_positivo, _ROSA_BARRA)):
                if total <= 0 or valor <= 0:
                    continue
                fatia = 360 * valor / total
                desenho.add(Wedge(cx, cy, raio, angulo - fatia, angulo, fillColor=cor, strokeColor=colors.white, strokeWidth=0.6))
                angulo -= fatia
        desenho.add(Circle(cx, cy, 26, fillColor=colors.white, strokeColor=colors.white))
        desenho.add(String(cx, cy + 3, _fmt_moeda(faturamento), fontSize=7, fontName="Helvetica-Bold", textAnchor="middle", fillColor=colors.HexColor("#111827")))
        desenho.add(String(cx, cy - 8, "Faturamento", fontSize=7, textAnchor="middle", fillColor=colors.HexColor("#4b5563")))
        texto_x = 112
        desenho.add(Rect(texto_x, cy + 18, 9, 9, fillColor=_VERDE_BARRA, strokeColor=_VERDE_BARRA, strokeWidth=0))
        desenho.add(String(texto_x + 14, cy + 19, f"Resultado ({_fmt_pct(composicao.get('percentual_resultado'))})", fontSize=8, fillColor=colors.HexColor("#374151")))
        desenho.add(String(texto_x + 14, cy + 7, _fmt_moeda(resultado), fontSize=9, fontName="Helvetica-Bold", fillColor=_VERDE_PDF))
        desenho.add(Rect(texto_x, cy - 16, 9, 9, fillColor=_ROSA_BARRA, strokeColor=_ROSA_BARRA, strokeWidth=0))
        desenho.add(String(texto_x + 14, cy - 15, f"Custo da locação ({_fmt_pct(composicao.get('percentual_custo'))})", fontSize=8, fillColor=colors.HexColor("#374151")))
        desenho.add(String(texto_x + 14, cy - 27, _fmt_moeda(custo), fontSize=9, fontName="Helvetica-Bold", fillColor=colors.HexColor("#9d174d")))
        return desenho
    linhas = [
        ("Faturamento dos procedimentos", faturamento, _VERDE_BARRA, _VERDE_PDF),
        ("Custo da locação", custo, _ROSA_BARRA, colors.HexColor("#9d174d")),
        ("Resultado após locação", resultado, _VERMELHO_BARRA if resultado < 0 else _VERDE_BARRA, _cor_numero(resultado)),
    ]
    maior = max(abs(faturamento), abs(custo), abs(resultado), 1)
    y = altura - 28
    for rotulo, valor, cor, cor_texto in linhas:
        if rotulo.startswith("Resultado"):
            desenho.add(Rect(4, y - 4, largura - 8, 24, fillColor=_fundo_numero(resultado), strokeColor=colors.HexColor("#fecaca") if resultado < 0 else colors.HexColor("#a7f3d0"), strokeWidth=0.4))
        desenho.add(String(8, y + 8, rotulo, fontSize=8, fillColor=colors.HexColor("#374151")))
        desenho.add(String(largura - 8, y + 8, _fmt_moeda(valor), fontSize=9, fontName="Helvetica-Bold", fillColor=cor_texto, textAnchor="end"))
        desenho.add(Rect(8, y - 2, largura - 16, 5, fillColor=colors.HexColor("#f3f4f6"), strokeColor=colors.HexColor("#f3f4f6"), strokeWidth=0))
        largura_barra = 0 if valor == 0 else max(abs(valor) / maior * (largura - 16), 3)
        desenho.add(Rect(8, y - 2, largura_barra, 5, fillColor=cor, strokeColor=cor, strokeWidth=0))
        y -= 34
    desenho.add(String(8, 6, "A composição percentual não se aplica quando não há faturamento ou o resultado é negativo.", fontSize=7, fillColor=colors.HexColor("#4b5563")))
    return desenho


def _texto_custo_pdf(locacao: dict) -> str:
    rotulo = locacao.get("custo_rotulo") or ""
    if rotulo == "Aguardando finalização da locação":
        return rotulo
    if rotulo == "Previsto":
        return f"{_fmt_moeda(locacao.get('custo'))} previsto"
    if locacao.get("provisoria"):
        return "Provisória"
    return _fmt_moeda(locacao.get("custo"))


def _texto_resultado_pdf(locacao: dict) -> str:
    rotulo = locacao.get("custo_rotulo") or ""
    if rotulo == "Aguardando finalização da locação":
        return "Provisório"
    if rotulo == "Previsto":
        return f"{_fmt_moeda(locacao.get('resultado'))} provisório"
    if locacao.get("provisoria"):
        return "Provisória"
    return _fmt_moeda(locacao.get("resultado"))


def _tabela_resultado_pdf(resultado: dict, largura: float) -> Table:
    indicadores = resultado.get("indicadores") or {}
    cabecalhos = ["Equipamento", "Modelo", "Locadora", "Período da locação", "Diárias", "Faturamento", "Custo da locação", "Resultado", "Margem"]
    dados = [[_paragrafo(titulo, tamanho=6.5, negrito=True, cor=colors.HexColor("#4b5563")) for titulo in cabecalhos]]
    for grupo in resultado.get("grupos") or []:
        for locacao in grupo.get("locacoes") or []:
            custo = _texto_custo_pdf(locacao)
            valor_resultado = locacao.get("resultado")
            margem = None if locacao.get("custo_rotulo") == "Aguardando finalização da locação" else locacao.get("margem")
            dados.append([
                _paragrafo(locacao.get("nome") or "—", negrito=True),
                _paragrafo(locacao.get("modelo") or "—"),
                _paragrafo(locacao.get("locadora") or "—"),
                _paragrafo(locacao.get("periodo") or "—"),
                _paragrafo(locacao.get("diarias") or 0, direita=True),
                _paragrafo(_fmt_moeda(locacao.get("faturamento")), direita=True, cor=_VERDE_PDF),
                _paragrafo(custo, direita=True),
                _paragrafo(_texto_resultado_pdf(locacao), direita=True, negrito=True, cor=_cor_numero(valor_resultado)),
                _paragrafo("—" if margem is None else _fmt_pct(margem), direita=True, cor=_cor_numero(margem) if margem is not None else colors.HexColor("#6b7280")),
            ])
    dados.append([
        _paragrafo("Total", negrito=True),
        _paragrafo(""),
        _paragrafo(""),
        _paragrafo(""),
        _paragrafo(""),
        _paragrafo(_fmt_moeda(indicadores.get("faturamento")), direita=True, negrito=True, cor=_VERDE_PDF),
        _paragrafo(_fmt_moeda(indicadores.get("custo")), direita=True, negrito=True),
        _paragrafo(_fmt_moeda(indicadores.get("resultado")), direita=True, negrito=True, cor=_cor_numero(indicadores.get("resultado"))),
        _paragrafo(_fmt_pct(indicadores.get("margem")), direita=True, negrito=True, cor=_cor_numero(indicadores.get("margem"))),
    ])
    pesos = [0.15, 0.11, 0.13, 0.16, 0.07, 0.11, 0.10, 0.10, 0.07]
    tabela = Table(dados, colWidths=[largura * peso for peso in pesos], repeatRows=1)
    comandos = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#fafafa")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e5e7eb")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
    ]
    tabela.setStyle(TableStyle(comandos))
    return tabela


def _caixas_indicadores(indicadores: dict, largura: float) -> Table:
    margem = indicadores.get("margem")
    itens = [
        ("Faturamento dos procedimentos", _fmt_moeda(indicadores.get("faturamento")), _cor_numero(indicadores.get("faturamento")), colors.HexColor("#ecfdf5")),
        ("Custo da locação", _fmt_moeda(indicadores.get("custo")), colors.HexColor("#9d174d"), colors.HexColor("#fdf2f8")),
        ("Resultado após locação", _fmt_moeda(indicadores.get("resultado")), _cor_numero(indicadores.get("resultado")), _fundo_numero(indicadores.get("resultado"))),
        ("Margem de resultado", _fmt_pct(margem), _cor_numero(margem), _fundo_numero(margem)),
    ]
    celulas = []
    for titulo, valor, cor, fundo in itens:
        celulas.append(Paragraph(
            f'<font size="7" color="#4b5563">{xml_escape(titulo)}</font><br/><font size="10"><b>{xml_escape(valor)}</b></font>',
            ParagraphStyle("ResEqInd", alignment=TA_CENTER, leading=12, textColor=cor, fontName="Helvetica"),
        ))
    tabela = Table([celulas], colWidths=[largura / 4.0] * 4)
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), itens[0][3]),
        ("BACKGROUND", (1, 0), (1, 0), itens[1][3]),
        ("BACKGROUND", (2, 0), (2, 0), itens[2][3]),
        ("BACKGROUND", (3, 0), (3, 0), itens[3][3]),
        ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#e5e7eb")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e5e7eb")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return tabela


def _legenda_resultado(itens: list) -> Paragraph:
    tem_negativo = any(float(item.get("resultado") or 0) < 0 for item in itens)
    tem_positivo = any(float(item.get("resultado") or 0) >= 0 for item in itens) or not tem_negativo
    blocos = [("#34d399", "Faturamento"), ("#f9a8d4", "Custo da locação")]
    if tem_positivo:
        blocos.append(("#c084fc", "Resultado positivo" if tem_negativo else "Resultado"))
    if tem_negativo:
        blocos.append(("#ef4444", "Resultado negativo" if tem_positivo else "Resultado"))
    pedacos = [
        f'<font color="{cor}">■</font> {xml_escape(texto)}'
        for cor, texto in blocos
    ]
    return Paragraph(
        "&nbsp;&nbsp;&nbsp;".join(pedacos),
        ParagraphStyle("ResEqLegenda", fontName="Helvetica", fontSize=8, leading=11, textColor=colors.HexColor("#374151")),
    )


def _resumo_pendencias(resultado: dict, largura: float, secao_style, styles) -> list:
    pendencias = resultado.get("inconsistencias") or []
    if not pendencias:
        return []
    resumo = resultado.get("pendencias") or {}
    elementos = [
        Paragraph("Atendimentos sem vínculo com equipamento ou locação", secao_style),
        Paragraph(
            "Estes valores não fazem parte do resultado calculado.",
            ParagraphStyle("ResEqAviso", fontName="Helvetica-Oblique", fontSize=8, leading=11, textColor=colors.HexColor("#6b7280")),
        ),
        Paragraph(
            f'{resumo.get("quantidade", len(pendencias))} registro(s) · Faturamento fora do resultado {_fmt_moeda(resumo.get("faturamento"))}',
            styles["Normal"],
        ),
        Spacer(1, 1.5 * mm),
    ]
    cabecalho = ["Data", "Cliente", "Procedimento", "Valor", "Motivo"]
    dados = [[_paragrafo(titulo, tamanho=7, negrito=True) for titulo in cabecalho]]
    for item in pendencias:
        dados.append([
            _paragrafo(_fmt_iso_br(item.get("data"))),
            _paragrafo(item.get("cliente") or "—"),
            _paragrafo(item.get("procedimento") or "—"),
            _paragrafo(_fmt_moeda(item.get("valor")), direita=True),
            _paragrafo(item.get("motivo") or "—"),
        ])
    tabela = Table(dados, colWidths=[largura * peso for peso in (0.14, 0.22, 0.24, 0.14, 0.26)], repeatRows=1)
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e5e7eb")),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
    ]))
    elementos.append(tabela)
    return elementos


def _data_br(valor) -> str:
    texto = str(valor or "")[:10]
    if len(texto) == 10 and texto[4] == "-" and texto[7] == "-":
        return f"{texto[8:10]}/{texto[5:7]}/{texto[0:4]}"
    return texto or "—"


def _atendimentos_pdf(resultado: dict, largura: float, secao_style) -> list:
    """Cada atendimento finalizado sai com o nome do cliente. O comprovante da locadora não usa esta lista."""
    blocos = []
    for grupo in resultado.get("grupos") or []:
        for locacao in grupo.get("locacoes") or []:
            atendimentos = locacao.get("atendimentos") or []
            if not atendimentos:
                continue
            if not blocos:
                blocos.append(Spacer(1, 3 * mm))
                blocos.append(Paragraph("Atendimentos", secao_style))
            blocos.append(Paragraph(
                f'{locacao.get("nome") or "—"} · {locacao.get("periodo") or "—"}',
                ParagraphStyle("ResEqAtTitulo", fontName="Helvetica-Bold", fontSize=8, leading=11, textColor=colors.HexColor("#111827")),
            ))
            cabecalhos = ["Data", "Cliente", "Profissional", "Procedimento", "Valor", "Desconto", "Recebido", "A receber"]
            dados = [[_paragrafo(titulo, tamanho=6.5, negrito=True, cor=colors.HexColor("#4b5563")) for titulo in cabecalhos]]
            for item in atendimentos:
                dados.append([
                    _paragrafo(_data_br(item.get("data")), tamanho=6.5),
                    _paragrafo(item.get("cliente") or "—", tamanho=6.5, negrito=True),
                    _paragrafo(item.get("profissional") or "—", tamanho=6.5),
                    _paragrafo(item.get("procedimento") or "—", tamanho=6.5),
                    _paragrafo(_fmt_moeda(item.get("valor")), tamanho=6.5, direita=True),
                    _paragrafo(_fmt_moeda(item.get("desconto")), tamanho=6.5, direita=True),
                    _paragrafo(_fmt_moeda(item.get("recebido")), tamanho=6.5, direita=True),
                    _paragrafo(_fmt_moeda(item.get("a_receber")), tamanho=6.5, direita=True),
                ])
            pesos = [0.11, 0.20, 0.16, 0.17, 0.09, 0.09, 0.09, 0.09]
            tabela = Table(dados, colWidths=[largura * peso for peso in pesos], repeatRows=1)
            tabela.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e5e7eb")),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]))
            blocos.append(tabela)
            blocos.append(Spacer(1, 2 * mm))
    return blocos


def gerar_pdf_resultado_equipamentos(*, resultado: dict, loja, data_inicio: date | None, data_fim: date | None) -> BytesIO:
    """Relatório interno, com o nome do cliente em cada atendimento. O comprovante da locadora não leva essa lista."""
    tipo_cab, dados_cab = _resolver_cabecalho(loja.id)
    com_timbrado = tipo_cab == "timbrado"
    topo = get_top_margin(loja.id)
    base_rodape = 12 * mm if com_timbrado else 6 * mm
    buffer = BytesIO()
    styles = _get_styles()
    titulo_style, subtitulo_style, secao_style = _styles_relatorio(styles)
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=_MARGEM_PRONTUARIO,
        rightMargin=_MARGEM_PRONTUARIO,
        topMargin=topo,
        bottomMargin=(_MARGEM_PRONTUARIO + 10 * mm) if com_timbrado else (1.8 * cm),
    )
    largura = A4[0] - (2 * _MARGEM_PRONTUARIO)
    elements = list(_build_header_elements(loja.id, styles))
    elements.extend(_periodo_elements(
        "Relatório de Resultado de Equipamentos",
        titulo_style,
        subtitulo_style,
        data_inicio,
        data_fim,
        "Faturamento, custo da locação e rentabilidade por equipamento.",
    ))
    elements.append(Spacer(1, 2 * mm))
    indicadores = resultado.get("indicadores") or {}
    elements.append(_caixas_indicadores(indicadores, largura))
    elements.append(Spacer(1, 3 * mm))
    grafico = resultado.get("grafico") or []
    composicao = resultado.get("composicao") or {}
    metade = (largura - 8) / 2
    quadros = Table(
        [[
            [
                Paragraph("Resultado por equipamento", secao_style),
                _desenho_barras(grafico, metade, 188),
                _legenda_resultado(grafico),
            ],
            [
                Paragraph("Composição do resultado", secao_style),
                _desenho_composicao(composicao, metade, 188),
            ],
        ]],
        colWidths=[metade + 4, metade + 4],
    )
    quadros.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#e5e7eb")),
        ("LINEAFTER", (0, 0), (0, 0), 0.4, colors.HexColor("#e5e7eb")),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(quadros)
    elements.append(Paragraph("Resultado por equipamento", secao_style))
    locacoes = [locacao for grupo in (resultado.get("grupos") or []) for locacao in (grupo.get("locacoes") or [])]
    if not locacoes:
        elements.append(Paragraph("Nenhuma locação no período selecionado.", styles["Normal"]))
    else:
        elements.append(_tabela_resultado_pdf(resultado, largura))
    elements.extend(_atendimentos_pdf(resultado, largura, secao_style))
    elements.extend(_resumo_pendencias(resultado, largura, secao_style, styles))
    doc.build(
        elements,
        canvasmaker=make_numbered_canvas(
            top_margin=topo,
            footer_base_y=base_rodape,
            texto_emissao="Emitido em {impresso}",
            texto_rodape=_RODAPE_RESULTADO,
        ),
    )
    buffer.seek(0)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)
