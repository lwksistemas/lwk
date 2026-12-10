"""Planilha simples da aba, sem biblioteca extra."""
from __future__ import annotations

import zipfile
from io import BytesIO
from xml.sax.saxutils import escape


_ROTULOS = {
    "total_vendas": "Total de vendas",
    "quantidade_vendas": "Vendas realizadas",
    "total_comissoes": "Total de comissões",
    "media_mensal_vendas": "Média mensal de vendas",
    "media_mensal_quantidade": "Média mensal da quantidade",
    "media_mensal_comissoes": "Média mensal de comissões",
    "ticket_medio": "Ticket médio",
    "leads": "Leads",
    "vendedores_ativos": "Vendedores ativos",
    "taxa_conversao": "Taxa de conversão",
    "crescimento_vendas": "Crescimento",
    "total_vendido": "Total vendido",
    "melhor_mes": "Melhor mês",
    "crescimento": "Crescimento",
    "total": "Total de comissões",
    "media_mensal": "Média mensal",
    "previstas": "Comissões previstas",
    "aprovadas": "Comissões aprovadas",
    "recebidas": "Comissões recebidas",
    "pendentes": "Pendentes de recebimento",
    "percentual": "Percentual médio",
    "adesao": "Adesão das vendas ganhas",
    "valor_mensal": "Valor mensal das vendas ganhas",
    "valor_trimestral": "Valor trimestral das vendas ganhas",
    "valor_semestral": "Valor semestral das vendas ganhas",
    "valor_anual": "Valor anual das vendas ganhas",
}


def planilha_da_aba(payload: dict) -> bytes:
    tabela = payload.get("tabela") or {}
    colunas = tabela.get("colunas") or []
    linhas = tabela.get("linhas") or []
    if colunas:
        cabecalho = [coluna["titulo"] for coluna in colunas]
        chaves = [coluna["chave"] for coluna in colunas]
        corpo = [[linha.get(chave, "") for chave in chaves] for linha in linhas]
        return _xlsx(cabecalho, corpo)
    indicadores = payload.get("indicadores") or {}
    if indicadores:
        corpo = []
        for chave, item in indicadores.items():
            if isinstance(item, dict) and not item.get("disponivel"):
                valor = item.get("rotulo") or "Não disponível"
            elif isinstance(item, dict):
                valor = item.get("valor")
                if item.get("rotulo"):
                    valor = f"{valor} — {item.get('rotulo')}"
            else:
                valor = item
            corpo.append([_ROTULOS.get(chave, chave), "" if valor is None else valor])
        return _xlsx(["Indicador", "Valor"], corpo)
    serie = payload.get("serie") or []
    if serie:
        return _xlsx(
            ["Período", "Vendas", "Quantidade", "Leads", "Conversão", "Ticket"],
            [[
                ponto.get("rotulo", ""),
                ponto.get("vendas", ""),
                ponto.get("qtd_vendas", ""),
                ponto.get("leads", ""),
                ponto.get("conversao", ""),
                ponto.get("ticket", ""),
            ] for ponto in serie],
        )
    return _xlsx(["Relatório"], [["Sem dados"]])


def _xlsx(cabecalho: list, linhas: list) -> bytes:
    linhas_xml = [_linha(cabecalho, 1)]
    for indice, linha in enumerate(linhas, start=2):
        linhas_xml.append(_linha(linha, indice))
    planilha = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(linhas_xml)}</sheetData></worksheet>"
    )
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as arquivo:
        arquivo.writestr("[Content_Types].xml", _CONTENT_TYPES)
        arquivo.writestr("_rels/.rels", _RELS)
        arquivo.writestr("xl/workbook.xml", _WORKBOOK)
        arquivo.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS)
        arquivo.writestr("xl/worksheets/sheet1.xml", planilha)
    return buf.getvalue()


def _linha(valores, numero: int) -> str:
    celulas = []
    for coluna, valor in enumerate(valores, start=1):
        ref = f"{_coluna(coluna)}{numero}"
        texto = "" if valor is None else str(valor)
        celulas.append(
            f'<c r="{ref}" t="inlineStr"><is><t>{escape(texto)}</t></is></c>'
        )
    return f'<row r="{numero}">{"".join(celulas)}</row>'


def _coluna(indice: int) -> str:
    nome = ""
    while indice:
        indice, resto = divmod(indice - 1, 26)
        nome = chr(65 + resto) + nome
    return nome


_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    "</Types>"
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
    "</Relationships>"
)
_WORKBOOK = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
    '<sheets><sheet name="Relatorio" sheetId="1" r:id="rId1"/></sheets></workbook>'
)
_WORKBOOK_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
    "</Relationships>"
)
