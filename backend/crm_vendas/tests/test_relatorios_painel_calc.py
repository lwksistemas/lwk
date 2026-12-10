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
    classificar_retorno,
    crescimento_percentual,
    formatar_telefone,
    media_mensal,
    separar_adesao_mensal,
    meses_considerados,
    periodo_anterior,
    periodo_equivalente,
    periodo_incompleto,
    repartir_comissoes,
    taxa_percentual,
    texto_conversao,
    texto_intervalos,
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

    def test_periodo_incompleto_compara_o_mesmo_trecho(self):
        inicio, fim, modo = periodo_equivalente(date(2026, 12, 1), date(2026, 12, 7))
        self.assertEqual(modo, "calendario")
        self.assertEqual(inicio, date(2026, 11, 1))
        self.assertEqual(fim, date(2026, 11, 7))
        texto = texto_intervalos(date(2026, 12, 1), date(2026, 12, 7), inicio, fim, modo)
        self.assertIn("01/12/2026", texto)
        self.assertIn("07/11/2026", texto)
        meio_inicio, meio_fim, meio_modo = periodo_equivalente(date(2026, 12, 3), date(2026, 12, 7))
        self.assertEqual(meio_modo, "duracao")
        self.assertEqual((meio_fim - meio_inicio).days, 4)

    def test_conversao_separa_vendas_de_leads(self):
        self.assertEqual(texto_conversao(1, 3), "33,3% (1 de 3)")
        self.assertIsNone(texto_conversao(0, 0))

    def test_adesao_nao_entra_no_valor_mensal(self):
        partes = separar_adesao_mensal([
            (1, "unico", "1500.00"),
            (1, "mensal", "392.50"),
            (1, "anual", "800.00"),
            (1, "trimestral", "50"),
            (1, "semestral", "25"),
            (1, None, "10"),
            (2, "mensal", "100"),
        ])
        self.assertEqual(partes[1], {
            "adesao": 1510.0, "mensal": 392.5, "trimestral": 50.0, "semestral": 25.0, "anual": 800.0,
        })
        self.assertEqual(partes[2], {
            "adesao": 0.0, "mensal": 100.0, "trimestral": 0.0, "semestral": 0.0, "anual": 0.0,
        })

    def test_comissao_nao_entra_em_duas_etapas(self):
        partes = repartir_comissoes(
            {1: 100, 2: 40, 3: 60, 4: 25},
            [
                {"status": "pendente_aprovacao", "pago": False, "ids": [2, 3]},
                {"status": "pago", "pago": True, "ids": [3]},
                {"status": "nfse_emitida", "pago": False, "ids": [4]},
                {"status": "reprovado", "pago": False, "ids": [1]},
            ],
        )
        self.assertEqual(partes["geracao"], 100)
        self.assertEqual(partes["aprovacao"], 40)
        self.assertEqual(partes["pagamento"], 25)
        self.assertEqual(partes["recebida"], 60)
        self.assertEqual(sum(partes.values()), 225)

    def test_sem_retorno_comeca_no_31_dia(self):
        self.assertEqual(classificar_retorno(True, False, 30, 90), "")
        self.assertEqual(classificar_retorno(True, False, 31, 1), "sem_retorno")
        self.assertEqual(classificar_retorno(True, False, None, 10), "")
        self.assertEqual(classificar_retorno(True, False, None, 31), "sem_retorno")
        self.assertEqual(classificar_retorno(True, True, 90, 90), "")
        self.assertEqual(classificar_retorno(False, False, 90, 90), "")

    def test_telefone_brasileiro(self):
        self.assertEqual(formatar_telefone("11999998888"), "(11) 99999-8888")
        self.assertEqual(formatar_telefone("1133334444"), "(11) 3333-4444")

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
