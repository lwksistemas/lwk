"""Canal prioritário e deduplicação de localização. Sem envio de alerta."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from lwk_saude.dispositivo_service import _aceitas_persistidas
from lwk_saude.prioridade_service import categorias_prioritarias, pedido_prioritario
from lwk_saude.throttles import DispositivoThrottle, EventoThrottle, PrioridadeThrottle


def _pessoa(**kwargs):
    base = dict(fc_minima=40, fc_maxima=125, localizacao_ativa=False, area_estado="", bateria_niveis=None, bateria_minima=20)
    base.update(kwargs)
    return SimpleNamespace(**base)


class PrioridadeValidacaoTests(SimpleTestCase):
    def test_fc_alta_e_prioritaria(self):
        ok, motivo = pedido_prioritario(_pessoa(), {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]})
        self.assertTrue(ok)
        self.assertEqual(motivo, "fc")

    def test_fc_normal_nao_e_prioritaria(self):
        ok, motivo = pedido_prioritario(_pessoa(), {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]})
        self.assertFalse(ok)
        self.assertIn("não é um evento prioritário", motivo)

    def test_zero_nao_conta_como_fc_baixa(self):
        ok, _ = pedido_prioritario(_pessoa(), {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 0}]})
        self.assertFalse(ok)

    def test_bateria_critica_e_prioritaria(self):
        with patch("lwk_saude.bateria_service.niveis", return_value=[{"nome": "critica", "pct": 10}]):
            ok, motivo = pedido_prioritario(_pessoa(), {"bateria": {"relogio": {"nivel": 9}}})
        self.assertTrue(ok)
        self.assertEqual(motivo, "bateria")

    def test_economia_de_energia_nao_e_prioritaria(self):
        ok, _ = pedido_prioritario(
            _pessoa(),
            {
                "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 86}],
                "bateria": {"relogio": {"nivel": 80, "economia": True}},
            },
        )
        self.assertFalse(ok)

    def test_fora_da_area_sem_posicao_nao_e_prioritario(self):
        ok, _ = pedido_prioritario(
            _pessoa(localizacao_ativa=True, area_estado="fora"),
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 86}]},
        )
        self.assertFalse(ok)

    def test_permanecer_fora_com_fc_normal_nao_e_prioritario(self):
        area = SimpleNamespace(id=1, raio_m=100, latitude=-21.0, longitude=-48.0, avisar_retorno=True)
        with patch("lwk_saude.models.AreaSegura") as Area, \
                patch("lwk_saude.area_service.vigente", return_value=True), \
                patch("lwk_saude.area_service._fora_com_certeza", return_value=(500, area)), \
                patch("lwk_saude.area_service.reforco_ativo", return_value=False):
            Area.objects.filter.return_value = [area]
            ok, _ = pedido_prioritario(
                _pessoa(localizacao_ativa=True, area_estado="fora"),
                {
                    "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 86}],
                    "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
                },
            )
        self.assertFalse(ok)

    def test_nova_saida_e_prioritaria(self):
        area = SimpleNamespace(id=1, raio_m=100, latitude=-21.0, longitude=-48.0, avisar_retorno=True)
        with patch("lwk_saude.models.AreaSegura") as Area, \
                patch("lwk_saude.area_service.vigente", return_value=True), \
                patch("lwk_saude.area_service._fora_com_certeza", return_value=(500, area)), \
                patch("lwk_saude.area_service.reforco_ativo", return_value=False):
            Area.objects.filter.return_value = [area]
            ok, motivo = pedido_prioritario(
                _pessoa(localizacao_ativa=True, area_estado="dentro"),
                {"localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}]},
            )
        self.assertTrue(ok)
        self.assertEqual(motivo, "area")

    def test_fc_normal_nao_entra_nas_categorias(self):
        cats = categorias_prioritarias(
            _pessoa(),
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 86}], "prioritario": True},
        )
        self.assertEqual(cats, [])

    def test_limites_independentes(self):
        self.assertEqual(DispositivoThrottle.rate, "120/hour")
        self.assertEqual(PrioridadeThrottle.rate, "120/hour")
        self.assertEqual(EventoThrottle.rate, "600/hour")
        self.assertEqual(len({DispositivoThrottle.scope, PrioridadeThrottle.scope, EventoThrottle.scope}), 3)


class AceitasPersistidasTests(SimpleTestCase):
    def test_registro_ja_existente_volta_como_aceito(self):
        pessoa = SimpleNamespace(id=1)
        gravada = SimpleNamespace(tipo="frequencia_cardiaca", chave="relogio-fc-m-1")
        campos = {"tipo": "frequencia_cardiaca", "chave": "relogio-fc-m-1", "inicio": None}
        with patch("lwk_saude.dispositivo_service.Medicao") as Med:
            Med.objects.filter.return_value = [gravada]
            aceitas = _aceitas_persistidas(pessoa, [campos], [campos])
        self.assertEqual(aceitas, ["frequencia_cardiaca:relogio-fc-m-1"])

    def test_confirma_chave_do_relogio_e_chave_consolidada_do_servidor(self):
        from datetime import datetime, timezone as tz

        pessoa = SimpleNamespace(id=1)
        inicio = datetime(2026, 12, 28, 3, 17, 49, tzinfo=tz.utc)
        gravada = SimpleNamespace(tipo="frequencia_cardiaca", chave="relogio-fc-m-1798427820")
        campos = {"tipo": "frequencia_cardiaca", "chave": "relogio-fc-m-29973797", "inicio": inicio}
        with patch("lwk_saude.dispositivo_service.Medicao") as Med:
            Med.objects.filter.return_value = [gravada]
            aceitas = _aceitas_persistidas(pessoa, [campos], [campos])
        self.assertIn("frequencia_cardiaca:relogio-fc-m-29973797", aceitas)
        self.assertIn("frequencia_cardiaca:relogio-fc-m-1798427820", aceitas)

    def test_chave_ainda_nao_gravada_nao_e_confirmada(self):
        pessoa = SimpleNamespace(id=1)
        campos = {"tipo": "frequencia_cardiaca", "chave": "relogio-fc-m-2", "inicio": None}
        with patch("lwk_saude.dispositivo_service.Medicao") as Med:
            Med.objects.filter.return_value = []
            aceitas = _aceitas_persistidas(pessoa, [campos], [campos])
        self.assertEqual(aceitas, [])

    def test_confirma_a_revisao_enviada_sem_trocar_a_chave_antiga(self):
        pessoa = SimpleNamespace(id=1)
        gravada = SimpleNamespace(tipo="passos", chave="relogio-passos-2026-12-28")
        campos = {"tipo": "passos", "chave": "relogio-passos-2026-12-28", "inicio": None, "revisao": "d|18|400"}
        with patch("lwk_saude.dispositivo_service.Medicao") as Med:
            Med.objects.filter.return_value = [gravada]
            aceitas = _aceitas_persistidas(pessoa, [campos], [campos])
        self.assertIn("passos:relogio-passos-2026-12-28", aceitas)
        self.assertIn("passos:relogio-passos-2026-12-28#d|18|400", aceitas)

    def test_total_antigo_nao_substitui_o_mais_novo(self):
        from datetime import datetime, timezone as tz
        from lwk_saude.dispositivo_service import _total_mais_novo

        atual = SimpleNamespace(
            gravado_no_hc=datetime(2026, 12, 28, 18, 0, tzinfo=tz.utc),
            fim=datetime(2026, 12, 28, 18, 0, tzinfo=tz.utc),
        )
        antigo = {"gravado_no_hc": datetime(2026, 12, 28, 10, 0, tzinfo=tz.utc), "fim": datetime(2026, 12, 28, 10, 0, tzinfo=tz.utc)}
        novo = {"gravado_no_hc": datetime(2026, 12, 28, 19, 0, tzinfo=tz.utc), "fim": datetime(2026, 12, 28, 19, 0, tzinfo=tz.utc)}
        self.assertFalse(_total_mais_novo(atual, antigo))
        self.assertTrue(_total_mais_novo(atual, novo))
        self.assertFalse(_total_mais_novo(atual, {"gravado_no_hc": atual.gravado_no_hc, "fim": atual.fim}))

    def test_reenvio_com_rota_nao_depende_de_variavel_rota(self):
        import inspect
        from lwk_saude.dispositivo_service import _gravar_medicoes

        from lwk_saude.dispositivo_service import _com_rota

        fonte = inspect.getsource(_gravar_medicoes)
        self.assertNotIn("elif rota ", fonte)
        self.assertIn("rota_ultima", fonte)
        self.assertIn("rota_envio=", inspect.getsource(_com_rota))


class LocalizacaoDedupTests(SimpleTestCase):
    def test_mesma_posicao_nao_grava_de_novo(self):
        from datetime import datetime, timezone as tz

        from lwk_saude.localizacao_service import receber

        momento = datetime(2026, 12, 27, 13, 56, 6, 915000, tzinfo=tz.utc)
        pessoa = SimpleNamespace(localizacao_ativa=True, pk=1)
        dispositivo = SimpleNamespace(pessoa=pessoa, id=2, loja_id=19)
        existente = MagicMock()
        existente.exists.return_value = True
        with patch("lwk_saude.localizacao_service.Localizacao") as Loc:
            Loc.objects.filter.return_value = existente
            n = receber(dispositivo, [{"latitude": -21.35, "longitude": -48.08, "em": momento.isoformat(), "precisao_m": 15}])
        self.assertEqual(n, 0)
        Loc.objects.bulk_create.assert_not_called()

    def test_observacao_guarda_so_o_que_o_relogio_informou(self):
        from lwk_saude.dispositivo_service import _observacao_fc

        texto = _observacao_fc({
            "inicio_min": "2026-12-27T18:28:10Z",
            "qualidade_min": "ACCURACY_HIGH",
            "amostras_validas": 42,
            "origem": "LWK Saúde (relógio)",
        })
        self.assertIn("inicio_min=2026-12-27T18:28:10Z", texto)
        self.assertIn("amostras_validas=42", texto)
        self.assertNotIn("inicio_max=", texto)
