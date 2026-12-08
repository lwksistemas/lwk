"""Cálculo da locação. Os números do exemplo são do contrato, não do equipamento."""

from decimal import Decimal

from django.test import SimpleTestCase

from clinica_beleza.locacao_calculo import calcular_periodo_isencao, dinheiro


class CalculoIsencaoTests(SimpleTestCase):
    def _calcular(self, disparos):
        return calcular_periodo_isencao(disparos, "2000", 500, "2", "1.50")

    def test_zero_cobra_a_diaria(self):
        resultado = self._calcular(0)
        self.assertEqual(resultado["total"], Decimal("2000.00"))
        self.assertFalse(resultado["isenta"])

    def test_abaixo_do_minimo_soma_diaria_e_disparos(self):
        self.assertEqual(self._calcular(100)["total"], Decimal("2200.00"))
        self.assertEqual(self._calcular(300)["total"], Decimal("2600.00"))
        self.assertEqual(self._calcular(499)["total"], Decimal("2998.00"))

    def test_no_minimo_isenta_a_diaria(self):
        resultado = self._calcular(500)
        self.assertTrue(resultado["isenta"])
        self.assertEqual(resultado["valor_periodo"], Decimal("0.00"))
        self.assertEqual(resultado["total"], Decimal("750.00"))

    def test_acima_do_minimo_cobra_todos_pelo_valor_menor(self):
        self.assertEqual(self._calcular(501)["total"], Decimal("751.50"))
        self.assertEqual(self._calcular(850)["total"], Decimal("1275.00"))
        self.assertEqual(self._calcular(1000)["total"], Decimal("1500.00"))
        self.assertEqual(self._calcular(2000)["total"], Decimal("3000.00"))

    def test_rejeita_disparo_negativo(self):
        with self.assertRaisesMessage(ValueError, "não pode ser negativo"):
            self._calcular(-1)

    def test_valor_fixo_multiplica_a_quantidade(self):
        from types import SimpleNamespace

        from clinica_beleza.locacao_calculo import calcular_locacao

        locacao = SimpleNamespace(
            modalidade="valor_fixo",
            periodo="diario",
            valor_fixo=Decimal("800"),
            valor_hora=0,
            valor_utilizacao=0,
            valor_disparo=0,
            valor_disparo_abaixo=0,
            minimo_disparos=0,
            isencao_por_periodo=True,
        )
        resultado = calcular_locacao(locacao, quantidade=2)
        self.assertEqual(resultado["valor_total"], Decimal("1600.00"))

    def test_duas_diarias_nao_juntam_os_disparos(self):
        from types import SimpleNamespace

        from clinica_beleza.locacao_calculo import calcular_locacao

        locacao = SimpleNamespace(
            modalidade="disparo_isencao",
            periodo="diario",
            valor_fixo=Decimal("2000"),
            valor_hora=0,
            valor_utilizacao=0,
            valor_disparo=Decimal("1.50"),
            valor_disparo_abaixo=Decimal("2"),
            minimo_disparos=500,
            isencao_por_periodo=True,
        )
        resultado = calcular_locacao(locacao, quantidade=2, dias=[{"disparos": 100}, {"disparos": 600}])
        self.assertEqual(resultado["valor_total"], dinheiro(Decimal("2200") + Decimal("900")))
        self.assertEqual(len(resultado["periodos"]), 2)
