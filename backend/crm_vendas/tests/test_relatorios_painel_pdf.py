"""O PDF de cada aba do painel traz os números e os gráficos da tela."""
from io import BytesIO
from unittest.mock import patch

from django.test import SimpleTestCase
from pypdf import PdfReader

from crm_vendas.relatorios_painel_pdf import gerar_pdf_painel


def _texto(pdf: BytesIO) -> str:
    return "\n".join(pagina.extract_text() or "" for pagina in PdfReader(pdf).pages)


def _dinheiro(valor):
    return {"valor": valor, "tipo": "dinheiro", "disponivel": True}


class PainelPdfTest(SimpleTestCase):
    @patch("crm_vendas.relatorios_painel_pdf._obter_logo_loja", return_value=None)
    def test_visao_geral_traz_os_tres_graficos_e_a_comissao_da_prestadora(self, _logo):
        pdf = gerar_pdf_painel(1, {
            "aba": "visao_geral",
            "periodo": {
                "inicio": "2026-12-01",
                "fim": "2026-12-10",
                "comparacao": "Crescimento: 01/12/2026 a 10/12/2026 contra 01/11/2026 a 10/11/2026.",
            },
            "indicadores": {
                "total_vendas": _dinheiro(12509),
                "total_comissoes": _dinheiro(6000),
                "ticket_medio": _dinheiro(1137.18),
                "quantidade_vendas": {"valor": 11, "tipo": "quantidade", "disponivel": True},
                "leads": {"valor": 17, "tipo": "quantidade", "disponivel": True},
            },
            "serie": [
                {"rotulo": "01/12", "vendas": 7000},
                {"rotulo": "03/12", "vendas": 800},
                {"rotulo": "08/12", "vendas": 2500},
            ],
            "serie_comissao": [
                {"rotulo": "01/12", "comissao": 2400},
                {"rotulo": "07/12", "comissao": 1800},
                {"rotulo": "10/12", "comissao": 0},
            ],
            "por_prestadora": [
                {"nome": "ULTRASIS INFORMATICA LTDA", "valor": 12509, "comissao": 6000},
            ],
        })
        texto = _texto(pdf)
        self.assertIn("Visão geral", texto)
        self.assertIn("Evolução de vendas", texto)
        self.assertIn("Evolução de comissões", texto)
        self.assertIn("Vendas por prestadora", texto)
        self.assertIn("R$ 12.509,00", texto)
        self.assertIn("R$ 6.000,00", texto)
        self.assertNotIn("Detalhamento por Vendedor", texto)
        self.assertNotIn("R$ 1.450,00", texto)

    @patch("crm_vendas.relatorios_painel_pdf._obter_logo_loja", return_value=None)
    def test_graficos_e_comissoes_usam_os_titulos_da_aba(self, _logo):
        graficos = gerar_pdf_painel(1, {
            "aba": "graficos",
            "periodo": {"inicio": "2026-12-01", "fim": "2026-12-10"},
            "serie": [{"rotulo": "01/12", "vendas": 100}],
            "serie_comissao": [{"rotulo": "01/12", "comissao": 40}, {"rotulo": "02/12", "comissao": 10}],
            "por_prestadora": [{"nome": "ULTRASIS", "valor": 100}],
            "por_vendedor": [{"nome": "Luiz", "valor": 100, "comissao": 40}],
            "tickets": [{"rotulo": "01/12", "ticket": 50}],
            "serie_conversao": [{"rotulo": "01/12", "conversao": 20}],
            "comparacao": {"vendas_atual": 100, "vendas_anterior": 50, "comissao_atual": 40, "comissao_anterior": 10},
            "funil": [{"nome": "Ganhas", "quantidade": 2, "percentual": 50}],
        })
        texto = _texto(graficos)
        self.assertIn("Ticket médio", texto)
        self.assertIn("Vendas por vendedor", texto)
        self.assertIn("Comparação com o período anterior", texto)
        self.assertIn("Conversão das oportunidades", texto)

        comissoes = gerar_pdf_painel(1, {
            "aba": "comissoes",
            "periodo": {"inicio": "2026-12-01", "fim": "2026-12-10"},
            "indicadores": {"total_comissoes": _dinheiro(6000)},
            "serie_comissao": [{"rotulo": "01/12", "comissao": 6000}, {"rotulo": "10/12", "comissao": 0}],
            "por_prestadora": [{"nome": "ULTRASIS", "comissao": 6000}],
            "por_vendedor": [{"nome": "Luiz", "comissao": 4500}],
            "distribuicao": [{"nome": "Aguardando relatório", "valor": 6000}],
        })
        texto = _texto(comissoes)
        self.assertIn("Comissões por prestadora", texto)
        self.assertIn("Distribuição por situação", texto)
        self.assertIn("R$ 6.000,00", texto)
