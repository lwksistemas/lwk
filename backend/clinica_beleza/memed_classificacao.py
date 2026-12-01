"""Classificação de prescrições Memed nas abas do prontuário.

Usa sinais já presentes no payload (tipo/receituário/TUSS/resumo).
Não altera o conteúdo nem o PDF original.
"""

from __future__ import annotations


def _texto_item(item: dict) -> str:
    partes = [
        item.get("tipo"),
        item.get("receituario"),
        item.get("nome"),
        item.get("posologia"),
    ]
    return " ".join(str(p or "") for p in partes).lower()


def classificar_secao_prescricao_memed(prescricao) -> str:
    """Retorna a seção do prontuário: receituario | pedido_exame | atestado."""
    itens = prescricao.itens if isinstance(getattr(prescricao, "itens", None), list) else []
    resumo = str(getattr(prescricao, "resumo", "") or "").lower()

    tem_exame = False
    tem_atestado = False
    for item in itens:
        if not isinstance(item, dict):
            continue
        texto = _texto_item(item)
        if "exame" in texto or item.get("tuss") or item.get("TUSS"):
            tem_exame = True
        if any(
            chave in texto
            for chave in ("atestado", "declara", "comparecimento", "comparec")
        ):
            tem_atestado = True

    if "tuss" in resumo or "pedido de exame" in resumo or "exames" in resumo:
        tem_exame = True
    if any(
        chave in resumo
        for chave in ("atestado", "declaração", "declaracao", "comparecimento")
    ):
        tem_atestado = True

    # Exame e atestado são mais específicos que receita genérica.
    if tem_exame and not tem_atestado:
        return "pedido_exame"
    if tem_atestado:
        return "atestado"
    return "receituario"


def titulo_prescricao_memed(prescricao) -> str:
    """Título curto para card/PDF, sem repetir o resumo inteiro."""
    secao = classificar_secao_prescricao_memed(prescricao)
    if secao == "pedido_exame":
        return "Pedido de Exame"
    if secao == "atestado":
        return "Atestado / Declaração"
    return "Receituário"
