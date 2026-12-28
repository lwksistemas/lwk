"""Validação local do canal prioritário. Não fala com produção."""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIRequestFactory

from lwk_saude.prioridade_service import pedido_prioritario
from lwk_saude.throttles import (
    BateriaCriticaThrottle,
    DispositivoThrottle,
    EventoThrottle,
    LocalizacaoEventoThrottle,
    PrioridadeThrottle,
)
from lwk_saude.views import CelularEventoView, CelularMedicoesView, CelularPrioridadeView

CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "prio-canal"}}
TOKEN = "token-relogio-teste"
LOJA = "loja-teste"


@contextmanager
def _ctx(_loja):
    yield


def _dispositivo(**pessoa_kw):
    pessoa = SimpleNamespace(
        id=1,
        fc_minima=40,
        fc_maxima=125,
        localizacao_ativa=False,
        area_estado="",
        bateria_niveis=None,
        reforco_ate=None,
        nome="TESTE",
    )
    for k, v in pessoa_kw.items():
        setattr(pessoa, k, v)
    return SimpleNamespace(id=2, tipo="relogio", pessoa=pessoa, pessoa_id=1, loja_id=1)


@override_settings(CACHES=CACHE)
class CanalPrioritarioTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.factory = APIRequestFactory()
        self.disp = _dispositivo()

    def _post(self, view, path, body, token=TOKEN, loja=LOJA):
        req = self.factory.post(
            path,
            body,
            format="json",
            HTTP_X_DISPOSITIVO_TOKEN=token,
            HTTP_X_LWK_LOJA=loja,
        )
        with patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
                patch("lwk_saude.views.contexto_da_loja", _ctx), \
                patch("lwk_saude.views.dispositivo_pelo_token", return_value=self.disp if token == TOKEN else None), \
                patch("lwk_saude.views.receber_medicoes", return_value={"recebidas": 1, "validas": 1, "novas": 1, "atualizadas": 0, "aceitas": ["frequencia_cardiaca:x"], "limites": {"versao": "abc"}}), \
                patch("lwk_saude.frequencia_service.registrar_diagnostico_fc"), \
                patch("lwk_saude.localizacao_service.receber", return_value=0), \
                patch("lwk_saude.alerta_service.agendar_verificacao"), \
                patch("lwk_saude.estado_relogio.registrar_rede"), \
                patch("lwk_saude.area_service.config_relogio", return_value={}), \
                patch("lwk_saude.area_service.pedir_se_incerta", return_value=False), \
                patch("lwk_saude.area_service.precisa_posicao", return_value=False), \
                patch("lwk_saude.localizacao_service.ultima", return_value=None), \
                patch("lwk_saude.relogio_service.registrar_evento", return_value={"ok": True}):
            return view.as_view()(req)

    def test_sem_token_recusa(self):
        resp = self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", {"medicoes": []}, token="")
        self.assertEqual(resp.status_code, 401)

    def test_token_de_outra_conta_nao_entra(self):
        resp = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
            token="token-outra-conta",
        )
        self.assertEqual(resp.status_code, 401)

    def test_fc_normal_nao_usa_canal_prioritario(self):
        resp = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80, "inicio": "2026-12-27T20:00:00Z"}]},
        )
        self.assertEqual(resp.status_code, 400)

    def test_fc_zero_nao_e_baixa(self):
        resp = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 0}]},
        )
        self.assertEqual(resp.status_code, 400)

    def test_fc_alta_e_baixa_sao_aceitas(self):
        alta = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
        )
        baixa = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 35}]},
        )
        self.assertEqual(alta.status_code, 200)
        self.assertEqual(baixa.status_code, 200)
        self.assertEqual(alta.data["novas"], 1)
        self.assertEqual(alta.data["aceitas"], ["frequencia_cardiaca:x"])

    def test_fora_da_area_com_fc_normal_nao_e_prioritario(self):
        self.disp.pessoa.localizacao_ativa = True
        self.disp.pessoa.area_estado = "fora"
        ok, motivo = pedido_prioritario(
            self.disp.pessoa,
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 86}], "localizacoes": []},
        )
        self.assertFalse(ok)
        resp = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 86}], "localizacoes": []},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("não é um evento prioritário", motivo)

    def test_bateria_critica_e_prioritaria(self):
        with patch("lwk_saude.bateria_service.niveis", return_value=[{"nome": "critica", "pct": 10}]):
            bat = self._post(
                CelularPrioridadeView,
                "/api/lwk-saude/celular/prioridade/",
                {"bateria": {"relogio": {"nivel": 8}}, "medicoes": []},
            )
        self.assertEqual(bat.status_code, 200)

    def test_canal_normal_esgotado_nao_bloqueia_prioridade_nem_queda(self):
        corpo_normal = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo_normal).status_code, 200)
        bloqueado = self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo_normal)
        self.assertEqual(bloqueado.status_code, 429)
        self.assertTrue(bloqueado.get("Retry-After"))
        prio = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
        )
        self.assertEqual(prio.status_code, 200)
        evento = self._post(CelularEventoView, "/api/lwk-saude/celular/evento/", {"tipo": "queda"})
        self.assertEqual(evento.status_code, 200)

    def test_prioridade_tem_429_e_retry_after_proprios(self):
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]}
        for _ in range(120):
            self.assertEqual(self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo).status_code, 200)
        bloqueado = self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(bloqueado.status_code, 429)
        self.assertTrue(bloqueado.get("Retry-After"))
        normal = self._post(
            CelularMedicoesView,
            "/api/lwk-saude/celular/medicoes/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]},
        )
        self.assertEqual(normal.status_code, 200)

    def test_localizacao_nao_esgota_reserva_cardiaca(self):
        self.disp.pessoa.localizacao_ativa = True
        self.disp.pessoa.area_estado = "dentro"
        area = SimpleNamespace(id=1, raio_m=100, latitude=-21.0, longitude=-48.0, avisar_retorno=True)
        corpo_area = {"medicoes": [], "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}]}
        with patch("lwk_saude.models.AreaSegura") as Area, \
                patch("lwk_saude.area_service.vigente", return_value=True), \
                patch("lwk_saude.area_service._fora_com_certeza", return_value=(500, area)), \
                patch("lwk_saude.area_service.reforco_ativo", return_value=False):
            Area.objects.filter.return_value = [area]
            for _ in range(60):
                self.assertEqual(
                    self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo_area).status_code,
                    200,
                )
            bloqueado = self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo_area)
            self.assertEqual(bloqueado.status_code, 429)
        cardiaca = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
        )
        self.assertEqual(cardiaca.status_code, 200)

    def test_bateria_nao_esgota_reserva_cardiaca(self):
        with patch("lwk_saude.bateria_service.niveis", return_value=[{"nome": "critica", "pct": 10}]):
            corpo = {"bateria": {"relogio": {"nivel": 8}}, "medicoes": []}
            for _ in range(30):
                self.assertEqual(self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo).status_code, 200)
            self.assertEqual(self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo).status_code, 429)
        cardiaca = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 35}]},
        )
        self.assertEqual(cardiaca.status_code, 200)

    def test_fc_alta_chega_a_ingestao_com_canal_normal_esgotado(self):
        corpo_normal = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo_normal).status_code, 200)
        self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo_normal).status_code, 429)
        visto = {}

        def _receber(dispositivo, itens, *args, **kwargs):
            visto["itens"] = itens
            visto["pessoa"] = dispositivo.pessoa_id
            return {"recebidas": 1, "validas": 1, "novas": 1, "atualizadas": 0, "aceitas": ["frequencia_cardiaca:sim-140"], "limites": {"versao": "abc"}}

        req = self.factory.post(
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "sim-140", "inicio": "2026-12-27T20:00:00Z"}]},
            format="json",
            HTTP_X_DISPOSITIVO_TOKEN=TOKEN,
            HTTP_X_LWK_LOJA=LOJA,
        )
        with patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
                patch("lwk_saude.views.contexto_da_loja", _ctx), \
                patch("lwk_saude.views.dispositivo_pelo_token", return_value=self.disp), \
                patch("lwk_saude.views.receber_medicoes", side_effect=_receber), \
                patch("lwk_saude.frequencia_service.registrar_diagnostico_fc"), \
                patch("lwk_saude.localizacao_service.receber", return_value=0), \
                patch("lwk_saude.alerta_service.agendar_verificacao"), \
                patch("lwk_saude.estado_relogio.registrar_rede"), \
                patch("lwk_saude.area_service.config_relogio", return_value={}), \
                patch("lwk_saude.area_service.pedir_se_incerta", return_value=False), \
                patch("lwk_saude.area_service.precisa_posicao", return_value=False), \
                patch("lwk_saude.localizacao_service.ultima", return_value=None):
            resp = CelularPrioridadeView.as_view()(req)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(visto["itens"][0]["valor"], 140)
        self.assertEqual(resp.data["aceitas"], ["frequencia_cardiaca:sim-140"])

    def test_reenvio_do_mesmo_evento_continua_aceito_no_servidor(self):
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "relogio-fc-m-1"}]}
        a = self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        b = self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)

    def test_recusa_de_prioridade_indica_rota_normal(self):
        resp = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 86}], "prioritario": True},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data.get("usar_rota"), "/api/lwk-saude/celular/medicoes/")
        normal = self._post(
            CelularMedicoesView,
            "/api/lwk-saude/celular/medicoes/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 86, "chave": "relogio-fc-m-1"}]},
        )
        self.assertEqual(normal.status_code, 200)
        self.assertEqual(normal.data["aceitas"], ["frequencia_cardiaca:x"])

    def test_lote_misto_fc_e_localizacao_usa_reserva_cardiaca(self):
        self.disp.pessoa.localizacao_ativa = True
        self.disp.pessoa.area_estado = "dentro"
        area = SimpleNamespace(id=1, raio_m=100, latitude=-21.0, longitude=-48.0, avisar_retorno=True)
        corpo_area = {"medicoes": [], "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}]}
        with patch("lwk_saude.models.AreaSegura") as Area, \
                patch("lwk_saude.area_service.vigente", return_value=True), \
                patch("lwk_saude.area_service._fora_com_certeza", return_value=(500, area)), \
                patch("lwk_saude.area_service.reforco_ativo", return_value=False):
            Area.objects.filter.return_value = [area]
            for _ in range(60):
                self.assertEqual(
                    self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo_area).status_code,
                    200,
                )
            misto = self._post(
                CelularPrioridadeView,
                "/api/lwk-saude/celular/prioridade/",
                {
                    "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}],
                    "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
                },
            )
        self.assertEqual(misto.status_code, 200)

    def test_lote_misto_bateria_e_localizacao_nao_fura_reserva_de_bateria(self):
        self.disp.pessoa.localizacao_ativa = True
        self.disp.pessoa.area_estado = "dentro"
        area = SimpleNamespace(id=1, raio_m=100, latitude=-21.0, longitude=-48.0, avisar_retorno=True)
        with patch("lwk_saude.bateria_service.niveis", return_value=[{"nome": "critica", "pct": 10}]):
            corpo_bat = {"bateria": {"relogio": {"nivel": 8}}, "medicoes": []}
            for _ in range(30):
                self.assertEqual(self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo_bat).status_code, 200)
        with patch("lwk_saude.models.AreaSegura") as Area, \
                patch("lwk_saude.area_service.vigente", return_value=True), \
                patch("lwk_saude.area_service._fora_com_certeza", return_value=(500, area)), \
                patch("lwk_saude.area_service.reforco_ativo", return_value=False), \
                patch("lwk_saude.bateria_service.niveis", return_value=[{"nome": "critica", "pct": 10}]):
            Area.objects.filter.return_value = [area]
            misto = self._post(
                CelularPrioridadeView,
                "/api/lwk-saude/celular/prioridade/",
                {
                    "bateria": {"relogio": {"nivel": 8}},
                    "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
                    "medicoes": [],
                },
            )
        self.assertEqual(misto.status_code, 429)

    def test_limites_do_servidor_prevalecem_sobre_fc_normal(self):
        self.disp.pessoa.fc_minima = 50
        self.disp.pessoa.fc_maxima = 110
        resp = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 120}]},
        )
        self.assertEqual(resp.status_code, 200)

    def test_limites_de_throttle_sao_independentes(self):
        scopes = {
            DispositivoThrottle.scope,
            PrioridadeThrottle.scope,
            EventoThrottle.scope,
            LocalizacaoEventoThrottle.scope,
            BateriaCriticaThrottle.scope,
        }
        self.assertEqual(len(scopes), 5)
        self.assertEqual(DispositivoThrottle.rate, "120/hour")
        self.assertEqual(PrioridadeThrottle.rate, "120/hour")
        self.assertEqual(EventoThrottle.rate, "600/hour")
        self.assertEqual(LocalizacaoEventoThrottle.rate, "60/hour")
        self.assertEqual(BateriaCriticaThrottle.rate, "30/hour")
