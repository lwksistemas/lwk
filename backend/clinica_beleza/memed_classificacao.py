"""Classificação de prescrições Memed nas abas do prontuário.

Usa sinais já presentes no payload (tipo/receituário/TUSS/resumo).
Não altera o conteúdo nem o PDF original.
"""

from __future__ import annotations


def classificar_secao_prescricao_memed(prescricao) -> str:
    """Retorna a seção do prontuário: receituario | pedido_exame | atestado.

    Só move de receita quando há sinal confiável no payload Memed.
    Sem classificação segura, permanece em receituario (aba de prescrições),
    mas o título não força o rótulo "Receituário".
    """
    itens = prescricao.itens if isinstance(getattr(prescricao, "itens", None), list) else []
    resumo = str(getattr(prescricao, "resumo", "") or "").lower()

    tem_exame = False
    tem_atestado = False
    for item in itens:
        if not isinstance(item, dict):
            continue
        tipo = str(item.get("tipo") or "").strip().lower()
        receituario = str(item.get("receituario") or "").strip().lower()
        # Prioriza o tipo original da Memed.
        if tipo == "exame" or receituario == "exame" or item.get("tuss") or item.get("TUSS"):
            tem_exame = True
        if tipo in ("atestado", "declaracao", "declaração") or any(
            chave in f"{tipo} {receituario}"
            for chave in ("atestado", "declara", "comparecimento")
        ):
            tem_atestado = True

    if "pedido de exame" in resumo or re_busca_tuss(resumo):
        tem_exame = True
    if any(
        chave in resumo
        for chave in ("atestado", "declaração de comparecimento", "declaracao de comparecimento", "comparecimento")
    ):
        tem_atestado = True

    if tem_exame and not tem_atestado:
        return "pedido_exame"
    if tem_atestado:
        return "atestado"
    return "receituario"


def re_busca_tuss(texto: str) -> bool:
    return "tuss" in (texto or "")


def titulo_prescricao_memed(prescricao) -> str:
    """Título curto: usa classificação confiável; senão "Prescrição Memed"."""
    secao = classificar_secao_prescricao_memed(prescricao)
    if secao == "pedido_exame":
        return "Pedido de Exame"
    if secao == "atestado":
        return "Atestado / Declaração"

    itens = prescricao.itens if isinstance(getattr(prescricao, "itens", None), list) else []
    tem_medicamento = False
    for item in itens:
        if not isinstance(item, dict):
            continue
        tipo = str(item.get("tipo") or "").strip().lower()
        if tipo in ("medicamento", "formula", "fórmula", "manipulado") or "medic" in tipo:
            tem_medicamento = True
            break
    if tem_medicamento:
        return "Receituário"
    return "Prescrição Memed"
