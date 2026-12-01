"""Sanitização de declaração (exibição) e categoria por conselho."""
from types import SimpleNamespace
from unittest import TestCase

from clinica_beleza.documento_texto import (
    MODELO_DECLARACAO_COMPARECIMENTO,
    categoria_atendimento_profissional,
    formatar_cpf_exibicao,
    pdf_memed_parece_original,
    sanitizar_declaracao_comparecimento_exibicao,
)
from clinica_beleza.documento_service import render_template


class DocumentoTextoTests(TestCase):
    def test_categoria_coren_enfermagem(self):
        prof = SimpleNamespace(conselho="COREN")
        self.assertEqual(
            categoria_atendimento_profissional(prof),
            "atendimento de enfermagem",
        )

    def test_categoria_crm_medico(self):
        self.assertEqual(
            categoria_atendimento_profissional(SimpleNamespace(conselho="CRM")),
            "atendimento médico",
        )

    def test_sanitiza_declaracao_luiz_exemplo(self):
        bruto = (
            "- Declaração de comparecimento — Declaro para os devidos fins que o(a) "
            "paciente LUIZ HENRIQUE FELIX, portador(a) do CPF , esteve em atendimento "
            "médico no dia 13/09/2026, de 16:00 à 17:30.CID:  "
            "(CID divulgado conforme autorização prévia)"
        )
        limpo = sanitizar_declaracao_comparecimento_exibicao(
            bruto,
            cpf_paciente="222.392.558-89",
            professional=SimpleNamespace(conselho="COREN"),
        )
        self.assertIn("CPF 222.392.558-89", limpo)
        self.assertIn("atendimento de enfermagem", limpo)
        self.assertNotIn("atendimento médico", limpo.casefold())
        self.assertNotIn("CID:", limpo)
        self.assertIn("16:00 a 17:30", limpo)
        self.assertNotIn("à 17:30", limpo)

    def test_sanitiza_mantem_cid_preenchido(self):
        bruto = "Compareceu.CID: Z00.0 (CID divulgado conforme autorização prévia)"
        limpo = sanitizar_declaracao_comparecimento_exibicao(bruto)
        self.assertIn("CID: Z00.0", limpo)
        self.assertIn(". CID:", limpo)

    def test_pdf_original_vs_lwk(self):
        self.assertTrue(
            pdf_memed_parece_original(
                "https://media.lwksistemas.com.br/files/x/prescricao_123.pdf"
            )
        )
        self.assertFalse(
            pdf_memed_parece_original(
                "https://media.lwksistemas.com.br/files/x/prescricao_123_lwk.pdf"
            )
        )
        self.assertFalse(pdf_memed_parece_original(""))

    def test_modelo_novo_renderiza_placeholders(self):
        patient = SimpleNamespace(
            nome="Paciente Teste",
            cpf="22239255889",
            data_nascimento=None,
        )
        professional = SimpleNamespace(
            nome="Nayara",
            registro_profissional="356480",
            conselho="COREN",
            formatar_conselho=lambda: "COREN-SP 356480",
        )
        consulta = SimpleNamespace(procedure=None)
        texto = render_template(
            MODELO_DECLARACAO_COMPARECIMENTO,
            {
                "patient": patient,
                "professional": professional,
                "consulta": consulta,
            },
        )
        self.assertIn("Paciente Teste", texto)
        self.assertIn("222.392.558-89", texto)
        self.assertIn("atendimento de enfermagem", texto)
        self.assertNotIn("{{", texto)
        self.assertNotIn("CID", texto)

    def test_formatar_cpf(self):
        self.assertEqual(formatar_cpf_exibicao("22239255889"), "222.392.558-89")
        self.assertEqual(formatar_cpf_exibicao(""), "")
