"""Geração de PDF para prontuário clínico com timbrado da clínica.
"""
from .comparacao_fotos import ComparacaoFotosPdfError, gerar_pdf_comparacao_fotos
from .generators import (
    gerar_pdf_consulta_secao,
    gerar_pdf_documento,
    gerar_pdf_prescricao_memed,
    gerar_pdf_prontuario_completo,
    gerar_pdf_secao,
    nome_arquivo_pdf_prontuario,
)
from .header import _resolver_cabecalho, _resolver_cabecalho_relatorio

__all__ = [
    "ComparacaoFotosPdfError",
    "_resolver_cabecalho",
    "_resolver_cabecalho_relatorio",
    "gerar_pdf_comparacao_fotos",
    "gerar_pdf_consulta_secao",
    "gerar_pdf_documento",
    "gerar_pdf_prescricao_memed",
    "gerar_pdf_prontuario_completo",
    "gerar_pdf_secao",
    "nome_arquivo_pdf_prontuario",
]
