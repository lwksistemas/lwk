"""Lê o demonstrativo de repasse em PDF e devolve o total e os beneficiários.

Os beneficiários ficam no repasse. Não viram cliente da loja nem entram na nota.
"""
from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal

from .catalogo_pdf import CatalogoPdfError, extrair_linhas_pdf

_META = re.compile(r"Compet[eê]ncia\s+(\d{2}/\d{4}).*Repasse\s+#(\d+)", re.I)
_CABECALHO = re.compile(
    r"(\d{2}/\d{2}/\d{4})\s+a\s+(\d{2}/\d{2}/\d{4}).*?(\d+)\s+R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})"
)
_LINHA = re.compile(
    r"^(\d+)\s+(.+?)\s+"
    r"(\d{3}\.\d{3}\.\d{3}-\d{2}|\d{2}\.\d{3}\.\d{3}/\d{4}-[\d_]{2})\s+"
    r"(\d{2}/\d{2}/\d{4})\s+"
    r"R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})\s+"
    r"R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})\s+"
    r"(\d{1,3},\d{2})%\s+"
    r"(\d{2}/\d{4})\s+"
    r"(\d{2}/\d{2}/\d{4})$"
)


def _decimal_br(texto: str) -> Decimal:
    return Decimal((texto or "0").replace(".", "").replace(",", "."))


def _data(texto: str):
    return datetime.strptime(texto, "%d/%m/%Y").date()


def _ignorar(linha: str) -> bool:
    inicio = linha.strip().lower()
    return (
        inicio.startswith("documento gerado")
        or inicio.startswith("id proposta")
        or inicio.startswith("demonstrativo")
        or inicio.startswith("comissionado")
    )


def ler_repasse_pdf(data: bytes) -> dict:
    """Cabeçalho e beneficiários de um demonstrativo de repasse."""
    try:
        linhas = extrair_linhas_pdf(data)
    except CatalogoPdfError as exc:
        raise CatalogoPdfError(str(exc)) from exc
    texto = "\n".join(linhas)
    if "demonstrativo de repasse" not in texto.lower():
        raise CatalogoPdfError("Este PDF não é um demonstrativo de repasse.")

    meta = None
    cabecalho = None
    for linha in linhas:
        if meta is None:
            encontrado = _META.search(linha)
            if encontrado:
                meta = encontrado
        if cabecalho is None:
            encontrado = _CABECALHO.search(linha)
            if encontrado:
                cabecalho = encontrado
    if meta is None or cabecalho is None:
        raise CatalogoPdfError("Não encontrei a competência, o número do repasse ou o valor total.")

    beneficiarios: list[dict] = []
    atual: dict | None = None
    for linha in linhas:
        item = _LINHA.match(linha.strip())
        if item:
            if atual:
                beneficiarios.append(atual)
            atual = {
                "proposta": item.group(1),
                "nome": item.group(2).strip(),
                "documento": item.group(3),
                "associado_desde": item.group(4),
                "comissao": str(_decimal_br(item.group(5))),
                "base_calculo": str(_decimal_br(item.group(6))),
                "porcentagem": item.group(7),
                "competencia": item.group(8),
                "data_pagamento": item.group(9),
            }
            continue
        if atual and linha.strip() and not _ignorar(linha) and _META.search(linha) is None and _CABECALHO.search(linha) is None:
            atual["nome"] = f"{atual['nome']} {linha.strip()}".strip()
    if atual:
        beneficiarios.append(atual)
    if not beneficiarios:
        raise CatalogoPdfError("Não encontrei os beneficiários deste repasse.")

    valor = _decimal_br(cabecalho.group(4))
    soma = sum((Decimal(item["comissao"]) for item in beneficiarios), Decimal("0"))
    aviso = ""
    if soma != valor:
        aviso = "A soma das comissões do PDF difere do valor total. A nota usa o valor total."
    inicio = _data(cabecalho.group(1))
    fim = _data(cabecalho.group(2))
    numero = meta.group(2)
    competencia = meta.group(1)
    return {
        "numero": numero,
        "competencia": competencia,
        "periodo_inicio": inicio,
        "periodo_fim": fim,
        "pedido": cabecalho.group(3),
        "valor": valor,
        "beneficiarios": beneficiarios,
        "aviso": aviso,
        "descricao": (
            f"Repasse {numero} · competência {competencia} · "
            f"período {inicio.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}."
        ),
    }
