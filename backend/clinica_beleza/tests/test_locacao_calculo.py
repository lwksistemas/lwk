"""Cálculo da locação. Os números do exemplo são do contrato, não do equipamento."""

from datetime import date, time
from decimal import Decimal

from django.test import SimpleTestCase

from clinica_beleza.estoque_equipamento_service import _decimal
from clinica_beleza.locacao_calculo import calcular_data_fim, calcular_periodo_isencao, dinheiro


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

    def test_contrato_de_1700_nao_esta_fixo_no_calculo(self):
        def calcular(disparos):
            return calcular_periodo_isencao(disparos, "1700", 500, "2", "1.50")["total"]

        self.assertEqual(calcular(0), Decimal("1700.00"))
        self.assertEqual(calcular(100), Decimal("1900.00"))
        self.assertEqual(calcular(300), Decimal("2300.00"))
        self.assertEqual(calcular(499), Decimal("2698.00"))
        self.assertEqual(calcular(500), Decimal("750.00"))
        self.assertEqual(calcular(501), Decimal("751.50"))
        self.assertEqual(calcular(3500), Decimal("5250.00"))
        self.assertEqual(calcular(4000), Decimal("6000.00"))
        self.assertEqual(calcular(5000), Decimal("7500.00"))

        from types import SimpleNamespace

        from clinica_beleza.locacao_calculo import calcular_locacao

        locacao = SimpleNamespace(
            modalidade="disparo_isencao",
            periodo="diario",
            valor_fixo=Decimal("1700"),
            valor_hora=0,
            valor_utilizacao=0,
            valor_disparo=Decimal("1.50"),
            valor_disparo_abaixo=Decimal("2"),
            minimo_disparos=500,
            isencao_por_periodo=True,
        )
        self.assertEqual(calcular_locacao(locacao, quantidade=1, disparos=0)["valor_total"], Decimal("1700.00"))
        self.assertEqual(calcular_locacao(locacao, quantidade=1, disparos=5000)["valor_total"], Decimal("7500.00"))

    def test_rejeita_disparo_negativo(self):
        with self.assertRaisesMessage(ValueError, "não pode ser negativo"):
            self._calcular(-1)

    def test_rejeita_disparo_vazio_fracionado_e_leitura_menor(self):
        from clinica_beleza.locacao_equipamento_service import _disparos_informados

        with self.assertRaisesMessage(ValueError, "Informe a quantidade de disparos"):
            self._calcular("")
        with self.assertRaisesMessage(ValueError, "Informe a quantidade de disparos"):
            self._calcular(None)
        for valor in ("1,5", "1.5", 1.5, Decimal("1.5")):
            with self.assertRaisesMessage(ValueError, "número inteiro"):
                self._calcular(valor)
        with self.assertRaisesMessage(ValueError, "não pode ser menor"):
            _disparos_informados({"leitura_inicial": 1000, "leitura_final": 999})
        with self.assertRaisesMessage(ValueError, "número inteiro"):
            _disparos_informados({"leitura_inicial": "1.5", "leitura_final": "10"})
        diferenca, inicio, fim = _disparos_informados({"leitura_inicial": "1000", "leitura_final": "5000"})
        self.assertEqual((diferenca, inicio, fim), (4000, 1000, 5000))

    def test_rotulo_da_locacao_nao_muda_a_situacao_do_equipamento(self):
        from types import SimpleNamespace

        from clinica_beleza.locacao_equipamento_service import rotulo_situacao_locacao

        hoje = date(2026, 12, 8)
        self.assertEqual(
            rotulo_situacao_locacao(SimpleNamespace(situacao="em_andamento", data_inicio=date(2026, 12, 9), data_fim=date(2026, 12, 9)), hoje),
            "Locação futura",
        )
        self.assertEqual(
            rotulo_situacao_locacao(SimpleNamespace(situacao="em_andamento", data_inicio=date(2026, 12, 8), data_fim=date(2026, 12, 8)), hoje),
            "Locação em andamento",
        )
        self.assertEqual(
            rotulo_situacao_locacao(SimpleNamespace(situacao="em_andamento", data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 7)), hoje),
            "Aguardando finalização",
        )
        self.assertEqual(
            rotulo_situacao_locacao(SimpleNamespace(situacao="finalizada", data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 1)), hoje),
            "Locação finalizada",
        )

    def test_foto_do_equipamento_e_do_visor_usam_pastas_diferentes(self):
        from unittest.mock import MagicMock, patch

        from django.core.files.uploadedfile import SimpleUploadedFile

        from clinica_beleza.estoque_equipamento_service import gravar_foto_equipamento, gravar_foto_visor

        loja = MagicMock()
        equipamento = MagicMock()
        equipamento.foto = ""
        arquivo = SimpleUploadedFile("maquina.jpg", b"jpg", content_type="image/jpeg")
        with patch("core.media_storage.media_upload", return_value="https://media.exemplo/files/x/fotos/equipamentos/a.jpg") as upload:
            gravar_foto_equipamento(equipamento, arquivo, loja)
        self.assertEqual(upload.call_args.kwargs["folder"], "fotos/equipamentos")

        fechamento = MagicMock()
        fechamento.foto_visor = ""
        visor = SimpleUploadedFile("visor.png", b"png", content_type="image/png")
        with patch("core.media_storage.media_upload", return_value="https://media.exemplo/files/x/fotos/visores/b.png") as upload:
            gravar_foto_visor(fechamento, visor, loja)
        self.assertEqual(upload.call_args.kwargs["folder"], "fotos/visores")
        self.assertNotEqual(equipamento.foto, fechamento.foto_visor)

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


