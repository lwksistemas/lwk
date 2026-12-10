"""O PDF de prestadoras leva os números da aba e os dois gráficos."""
from io import BytesIO

from unittest.mock import patch

from django.test import SimpleTestCase
from pypdf import PdfReader

from crm_vendas.relatorios_prestadoras_pdf import gerar_pdf_prestadoras


def _texto(pdf: BytesIO) -> str:
    return "\n".join(pagina.extract_text() or "" for pagina in PdfReader(pdf).pages)


class PrestadorasPdfTest(SimpleTestCase):
    @patch("crm_vendas.relatorios_prestadoras_pdf._obter_logo_loja", return_value=None)
    def test_pdf_traz_adesao_mensal_e_os_graficos(self, _logo):
        pdf = gerar_pdf_prestadoras(1, {
            "periodo": {"inicio": "2026-01-01", "fim": "2026-12-10"},
            "indicadores": {
                "total_vendas": {"valor": 129566, "tipo": "dinheiro", "disponivel": True},
                "adesao": {"valor": 70125, "tipo": "dinheiro", "disponivel": True},
                "valor_mensal": {"valor": 30784, "tipo": "dinheiro", "disponivel": True},
                "valor_trimestral": {"valor": 1200, "tipo": "dinheiro", "disponivel": True},
                "valor_semestral": {"valor": 800, "tipo": "dinheiro", "disponivel": True},
                "valor_anual": {"valor": 22015, "tipo": "dinheiro", "disponivel": True},
                "quantidade": {"valor": 131, "tipo": "quantidade", "disponivel": True},
            },
            "por_prestadora": [
                {"nome": "ULTRASIS INFORMATICA LTDA", "valor": 116566, "comissao": 69750},
                {"nome": "FELIX REPRESENTACOES", "valor": 13000, "comissao": 3000},
            ],
            "tabela": {
                "colunas": [
                    {"chave": "prestadora", "titulo": "Prestadora"},
                    {"chave": "adesao", "titulo": "Adesão (R$)"},
                    {"chave": "valor_mensal", "titulo": "Valor mensal (R$)"},
                    {"chave": "valor_anual", "titulo": "Valor anual (R$)"},
                ],
                "linhas": [{
                    "prestadora": "ULTRASIS INFORMATICA LTDA",
                    "adesao": 70125,
                    "valor_mensal": 30784,
                    "valor_anual": 22015,
                }],
            },
        })
        self.assertTrue(pdf.getvalue().startswith(b"%PDF"))
        texto = _texto(pdf)
        self.assertIn("Prestadoras", texto)
        self.assertIn("Adesão das vendas ganhas", texto)
        self.assertIn("Valor mensal das vendas ganhas", texto)
        self.assertIn("Valor anual das vendas ganhas", texto)
        self.assertIn("Valor trimestral das vendas ganhas", texto)
        self.assertIn("Valor semestral das vendas ganhas", texto)
        self.assertIn("R$ 1.200,00", texto)
        self.assertIn("são da prestadora", texto)
        self.assertNotIn("ficam no total de vendas", texto)
        self.assertIn("R$ 22.015,00", texto)
        self.assertIn("R$ 70.125,00", texto)
        self.assertIn("R$ 30.784,00", texto)
        self.assertIn("Vendas por prestadora", texto)
        self.assertIn("Comissões por prestadora", texto)
        self.assertIn("ULTRASIS INFORMATICA LTDA", texto)
        self.assertNotIn("Detalhamento por Vendedor", texto)
