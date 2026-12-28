"""Validação local do canal prioritário. Não fala com produção."""
import threading
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIRequestFactory

from lwk_saude.prioridade_service import pedido_prioritario
from lwk_saude.tests.isola_contingencia import IsolaContingenciaMixin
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
_POST_TRAVA = threading.Lock()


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
class CanalPrioritarioTests(IsolaContingenciaMixin, SimpleTestCase):
    def setUp(self):
        super().setUp()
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
        with _POST_TRAVA, patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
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
        self.assertEqual(bloqueado.data.get("categoria"), "normal")
        prio = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
        )
        self.assertEqual(prio.status_code, 200)
        evento = self._post(CelularEventoView, "/api/lwk-saude/celular/evento/", {"tipo": "queda"})
        self.assertEqual(evento.status_code, 200)
        baixa = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 35}]},
        )
        self.assertEqual(baixa.status_code, 200)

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
        queda = self._post(CelularEventoView, "/api/lwk-saude/celular/evento/", {"tipo": "queda"})
        self.assertEqual(queda.status_code, 200)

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

    def _post_rastreado(self, view, path, body, token=TOKEN):
        visto = {"medicoes": None, "posicoes": None}

        def _receber(dispositivo, itens, *args, **kwargs):
            visto["medicoes"] = itens
            return {
                "recebidas": len(itens or []),
                "validas": len(itens or []),
                "novas": len(itens or []),
                "atualizadas": 0,
                "aceitas": [
                    f"{i.get('tipo')}:{i.get('chave')}"
                    for i in (itens or [])
                    if isinstance(i, dict) and i.get("chave")
                ],
                "limites": {"versao": "abc"},
            }

        def _posicoes(dispositivo, itens):
            visto["posicoes"] = itens
            return len(itens or [])

        req = self.factory.post(
            path,
            body,
            format="json",
            HTTP_X_DISPOSITIVO_TOKEN=token,
            HTTP_X_LWK_LOJA=LOJA,
        )
        with _POST_TRAVA, patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
                patch("lwk_saude.views.contexto_da_loja", _ctx), \
                patch("lwk_saude.views.dispositivo_pelo_token", return_value=self.disp if token == TOKEN else None), \
                patch("lwk_saude.views.receber_medicoes", side_effect=_receber), \
                patch("lwk_saude.frequencia_service.registrar_diagnostico_fc"), \
                patch("lwk_saude.localizacao_service.receber", side_effect=_posicoes), \
                patch("lwk_saude.alerta_service.agendar_verificacao"), \
                patch("lwk_saude.estado_relogio.registrar_rede"), \
                patch("lwk_saude.area_service.config_relogio", return_value={}), \
                patch("lwk_saude.area_service.pedir_se_incerta", return_value=False), \
                patch("lwk_saude.area_service.precisa_posicao", return_value=False), \
                patch("lwk_saude.localizacao_service.ultima", return_value=None), \
                patch("lwk_saude.queda_service.posicao_recebida"), \
                patch("lwk_saude.relogio_service.registrar_evento", return_value={"ok": True}):
            return view.as_view()(req), visto

    def _esgotar_localizacao(self):
        self.disp.pessoa.localizacao_ativa = True
        self.disp.pessoa.area_estado = "dentro"
        area = SimpleNamespace(id=1, raio_m=100, latitude=-21.0, longitude=-48.0, avisar_retorno=True)
        corpo_area = {"medicoes": [], "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}]}
        patchers = [
            patch("lwk_saude.models.AreaSegura"),
            patch("lwk_saude.area_service.vigente", return_value=True),
            patch("lwk_saude.area_service._fora_com_certeza", return_value=(500, area)),
            patch("lwk_saude.area_service.reforco_ativo", return_value=False),
        ]
        mocks = [p.start() for p in patchers]
        mocks[0].objects.filter.return_value = [area]
        self.addCleanup(lambda: [p.stop() for p in patchers])
        for _ in range(60):
            self.assertEqual(
                self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo_area).status_code,
                200,
            )
        return corpo_area

    def test_lote_misto_fc_e_localizacao_usa_reserva_cardiaca(self):
        self._esgotar_localizacao()
        misto, visto = self._post_rastreado(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {
                "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}],
                "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
            },
        )
        self.assertEqual(misto.status_code, 429)
        self.assertTrue(misto.get("Retry-After"))
        self.assertEqual(visto["medicoes"][0]["valor"], 140)
        self.assertFalse(visto["posicoes"])
        self.assertEqual(misto.data.get("aceitas"), ["frequencia_cardiaca:fc-140"])
        self.assertEqual(misto.data.get("pendentes"), ["area"])

    def test_localizacao_esgotada_nao_impede_fc_baixa(self):
        self._esgotar_localizacao()
        misto, visto = self._post_rastreado(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {
                "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 35, "chave": "fc-35"}],
                "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
            },
        )
        self.assertEqual(misto.status_code, 429)
        self.assertEqual(visto["medicoes"][0]["valor"], 35)
        self.assertFalse(visto["posicoes"])

    def test_bateria_esgotada_nao_impede_fc(self):
        with patch("lwk_saude.bateria_service.niveis", return_value=[{"nome": "critica", "pct": 10}]):
            corpo_bat = {"bateria": {"relogio": {"nivel": 8}}, "medicoes": []}
            for _ in range(30):
                self.assertEqual(self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo_bat).status_code, 200)
            misto, visto = self._post_rastreado(
                CelularPrioridadeView,
                "/api/lwk-saude/celular/prioridade/",
                {
                    "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}],
                    "bateria": {"relogio": {"nivel": 8}},
                },
            )
        self.assertEqual(misto.status_code, 429)
        self.assertEqual(visto["medicoes"][0]["valor"], 140)
        self.assertIn("bateria", misto.data.get("pendentes") or [])

    def test_reserva_cardiaca_esgotada_nao_bloqueia_queda(self):
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]}
        for _ in range(120):
            self.assertEqual(self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo).status_code, 200)
        self.assertEqual(self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo).status_code, 429)
        evento = self._post(CelularEventoView, "/api/lwk-saude/celular/evento/", {"tipo": "queda"})
        self.assertEqual(evento.status_code, 200)

    def test_reenvio_parcial_confirma_o_que_ja_estava_gravado(self):
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}]}
        primeiro = self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        segundo = self._post(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(primeiro.status_code, 200)
        self.assertEqual(segundo.status_code, 200)
        self.assertEqual(segundo.data["aceitas"], ["frequencia_cardiaca:x"])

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

    def test_cota_atomica_nao_ultrapassa_com_pedidos_simultaneos(self):
        from concurrent.futures import ThreadPoolExecutor

        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        for _ in range(118):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 200)

        def _um(_n):
            return self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            codigos = list(pool.map(_um, range(8)))
        self.assertEqual(codigos.count(200), 2)
        self.assertEqual(codigos.count(429), 6)

    def test_token_diferente_nao_compartilha_cota(self):
        outro = "token-outro-aparelho"
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 200)
        self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 429)
        req = self.factory.post(
            "/api/lwk-saude/celular/medicoes/",
            corpo,
            format="json",
            HTTP_X_DISPOSITIVO_TOKEN=outro,
            HTTP_X_LWK_LOJA=LOJA,
        )
        with patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
                patch("lwk_saude.views.contexto_da_loja", _ctx), \
                patch("lwk_saude.views.dispositivo_pelo_token", return_value=self.disp), \
                patch("lwk_saude.views.receber_medicoes", return_value={"recebidas": 1, "validas": 1, "novas": 1, "atualizadas": 0, "aceitas": ["frequencia_cardiaca:x"], "limites": {"versao": "abc"}}), \
                patch("lwk_saude.frequencia_service.registrar_diagnostico_fc"), \
                patch("lwk_saude.localizacao_service.receber", return_value=0), \
                patch("lwk_saude.alerta_service.agendar_verificacao"), \
                patch("lwk_saude.estado_relogio.registrar_rede"), \
                patch("lwk_saude.area_service.config_relogio", return_value={}), \
                patch("lwk_saude.area_service.pedir_se_incerta", return_value=False), \
                patch("lwk_saude.area_service.precisa_posicao", return_value=False), \
                patch("lwk_saude.localizacao_service.ultima", return_value=None):
            resp = CelularMedicoesView.as_view()(req)
        self.assertEqual(resp.status_code, 200)

    def test_reenvio_do_lote_inteiro_enquanto_localizacao_pendente(self):
        self._esgotar_localizacao()
        corpo = {
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}],
            "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
        }
        primeiro, visto1 = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        segundo, visto2 = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(primeiro.status_code, 429)
        self.assertEqual(segundo.status_code, 429)
        self.assertEqual(visto1["medicoes"][0]["chave"], "fc-140")
        self.assertEqual(visto2["medicoes"][0]["chave"], "fc-140")
        self.assertFalse(visto1["posicoes"])
        self.assertFalse(visto2["posicoes"])

    def test_recuperacao_da_cota_confirma_o_lote(self):
        self._esgotar_localizacao()
        corpo = {
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}],
            "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
        }
        pendente, _ = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(pendente.status_code, 429)
        cache.clear()
        ainda, _ = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(ainda.status_code, 429)
        from lwk_saude import contingencia_redis as cont

        cont.reiniciar(self._cont_tmp.name)
        cache.clear()
        final, visto = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(final.status_code, 200)
        self.assertEqual(visto["medicoes"][0]["valor"], 140)
        self.assertEqual(len(visto["posicoes"] or []), 1)

    def test_registro_invalido_nao_bloqueia_a_fila(self):
        req = self.factory.post(
            "/api/lwk-saude/celular/medicoes/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 0, "chave": "fc-zero"}]},
            format="json",
            HTTP_X_DISPOSITIVO_TOKEN=TOKEN,
            HTTP_X_LWK_LOJA=LOJA,
        )
        with patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
                patch("lwk_saude.views.contexto_da_loja", _ctx), \
                patch("lwk_saude.views.dispositivo_pelo_token", return_value=self.disp), \
                patch("lwk_saude.views.receber_medicoes", return_value={
                    "recebidas": 1, "validas": 0, "novas": 0, "atualizadas": 0,
                    "aceitas": [], "rejeitadas": ["frequencia_cardiaca:fc-zero"], "limites": {"versao": "abc"},
                }), \
                patch("lwk_saude.frequencia_service.registrar_diagnostico_fc"), \
                patch("lwk_saude.localizacao_service.receber", return_value=0), \
                patch("lwk_saude.alerta_service.agendar_verificacao"), \
                patch("lwk_saude.estado_relogio.registrar_rede"), \
                patch("lwk_saude.area_service.config_relogio", return_value={}), \
                patch("lwk_saude.area_service.pedir_se_incerta", return_value=False), \
                patch("lwk_saude.area_service.precisa_posicao", return_value=False), \
                patch("lwk_saude.localizacao_service.ultima", return_value=None):
            resp = CelularMedicoesView.as_view()(req)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data.get("rejeitadas"), ["frequencia_cardiaca:fc-zero"])
        self.assertEqual(resp.data.get("aceitas"), [])

    def test_fc_nova_passa_enquanto_lote_anterior_pendente(self):
        self._esgotar_localizacao()
        pendente, _ = self._post_rastreado(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {
                "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}],
                "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
            },
        )
        self.assertEqual(pendente.status_code, 429)
        nova, visto = self._post_rastreado(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 141, "chave": "fc-141"}]},
        )
        self.assertEqual(nova.status_code, 200)
        self.assertEqual(visto["medicoes"][0]["chave"], "fc-141")

    def test_mesmo_token_compartilha_cota_no_encaminhamento(self):
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 200)
        self.assertEqual(
            self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo, token=TOKEN).status_code,
            429,
        )

    def test_retry_after_fica_dentro_da_janela(self):
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 200)
        bloqueado = self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo)
        self.assertEqual(bloqueado.status_code, 429)
        espera = int(bloqueado["Retry-After"])
        self.assertGreaterEqual(espera, 1)
        self.assertLessEqual(espera, 3600)

    def test_categorias_diferentes_nao_compartilham_contador(self):
        self._esgotar_localizacao()
        cardiaca = self._post(
            CelularPrioridadeView,
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
        )
        self.assertEqual(cardiaca.status_code, 200)

    def test_reinicio_do_cache_reabre_a_janela(self):
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 200)
        self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 429)
        cache.clear()
        # O arquivo conserva a cota: limpar só o Redis não reabre a janela.
        self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 429)
        from lwk_saude import contingencia_redis as cont

        cont.reiniciar(self._cont_tmp.name)
        cache.clear()
        self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 200)

    def test_reenvio_da_mesma_fc_nao_muda_a_chave(self):
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}]}
        a, visto_a = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        b, visto_b = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertEqual(visto_a["medicoes"][0]["chave"], visto_b["medicoes"][0]["chave"])

    def test_medicoes_fc_gravada_e_localizacao_pendente(self):
        self._esgotar_localizacao()
        misto, visto = self._post_rastreado(
            CelularMedicoesView,
            "/api/lwk-saude/celular/medicoes/",
            {
                "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}],
                "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
            },
        )
        self.assertEqual(misto.status_code, 429)
        self.assertNotEqual(misto.status_code, 400)
        self.assertNotEqual(misto.status_code, 200)
        self.assertTrue(misto.get("Retry-After"))
        self.assertEqual(visto["medicoes"][0]["valor"], 140)
        self.assertFalse(visto["posicoes"])

    def test_reinicio_durante_espera_mantem_pendente_e_depois_confirma(self):
        self._esgotar_localizacao()
        corpo = {
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}],
            "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
        }
        pendente, visto1 = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(pendente.status_code, 429)
        self.assertEqual(visto1["medicoes"][0]["chave"], "fc-140")
        depois_reboot, visto2 = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(depois_reboot.status_code, 429)
        self.assertEqual(visto2["medicoes"][0]["chave"], "fc-140")
        self.assertFalse(visto2["posicoes"])
        cache.clear()
        ainda, _ = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(ainda.status_code, 429)
        from lwk_saude import contingencia_redis as cont

        cont.reiniciar(self._cont_tmp.name)
        cache.clear()
        final, visto3 = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
        self.assertEqual(final.status_code, 200)
        self.assertEqual(len(visto3["posicoes"] or []), 1)

    def test_encaminhamento_simultaneo_relogio_e_celular(self):
        from concurrent.futures import ThreadPoolExecutor

        self._esgotar_localizacao()
        corpo = {
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"}],
            "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
        }

        def _relogio(_n):
            resp, visto = self._post_rastreado(CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/", corpo)
            return resp.status_code, visto

        def _celular(_n):
            resp, visto = self._post_rastreado(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo)
            return resp.status_code, visto

        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(_relogio, 1)
            b = pool.submit(_celular, 2)
            cod_a, visto_a = a.result()
            cod_b, visto_b = b.result()
        self.assertEqual({cod_a, cod_b}, {429})
        self.assertEqual(visto_a["medicoes"][0]["chave"], "fc-140")
        self.assertEqual(visto_b["medicoes"][0]["chave"], "fc-140")
        self.assertFalse(visto_a["posicoes"])
        self.assertFalse(visto_b["posicoes"])

    def test_invalido_junto_com_pendente_nao_vira_200(self):
        self._esgotar_localizacao()
        req = self.factory.post(
            "/api/lwk-saude/celular/prioridade/",
            {
                "medicoes": [
                    {"tipo": "frequencia_cardiaca", "valor": 140, "chave": "fc-140"},
                    {"tipo": "frequencia_cardiaca", "valor": 0, "chave": "fc-zero"},
                ],
                "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}],
            },
            format="json",
            HTTP_X_DISPOSITIVO_TOKEN=TOKEN,
            HTTP_X_LWK_LOJA=LOJA,
        )
        with patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
                patch("lwk_saude.views.contexto_da_loja", _ctx), \
                patch("lwk_saude.views.dispositivo_pelo_token", return_value=self.disp), \
                patch("lwk_saude.views.receber_medicoes", return_value={
                    "recebidas": 2, "validas": 1, "novas": 1, "atualizadas": 0,
                    "aceitas": ["frequencia_cardiaca:fc-140"],
                    "rejeitadas": ["frequencia_cardiaca:fc-zero"],
                    "limites": {"versao": "abc"},
                }), \
                patch("lwk_saude.frequencia_service.registrar_diagnostico_fc"), \
                patch("lwk_saude.localizacao_service.receber", return_value=0), \
                patch("lwk_saude.alerta_service.agendar_verificacao"), \
                patch("lwk_saude.estado_relogio.registrar_rede"), \
                patch("lwk_saude.area_service.config_relogio", return_value={}), \
                patch("lwk_saude.area_service.pedir_se_incerta", return_value=False), \
                patch("lwk_saude.area_service.precisa_posicao", return_value=False), \
                patch("lwk_saude.localizacao_service.ultima", return_value=None), \
                patch("lwk_saude.queda_service.posicao_recebida"):
            resp = CelularPrioridadeView.as_view()(req)
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.data.get("aceitas"), ["frequencia_cardiaca:fc-140"])
        self.assertEqual(resp.data.get("rejeitadas"), ["frequencia_cardiaca:fc-zero"])
        self.assertEqual(resp.data.get("pendentes"), ["area"])

    def test_reenvio_nao_abre_segundo_alerta_da_mesma_ocorrencia(self):
        from datetime import timedelta

        from django.utils import timezone

        from lwk_saude.alerta_service import INTERVALO_REPETICAO, _recente

        agora = timezone.now()
        pessoa = SimpleNamespace(id=1)
        with patch("lwk_saude.alerta_service.AlertaEnviado") as Alerta:
            Alerta.objects.filter.return_value.exists.return_value = True
            self.assertTrue(_recente(pessoa, "fc_alta", agora))
            Alerta.objects.filter.assert_called()
            kwargs = Alerta.objects.filter.call_args.kwargs
            self.assertEqual(kwargs["tipo"], "fc_alta")
            self.assertGreaterEqual(kwargs["criado_em__gte"], agora - INTERVALO_REPETICAO - timedelta(seconds=1))

    def test_inicializacao_atomica_da_chave(self):
        from concurrent.futures import ThreadPoolExecutor

        req = self.factory.post(
            "/api/lwk-saude/celular/medicoes/",
            {"medicoes": []},
            format="json",
            HTTP_X_DISPOSITIVO_TOKEN=TOKEN,
        )

        def _um(_n):
            throttle = DispositivoThrottle()
            return throttle.allow_request(req, None)

        with ThreadPoolExecutor(max_workers=8) as pool:
            aceitos = list(pool.map(_um, range(8)))
        self.assertEqual(aceitos.count(True), 8)
        self.assertEqual(aceitos.count(False), 0)
        for _ in range(112):
            self.assertTrue(DispositivoThrottle().allow_request(req, None))
        self.assertFalse(DispositivoThrottle().allow_request(req, None))

    def test_expiracao_da_janela_fixa_reabre_a_cota(self):
        import time

        throttle = DispositivoThrottle()
        throttle.num_requests = 2
        throttle.duration = 1
        req = self.factory.post(
            "/api/lwk-saude/celular/medicoes/",
            {"medicoes": []},
            format="json",
            HTTP_X_DISPOSITIVO_TOKEN=TOKEN,
        )
        self.assertTrue(throttle.allow_request(req, None))
        outro = DispositivoThrottle()
        outro.num_requests = 2
        outro.duration = 1
        self.assertTrue(outro.allow_request(req, None))
        terceiro = DispositivoThrottle()
        terceiro.num_requests = 2
        terceiro.duration = 1
        self.assertFalse(terceiro.allow_request(req, None))
        time.sleep(1.2)
        quarto = DispositivoThrottle()
        quarto.num_requests = 2
        quarto.duration = 1
        self.assertTrue(quarto.allow_request(req, None))

    def test_categorias_diferentes_simultaneas_nao_se_bloqueiam(self):
        from concurrent.futures import ThreadPoolExecutor

        self.disp.pessoa.localizacao_ativa = True
        self.disp.pessoa.area_estado = "dentro"
        area = SimpleNamespace(id=1, raio_m=100, latitude=-21.0, longitude=-48.0, avisar_retorno=True)

        def _fc(_n):
            return self._post(
                CelularPrioridadeView,
                "/api/lwk-saude/celular/prioridade/",
                {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
            ).status_code

        def _area(_n):
            return self._post(
                CelularPrioridadeView,
                "/api/lwk-saude/celular/prioridade/",
                {"medicoes": [], "localizacoes": [{"latitude": -21.1, "longitude": -48.1, "precisao_m": 10}]},
            ).status_code

        with patch("lwk_saude.models.AreaSegura") as Area, \
                patch("lwk_saude.area_service.vigente", return_value=True), \
                patch("lwk_saude.area_service._fora_com_certeza", return_value=(500, area)), \
                patch("lwk_saude.area_service.reforco_ativo", return_value=False):
            Area.objects.filter.return_value = [area]
            with ThreadPoolExecutor(max_workers=2) as pool:
                fc = pool.submit(_fc, 1)
                loc = pool.submit(_area, 2)
                self.assertEqual(fc.result(), 200)
                self.assertEqual(loc.result(), 200)
