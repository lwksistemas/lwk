"""Fluxo do alerta com Redis simulado fora. Provedor simulado. Sem disparo externo."""
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from lwk_saude import entrega_service as es
from lwk_saude import filas
from lwk_saude.tests.isola_contingencia import IsolaContingenciaMixin
from lwk_saude.throttles import EventoThrottle

CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "fluxo-alerta"}}


def _alerta(tipo="frequencia_cardiaca"):
    agora = timezone.now()
    return SimpleNamespace(
        pk=1, id=1, tipo=tipo, medido_em=agora, criado_em=agora,
        contexto={"simulacao": {"latencia_ms": {"whatsapp": 1}}},
        pessoa=SimpleNamespace(nome="TESTE", id=1), pessoa_id=1,
        mensagem="simulado", mensagem_html="",
    )


def _envio(tipo="frequencia_cardiaca"):
    e = MagicMock()
    e.id = e.pk = 7
    e.canal, e.prioritario, e.tentativas, e.estado = "whatsapp", True, 0, "aguardando"
    e.sequencia, e.historico, e.destino, e.loja_id = 0, [], "5500000000000", 19
    e.alerta = _alerta(tipo)
    e.criado_em = timezone.now()
    e.provedor_id = ""
    e.contato = None
    return e


@override_settings(CACHES=CACHE)
class FluxoAlertaContingenciaTests(IsolaContingenciaMixin, SimpleTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        filas._redis_falhou_em = 0.0
        self.addCleanup(setattr, filas, "_redis_falhou_em", 0.0)
        for nome in ("_autorizado", "_situacao_resolvida", "_restabelecimento_isolado"):
            patch.object(es, nome, return_value="").start()
        patch.object(es, "_texto_envio", return_value=("texto", "")).start()
        self.reservas = set()

        def reservar(envio, agora):
            if envio.id in self.reservas:
                return False
            self.reservas.add(envio.id)
            envio.estado, envio.tentativas = "enviando", envio.tentativas + 1
            return True

        patch.object(es, "_reservar", side_effect=reservar).start()
        self.addCleanup(patch.stopall)

    def _esperar(self, envio, estado="enviado"):
        for _ in range(50):
            if envio.estado == estado:
                return
            time.sleep(0.05)

    def test_redis_das_cotas_fora_nao_impede_classificacao(self):
        from lwk_saude.prioridade_service import pedido_prioritario

        pessoa = SimpleNamespace(fc_minima=40, fc_maxima=125, bateria_niveis=None, reforco_ate=None, localizacao_ativa=False, area_estado="")
        ok, motivo = pedido_prioritario(pessoa, {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]})
        self.assertTrue(ok)
        self.assertEqual(motivo, "fc")
        pessoa_normal = SimpleNamespace(fc_minima=40, fc_maxima=125)
        from lwk_saude.prioridade_service import fc_fora_no_lote

        self.assertFalse(fc_fora_no_lote(pessoa_normal, {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 80}]}))

    def test_redis_das_filas_fora_processa_envio_simulado(self):
        envio = _envio()
        with patch("core.task_queue.task_queue_enabled", return_value=True), \
                patch("django_q.tasks.async_task", side_effect=ConnectionError("redis")), \
                patch("core.task_queue._resolve_callable", return_value=lambda *a: es._tentar(SimpleNamespace(id=19), envio, None)), \
                patch("lwk_saude.alerta_service._enviar_whatsapp") as wa:
            self.assertFalse(filas.enfileirar("saude_alertas", "n", "lwk_saude.entrega_service.enviar_tarefa", 19, 7))
            self._esperar(envio)
        wa.assert_not_called()
        self.assertEqual(envio.estado, "enviado")
        self.assertEqual(envio.provedor_id, "SIM7")

    def test_http_200_nao_substitui_aceite_do_provedor(self):
        envio = _envio()
        envio.alerta.contexto = {}
        with patch("lwk_saude.alerta_service._enviar_whatsapp", return_value=(False, "provedor recusou")):
            es._tentar(SimpleNamespace(id=19), envio, None)
        self.assertNotEqual(envio.estado, "enviado")
        self.assertNotEqual(envio.provedor_id, "SIM1")

    def test_envio_ja_aceito_nao_reenvia(self):
        envio = _envio()
        envio.estado = "enviado"
        envio.provedor_id = "SIM1"
        with patch("lwk_saude.alerta_service._enviar_whatsapp") as wa:
            es._tentar(SimpleNamespace(id=19), envio, None)
        wa.assert_not_called()
        self.assertEqual(envio.provedor_id, "SIM1")

    def test_retorno_do_redis_volta_a_usar_a_fila(self):
        filas.marcar_falha_redis()
        filas._redis_falhou_em = 0.0
        with patch("core.task_queue.task_queue_enabled", return_value=True), \
                patch("django_q.tasks.async_task") as tarefa, \
                patch("core.task_queue._resolve_callable", return_value=lambda *a: None):
            self.assertTrue(filas.enfileirar("saude_alertas", "n", "x.y", 19, 7))
        tarefa.assert_called_once()

    def test_cotas_e_filas_fora_ainda_aceitam_queda_simulada(self):
        req = APIRequestFactory().post(
            "/api/lwk-saude/celular/evento/", {"tipo": "queda"}, format="json", HTTP_X_DISPOSITIVO_TOKEN="t",
        )
        with patch.object(EventoThrottle, "cache") as cache_quebrado:
            cache_quebrado.add.side_effect = ConnectionError("redis")
            cache_quebrado.get.side_effect = ConnectionError("redis")
            cache_quebrado.incr.side_effect = ConnectionError("redis")
            cache_quebrado.set.side_effect = ConnectionError("redis")
            self.assertTrue(EventoThrottle().allow_request(req, None))
        envio = _envio("queda")
        with patch("core.task_queue.task_queue_enabled", return_value=True), \
                patch("django_q.tasks.async_task", side_effect=ConnectionError("redis")), \
                patch("core.task_queue._resolve_callable", return_value=lambda *a: es._tentar(SimpleNamespace(id=19), envio, None)), \
                patch("lwk_saude.alerta_service._enviar_whatsapp") as wa:
            self.assertFalse(filas.enfileirar("saude_alertas", "n", "lwk_saude.entrega_service.enviar_tarefa", 19, 7))
            self._esperar(envio)
        wa.assert_not_called()
        self.assertEqual(envio.estado, "enviado")
        self.assertEqual(envio.provedor_id, "SIM7")

    def test_redis_das_cotas_fora_ainda_classifica_e_envia_simulado(self):
        req = APIRequestFactory().post(
            "/api/lwk-saude/celular/prioridade/",
            {"medicoes": [{"tipo": "frequencia_cardiaca", "valor": 140}]},
            format="json",
            HTTP_X_DISPOSITIVO_TOKEN="t",
        )
        from lwk_saude.throttles import PrioridadeThrottle

        with patch.object(PrioridadeThrottle, "cache") as cache_quebrado:
            cache_quebrado.add.side_effect = ConnectionError("redis")
            cache_quebrado.get.side_effect = ConnectionError("redis")
            cache_quebrado.incr.side_effect = ConnectionError("redis")
            cache_quebrado.set.side_effect = ConnectionError("redis")
            self.assertTrue(PrioridadeThrottle().allow_request(req, None))
        envio = _envio()
        with patch("lwk_saude.alerta_service._enviar_whatsapp") as wa:
            es._tentar(SimpleNamespace(id=19), envio, None)
        wa.assert_not_called()
        self.assertEqual(envio.estado, "enviado")
        self.assertEqual(envio.provedor_id, "SIM7")
