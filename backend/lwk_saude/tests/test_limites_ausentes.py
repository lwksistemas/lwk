"""Contingência limites_ausentes. Não publica e não fala com produção."""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIRequestFactory

from lwk_saude.prioridade_service import fc_fora_no_lote, limites_ausentes
from lwk_saude.tests.isola_contingencia import IsolaContingenciaMixin
from lwk_saude.throttles import DispositivoThrottle, LimitesAusentesThrottle, PrioridadeThrottle
from lwk_saude.views import CelularMedicoesView, CelularPrioridadeView

CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "limites-ausentes"}}
TOKEN = "token-relogio-teste"
LOJA = "loja-teste"


@contextmanager
def _ctx(_loja):
    yield


def _dispositivo(**kwargs):
    pessoa = SimpleNamespace(
        id=1, fc_minima=40, fc_maxima=125, spo2_minima=92, localizacao_ativa=False,
        area_estado="", bateria_niveis=None, reforco_ate=None, nome="TESTE",
        atualizado_em=None,
    )
    disp = SimpleNamespace(
        id=2, tipo="relogio", pessoa=pessoa, pessoa_id=1, loja_id=1,
        diagnostico_fc={"limites_conhecidos": False, "situacao_limites": "limites_ausentes"},
    )
    for k, v in kwargs.items():
        setattr(disp, k, v)
    return disp


