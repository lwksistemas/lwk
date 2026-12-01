"""Snapshot do PDF de atendimento: notas + refs Memed sem embutir PDF assinado."""
from types import SimpleNamespace
from unittest import TestCase

from clinica_beleza.prontuario_pdf.elements import (
    _build_atendimento_elements,
    _build_atendimento_fotos_ref_elements,
    _build_atendimento_memed_refs_elements,
)
from clinica_beleza.prontuario_pdf.styles import _get_styles


class AtendimentoPdfSnapshotTests(TestCase):
    def setUp(self):
        self.styles = _get_styles()

    def test_notas_vazias_ainda_tem_titulo(self):
        consulta = SimpleNamespace(observacoes_gerais="", protocolo_notas="")
        els = _build_atendimento_elements(consulta, self.styles)
        textos = [getattr(e, "text", "") for e in els if hasattr(e, "text")]
        self.assertTrue(any("Notas do atendimento" in t for t in textos))
        self.assertTrue(any("Nenhuma anotação" in t for t in textos))

    def test_memed_refs_nao_incluem_aviso_de_assinatura_local(self):
        presc = SimpleNamespace(
            itens=[{"tipo": "medicamento", "nome": "Dipirona"}],
            resumo="- Dipirona 500mg",
            created_at=None,
        )
        els = _build_atendimento_memed_refs_elements([presc], self.styles)
        textos = " ".join(getattr(e, "text", "") for e in els if hasattr(e, "text"))
        self.assertIn("Documentos Memed", textos)
        self.assertIn("Receituário", textos)
        self.assertIn("Visualizar/Baixar", textos)
        self.assertNotIn("não foi assinado eletronicamente", textos.lower())

    def test_fotos_contagem(self):
        els = _build_atendimento_fotos_ref_elements(2, self.styles)
        textos = " ".join(getattr(e, "text", "") for e in els if hasattr(e, "text"))
        self.assertIn("2 fotografias", textos)
