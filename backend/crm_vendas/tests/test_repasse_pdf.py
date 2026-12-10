"""Leitura do demonstrativo de repasse, sem gravar beneficiário como cliente."""
from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase

from crm_vendas.catalogo_pdf import CatalogoPdfError
from crm_vendas.repasse_pdf import ler_repasse_pdf

LINHAS = [
    "Demonstrativo de Repasse",
    "Competência 11/2026 · Repasse #2993",
    "FELIX 01/11/2026 a 30/11/2026 Vendedor 24517 R$ 227,28",
    "27665 Ana Silva 043.208.311-10 17/09/2024 R$ 100,63 R$ 670,87 15,00% 11/2026 04/11/2026",
    "29603 Maria 045.301.431-39 05/07/2025 R$ 85,09 R$ 567,27 15,00% 11/2026 16/11/2026",
    "Lemes",
    "25012 Paula 036.066.831-38 22/05/2023 R$ 41,56 R$ 277,07 15,00% 10/2026 09/11/2026",
]


class RepassePdfTest(SimpleTestCase):
    @patch("crm_vendas.repasse_pdf.extrair_linhas_pdf", return_value=LINHAS)
    def test_le_o_total_e_junta_o_nome_quebrado(self, _linhas):
        lido = ler_repasse_pdf(b"%PDF")
        self.assertEqual(lido["numero"], "2993")
        self.assertEqual(lido["competencia"], "11/2026")
        self.assertEqual(lido["valor"], Decimal("227.28"))
        self.assertEqual(len(lido["beneficiarios"]), 3)
        self.assertEqual(lido["beneficiarios"][1]["nome"], "Maria Lemes")
        self.assertEqual(lido["beneficiarios"][2]["competencia"], "10/2026")
        self.assertIn("Repasse 2993", lido["descricao"])
        self.assertEqual(lido["aviso"], "")

    @patch("crm_vendas.repasse_pdf.extrair_linhas_pdf", return_value=["Tabela comercial", "R$ 10,00"])
    def test_recusa_pdf_que_nao_e_repasse(self, _linhas):
        with self.assertRaises(CatalogoPdfError):
            ler_repasse_pdf(b"%PDF")
