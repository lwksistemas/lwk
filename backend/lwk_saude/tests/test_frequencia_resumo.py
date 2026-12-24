"""Frequência do relógio: uma linha por minuto, guardando a batida fora da faixa."""
from datetime import timedelta
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.dispositivo_service import _resumir_fc_relogio


def _fc(inicio, valor, chave="relogio-fc-x"):
    return {"tipo": "frequencia_cardiaca", "chave": chave, "inicio": inicio, "fim": inicio, "valor": valor}


class ResumoFrequenciaTests(SimpleTestCase):
    def setUp(self):
        self.pessoa = SimpleNamespace(fc_maxima=120, fc_minima=50)
        self.minuto = timezone.now().replace(second=0, microsecond=0)

    def test_varias_batidas_no_mesmo_minuto_viram_uma(self):
        itens = [
            _fc(self.minuto, 70),
            _fc(self.minuto + timedelta(seconds=20), 72),
            _fc(self.minuto + timedelta(seconds=40), 71),
            {"tipo": "passos", "chave": "relogio-passos-hoje", "inicio": self.minuto, "valor": 100},
        ]
        saida = _resumir_fc_relogio(itens, self.pessoa)
        fc = [i for i in saida if i["tipo"] == "frequencia_cardiaca"]
        self.assertEqual(len(fc), 1)
        self.assertEqual(fc[0]["valor"], 71)
        self.assertEqual(fc[0]["valor_min"], 70)
        self.assertEqual(fc[0]["valor_max"], 72)
        self.assertTrue(fc[0]["chave"].startswith("relogio-fc-m-"))
        self.assertEqual([i for i in saida if i["tipo"] == "passos"][0]["chave"], "relogio-passos-hoje")

    def test_batida_fora_da_faixa_vence_a_mais_nova(self):
        itens = [
            _fc(self.minuto + timedelta(seconds=5), 140),
            _fc(self.minuto + timedelta(seconds=50), 80),
        ]
        saida = _resumir_fc_relogio(itens, self.pessoa)
        self.assertEqual(saida[0]["valor"], 140)
        self.assertEqual(saida[0]["valor_min"], 80)
        self.assertEqual(saida[0]["valor_max"], 140)

    def test_pressao_e_outro_tipo_nao_entram_no_resumo(self):
        item = _fc(self.minuto, 88, chave="pressao:fc")
        saida = _resumir_fc_relogio([item], self.pessoa)
        self.assertEqual(saida[0]["chave"], "pressao:fc")
