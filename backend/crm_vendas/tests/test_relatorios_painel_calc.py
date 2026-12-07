import zipfile
from datetime import date
from io import BytesIO
from unittest.mock import patch

from django.test import SimpleTestCase
from django.utils import timezone

from crm_vendas.periodo import calcular_intervalo_datas
from crm_vendas.relatorios_painel import PainelRelatorioErro, resolver_acesso
from crm_vendas.relatorios_painel_xlsx import planilha_da_aba
from crm_vendas.relatorios_painel_calc import (
    crescimento_percentual,
    media_mensal,
    meses_considerados,
    periodo_anterior,
    periodo_incompleto,
    taxa_percentual,
    ticket_medio,
)


class RelatoriosPainelCalcTests(SimpleTestCase):
    def test_media_considera_mes_sem_movimento(self):
        inicio = date(2026, 1, 1)
        fim = date(2026, 3, 31)
        self.assertEqual(meses_considerados(inicio, fim), 3)
        self.assertEqual(media_mensal(300, 3), 100)
        self.assertFalse(periodo_incompleto(inicio, fim))

    def test_periodo_parcial_e_sem_divisao_por_zero(self):
        inicio = date(2026, 12, 1)
        fim = date(2026, 12, 7)
        self.assertTrue(periodo_incompleto(inicio, fim))
        self.assertIsNone(ticket_medio(0, 0))
        self.assertIsNone(crescimento_percentual(10, 0))
        self.assertIsNone(taxa_percentual(1, 0))
        self.assertIsNone(media_mensal(10, 0))

    def test_crescimento_e_periodo_anterior_equivalente(self):
        self.assertEqual(crescimento_percentual(150, 100), 50)
        inicio, fim = periodo_anterior(date(2026, 3, 1), date(2026, 3, 31))
        self.assertEqual((fim - inicio).days, 30)

    def test_ano_anterior_e_ultimos_12_meses(self):
        inicio, fim = calcular_intervalo_datas("ano_anterior")
        self.assertEqual(inicio.month, 1)
        self.assertEqual(inicio.day, 1)
        self.assertEqual(fim.month, 12)
        self.assertEqual(fim.day, 31)
        self.assertEqual(fim.year, inicio.year)
        doze_inicio, doze_fim = calcular_intervalo_datas("ultimos_12_meses")
        self.assertEqual(meses_considerados(doze_inicio, doze_fim), 12)
        self.assertEqual(doze_fim, timezone.now().date())
        self.assertEqual(fim.year, timezone.now().year - 1)

    def test_planilha_sem_tabela_usa_os_indicadores(self):
        conteudo = planilha_da_aba({
            "indicadores": {"total_vendas": {"valor": 10, "disponivel": True, "tipo": "dinheiro"}},
        })
        self.assertTrue(conteudo.startswith(b"PK"))
        xml = zipfile.ZipFile(BytesIO(conteudo)).read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("Total de vendas", xml)


class RelatoriosPainelAcessoTests(SimpleTestCase):
    @patch("crm_vendas.relatorios_painel.usuario_administra_crm", return_value=False)
    @patch("crm_vendas.relatorios_painel.vendedor_tem_controle_qualidade", return_value=False)
    @patch("crm_vendas.relatorios_painel.get_current_vendedor_id", return_value=5)
    def test_vendedor_nao_consulta_outro_vendedor(self, *_args):
        vendedor_id, ve_comissao = resolver_acesso(object(), "vendas", 99)
        self.assertEqual(vendedor_id, 5)
        self.assertTrue(ve_comissao)

    @patch("crm_vendas.relatorios_painel.usuario_administra_crm", return_value=False)
    @patch("crm_vendas.relatorios_painel.vendedor_tem_controle_qualidade", return_value=True)
    @patch("crm_vendas.relatorios_painel.get_current_vendedor_id", return_value=5)
    def test_nota_fiscal_continua_so_com_administrador(self, *_args):
        with self.assertRaises(PainelRelatorioErro) as ctx:
            resolver_acesso(object(), "notas_fiscais", None)
        self.assertEqual(ctx.exception.status, 403)

    @patch("crm_vendas.relatorios_painel.usuario_administra_crm", return_value=False)
    @patch("crm_vendas.relatorios_painel.vendedor_tem_controle_qualidade", return_value=True)
    @patch("crm_vendas.relatorios_painel.get_current_vendedor_id", return_value=5)
    def test_qualidade_so_ve_a_propria_comissao(self, *_args):
        outro_id, ve_outro = resolver_acesso(object(), "vendas", 99)
        propria_id, ve_propria = resolver_acesso(object(), "vendas", 5)
        loja_id, ve_loja = resolver_acesso(object(), "vendas", None)
        self.assertEqual((outro_id, ve_outro), (99, False))
        self.assertEqual((propria_id, ve_propria), (5, True))
        self.assertEqual((loja_id, ve_loja), (None, False))
