"""Canal prioritário e deduplicação de localização. Sem envio de alerta."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from lwk_saude.prioridade_service import pedido_prioritario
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

    def test_limites_independentes(self):
        self.assertEqual(DispositivoThrottle.rate, "120/hour")
        self.assertEqual(PrioridadeThrottle.rate, "120/hour")
        self.assertEqual(EventoThrottle.rate, "600/hour")
        self.assertEqual(len({DispositivoThrottle.scope, PrioridadeThrottle.scope, EventoThrottle.scope}), 3)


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
