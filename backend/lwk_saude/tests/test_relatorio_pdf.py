"""O PDF conta a semana como um app de saúde, sem a planilha de sincronização."""
from datetime import datetime, timedelta, timezone as tz
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.relatorio_service import html_relatorio


def _dia(offset, passos, fc=None, sono=None, fora=0):
    base = timezone.localtime().date() - timedelta(days=6 - offset)
    return {
        "dia": base.isoformat(),
        "passos": passos,
        "fc_min": None if fc is None else fc[0],
        "fc_media": None if fc is None else fc[1],
        "fc_max": None if fc is None else fc[2],
        "fc_fora": fora,
        "sono_min": sono,
        "spo2_media": None,
    }


class RelatorioPdfTests(SimpleTestCase):
    def _html(self):
        agora = timezone.now()
        pessoa = SimpleNamespace(nome="Pessoa Teste", fc_minima=45, fc_maxima=115)
        loja = SimpleNamespace(nome="Conta Teste")
        dias = [
            _dia(0, 1922, (77, 78, 80), 198),
            _dia(1, 5402),
            _dia(2, 2689, (59, 87, 180), fora=10),
            _dia(3, 6610, (53, 82, 155), 315, fora=4),
            _dia(4, 7844, (54, 81, 151), 423),
            _dia(5, 11825, (60, 90, 141)),
            _dia(6, 1231, (87, 92, 100), 445),
        ]
        resumo = {
            "dias": 7,
            "desde": (agora - timedelta(days=7)).isoformat(),
            "ate": agora.isoformat(),
            "ultimo_contato": agora,
            "dispositivos": [
                {"ativo": True, "tipo": "relogio", "nome": "SM-L340", "bateria_relogio": 94, "relogio_carregando": True, "bateria_celular": None},
                {"ativo": True, "tipo": "celular", "nome": "S26 Ultra", "bateria_celular": 50, "celular_carregando": False, "bateria_relogio": None},
            ],
            "tipos": [
                {"tipo": "frequencia_cardiaca", "nome": "Frequência cardíaca", "registros": 10},
                {"tipo": "spo2", "nome": "Oxigenação (SpO2)", "registros": 0},
                {"tipo": "passos", "nome": "Passos", "registros": 7},
                {"tipo": "sono", "nome": "Sono", "registros": 4},
                {"tipo": "pressao", "nome": "Pressão arterial", "registros": 1},
                {"tipo": "exercicio", "nome": "Exercício", "registros": 1},
                {"tipo": "hrv", "nome": "Variabilidade da FC (HRV)", "registros": 0},
            ],
            "por_dia": dias,
        }
        pressoes = [{"momento": datetime(2026, 12, 15, 22, 24, tzinfo=tz.utc), "valor": 110, "valor2": 70}]
        exercicios = [{"momento": datetime(2026, 12, 17, 20, 50, tzinfo=tz.utc), "valor": 54, "valor2": None}]
        return html_relatorio(loja, pessoa, resumo, quedas=[], pressoes=pressoes, exercicios=exercicios)

    def test_mostra_a_semana_e_omite_a_planilha_tecnica(self):
        html = self._html()
        self.assertIn("Passos", html)
        self.assertIn("Frequência cardíaca", html)
        self.assertIn("Sono", html)
        self.assertIn("110/70 mmHg", html)
        self.assertIn("54 min", html)
        self.assertIn("acima do limite", html)
        self.assertIn("Sem medição neste período", html)
        self.assertNotIn("Atraso até o LWK", html)
        self.assertNotIn("Intervalo típico", html)
        self.assertNotIn("sem dados", html)
        self.assertIn("Relógio SM-L340", html)
        self.assertIn("Celular S26 Ultra", html)
