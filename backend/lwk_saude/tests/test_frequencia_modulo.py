"""Critérios de episódio, duração pelos horários e aviso do relatório médico."""
from datetime import timedelta
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.frequencia_relatorio_service import html_relatorio_fc
from lwk_saude.frequencia_service import AVISO_MEDICO, agrupar_episodios, resolver_periodo, serie_agrupada, serie_canonica


def _m(base, segundos, valor, pk, fonte="relogio", valor_min=None, valor_max=None):
    return SimpleNamespace(
        id=pk,
        momento=base + timedelta(seconds=segundos),
        valor=valor,
        fonte=fonte,
        origem="LWK Saúde (relógio)" if fonte == "relogio" else "Samsung Health",
        aparelho="relógio",
        detalhe="",
        recebido_em=base + timedelta(seconds=segundos),
        valor_min=valor_min,
        valor_max=valor_max,
    )


class PeriodoFrequenciaTests(SimpleTestCase):
    def test_hoje_e_dia_civil_e_24h_e_janela_movel(self):
        hoje = resolver_periodo({"recorte": "hoje"})
        movel = resolver_periodo({"recorte": "24h"})
        self.assertEqual(hoje["tipo"], "civil")
        self.assertEqual(movel["tipo"], "movel")
        self.assertIn("dia civil", hoje["rotulo"])
        self.assertIn("janela móvel", movel["rotulo"])
        self.assertNotEqual(hoje["desde"], movel["desde"])


class EpisodioFrequenciaTests(SimpleTestCase):
    def setUp(self):
        self.pessoa = SimpleNamespace(fc_minima=40, fc_maxima=125)
        self.base = timezone.now().replace(second=0, microsecond=0)

    def test_duracao_usa_horarios_e_nao_quantidade_de_medicoes(self):
        medicoes = [
            _m(self.base, 0, 130, 1),
            _m(self.base, 1, 140, 2),
            _m(self.base, 2, 150, 3),
            _m(self.base, 90, 120, 4),
        ]
        episodios = agrupar_episodios(medicoes, self.pessoa)
        self.assertEqual(len(episodios), 1)
        self.assertEqual(episodios[0]["quantidade"], 3)
        self.assertEqual(episodios[0]["duracao_s"], 2)
        self.assertEqual(episodios[0]["tipo"], "isolada")
        self.assertEqual(episodios[0]["situacao"], "recuperado")

    def test_lacuna_nao_conta_como_recuperacao(self):
        medicoes = [
            _m(self.base, 0, 140, 1),
            _m(self.base, 60, 142, 2),
            _m(self.base, 400, 80, 3),
        ]
        episodios = agrupar_episodios(medicoes, self.pessoa)
        self.assertEqual(episodios[0]["tipo"], "sustentada")
        self.assertEqual(episodios[0]["situacao"], "recuperado")
        medicoes_sem_volta = [
            _m(self.base, 0, 140, 1),
            _m(self.base, 60, 142, 2),
        ]
        aberto = agrupar_episodios(medicoes_sem_volta, self.pessoa)
        self.assertEqual(aberto[0]["situacao"], "sem_medicao_depois")

    def test_serie_nao_liga_periodo_sem_dados(self):
        desde = self.base
        ate = self.base + timedelta(minutes=20)
        medicoes = [_m(self.base, 0, 70, 1), _m(self.base, 15 * 60, 72, 2)]
        serie = serie_agrupada(medicoes, 5, desde, ate)
        self.assertTrue(any(p["valor"] is None for p in serie))

    def test_serie_canonica_prefere_relogio_e_mediana_samsung(self):
        medicoes = [
            _m(self.base, 5, 80, 1, fonte="health_connect"),
            _m(self.base, 20, 90, 2, fonte="health_connect"),
            _m(self.base, 40, 100, 3, fonte="health_connect"),
            _m(self.base, 50, 82, 4, fonte="relogio", valor_min=78, valor_max=88),
            _m(self.base, 70, 70, 5, fonte="health_connect"),
            _m(self.base, 80, 74, 6, fonte="health_connect"),
        ]
        canon = serie_canonica(medicoes)
        self.assertEqual(len(canon), 2)
        self.assertEqual(canon[0].fonte, "relogio")
        self.assertEqual(canon[0].valor, 82)
        self.assertEqual(canon[0].minuto_min, 78)
        self.assertEqual(canon[0].minuto_max, 88)
        self.assertEqual(canon[1].fonte, "health_connect")
        self.assertEqual(canon[1].valor, 72)
        self.assertEqual(canon[1].minuto_min, 70)
        self.assertEqual(canon[1].minuto_max, 74)


class RelatorioMedicoHtmlTests(SimpleTestCase):
    def test_aviso_nao_e_diagnostico(self):
        self.assertIn("não constituem laudo médico", AVISO_MEDICO)
        self.assertIn("não substituem avaliação profissional", AVISO_MEDICO)