@override_settings(CACHES=CACHE)
class LimitesAusentesTests(IsolaContingenciaMixin, SimpleTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.factory = APIRequestFactory()
        self.disp = _dispositivo()

    def _post(self, view, path, body):
        req = self.factory.post(
            path, body, format="json",
            HTTP_X_DISPOSITIVO_TOKEN=TOKEN, HTTP_X_LWK_LOJA=LOJA,
        )
        with patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
                patch("lwk_saude.views.contexto_da_loja", _ctx), \
                patch("lwk_saude.views.dispositivo_pelo_token", return_value=self.disp), \
                patch("lwk_saude.views.receber_medicoes", return_value={
                    "recebidas": 1, "validas": 1, "novas": 1, "atualizadas": 0,
                    "aceitas": ["frequencia_cardiaca:x"],
                    "limites": {"versao": "abc", "fc_minima": self.disp.pessoa.fc_minima, "fc_maxima": self.disp.pessoa.fc_maxima},
                }), \
                patch("lwk_saude.frequencia_service.registrar_diagnostico_fc"), \
                patch("lwk_saude.localizacao_service.receber", return_value=0), \
                patch("lwk_saude.alerta_service.agendar_verificacao"), \
                patch("lwk_saude.estado_relogio.registrar_rede"), \
                patch("lwk_saude.area_service.config_relogio", return_value={}), \
                patch("lwk_saude.area_service.pedir_se_incerta", return_value=False), \
                patch("lwk_saude.area_service.precisa_posicao", return_value=False), \
                patch("lwk_saude.localizacao_service.ultima", return_value=None):
            return view.as_view()(req)

    def _esgotar_normal(self, body):
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", body).status_code, 200)

    def test_servidor_usa_limites_reais_da_pessoa(self):
        self.disp.pessoa.fc_minima = 50
        self.disp.pessoa.fc_maxima = 110
        self.assertTrue(fc_fora_no_lote(self.disp.pessoa, {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 120}]}))
        self.assertFalse(fc_fora_no_lote(self.disp.pessoa, {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}))
        self.assertFalse(fc_fora_no_lote(self.disp.pessoa, {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 0}]}))
        self.assertTrue(fc_fora_no_lote(self.disp.pessoa, {"medicoes": [{
            "tipo": "frequencia_cardiaca", "valor": 80, "valor_min": 78, "valor_max": 140,
        }]}))
        self.assertTrue(fc_fora_no_lote(self.disp.pessoa, {"medicoes": [{
            "tipo": "frequencia_cardiaca", "valor": 80, "valor_min": 35, "valor_max": 82,
        }]}))
        self.assertFalse(fc_fora_no_lote(self.disp.pessoa, {"medicoes": [{
            "tipo": "frequencia_cardiaca", "valor": 80, "valor_min": 0, "valor_max": 0,
        }]}))

    def test_indicacao_limites_ausentes(self):
        self.assertTrue(limites_ausentes(self.disp, {"diagnostico_fc": {"limites_conhecidos": False}}))
        self.assertTrue(limites_ausentes(self.disp, {"limites_ausentes": True}))
        self.assertFalse(limites_ausentes(
            _dispositivo(diagnostico_fc={"limites_conhecidos": True}),
            {"diagnostico_fc": {"limites_conhecidos": True}},
        ))

    def test_fc_normal_com_limites_ausentes_usa_canal_normal(self):
        corpo = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}],
        }
        self._esgotar_normal(corpo)
        bloqueado = self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo)
        self.assertEqual(bloqueado.status_code, 429)
        throttle = LimitesAusentesThrottle()
        chave = throttle.get_cache_key(
            self.factory.post("/api/lwk-saude/celular/medicoes/", corpo, format="json", HTTP_X_DISPOSITIVO_TOKEN=TOKEN),
            None,
        )
        self.assertIsNone(cache.get(chave))

    def test_fc_normal_nao_esgota_contingencia_nem_bloqueia_anormal_depois(self):
        normal = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}],
        }
        self._esgotar_normal(normal)
        for _ in range(12):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", normal).status_code, 429)
        anormal = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}],
        }
        aceito = self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", anormal)
        self.assertEqual(aceito.status_code, 200)
        self.assertEqual(aceito.data["limites"]["fc_minima"], 40)
        self.assertEqual(aceito.data["limites"]["fc_maxima"], 125)

    def test_reserva_120h_cobre_a_decima_terceira_fc_anormal(self):
        normal = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        self._esgotar_normal(normal)
        anormal = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}],
        }
        for i in range(13):
            resp = self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", anormal)
            self.assertEqual(resp.status_code, 200, f"envio anormal {i + 1}")
        self.assertEqual(LimitesAusentesThrottle.rate, "120/hour")
        self.assertEqual(PrioridadeThrottle.rate, "120/hour")
        self.assertEqual(DispositivoThrottle.rate, "120/hour")

    def test_reserva_120h_bloqueia_depois_do_teto(self):
        normal = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        self._esgotar_normal(normal)
        anormal = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}],
        }
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", anormal).status_code, 200)
        bloqueado = self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", anormal)
        self.assertEqual(bloqueado.status_code, 429)
        self.assertTrue(bloqueado.get("Retry-After"))

    def test_contingencia_nao_consome_reserva_cardiaca(self):
        normal = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        self._esgotar_normal(normal)
        anormal = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 35}],
        }
        self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", anormal).status_code, 200)
        cardiaca = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
        )
        self.assertEqual(cardiaca.status_code, 200)

    def test_resposta_autenticada_devolve_limites_para_o_relogio(self):
        resp = self._post(
            CelularMedicoesView,
            "/api/lwk-saude/celular/medicoes/",
            {
                "diagnostico_fc": {"limites_conhecidos": False},
                "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}],
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["limites"]["fc_minima"], 40)
        self.assertEqual(resp.data["limites"]["versao"], "abc")

    def test_min_max_fora_do_limite_usam_a_contingencia(self):
        normal = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        self._esgotar_normal(normal)
        lote = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80, "valor_min": 78, "valor_max": 140}],
        }
        self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", lote).status_code, 200)

    def test_depois_da_sincronizacao_valida_a_contingencia_nao_permanece(self):
        from lwk_saude.dispositivo_service import limites_da_pessoa

        versao = limites_da_pessoa(self.disp.pessoa)["versao"]
        self.disp.diagnostico_fc = {
            "limites_conhecidos": True,
            "confirmacao_limites": {"versao": versao, "aplicado_em": "2026-12-27T21:00:00+00:00", "fc_minima": 40, "fc_maxima": 125},
        }
        normal = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        self._esgotar_normal(normal)
        ainda_marcado_ausente = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}],
        }
        bloqueado = self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", ainda_marcado_ausente)
        self.assertEqual(bloqueado.status_code, 429)
        self.assertFalse(limites_ausentes(self.disp, ainda_marcado_ausente))

    def test_alteracao_do_administrador_vale_mesmo_com_relogio_desconectado(self):
        self.disp.pessoa.fc_minima = 50
        self.disp.pessoa.fc_maxima = 90
        self.assertTrue(fc_fora_no_lote(self.disp.pessoa, {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 100}]}))
        self.assertFalse(fc_fora_no_lote(
            _dispositivo().pessoa,
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 100}]},
        ))
        resp = self._post(
            CelularMedicoesView,
            "/api/lwk-saude/celular/medicoes/",
            {
                "diagnostico_fc": {"limites_conhecidos": False},
                "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 100}],
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["limites"]["fc_minima"], 50)
        self.assertEqual(resp.data["limites"]["fc_maxima"], 90)

    def test_sem_token_nao_autentica(self):
        req = self.factory.post(
            "/api/lwk-saude/celular/medicoes/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
            format="json",
            HTTP_X_LWK_LOJA=LOJA,
        )
        with patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
                patch("lwk_saude.views.contexto_da_loja", _ctx), \
                patch("lwk_saude.views.dispositivo_pelo_token", return_value=None):
            resp = CelularMedicoesView.as_view()(req)
        self.assertEqual(resp.status_code, 401)
