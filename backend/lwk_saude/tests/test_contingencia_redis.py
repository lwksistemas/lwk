"""Contingência local quando o Redis das cotas não responde. Não fala com produção."""
import json
import multiprocessing
import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIRequestFactory

from lwk_saude import contingencia_redis as cont
from lwk_saude.throttles import (
    BateriaCriticaThrottle,
    DispositivoThrottle,
    EventoThrottle,
    LimitesAusentesThrottle,
    LocalizacaoEventoThrottle,
    PrioridadeThrottle,
)
from lwk_saude.views import CelularEventoView, CelularMedicoesView, CelularPrioridadeView

CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "redis-contingencia"}}
TOKEN = "token-relogio-teste"
LOJA = "loja-teste"


@contextmanager
def _ctx(_loja):
    yield


def _dispositivo():
    pessoa = SimpleNamespace(
        id=1, fc_minima=40, fc_maxima=125, spo2_minima=92, localizacao_ativa=False,
        area_estado="", bateria_niveis=None, reforco_ate=None, nome="TESTE",
        atualizado_em=None,
    )
    return SimpleNamespace(
        id=2, tipo="relogio", pessoa=pessoa, pessoa_id=1, loja_id=1,
        diagnostico_fc={"limites_conhecidos": False, "situacao_limites": "limites_ausentes"},
    )


class _CacheQuebrado:
    def add(self, *args, **kwargs):
        raise ConnectionError("redis")

    def incr(self, *args, **kwargs):
        raise ConnectionError("redis")

    def get(self, *args, **kwargs):
        raise ConnectionError("redis")

    def set(self, *args, **kwargs):
        raise ConnectionError("redis")


def _contar_remoto(args):
    pasta, chave, n = args
    os.environ["LWK_SAUDE_CONTINGENCIA_DIR"] = pasta
    aceites = 0
    agora = time.time()
    for _ in range(n):
        resultado = cont._contar_arquivo("saude_dispositivo", chave, 120, 3600, agora, 0.2)
        if resultado and resultado[0]:
            aceites += 1
    return aceites