class PeriodoContratadoTests(SimpleTestCase):
    def test_primeiro_dia_entra_no_periodo(self):
        inicio = date(2026, 12, 9)
        self.assertEqual(calcular_data_fim(inicio, "diario", 1), date(2026, 12, 9))
        self.assertEqual(calcular_data_fim(inicio, "diario", 2), date(2026, 12, 10))
        self.assertEqual(calcular_data_fim(inicio, "diario", 3), date(2026, 12, 11))
        self.assertEqual(calcular_data_fim(inicio, "semanal", 1), date(2026, 12, 15))
        self.assertEqual(calcular_data_fim(inicio, "quinzenal", 1), date(2026, 12, 23))
        self.assertEqual(calcular_data_fim(inicio, "mensal", 1), date(2027, 1, 8))
        self.assertEqual(calcular_data_fim(inicio, "mensal", 2), date(2027, 2, 8))

    def test_hora_usa_o_horario_de_inicio(self):
        inicio = date(2026, 12, 9)
        self.assertEqual(calcular_data_fim(inicio, "por_hora", 4, time(8, 0)), date(2026, 12, 9))
        self.assertEqual(calcular_data_fim(inicio, "por_hora", 8, time(20, 0)), date(2026, 12, 10))
        self.assertIsNone(calcular_data_fim(inicio, "personalizado", 1))

    def test_valor_brasileiro(self):
        self.assertEqual(_decimal("2.000,00"), Decimal("2000.00"))
        self.assertEqual(_decimal("1,50"), Decimal("1.50"))
        self.assertEqual(_decimal("1.50"), Decimal("1.50"))
        self.assertEqual(_decimal("R$ 1.500,00"), Decimal("1500.00"))

    def test_retirada_nao_aumenta_a_quantidade_contratada(self):
        from types import SimpleNamespace

        from clinica_beleza.locacao_equipamento_service import sugerir_quantidade

        locacao = SimpleNamespace(
            quantidade=1,
            data_inicio=date(2026, 12, 9),
            previsao_devolucao=date(2026, 12, 10),
            periodo="diario",
            data_fim=date(2026, 12, 9),
            horario_inicio=None,
        )
        self.assertEqual(sugerir_quantidade(locacao), 1)
