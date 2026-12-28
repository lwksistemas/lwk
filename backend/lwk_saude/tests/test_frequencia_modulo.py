"""Critérios de episódio, duração pelos horários e aviso do relatório médico."""
from datetime import timedelta
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.frequencia_relatorio_service import _n, _svg_evolucao
from lwk_saude.frequencia_service import (
    AVISO_MEDICO,
    CRITERIOS_EPISODIO,
    agrupar_episodios,
    cobertura_detalhada,
    filtrar_uso_medico,
    resolver_periodo,
    serie_agrupada,
    serie_canonica,
    texto_duracao,
    texto_sintomas_episodio,
    _lado_minuto,
)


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
        chave="",
        observacao="",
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
        self.assertEqual(episodios[0]["situacao"], "interrompido_sem_dados")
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

    def test_serie_guarda_horario_original_da_captura(self):
        desde = self.base
        ate = self.base + timedelta(minutes=2)
        captura = self.base + timedelta(seconds=51)
        medicoes = [_m(captura, 0, 127, 1)]
        serie = serie_agrupada(medicoes, 1, desde, ate)
        ponto = next(p for p in serie if p["valor"] is not None)
        self.assertEqual(ponto["captura_em"], captura.isoformat())
        self.assertNotEqual(ponto["em"], ponto["captura_em"])
        self.assertEqual(ponto["valor"], 127)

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

    def test_pico_curto_no_minuto_entra_no_episodio(self):
        medicoes = serie_canonica([
            _m(self.base, 5, 118, 1, valor_min=110, valor_max=140),
            _m(self.base, 70, 80, 2, valor_min=78, valor_max=82),
        ])
        self.assertEqual(_lado_minuto(self.pessoa, medicoes[0]), "alta")
        episodios = agrupar_episodios(medicoes, self.pessoa)
        self.assertEqual(len(episodios), 1)
        self.assertEqual(episodios[0]["maximo"], 140)
        self.assertEqual(episodios[0]["media"], 118)
        self.assertIn("Não confirma alteração contínua", episodios[0]["duracao_nota"])

    def test_uso_exclusivo_nao_apaga_e_so_filtra(self):
        pessoa = SimpleNamespace(id=None, uso_exclusivo_desde=self.base + timedelta(minutes=2), fc_minima=40, fc_maxima=125)
        medicoes = [_m(self.base, 0, 70, 1), _m(self.base, 180, 72, 2)]
        filtradas = filtrar_uso_medico(pessoa, medicoes)
        self.assertEqual(len(medicoes), 2)
        self.assertEqual([m.id for m in filtradas], [2])

    def test_duracao_isolada_e_sintoma_nao_informado(self):
        self.assertEqual(texto_duracao(0, "isolada"), "Medição isolada — duração desconhecida")
        self.assertEqual(texto_sintomas_episodio([]), "Não informado")
        self.assertEqual(texto_sintomas_episodio([{"sintomas": ["sem_sintomas"], "sintomas_nomes": ["Sem sintomas"]}]), "Sem sintomas declarados")

    def test_cobertura_separa_minutos_sem_medicao_e_lacunas(self):
        desde = self.base
        ate = self.base + timedelta(minutes=100)
        lacunas = [{"minutos": 12.0}, {"minutos": 20.0}]
        info = cobertura_detalhada(desde, ate, 70, lacunas)
        self.assertEqual(info["minutos_sem_medicao"], 30)
        self.assertEqual(info["lacunas_minutos"], 32.0)
        self.assertEqual(info["maior_lacuna_min"], 20.0)
        self.assertIn("fora do pulso", info["nota"])


class RelatorioMedicoHtmlTests(SimpleTestCase):
    def test_aviso_nao_e_diagnostico(self):
        self.assertIn("não constituem laudo médico", AVISO_MEDICO)
        self.assertIn("não substituem avaliação profissional", AVISO_MEDICO)
        texto = " ".join(CRITERIOS_EPISODIO).lower()
        self.assertNotIn("fibrilação atrial diagnostic", texto)
        self.assertIn("não diagnosticam", texto)

    def test_numero_brasileiro_e_grafico_com_lacuna(self):
        self.assertEqual(_n(12.5), "12,5")
        svg = _svg_evolucao(
            [
                {"em": "2026-12-24T10:00:00-03:00", "valor": 80, "min": 78, "max": 82},
                {"em": "2026-12-24T10:05:00-03:00", "valor": None, "min": None, "max": None},
                {"em": "2026-12-24T10:20:00-03:00", "valor": 140, "min": 130, "max": 145},
            ],
            40,
            125,
        )
        self.assertIn("<svg", svg)
        self.assertIn("Períodos sem medição não são ligados", svg)
        self.assertEqual(svg.count("<polyline"), 0)
        self.assertIn("O eixo horizontal respeita a duração real", svg)
        self.assertIn("40", svg)
        self.assertIn("125", svg)