@override_settings(CACHES=CACHE)
class ContingenciaRedisTests(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cont.reiniciar(self.tmp.name)
        cache.clear()
        self.factory = APIRequestFactory()
        self.disp = _dispositivo()
        self.patches = [
            patch.object(DispositivoThrottle, "cache", _CacheQuebrado()),
            patch.object(PrioridadeThrottle, "cache", _CacheQuebrado()),
            patch.object(EventoThrottle, "cache", _CacheQuebrado()),
            patch.object(BateriaCriticaThrottle, "cache", _CacheQuebrado()),
            patch.object(LocalizacaoEventoThrottle, "cache", _CacheQuebrado()),
            patch.object(LimitesAusentesThrottle, "cache", _CacheQuebrado()),
            patch.object(cont, "_workers_da_linha_de_comando", return_value=None),
            patch.object(cont, "_workers_em_execucao", return_value=None),
            patch.dict(os.environ, {
                "GUNICORN_WORKERS": "",
                "WEB_CONCURRENCY": "",
                "LWK_GUNICORN_WORKERS": "",
                "GUNICORN_CMD_ARGS": "",
            }),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in self.patches:
            item.stop()
        self.tmp.cleanup()

    def _req(self, token=TOKEN):
        return self.factory.post(
            "/api/lwk-saude/celular/medicoes/", {}, format="json", HTTP_X_DISPOSITIVO_TOKEN=token,
        )

    def _post(self, view, path, body):
        req = self.factory.post(
            path, body, format="json",
            HTTP_X_DISPOSITIVO_TOKEN=TOKEN, HTTP_X_LWK_LOJA=LOJA,
        )
        with patch("lwk_saude.views.loja_saude_por_slug", return_value=SimpleNamespace(id=1, database_name="x")), \
                patch("lwk_saude.views.contexto_da_loja", _ctx), \
                patch("lwk_saude.views.dispositivo_pelo_token", return_value=self.disp), \
                patch("lwk_saude.views.receber_medicoes", return_value={
                    "recebidas": 1, "validas": 1, "novas": 1, "atualizadas": 0, "aceitas": ["frequencia_cardiaca:x"],
                    "limites": {"versao": "abc", "fc_minima": 40, "fc_maxima": 125},
                }), \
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

    def test_envio_comum_nao_fica_ilimitado(self):
        corpo = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo).status_code, 200)
        bloqueado = self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", corpo)
        self.assertEqual(bloqueado.status_code, 429)
        self.assertTrue(bloqueado.get("Retry-After"))

    def test_fc_prioritaria_nao_usa_a_cota_comum(self):
        comum = {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}
        for _ in range(120):
            self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", comum)
        aceita = self._post(
            CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
        )
        self.assertEqual(aceita.status_code, 200)

    def test_queda_segue_na_propria_cota(self):
        resp = self._post(CelularEventoView, "/api/lwk-saude/celular/evento/", {"tipo": "queda"})
        self.assertIn(resp.status_code, (200, 201))

    def test_arquivo_compartilhado_nao_multiplica_o_teto(self):
        aceites = 0
        for _ in range(2):
            throttle = DispositivoThrottle()
            for _ in range(120):
                if throttle.allow_request(self._req(), None):
                    aceites += 1
        self.assertEqual(aceites, 120)

    def test_seis_processos_e_threads_respeitam_o_teto(self):
        pasta = self.tmp.name
        with multiprocessing.Pool(6) as pool:
            parciais = pool.map(_contar_remoto, [(pasta, "token-a", 40)] * 6)
        self.assertEqual(sum(parciais), 120)
        with ThreadPoolExecutor(max_workers=12) as pool:
            extras = list(pool.map(lambda _: cont._contar_arquivo("saude_dispositivo", "token-a", 120, 3600, time.time(), 0.2), range(24)))
        self.assertTrue(all(item and item[0] is False for item in extras))

    def test_reinicio_do_processo_conserva_o_arquivo(self):
        req = self._req()
        for _ in range(10):
            self.assertTrue(DispositivoThrottle().allow_request(req, None))
        cont._local = {}
        aceites = sum(1 for _ in range(120) if DispositivoThrottle().allow_request(req, None))
        self.assertEqual(aceites, 110)

    def test_arquivo_corrompido_cai_para_memoria(self):
        caminho = cont._arquivo_escopo("saude_dispositivo")
        caminho.write_text("{quebrado", encoding="utf-8")
        with patch.dict(os.environ, {"GUNICORN_WORKERS": "6"}):
            aceites = sum(1 for _ in range(30) if DispositivoThrottle().allow_request(self._req(), None))
        self.assertEqual(aceites, 20)
        self.assertGreaterEqual(cont.estado()["falhas"], 1)
        self.assertEqual(cont.estado()["controle"], "memoria")

    def test_arquivo_sem_escrita_cai_para_memoria(self):
        pasta = Path(self.tmp.name)
        pasta.chmod(0o555)
        try:
            with patch.dict(os.environ, {"GUNICORN_WORKERS": "6"}):
                aceites = sum(1 for _ in range(25) if DispositivoThrottle().allow_request(self._req(), None))
            self.assertEqual(aceites, 20)
        finally:
            pasta.chmod(0o755)

    def test_disco_cheio_cai_para_memoria(self):
        with patch.object(Path, "open", side_effect=OSError(28, "No space left on device")), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "6"}):
            aceites = sum(1 for _ in range(25) if DispositivoThrottle().allow_request(self._req(), None))
        self.assertEqual(aceites, 20)

    def test_cota_expira_e_arquivo_limpa_chave_vencida(self):
        caminho = cont._arquivo_escopo("saude_dispositivo")
        caminho.write_text(json.dumps({"velha": [time.time() - 4000, 120], "outra": [time.time() - 4000, 3]}), encoding="utf-8")
        self.assertTrue(DispositivoThrottle().allow_request(self._req(), None))
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        self.assertNotIn("velha", dados)
        self.assertNotIn("outra", dados)

    def test_isolamento_por_token_e_categoria(self):
        a = self._req("token-a")
        b = self._req("token-b")
        for _ in range(120):
            self.assertTrue(DispositivoThrottle().allow_request(a, None))
        self.assertFalse(DispositivoThrottle().allow_request(a, None))
        self.assertTrue(DispositivoThrottle().allow_request(b, None))
        self.assertTrue(PrioridadeThrottle().allow_request(a, None))
        self.assertTrue(EventoThrottle().allow_request(a, None))
        self.assertTrue(BateriaCriticaThrottle().allow_request(a, None))
        self.assertTrue(LocalizacaoEventoThrottle().allow_request(a, None))

    def test_reservas_quando_arquivo_tambem_falha(self):
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "6"}):
            comum = sum(1 for _ in range(30) if DispositivoThrottle().allow_request(self._req(), None))
            cardiaca = sum(1 for _ in range(5) if PrioridadeThrottle().allow_request(self._req(), None))
            queda = sum(1 for _ in range(5) if EventoThrottle().allow_request(self._req(), None))
            bateria = sum(1 for _ in range(5) if BateriaCriticaThrottle().allow_request(self._req(), None))
            local = sum(1 for _ in range(5) if LocalizacaoEventoThrottle().allow_request(self._req(), None))
        self.assertEqual(comum, 20)
        self.assertEqual(cardiaca, 5)
        self.assertEqual(queda, 5)
        self.assertEqual(bateria, 5)
        self.assertEqual(local, 5)
        self.assertEqual(DispositivoThrottle.rate, "120/hour")
        self.assertEqual(PrioridadeThrottle.rate, "120/hour")
        self.assertEqual(LocalizacaoEventoThrottle.rate, "60/hour")
        self.assertEqual(BateriaCriticaThrottle.rate, "30/hour")
        self.assertEqual(EventoThrottle.rate, "600/hour")

    def test_memoria_com_seis_processos_divide_todas_as_reservas(self):
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "6", "WEB_CONCURRENCY": "4"}):
            comum = sum(1 for _ in range(30) if DispositivoThrottle().allow_request(self._req("n"), None))
            cardiaca = sum(1 for _ in range(30) if PrioridadeThrottle().allow_request(self._req("c"), None))
            local = sum(1 for _ in range(20) if LocalizacaoEventoThrottle().allow_request(self._req("l"), None))
            bateria = sum(1 for _ in range(10) if BateriaCriticaThrottle().allow_request(self._req("b"), None))
            queda = sum(1 for _ in range(110) if EventoThrottle().allow_request(self._req("q"), None))
            ausentes = sum(1 for _ in range(30) if LimitesAusentesThrottle().allow_request(self._req("a"), None))
        self.assertEqual(comum, 20)
        self.assertEqual(cardiaca, 20)
        self.assertEqual(local, 10)
        self.assertEqual(bateria, 5)
        self.assertEqual(queda, 100)
        self.assertEqual(ausentes, 20)
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "6"}):
            self.assertFalse(DispositivoThrottle().allow_request(self._req("n"), None))
            self.assertFalse(PrioridadeThrottle().allow_request(self._req("c"), None))
            self.assertFalse(LocalizacaoEventoThrottle().allow_request(self._req("l"), None))
            self.assertFalse(BateriaCriticaThrottle().allow_request(self._req("b"), None))
            self.assertFalse(EventoThrottle().allow_request(self._req("q"), None))
            self.assertFalse(LimitesAusentesThrottle().allow_request(self._req("a"), None))

    def test_quantidade_de_processos_altera_a_divisao_da_memoria(self):
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "4"}):
            aceites = sum(1 for _ in range(40) if DispositivoThrottle().allow_request(self._req(), None))
            cardiaca = sum(1 for _ in range(40) if PrioridadeThrottle().allow_request(self._req("fc4"), None))
            local = sum(1 for _ in range(20) if LocalizacaoEventoThrottle().allow_request(self._req("loc4"), None))
            bateria = sum(1 for _ in range(12) if BateriaCriticaThrottle().allow_request(self._req("bat4"), None))
        self.assertEqual(aceites, 30)
        self.assertEqual(cardiaca, 30)
        self.assertEqual(local, 15)
        self.assertEqual(bateria, 7)

    def test_divisao_inteira_nao_multiplica_as_cotas(self):
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "7"}):
            comum = sum(1 for _ in range(30) if DispositivoThrottle().allow_request(self._req("n7"), None))
            bateria = sum(1 for _ in range(10) if BateriaCriticaThrottle().allow_request(self._req("b7"), None))
            cfg = cont.configuracao_processos()
            self.assertEqual(cont.cota_por_processo(120), 17)
        self.assertEqual(comum, 17)
        self.assertEqual(bateria, 4)
        self.assertEqual(cfg["cotas_memoria"]["normal"] * 7, 119)
        self.assertLessEqual(cfg["cotas_memoria"]["normal"] * 7, 120)
        self.assertLessEqual(cfg["cotas_memoria"]["bateria"] * 7, 30)

    def test_reinicio_com_outra_quantidade_recalcula_a_cota(self):
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "6"}):
            primeiros = sum(1 for _ in range(25) if DispositivoThrottle().allow_request(self._req("rst"), None))
        self.assertEqual(primeiros, 20)
        cont._local = {}
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "4"}):
            depois = sum(1 for _ in range(40) if DispositivoThrottle().allow_request(self._req("rst"), None))
        self.assertEqual(depois, 30)

    def test_arquivo_volta_depois_da_memoria(self):
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "6"}):
            for _ in range(20):
                self.assertTrue(DispositivoThrottle().allow_request(self._req(), None))
        aceites = sum(1 for _ in range(110) if DispositivoThrottle().allow_request(self._req(), None))
        self.assertEqual(aceites, 100)
        self.assertFalse(DispositivoThrottle().allow_request(self._req(), None))
        self.assertEqual(cont.estado()["controle"], "arquivo")

    def test_redis_de_volta_nao_zera_a_cota_do_arquivo(self):
        req = self._req()
        for _ in range(120):
            self.assertTrue(DispositivoThrottle().allow_request(req, None))
        for item in self.patches:
            item.stop()
        cache.clear()
        self.assertFalse(DispositivoThrottle().allow_request(req, None))
        for item in self.patches:
            item.start()

    def test_quedas_repetidas_nao_reabrem_a_cota(self):
        req = self._req()
        for _ in range(120):
            self.assertTrue(DispositivoThrottle().allow_request(req, None))
        for item in self.patches:
            item.stop()
        cache.clear()
        self.assertFalse(DispositivoThrottle().allow_request(req, None))
        for item in self.patches:
            item.start()
        self.assertFalse(DispositivoThrottle().allow_request(req, None))

    def test_limites_ausentes_com_redis_fora_usa_limites_da_pessoa(self):
        comum = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}],
        }
        for _ in range(120):
            self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", comum).status_code, 200)
        self.assertEqual(self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", comum).status_code, 429)
        anormal = {
            "diagnostico_fc": {"limites_conhecidos": False},
            "medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}],
        }
        aceito = self._post(CelularMedicoesView, "/api/lwk-saude/celular/medicoes/", anormal)
        self.assertEqual(aceito.status_code, 200)
        self.assertEqual(aceito.data["limites"]["fc_minima"], 40)
        cardiaca = self._post(
            CelularPrioridadeView, "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
        )
        self.assertEqual(cardiaca.status_code, 200)

    def test_espera_da_trava_fica_registrada(self):
        caminho = cont._arquivo_escopo("saude_dispositivo")
        caminho.write_text("{}", encoding="utf-8")
        segurou = threading.Event()
        soltou = threading.Event()

        def ocupar():
            with caminho.open("a+", encoding="utf-8") as handle:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                segurou.set()
                soltou.wait(1)
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

        thread = threading.Thread(target=ocupar)
        thread.start()
        self.assertTrue(segurou.wait(1))
        inicio = time.monotonic()
        DispositivoThrottle().allow_request(self._req(), None)
        espera = time.monotonic() - inicio
        soltou.set()
        thread.join()
        self.assertLess(espera, 1.0)
        self.assertGreaterEqual(cont.estado()["espera_trava_ms_max"], 0)

    def test_carga_desigual_nao_multiplica_o_teto(self):
        pasta = self.tmp.name
        with multiprocessing.Pool(6) as pool:
            parciais = pool.map(_contar_remoto, [
                (pasta, "token-desigual", 120),
                (pasta, "token-desigual", 0),
                (pasta, "token-desigual", 0),
                (pasta, "token-desigual", 0),
                (pasta, "token-desigual", 0),
                (pasta, "token-desigual", 0),
            ])
        self.assertEqual(sum(parciais), 120)
        self.assertEqual(parciais[0], 120)

    def test_reinicio_perde_memoria_mas_arquivo_permanece(self):
        req = self._req()
        for _ in range(8):
            self.assertTrue(DispositivoThrottle().allow_request(req, None))
        cont._local = {}
        self.assertTrue(DispositivoThrottle().allow_request(req, None))
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.dict(os.environ, {"GUNICORN_WORKERS": "6"}):
            aceites = sum(1 for _ in range(25) if DispositivoThrottle().allow_request(self._req("token-mem"), None))
            self.assertEqual(aceites, 20)
            cont._local = {}
            self.assertTrue(DispositivoThrottle().allow_request(self._req("token-mem"), None))

    def test_recriacao_do_diretorio_conserva_os_contadores(self):
        req = self._req()
        for _ in range(15):
            self.assertTrue(DispositivoThrottle().allow_request(req, None))
        pasta = self.tmp.name
        cont._local = {}
        os.environ["LWK_SAUDE_CONTINGENCIA_DIR"] = pasta
        aceites = sum(1 for _ in range(120) if DispositivoThrottle().allow_request(req, None))
        self.assertEqual(aceites, 105)

    def test_processos_efetivos_saem_do_gunicorn(self):
        with patch.dict(os.environ, {"GUNICORN_WORKERS": "", "WEB_CONCURRENCY": "4", "LWK_GUNICORN_WORKERS": "", "GUNICORN_CMD_ARGS": ""}), \
                patch.object(cont, "_workers_da_linha_de_comando", return_value=6):
            cfg = cont.configuracao_processos()
            self.assertEqual(cfg["quantidade"], 6)
            self.assertEqual(cfg["origem"], "gunicorn --workers")
            self.assertEqual(cfg["cotas_memoria"]["normal"], 20)
            self.assertEqual(cfg["cotas_memoria"]["cardiaca"], 20)
            self.assertEqual(cfg["cotas_memoria"]["localizacao"], 10)
            self.assertEqual(cfg["cotas_memoria"]["bateria"], 5)
            self.assertEqual(cfg["cotas_memoria"]["queda"], 100)
            self.assertEqual(cfg["cotas_memoria"]["limites_ausentes"], 20)
        with patch.object(cont, "_contar_arquivo", return_value=None), \
                patch.object(cont, "processos_web", return_value=4):
            aceites = sum(1 for _ in range(40) if DispositivoThrottle().allow_request(self._req("token-proc"), None))
        self.assertEqual(aceites, 30)

    def test_web_concurrency_so_vale_sem_workers_explicito(self):
        with patch.dict(os.environ, {"GUNICORN_WORKERS": "", "WEB_CONCURRENCY": "4", "LWK_GUNICORN_WORKERS": "", "GUNICORN_CMD_ARGS": ""}):
            cfg = cont.configuracao_processos()
        self.assertEqual(cfg["quantidade"], 4)
        self.assertEqual(cfg["origem"], "WEB_CONCURRENCY")

    def test_conta_workers_reais_sem_incluir_o_master(self):
        cmd = {
            1: ["runuser", "-u", "app", "--", "gunicorn", "config.wsgi", "--workers", "6"],
            17: ["gunicorn", "config.wsgi", "--workers", "6"],
            18: ["gunicorn", "config.wsgi", "--workers", "6"],
            19: ["gunicorn", "config.wsgi", "--workers", "6"],
            20: ["gunicorn", "config.wsgi", "--workers", "6"],
            21: ["gunicorn", "config.wsgi", "--workers", "6"],
            22: ["gunicorn", "config.wsgi", "--workers", "6"],
            23: ["gunicorn", "config.wsgi", "--workers", "6"],
        }
        pais = {1: 0, 17: 1, 18: 17, 19: 17, 20: 17, 21: 17, 22: 17, 23: 17}
        for item in self.patches:
            item.stop()
        try:
            with patch.object(cont, "_pids_proc", return_value=list(cmd)), \
                    patch.object(cont, "_args_de", side_effect=lambda pid: cmd.get(pid, [])), \
                    patch.object(cont, "_ppid_de", side_effect=lambda pid: pais.get(pid)):
                self.assertEqual(cont._workers_em_execucao(), 6)
        finally:
            for item in self.patches:
                item.start()

    def test_quantidade_indeterminada_usa_divisor_conservador(self):
        with patch.dict(os.environ, {"GUNICORN_WORKERS": "", "WEB_CONCURRENCY": "", "LWK_GUNICORN_WORKERS": "", "GUNICORN_CMD_ARGS": ""}):
            cfg = cont.configuracao_processos()
        self.assertFalse(cfg["determinado"])
        self.assertEqual(cfg["origem"], "indeterminado")
        self.assertEqual(cfg["quantidade"], cont.DIVISOR_CONSERVADOR)
        self.assertEqual(cfg["cotas_memoria"]["normal"], 120 // cont.DIVISOR_CONSERVADOR)
        self.assertEqual(cfg["cotas_memoria"]["bateria"], 30 // cont.DIVISOR_CONSERVADOR)

    def test_prioridade_nao_espera_a_trava_do_arquivo_comum(self):
        caminho = cont._arquivo_escopo("saude_prioridade")
        caminho.write_text("{}", encoding="utf-8")
        segurou = threading.Event()
        soltou = threading.Event()

        def ocupar():
            with caminho.open("a+", encoding="utf-8") as handle:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                segurou.set()
                soltou.wait(1)
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

        thread = threading.Thread(target=ocupar)
        thread.start()
        self.assertTrue(segurou.wait(1))
        inicio = time.monotonic()
        self.assertTrue(PrioridadeThrottle().allow_request(self._req(), None))
        espera = time.monotonic() - inicio
        soltou.set()
        thread.join()
        self.assertLess(espera, 0.3)

    def test_limites_ausentes_reserva_propria_com_redis_fora(self):
        req = self._req()
        for _ in range(120):
            self.assertTrue(LimitesAusentesThrottle().allow_request(req, None))
        self.assertFalse(LimitesAusentesThrottle().allow_request(req, None))
        self.assertTrue(PrioridadeThrottle().allow_request(req, None))
        self.assertEqual(LimitesAusentesThrottle.rate, "120/hour")
