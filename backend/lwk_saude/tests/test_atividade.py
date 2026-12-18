"""Totais do dia vindos do relógio e do Samsung Health não se somam duas vezes."""
from datetime import timedelta
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.resumo_service import _dias, formatar_valor


class AtividadeDiariaTests(SimpleTestCase):
    def test_vale_a_maior_origem_e_formata(self):
        agora = timezone.now()
        pessoa = SimpleNamespace(
            fc_maxima=120, fc_minima=45, spo2_minima=92,
            pa_sistolica_max=None, pa_diastolica_max=None, pa_sistolica_min=None, pa_diastolica_min=None,
        )
        por_tipo = {
            "calorias": [
                {"valor": 400, "origem": "LWK Saúde (relógio)", "momento": agora, "fim": agora},
                {"valor": 900, "origem": "Samsung Health", "momento": agora, "fim": agora},
                {"valor": 500, "origem": "Samsung Health", "momento": agora, "fim": agora},
            ],
            "distancia": [
                {"valor": 3200, "origem": "LWK Saúde (relógio)", "momento": agora, "fim": agora},
            ],
        }
        dia = _dias(pessoa, por_tipo, agora - timedelta(hours=1), agora, {}, 1)[-1]
        self.assertEqual(dia["calorias"], 1400)
        self.assertEqual(dia["distancia"], 3200)
        self.assertIsNone(dia["andares"])
        self.assertEqual(formatar_valor("distancia", 3200), "3,2 km")
        self.assertEqual(formatar_valor("calorias", 1400), "1400 kcal")
        self.assertEqual(formatar_valor("andares", 2.0), "2 andares")
