"""Textos e modelos de documentos clínicos (exibição e templates novos).

Não altera PrescricaoMemed, PDFs Memed assinados nem DocumentoClinico já
gravados — só formata na hora de montar PDF/local ou preenche templates novos.
"""
from __future__ import annotations

import re

# Expressão do tipo de atendimento conforme o conselho do profissional.
_CATEGORIA_ATENDIMENTO_POR_CONSELHO = {
    "CRM": "atendimento médico",
    "CRO": "atendimento odontológico",
    "COREN": "atendimento de enfermagem",
    "CRF": "atendimento farmacêutico",
    "CRP": "atendimento psicológico",
    "CRN": "atendimento nutricional",
    "CREFITO": "atendimento fisioterapêutico",
    "CRBM": "atendimento biomédico",
    "CRFA": "atendimento fonoaudiológico",
    "CRMV": "atendimento veterinário",
}

# Modelo LWK para novos atestados/declarações (sem CID vazio; placeholders dinâmicos).
MODELO_DECLARACAO_COMPARECIMENTO = (
    "Declaro para os devidos fins que o(a) paciente {{paciente_nome}}, "
    "portador(a) do CPF {{paciente_cpf}}, esteve em {{categoria_atendimento}} "
    "no dia {{data_atual}}.\n\n"
    "Horário: ____:____ a ____:____\n\n"
    "{{profissional_nome}}\n"
    "{{profissional_conselho}}"
)

NOME_TEMPLATE_DECLARACAO_COMPARECIMENTO = "Declaração de comparecimento"


def formatar_cpf_exibicao(cpf: str | None) -> str:
    d = re.sub(r"\D", "", cpf or "")
    if len(d) != 11:
        return (cpf or "").strip()
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"


def categoria_atendimento_profissional(professional) -> str:
    """'atendimento de enfermagem', 'atendimento médico', etc. Sem hardcode de nome."""
    if professional is None:
        return "atendimento profissional"
    conselho = (getattr(professional, "conselho", "") or "").strip().upper()
    if conselho in _CATEGORIA_ATENDIMENTO_POR_CONSELHO:
        return _CATEGORIA_ATENDIMENTO_POR_CONSELHO[conselho]
    return "atendimento profissional"


def categoria_atendimento_por_conselho(conselho: str | None) -> str:
    chave = (conselho or "").strip().upper()
    return _CATEGORIA_ATENDIMENTO_POR_CONSELHO.get(chave, "atendimento profissional")


def sanitizar_declaracao_comparecimento_exibicao(
    texto: str,
    *,
    cpf_paciente: str = "",
    professional=None,
    conselho: str = "",
) -> str:
    """Limpa texto de declaração só para exibição no PDF LWK.

    - Preenche CPF vazio com o do paciente (quando houver).
    - Troca 'atendimento médico' pela categoria do conselho.
    - Oculta CID sem código (respeitando autorização: sem inventar CID).
    - Corrige espaçamento/pontuação comuns do payload Memed.
    Não grava no banco nem altera o PDF original Memed.
    """
    if not (texto or "").strip():
        return texto or ""

    out = texto
    cpf_fmt = formatar_cpf_exibicao(cpf_paciente)

    if cpf_fmt:
        # "CPF ," / "CPF:" / "CPF  ,"
        out = re.sub(r"\bCPF\s*,", f"CPF {cpf_fmt},", out)
        out = re.sub(r"\bCPF:\s*(?=,|\s|$)", f"CPF: {cpf_fmt}", out)
        out = re.sub(r"\bCPF\s{2,}", f"CPF {cpf_fmt} ", out)

    cat = (
        categoria_atendimento_profissional(professional)
        if professional is not None
        else categoria_atendimento_por_conselho(conselho)
    )
    if cat:
        out = re.sub(r"atendimento\s+m[eé]dico", cat, out, flags=re.IGNORECASE)

    # CID vazio: "CID:" / "CID:  (nota de autorização)" — remove o trecho.
    out = re.sub(
        r"\.?\s*CID\s*:\s*(?:\([^)]*\))?\s*(?=$|\n)",
        ".",
        out,
        flags=re.IGNORECASE,
    )
    # "CID: ." residual
    out = re.sub(r"\.?\s*CID\s*:\s*\.?\s*$", ".", out, flags=re.IGNORECASE | re.MULTILINE)

    # CID com código: garantir espaço após o ponto ("17:30.CID: Z00" → "17:30. CID: Z00")
    out = re.sub(r"\.(\s*)CID\s*:", r". CID:", out, flags=re.IGNORECASE)

    # Intervalo de horário: "de 16:00 à 17:30" → "de 16:00 a 17:30"
    out = re.sub(
        r"(\d{1,2}:\d{2})\s*[àá]\s*(\d{1,2}:\d{2})",
        r"\1 a \2",
        out,
        flags=re.IGNORECASE,
    )

    # Espaços múltiplos e pontuação ". ." / " ,"
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\.\s*\.", ".", out)
    out = re.sub(r"\s+,", ",", out)
    out = re.sub(r"\s+\.", ".", out)
    out = out.strip()
    if out and out[-1] not in ".!?":
        # Declarações costumam terminar em ponto; não força se já houver.
        pass
    return out


def pdf_memed_parece_original(pdf_url: str | None) -> bool:
    """True se a URL aponta para PDF Memed/arquivado (não fallback LWK *_lwk.pdf)."""
    url = (pdf_url or "").strip()
    if not url:
        return False
    if "_lwk.pdf" in url.lower():
        return False
    return True
