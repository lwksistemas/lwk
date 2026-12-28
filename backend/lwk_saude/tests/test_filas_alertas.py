"""Filas próprias dos alertas: roteamento, envio em paralelo, sem duplicar e estratégia de nova tentativa."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import requests
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from lwk_saude import entrega_service as es
from lwk_saude import filas

CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "filas-alertas"}}


def _alerta(tipo="queda"):
    agora = timezone.now()
    return SimpleNamespace(pk=1, id=1, tipo=tipo, medido_em=agora, criado_em=agora, contexto={}, pessoa=SimpleNamespace(nome="X"), mensagem="🚨 *T*\nx", mensagem_html="")


def _envio(pk, canal="whatsapp", prioritario=True, tipo="queda", tentativas=0):
    e = MagicMock()
    e.id = e.pk = pk
    e.canal, e.prioritario, e.tentativas, e.estado = canal, prioritario, tentativas, "aguardando"
    e.sequencia, e.historico, e.destino, e.loja_id = 0, [], "5516999990000", 19
    e.alerta = _alerta(tipo)
    e.criado_em = timezone.now()
    return e


class RoteamentoTests(SimpleTestCase):
    def test_prioritario_tem_filas_proprias_por_canal(self):
        self.assertEqual(es.fila_do_envio(_envio(1, "whatsapp")), filas.FILA_SAUDE_ALERTAS)
        self.assertEqual(es.fila_do_envio(_envio(2, "email")), filas.FILA_SAUDE_ALERTAS_EMAIL)

    def test_tecnico_vai_para_a_fila_tecnica(self):
        self.assertEqual(es.fila_do_envio(_envio(1, prioritario=False, tipo="bateria_relogio")), filas.FILA_SAUDE_TECNICO)

    def test_comum_vai_para_a_fila_do_canal(self):
        self.assertEqual(es.fila_do_envio(_envio(1, "whatsapp", False, "comunicacao_ok")), filas.FILA_SAUDE_WHATSAPP)
        self.assertEqual(es.fila_do_envio(_envio(2, "email", False, "teste")), filas.FILA_SAUDE_EMAIL)


@override_settings(CACHES=CACHE)
class DespacharTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        filas._redis_falhou_em = 0.0
        self.loja = SimpleNamespace(id=19)

    def test_um_por_envio_em_paralelo_e_sem_duplicar(self):
        alerta = _alerta()
        envios = [_envio(1, "whatsapp"), _envio(2, "email"), _envio(3, "whatsapp")]
        with patch("core.task_queue.task_queue_enabled", return_value=True), \
                patch.object(filas, "enfileirar", return_value=True) as enf:
            self.assertEqual(es.despachar(self.loja, alerta, envios), 3)
            # Rodada de recuperação logo depois: já estão na fila, não enfileira de novo.
            self.assertEqual(es.despachar(self.loja, alerta, envios), 0)
        self.assertEqual(enf.call_count, 3)
        self.assertEqual([c.args[0] for c in enf.call_args_list], [filas.FILA_SAUDE_ALERTAS, filas.FILA_SAUDE_ALERTAS_EMAIL, filas.FILA_SAUDE_ALERTAS])
        self.assertEqual([c.args[4] for c in enf.call_args_list], [1, 2, 3])

    def test_sem_fila_envia_na_hora(self):
        alerta = _alerta()
        with patch("core.task_queue.task_queue_enabled", return_value=False), \
                patch.object(es, "processar_alerta") as proc:
            es.despachar(self.loja, alerta, [_envio(1)])
        proc.assert_called_once()

    def test_redis_fora_do_ar_nao_impede_o_envio(self):
        alerta = _alerta()
        quebrado = MagicMock()
        quebrado.add.side_effect = ConnectionError("redis")
        with patch("core.task_queue.task_queue_enabled", return_value=True), \
                patch.object(es, "cache", quebrado), \
                patch.object(filas, "enfileirar", return_value=False) as enf:
            es.despachar(self.loja, alerta, [_envio(1)])
        enf.assert_called_once()


class EnfileirarTests(SimpleTestCase):
    def test_fila_desligada_roda_na_hora(self):
        chamado = []
        with patch("core.task_queue.task_queue_enabled", return_value=False), \
                patch("core.task_queue._resolve_callable", return_value=lambda *a: chamado.append(a)):
            self.assertFalse(filas.enfileirar("saude_alertas", "n", "x.y", 19, 7))
        self.assertEqual(chamado, [(19, 7)])

    def test_vai_para_a_fila_certa(self):
        filas._redis_falhou_em = 0.0
        with patch("core.task_queue.task_queue_enabled", return_value=True), \
                patch("core.task_queue._resolve_callable", return_value=lambda *a: None), \
                patch("django_q.tasks.async_task") as at:
            self.assertTrue(filas.enfileirar("saude_alertas", "n", "x.y", 19, 7))
        self.assertEqual(at.call_args.kwargs["cluster"], "saude_alertas")
        self.assertFalse(at.call_args.kwargs["save"])


@override_settings(CACHES=CACHE)
class TentativaTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        filas._redis_falhou_em = 0.0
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

    def _tentar(self, envio, resultado):
        with patch("lwk_saude.alerta_service._enviar_whatsapp", return_value=resultado), \
                patch("lwk_saude.alerta_service._enviar_email", return_value=resultado):
            es._tentar(SimpleNamespace(id=19), envio, None)
        return envio

    def test_aceito(self):
        e = self._tentar(_envio(1), (True, ""))
        self.assertEqual(e.estado, "enviado")

    def test_tempo_esgotado_fica_incerto_sem_reenvio(self):
        e = self._tentar(_envio(1), (False, "Tempo esgotado aguardando a Evolution: resultado incerto (a mensagem pode ter saído)."))
        self.assertEqual(e.estado, "incerto")
        self.assertIsNone(e.proxima_tentativa_em)

    def test_falha_confirmada_prioritario_tenta_em_15_s(self):
        antes = timezone.now()
        e = self._tentar(_envio(1), (False, "Erro de conexão com Evolution API"))
        self.assertEqual(e.estado, "aguardando")
        espera = (e.proxima_tentativa_em - antes).total_seconds()
        self.assertTrue(14 <= espera <= 20, espera)

    def test_falha_confirmada_comum_tenta_em_1_min(self):
        antes = timezone.now()
        e = self._tentar(_envio(1, prioritario=False, tipo="comunicacao_ok"), (False, "Erro de conexão"))
        self.assertTrue(59 <= (e.proxima_tentativa_em - antes).total_seconds() <= 65)

    def test_prioritario_desiste_depois_das_7_tentativas(self):
        e = self._tentar(_envio(1, tentativas=6), (False, "Erro de conexão"))
        self.assertEqual(e.estado, "falhou")

    def test_erro_definitivo_nao_insiste(self):
        e = self._tentar(_envio(1), (False, "Telefone inválido"))
        self.assertEqual(e.estado, "falhou")

    def test_envio_ja_em_andamento_em_outro_processo_nao_duplica(self):
        from django.core.cache import cache

        cache.add("lwk_saude:envio:19:1", 1, 300)
        with patch("lwk_saude.alerta_service._enviar_whatsapp") as wa:
            es._tentar(SimpleNamespace(id=19), _envio(1), None)
        wa.assert_not_called()

    def test_simulacao_nao_chama_provedor_real(self):
        e = _envio(1)
        e.alerta.contexto = {"simulacao": {"latencia_ms": {"whatsapp": 1}}}
        with patch("lwk_saude.alerta_service._enviar_whatsapp") as wa:
            es._tentar(SimpleNamespace(id=19), e, None)
        wa.assert_not_called()
        self.assertEqual(e.estado, "enviado")
        self.assertEqual(e.provedor_id, "SIM1")


    def test_reserva_no_banco_impede_dois_processos_no_mesmo_envio(self):
        e = _envio(9)
        self.reservas.add(9)  # outro processo já reservou (sem Redis, a trava de cache libera)
        with patch("lwk_saude.alerta_service._enviar_whatsapp") as wa:
            es._tentar(SimpleNamespace(id=19), e, None)
        wa.assert_not_called()


class ClassificacaoProvedorTests(SimpleTestCase):
    def test_evolution_tempo_esgotado_depois_do_pedido_e_incerto(self):
        from whatsapp import evolution_client as ec

        with patch.object(ec, "resolve_recipient_number", return_value="5516999990000"), \
                patch.object(ec, "_base_url", return_value="http://evo.local"), \
                patch.object(ec, "_headers", return_value={}), \
                patch.object(ec.requests, "request", side_effect=requests.exceptions.ReadTimeout("lento")):
            with self.assertRaises(ec.EvolutionAPIError) as ctx:
                ec.send_text("inst", "5516999990000", "oi")
        self.assertIn(es.RESULTADO_INCERTO, str(ctx.exception))

    def test_evolution_sem_conexao_e_falha_confirmada(self):
        from whatsapp import evolution_client as ec

        with patch.object(ec, "resolve_recipient_number", return_value="5516999990000"), \
                patch.object(ec, "_base_url", return_value="http://evo.local"), \
                patch.object(ec, "_headers", return_value={}), \
                patch.object(ec.requests, "request", side_effect=requests.exceptions.ConnectionError("recusado")):
            with self.assertRaises(ec.EvolutionAPIError) as ctx:
                ec.send_text("inst", "5516999990000", "oi")
        self.assertNotIn(es.RESULTADO_INCERTO, str(ctx.exception))

    def test_email_tempo_esgotado_e_incerto(self):
        from lwk_saude.alerta_service import _enviar_email

        with patch("core.email_delivery.send_system_mail", side_effect=requests.exceptions.ReadTimeout("lento")):
            ok, erro = _enviar_email("a@b.c", "s", "m")
        self.assertFalse(ok)
        self.assertIn(es.RESULTADO_INCERTO, erro)

    def test_esperas_prioritarias_mais_curtas(self):
        self.assertEqual(es.ESPERAS_PRIORITARIO[0], timedelta(seconds=15))
        self.assertLess(sum(es.ESPERAS_PRIORITARIO, timedelta()), timedelta(minutes=20))


class ContingenciaTests(SimpleTestCase):
    def setUp(self):
        import tempfile

        from lwk_saude import contingencia_redis as cont

        filas._redis_falhou_em = 0.0
        self.addCleanup(setattr, filas, "_redis_falhou_em", 0.0)
        self._cont_tmp = tempfile.TemporaryDirectory()
        cont.reiniciar(self._cont_tmp.name)
        self.addCleanup(self._cont_tmp.cleanup)

    def test_fila_fora_do_ar_nao_prende_quem_chamou(self):
        import threading
        import time

        liberar = threading.Event()
        feito = []

        def lento(*a):
            liberar.wait(5)
            feito.append(a)

        with patch("core.task_queue.task_queue_enabled", return_value=True), \
                patch("django_q.tasks.async_task", side_effect=ConnectionError("redis")), \
                patch("core.task_queue._resolve_callable", return_value=lento):
            t0 = time.monotonic()
            self.assertFalse(filas.enfileirar("saude_alertas", "n", "x.y", 19, 7))
            self.assertLess(time.monotonic() - t0, 0.5)  # não esperou o "provedor"
            self.assertTrue(filas.redis_em_pausa())
        liberar.set()
        for _ in range(50):
            if feito:
                break
            time.sleep(0.05)
        self.assertEqual(feito, [(19, 7)])

    def test_redis_em_pausa_nem_tenta_a_fila(self):
        filas.marcar_falha_redis()
        with patch("core.task_queue.task_queue_enabled", return_value=True), \
                patch("django_q.tasks.async_task") as at, \
                patch("core.task_queue._resolve_callable", return_value=lambda *a: None):
            filas.enfileirar("saude_alertas", "n", "x.y", 1)
        at.assert_not_called()

    def test_limite_do_evento_libera_sem_cache(self):
        from lwk_saude.throttles import EventoThrottle

        t = EventoThrottle()
        req = MagicMock()
        req.headers = {"X-Dispositivo-Token": "abc"}
        with patch.object(t, "cache") as c:
            c.add.side_effect = ConnectionError("redis")
            c.get.side_effect = ConnectionError("redis")
            c.incr.side_effect = ConnectionError("redis")
            c.set.side_effect = ConnectionError("redis")
            self.assertTrue(t.allow_request(req, None))


class VigiaAvisoTests(SimpleTestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path

        from lwk_saude import vigia_service

        self.v = vigia_service
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        patch.object(vigia_service, "ESTADO", Path(self.dir.name) / "e.json").start()
        self.addCleanup(patch.stopall)
        self.msgs = []
        patch.object(vigia_service, "_telegram", side_effect=lambda t: self.msgs.append(t) or True).start()

    def test_avisa_so_quando_muda(self):
        self.v._avisar(["Redis sem resposta"])
        self.v._avisar(["Redis sem resposta"])
        self.v._avisar([])
        self.assertEqual(len(self.msgs), 2)
        self.assertIn("🔴 Redis sem resposta", self.msgs[0])
        self.assertIn("🟢 Resolvido: Redis sem resposta", self.msgs[1])

    def test_rodar_da_sinal_externo_e_marca_falha(self):
        sinais = []
        with patch.object(self.v, "_checar_redis", return_value=None), \
                patch.object(self.v, "_checar_processos", return_value=[]), \
                patch.object(self.v, "_checar_atrasos", return_value=["1 alerta(s) prioritário(s) sem início"]), \
                patch.object(self.v, "_checar_evolution", return_value=[]), \
                patch.object(self.v, "_batimento_externo", side_effect=lambda ok, r: sinais.append(ok)):
            r = self.v.rodar(0)
        self.assertEqual(sinais, [False])
        self.assertEqual(len(r["problemas"]), 1)


class TentativasComFalhaTests(SimpleTestCase):
    def test_historico_antigo_recuperado_conta(self):
        e = SimpleNamespace(estado="enviado", historico=[{"em": "x", "ok": False, "erro": "e"}] * 3 + [{"em": "y", "ok": True}])
        self.assertEqual(es.tentativas_com_falha(e), 3)

    def test_cancelamento_sem_inicio_nao_conta_em_tarefa_cancelada(self):
        e = SimpleNamespace(estado="cancelado", historico=[{"em": "x", "ok": False, "erro": "Contato desativado."}])
        self.assertEqual(es.tentativas_com_falha(e), 0)

    def test_reenvio_e_webhook_nao_contam(self):
        e = SimpleNamespace(estado="entregue", historico=[
            {"em": "a", "acao": "reenvio solicitado"}, {"inicio": "b", "em": "b", "ok": False, "erro": "x"},
            {"inicio": "c", "em": "c", "ok": True}, {"em": "d", "evento": "DELIVERY_ACK", "origem": "webhook"},
        ])
        self.assertEqual(es.tentativas_com_falha(e), 1)


class ContatosDeTesteTests(SimpleTestCase):
    def test_so_da_propria_conta(self):
        from lwk_saude.teste_service import contatos_de_teste

        with patch.dict("os.environ", {"LWK_SAUDE_TESTE_CONTATOS": "19:1, 19:7,4:2,lixo"}):
            self.assertEqual(contatos_de_teste(19), {1, 7})
            self.assertEqual(contatos_de_teste(4), {2})
            self.assertEqual(contatos_de_teste(6), set())

    def test_sem_configuracao_nao_envia(self):
        from lwk_saude.teste_service import destinos_de_teste

        with patch.dict("os.environ", {"LWK_SAUDE_TESTE_CONTATOS": ""}):
            self.assertIsNone(destinos_de_teste(SimpleNamespace(loja_id=19)))


class LiberarConexoesTests(SimpleTestCase):
    def _conn(self, atomic=False, autocommit=True, aberta=True):
        c = MagicMock()
        c.connection = object() if aberta else None
        c.in_atomic_block = atomic
        c.get_autocommit.return_value = autocommit
        return c

    def test_fora_de_worker_nao_faz_nada(self):
        with patch.dict("os.environ", {"LWK_PROCESS_ROLE": "web"}):
            self.assertEqual(filas.liberar_conexoes(), 0)

    def test_fecha_conexoes_abertas_e_desfaz_transacao_pendente(self):
        a, b, c = self._conn(), self._conn(autocommit=False), self._conn(aberta=False)
        with patch.dict("os.environ", {"LWK_PROCESS_ROLE": "worker"}), \
                patch("django.db.connections") as cs:
            cs.all.return_value = [a, b, c]
            self.assertEqual(filas.liberar_conexoes(), 2)
        a.close.assert_called_once()
        b.rollback.assert_called_once()
        b.close.assert_called_once()
        c.close.assert_not_called()

    def test_nao_fecha_dentro_de_transacao_de_outro(self):
        d = self._conn(atomic=True)
        with patch.dict("os.environ", {"LWK_PROCESS_ROLE": "worker"}), patch("django.db.connections") as cs:
            cs.all.return_value = [d]
            self.assertEqual(filas.liberar_conexoes(), 0)
        d.close.assert_not_called()

    def test_erro_ao_fechar_nao_derruba_a_tarefa(self):
        e = self._conn()
        e.close.side_effect = RuntimeError("x")
        with patch.dict("os.environ", {"LWK_PROCESS_ROLE": "worker"}), patch("django.db.connections") as cs:
            cs.all.return_value = [e]
            self.assertEqual(filas.liberar_conexoes(), 0)

    def test_libera_mesmo_com_excecao_na_tarefa(self):
        with patch.object(es, "cache"), patch("lwk_saude.filas.liberar_conexoes") as lib, \
                patch("superadmin.models.Loja.objects") as lojas:
            lojas.filter.return_value.first.side_effect = RuntimeError("falha")
            with self.assertRaises(RuntimeError):
                es.enviar_tarefa(19, 1)
        lib.assert_called_once()


@override_settings(CACHES=CACHE)
class ModoTesteTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.pessoa = SimpleNamespace(id=1, loja_id=19)

    def test_desligado_envia_a_todos(self):
        from lwk_saude.teste_service import destinos_em_modo_teste

        self.assertIsNone(destinos_em_modo_teste(self.pessoa))

    def test_ligado_limita_aos_contatos_de_teste_e_expira(self):
        from lwk_saude import teste_service as t

        with patch.dict("os.environ", {"LWK_SAUDE_TESTE_CONTATOS": "19:1"}), \
                patch.object(t, "destinos_de_teste", return_value=["d1"]):
            t.ativar_modo_teste(19, 1, 30)
            self.assertEqual(t.destinos_em_modo_teste(self.pessoa), ["d1"])
            t.desativar_modo_teste(19, 1)
            self.assertIsNone(t.destinos_em_modo_teste(self.pessoa))

    def test_ligado_sem_contato_de_teste_nao_envia_a_ninguem(self):
        from lwk_saude import teste_service as t

        with patch.object(t, "destinos_de_teste", return_value=None):
            t.ativar_modo_teste(19, 1, 30)
            self.assertEqual(t.destinos_em_modo_teste(self.pessoa), [])

    def test_prazo_maximo_de_4_horas(self):
        from lwk_saude import teste_service as t

        ate = t.ativar_modo_teste(19, 1, 9999)
        self.assertLessEqual((ate - timezone.now()).total_seconds(), 4 * 3600 + 5)

    def test_sem_redis_modo_fica_desligado(self):
        from lwk_saude import teste_service as t

        with patch("django.core.cache.cache") as c:
            c.get.side_effect = ConnectionError("x")
            self.assertIsNone(t.modo_teste_ate(19, 1))


@override_settings(CACHES=CACHE)
class CarregadorTests(SimpleTestCase):
    def test_lembra_e_le(self):
        from django.core.cache import cache

        from lwk_saude import dispositivo_service as ds

        cache.clear()
        agora = timezone.now()
        self.assertIsNone(ds.ultimo_carregador(7))
        ds._lembrar_carregador(7, agora)
        self.assertEqual(ds.ultimo_carregador(7).replace(microsecond=0), agora.replace(microsecond=0))


@override_settings(CACHES=CACHE)
class EstadoRelogioTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.agora = timezone.now()
        self.pessoa = SimpleNamespace(id=1)

    def _estado(self, **kw):
        from lwk_saude import estado_relogio as er

        base = dict(id=9, ultimo_contato_em=self.agora - timedelta(minutes=5), bateria_relogio_em=self.agora - timedelta(minutes=5), relogio_carregando=False, bateria_relogio=80)
        base.update(kw)
        d = SimpleNamespace(**base)
        qs = MagicMock()
        qs.filter.return_value.order_by.return_value.first.return_value = d
        ultima = kw.pop("ultima", None) if False else self._ultima
        with patch.object(er.Dispositivo, "objects", qs), \
                patch("lwk_saude.resumo_service._ultima_fc_do_app", return_value=ultima):
            return er.estado_relogio(self.pessoa, self.agora)

    _ultima = None

    def test_ativo_com_medicao_recente(self):
        self._ultima = self.agora - timedelta(minutes=10)
        e = self._estado()
        self.assertEqual(e["estado"], "ativo")
        self.assertTrue(e["monitoramento_disponivel"])

    def test_fc_de_vinte_minutos_nao_e_monitoramento_ativo(self):
        self._ultima = self.agora - timedelta(minutes=20)
        e = self._estado()
        self.assertEqual(e["estado"], "sem_medicoes")
        self.assertFalse(e["monitoramento_disponivel"])

    def test_sem_medicoes_quando_comunica_mas_nao_mede(self):
        self._ultima = self.agora - timedelta(hours=3)
        e = self._estado()
        self.assertEqual(e["estado"], "sem_medicoes")
        self.assertFalse(e["monitoramento_disponivel"])

    def test_carregando_nao_e_sem_medicoes_e_nao_e_normal(self):
        self._ultima = self.agora - timedelta(hours=3)
        e = self._estado(relogio_carregando=True)
        self.assertEqual(e["estado"], "carregando")
        self.assertFalse(e["monitoramento_disponivel"])

    def test_carregando_nao_dura_para_sempre_sem_comunicacao(self):
        self._ultima = self.agora - timedelta(hours=9)
        e = self._estado(relogio_carregando=True, ultimo_contato_em=self.agora - timedelta(hours=5), bateria_relogio_em=self.agora - timedelta(hours=5))
        self.assertEqual(e["estado"], "sem_comunicacao")

    def test_relato_de_carregando_velho_vira_sem_medicoes(self):
        self._ultima = self.agora - timedelta(hours=3)
        e = self._estado(relogio_carregando=True, bateria_relogio_em=self.agora - timedelta(hours=2))
        self.assertEqual(e["estado"], "sem_medicoes")

    def test_fora_do_pulso_so_com_relato_do_sensor(self):
        from lwk_saude import estado_relogio as er

        self._ultima = self.agora - timedelta(hours=3)
        er.registrar_no_pulso(9, False, self.agora - timedelta(minutes=10))
        self.assertEqual(self._estado()["estado"], "fora_do_pulso")

    def test_sem_nenhuma_medicao_e_desconhecido_nunca_normal(self):
        self._ultima = None
        e = self._estado()
        self.assertEqual(e["estado"], "desconhecido")
        self.assertFalse(e["monitoramento_disponivel"])

    def test_no_pulso_verdadeiro_nao_vira_fora_do_pulso(self):
        from lwk_saude import estado_relogio as er

        self._ultima = self.agora - timedelta(minutes=10)
        er.registrar_no_pulso(9, True, self.agora - timedelta(minutes=2))
        self.assertEqual(self._estado()["estado"], "ativo")


@override_settings(CACHES=CACHE)
class SemMedicaoDiretaTests(SimpleTestCase):
    """Com relógio direto, a cópia do Samsung Health não segura nem encerra o aviso de sem medição."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.agora = timezone.now()
        self.pessoa = SimpleNamespace(id=1, sem_medicao_horas=2, loja_id=19)
        self.relogio = SimpleNamespace(
            id=2, ultimo_contato_em=self.agora - timedelta(minutes=4),
            relogio_carregando=False, bateria_relogio_em=self.agora - timedelta(minutes=4),
        )

    def _rodar(self, relogios, ultima, celular_vivo=True, **rel):
        from lwk_saude import alerta_service as al

        if rel:
            for k, v in rel.items():
                setattr(self.relogio, k, v)
        validas = MagicMock()
        validas.order_by.return_value.values_list.return_value.first.return_value = ultima
        base = MagicMock()
        base.filter.return_value = validas
        disp = MagicMock()
        disp.filter.return_value = relogios
        oc = MagicMock()
        oc.filter.return_value.first.return_value = None
        oc.create.return_value = SimpleNamespace(id=1)
        with patch.object(al.Medicao, "objects", MagicMock(filter=MagicMock(return_value=base))), \
                patch.object(al.Dispositivo, "objects", disp), \
                patch.object(al.Ocorrencia, "objects", oc), \
                patch("lwk_saude.resumo_service._do_relogio", return_value=validas):
            return al._ocorrencia_sem_medicao(self.pessoa, self.agora, celular_vivo), base

    def test_copia_do_celular_nao_segura_com_relogio_falando(self):
        from lwk_saude.mensagem_service import construir, texto_whatsapp

        cands, base = self._rodar([self.relogio], self.agora - timedelta(hours=5))
        self.assertEqual(cands[0][0], "sem_medicao")
        self.assertTrue(cands[0][4]["app_relogio"])
        base.filter.assert_called_with(fonte="relogio")
        texto = texto_whatsapp(construir(SimpleNamespace(nome="Pessoa"), "sem_medicao", "", cands[0][2], extra=cands[0][4]))
        self.assertIn("app do relógio", texto)
        self.assertIn("não substitui", texto)

    def test_carregando_nao_abre(self):
        cands, _ = self._rodar([self.relogio], self.agora - timedelta(hours=5), relogio_carregando=True)
        self.assertEqual(cands, [])

    def test_fora_do_pulso_nao_abre(self):
        from lwk_saude.estado_relogio import registrar_no_pulso

        registrar_no_pulso(2, False, self.agora - timedelta(minutes=5))
        cands, _ = self._rodar([self.relogio], self.agora - timedelta(hours=5))
        self.assertEqual(cands, [])

    def test_relogio_calado_nao_abre(self):
        cands, _ = self._rodar([self.relogio], self.agora - timedelta(hours=5), ultimo_contato_em=self.agora - timedelta(hours=2))
        self.assertEqual(cands, [])

    def test_frequencia_recente_do_app_nao_abre(self):
        cands, _ = self._rodar([self.relogio], self.agora - timedelta(minutes=30))
        self.assertEqual(cands, [])


class AvisoLocalizacaoIndisponivelTests(SimpleTestCase):
    """Posição que acaba de chegar não vira indisponível no minuto seguinte."""

    def _d(self, chegada_min, momento_min, prazo_min, avisado_min):
        from lwk_saude.area_service import decisao_sem_localizacao

        agora = timezone.now()
        return decisao_sem_localizacao(
            agora - timedelta(minutes=chegada_min),
            None if momento_min is None else agora - timedelta(minutes=momento_min),
            agora,
            timedelta(minutes=prazo_min),
            None if avisado_min is None else agora - timedelta(minutes=avisado_min),
        )

    def test_ponto_recente_no_servidor_nao_oscila(self):
        # Capturado há 10 min, chegou há 4. Encerra o aviso antigo e não reabre no minuto seguinte.
        self.assertEqual(self._d(4, 10, 15, 7 * 60), "ok")
        self.assertIsNone(self._d(5, 11, 15, None))

    def test_intervalo_normal_de_11_min_nao_avisa(self):
        self.assertIsNone(self._d(11, 16, 15, None))

    def test_silencio_real_avisa_uma_vez(self):
        self.assertEqual(self._d(20, 25, 15, None), "sem")
        self.assertIsNone(self._d(20, 25, 15, 1))

    def test_ponto_anterior_ao_aviso_nao_encerra(self):
        self.assertIsNone(self._d(1, 180, 15, 60))

    def test_prazo_do_modo_padrao_inclui_a_folga_do_envio(self):
        from lwk_saude.area_service import prazo_sem_posicao

        pessoa = SimpleNamespace(localizacao_modo="padrao", reforco_ate=None, reforco_intervalo_s=60)
        self.assertEqual(prazo_sem_posicao(pessoa), timedelta(minutes=15))


@override_settings(CACHES=CACHE)
class AtrasoMensagemTests(SimpleTestCase):
    """Alerta atrasado: horário original, recebimento, atraso e motivo só quando comprovado."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.agora = timezone.now()
        self.pessoa = SimpleNamespace(id=1, nome="Pessoa Teste", fc_maxima=120, fc_minima=40, spo2_minima=90)

    def _texto(self, tipo, atraso_s, **x):
        from lwk_saude.mensagem_service import construir, html_email, texto_whatsapp

        em = self.agora - timedelta(seconds=atraso_s)
        m = construir(self.pessoa, tipo, "150 bpm", em, extra={"recebido_em": self.agora, **x})
        return texto_whatsapp(m), html_email(m)

    def test_queda_com_poucos_minutos_de_atraso_informa_atraso(self):
        wa, html = self._texto("queda", 200, motivo_atraso="o relógio ficou sem conexão com a internet entre 08:14:00 e 08:17:20")
        self.assertIn("Alerta recebido com atraso", wa)
        self.assertIn("Recebido pelo servidor", wa)
        self.assertIn("3 min 20 s", wa)
        self.assertIn("sem conexão", wa)
        self.assertIn("Alerta recebido com atraso", html)

    def test_sem_prova_motivo_nao_identificado(self):
        wa, _ = self._texto("fc_alta", 300)
        self.assertIn("Medição recebida com atraso", wa)
        self.assertIn("não identificado", wa)
        self.assertNotIn("internet", wa)

    def test_entrega_rapida_sem_bloco(self):
        wa, _ = self._texto("queda", 5)
        self.assertNotIn("com atraso", wa)

    def test_queda_atrasada_traz_motivo(self):
        wa, _ = self._texto("queda_atrasada", 3600)
        self.assertIn("Motivo do atraso", wa)

    def _motivo(self, rede_no_evento=None, lido=None, interrupcao=None):
        from lwk_saude import estado_relogio as er

        if interrupcao:
            er.registrar_rede(9, "wifi", interrupcao[0], interrupcao[1])
        qs = MagicMock()
        qs.filter.return_value.order_by.return_value.first.return_value = SimpleNamespace(id=9)
        with patch.object(er.Dispositivo, "objects", qs):
            return er.motivo_atraso(self.pessoa, self.agora - timedelta(minutes=4), self.agora, rede_no_evento, lido)

    def test_motivo_rede_no_evento(self):
        self.assertIn("sem conexão", self._motivo("sem_conexao"))

    def test_motivo_periodo_relatado(self):
        self.assertIn("entre", self._motivo(interrupcao=(self.agora - timedelta(minutes=5), self.agora - timedelta(seconds=5))))

    def test_periodo_fora_do_intervalo_nao_conta(self):
        antigo = (self.agora - timedelta(hours=3), self.agora - timedelta(hours=2))
        self.assertEqual(self._motivo(interrupcao=antigo), "causa indeterminada")

    def test_motivo_lote_do_sistema(self):
        self.assertIn("entregou a medição", self._motivo(lido=self.agora - timedelta(seconds=30)))

    def test_sem_prova_vazio(self):
        self.assertEqual(self._motivo(rede_no_evento="wifi"), "causa indeterminada")

    def test_espera_na_fila_local(self):
        from lwk_saude import estado_relogio as er

        qs = MagicMock()
        qs.filter.return_value.order_by.return_value.first.return_value = SimpleNamespace(id=9)
        with patch.object(er.Dispositivo, "objects", qs):
            motivo = er.motivo_atraso(
                self.pessoa,
                self.agora - timedelta(minutes=6),
                self.agora,
                "wifi",
                self.agora - timedelta(minutes=5),
                self.agora - timedelta(minutes=1),
            )
        self.assertIn("fila local", motivo)


class LocalizacaoDepoisTests(SimpleTestCase):
    """Localização capturada bem depois da queda não passa por 'última conhecida' nem por posição do momento."""

    def test_rotulo_e_aviso_de_deslocamento(self):
        from lwk_saude.mensagem_service import construir, texto_whatsapp

        agora = timezone.now()
        pessoa = SimpleNamespace(id=1, nome="P")
        m = construir(pessoa, "queda_local", "", agora - timedelta(minutes=11), extra={
            "mapa": "https://x", "endereco": "Rua A", "posicao_em": agora, "posicao_depois": True,
        })
        wa = texto_whatsapp(m)
        self.assertIn("Localização obtida depois da ocorrência", wa)
        self.assertIn("11 min", wa)
        self.assertIn("pode ter se deslocado", wa)
        self.assertNotIn("Última localização conhecida", wa)


@override_settings(CACHES=CACHE)
class ModoTesteTests(SimpleTestCase):
    """Modo de teste: não limita saúde nem segurança; aviso técnico real prolongado ou ainda ativo vai a todos."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def test_sem_contato_de_teste_nao_limita(self):
        from lwk_saude import teste_service as ts

        with patch.object(ts, "modo_teste_ate", return_value=timezone.now()), patch.object(ts, "destinos_de_teste", return_value=None):
            self.assertEqual(ts.destinos_em_modo_teste(SimpleNamespace(loja_id=19, id=1)), [])
        # alerta_service só limita com lista não vazia (if limitado:)

    def test_area_segura_e_saude_fora_do_modo_de_teste(self):
        from lwk_saude.entrega_service import TIPOS_INFORMATIVOS, TIPOS_TECNICOS

        for tipo in ("queda", "fc_alta", "spo2_baixa", "pa_alta", "fora_area", "queda_local"):
            self.assertNotIn(tipo, TIPOS_TECNICOS | TIPOS_INFORMATIVOS)

    def test_ativacao_guarda_sessao_e_prorrogacao_mantem_inicio(self):
        from lwk_saude import teste_service as ts

        with patch.object(ts, "_auditar") as aud, patch.object(ts, "contatos_de_teste", return_value={1}):
            ts.ativar_modo_teste(19, 1, 30, "Fulano")
            inicio = ts.sessao_modo_teste(19, 1)["inicio"]
            ts.ativar_modo_teste(19, 1, 60)
            s = ts.sessao_modo_teste(19, 1)
        self.assertEqual(s["inicio"], inicio)
        self.assertEqual(s["responsavel"], "Fulano")
        self.assertEqual(s["contatos_teste"], [1])
        self.assertEqual([c.args[0] for c in aud.call_args_list], ["ativado", "prorrogado"])

    def _revisar(self, ativo, idade_min, ainda_ativo):
        from lwk_saude import teste_service as ts

        agora = timezone.now()
        alerta = MagicMock(tipo="sem_medicao", criado_em=agora - timedelta(minutes=idade_min), contexto={"modo_teste": True})
        qs = MagicMock()
        qs.filter.return_value = qs
        qs.exclude.return_value = qs
        qs.select_related.return_value = qs
        qs.order_by.return_value = [alerta]
        sessao = {"inicio": (agora - timedelta(hours=1)).isoformat(), "ate": agora.isoformat()}
        with patch.object(ts, "sessao_modo_teste", return_value=sessao), \
                patch.object(ts, "modo_teste_ate", return_value=agora if ativo else None), \
                patch.object(ts, "_ainda_ativo", return_value=ainda_ativo), patch.object(ts, "_auditar"), \
                patch("lwk_saude.models.AlertaEnviado.objects", qs), \
                patch("lwk_saude.models.DestinoAlerta.objects") as dest, \
                patch("lwk_saude.entrega_service.criar_envios", return_value=[1, 2]) as criar, \
                patch("lwk_saude.entrega_service.despachar") as desp:
            dest.filter.return_value.select_related.return_value = ["d1", "d2"]
            n = ts.revisar_modo_teste(SimpleNamespace(id=19), SimpleNamespace(id=1))
        return n, alerta, criar, desp

    def test_recente_com_modo_ligado_continua_retido(self):
        n, alerta, criar, _ = self._revisar(ativo=True, idade_min=5, ainda_ativo=True)
        self.assertEqual(n, 0)
        criar.assert_not_called()

    def test_prolongado_ainda_ativo_vai_a_todos(self):
        n, alerta, criar, desp = self._revisar(ativo=True, idade_min=31, ainda_ativo=True)
        self.assertEqual(n, 1)
        criar.assert_called_once()
        desp.assert_called_once()
        self.assertIn("modo_teste_liberado", alerta.contexto)

    def test_fim_do_modo_libera_situacao_ainda_ativa(self):
        n, _, criar, _ = self._revisar(ativo=False, idade_min=2, ainda_ativo=True)
        self.assertEqual(n, 1)
        criar.assert_called_once()

    def test_fim_do_modo_nao_reenvia_situacao_resolvida(self):
        n, alerta, criar, _ = self._revisar(ativo=False, idade_min=2, ainda_ativo=False)
        self.assertEqual(n, 0)
        criar.assert_not_called()
        self.assertTrue(alerta.contexto["modo_teste_liberado"]["resolvido"])


@override_settings(CACHES=CACHE)
class RetencaoPorGravidadeTests(SimpleTestCase):
    """Falha grave não prevista pelo teste nunca fica retida; leve e prevista ficam por prazo limitado."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.p = SimpleNamespace(loja_id=19, id=1)

    def _ret(self, tipo, previstas=(), original=None):
        from lwk_saude import teste_service as ts

        qs = MagicMock()
        qs.filter.return_value.order_by.return_value.only.return_value.first.return_value = original
        with patch.object(ts, "destinos_em_modo_teste", return_value=["teste"]), \
                patch.object(ts, "sessao_modo_teste", return_value={"falhas_previstas": list(previstas)}), \
                patch("lwk_saude.models.AlertaEnviado.objects", qs):
            return ts.retencao_do_aviso(self.p, tipo)

    def test_grave_nao_prevista_vai_a_todos(self):
        self.assertEqual(self._ret("relogio_sem_sinal"), (None, "grave_nao_prevista"))

    def test_grave_prevista_fica_retida(self):
        self.assertEqual(self._ret("relogio_sem_sinal", ["relogio_sem_sinal"]), (["teste"], "grave_prevista"))

    def test_leve_fica_retida(self):
        self.assertEqual(self._ret("bateria_relogio"), (["teste"], "leve"))

    def test_restabelecido_de_aviso_enviado_a_todos_vai_a_todos(self):
        original = SimpleNamespace(contexto={})
        self.assertEqual(self._ret("comunicacao_ok", original=original), (None, "informativo_de_aviso_enviado"))

    def test_restabelecido_de_aviso_retido_fica_retido(self):
        original = SimpleNamespace(contexto={"modo_teste": True})
        self.assertEqual(self._ret("comunicacao_ok", original=original), (["teste"], "informativo"))

    def test_restabelecido_de_aviso_liberado_vai_a_todos(self):
        original = SimpleNamespace(contexto={"modo_teste": True, "modo_teste_liberado": {"em": "x"}})
        self.assertEqual(self._ret("comunicacao_ok", original=original)[0], None)

    def test_prazo_grave_menor(self):
        from lwk_saude import teste_service as ts

        self.assertEqual(ts._prazo_retencao(SimpleNamespace(tipo="relogio_sem_sinal", contexto={})), ts.RETENCAO_GRAVE_MIN)
        self.assertEqual(ts._prazo_retencao(SimpleNamespace(tipo="bateria_relogio", contexto={})), ts.RETENCAO_MAXIMA_MIN)


class NiveisBateriaTests(SimpleTestCase):
    """Níveis de bateria: um aviso por faixa, só a mais grave ao pular faixas, recuperação com margem."""

    def test_padrao_e_aviso_desligado_preservado(self):
        from lwk_saude import bateria_service as bs

        padrao = bs.niveis(SimpleNamespace(bateria_niveis=None, bateria_minima=10))
        self.assertEqual([n["pct"] for n in padrao], [30, 20, 10, 5])
        self.assertFalse(padrao[0]["contatos"])  # 30%: só no aparelho
        self.assertTrue(all(n["contatos"] for n in padrao[1:]))
        desligado = bs.niveis(SimpleNamespace(bateria_niveis=None, bateria_minima=0))
        self.assertFalse(any(n["contatos"] for n in desligado))

    def test_faixa_mais_grave(self):
        from lwk_saude import bateria_service as bs

        lista = bs.niveis(SimpleNamespace(bateria_niveis=None, bateria_minima=10))
        self.assertIsNone(bs.faixa(lista, 25))  # 30% não avisa contatos
        self.assertEqual(bs.faixa(lista, 25, so_contatos=False)["nome"], "preventivo")
        self.assertEqual(bs.faixa(lista, 20)["nome"], "baixa")
        self.assertEqual(bs.faixa(lista, 4)["nome"], "desligamento")  # pulou 20 e 10: só a mais grave
        self.assertEqual(bs.limite_recuperacao(lista, 5), 25)

    def test_validacao(self):
        from lwk_saude import bateria_service as bs

        ok, erro = bs.validar([
            {"nome": "preventivo", "pct": 35, "contatos": False, "canais": []},
            {"nome": "baixa", "pct": 20, "contatos": True, "canais": ["whatsapp"], "contato_ids": [3]},
        ])
        self.assertIsNone(erro)
        self.assertEqual(ok[1]["contato_ids"], [3])
        _, erro = bs.validar([{"nome": "baixa", "pct": 10, "contatos": True, "canais": ["email"]},
                              {"nome": "critica", "pct": 20, "contatos": True, "canais": ["email"]}])
        self.assertIn("diminuir", erro)
        _, erro = bs.validar([{"nome": "baixa", "pct": 20, "contatos": True, "canais": []}])
        self.assertIn("WhatsApp ou e-mail", erro)

    def _rodar(self, nivel, avisada=None, carregando=False, idade_min=1, niveis=None):
        from lwk_saude import alerta_service as al

        agora = timezone.now()
        d = SimpleNamespace(
            id=7, tipo="relogio", nome="Relógio", modelo="", relogio_nome="", bateria_relogio=nivel, relogio_carregando=carregando,
            bateria_relogio_em=agora - timedelta(minutes=idade_min), alerta_bateria_relogio_enviado=avisada is not None,
            faixa_bateria_relogio=avisada, bateria_celular=None, celular_carregando=False, bateria_celular_em=None,
            alerta_bateria_celular_enviado=False, faixa_bateria_celular=None,
        )
        qs = MagicMock()
        qs.filter.return_value = [d]
        pessoa = SimpleNamespace(bateria_niveis=niveis, bateria_minima=10)
        with patch.object(al.Dispositivo, "objects", qs):
            alertas, _ = al._alertas_bateria(pessoa, agora)
        return alertas, d

    def test_primeiro_aviso_e_sem_repeticao_na_mesma_faixa(self):
        alertas, d = self._rodar(18)
        self.assertEqual([(a[0], a[4]["nivel_bateria"]) for a in alertas], [("bateria_relogio", "baixa")])
        self.assertEqual(d.faixa_bateria_relogio, 20)
        alertas, _ = self._rodar(15, avisada=20)
        self.assertEqual(alertas, [])

    def test_faixa_mais_grave_avisa_de_novo(self):
        alertas, d = self._rodar(9, avisada=20)
        self.assertEqual(alertas[0][4]["nivel_bateria"], "critica")
        self.assertEqual(d.faixa_bateria_relogio, 10)

    def test_carregando_nao_avisa_e_nao_restabelece_cedo(self):
        self.assertEqual(self._rodar(8, carregando=True)[0], [])
        self.assertEqual(self._rodar(22, avisada=10, carregando=True)[0], [])  # carregador ligado não é recuperação

    def test_recuperada_com_margem(self):
        alertas, d = self._rodar(26, avisada=10, carregando=True)
        self.assertEqual([a[0] for a in alertas], ["bateria_ok"])
        self.assertIsNone(d.faixa_bateria_relogio)

    def test_leitura_antiga_nao_avisa(self):
        self.assertEqual(self._rodar(9, idade_min=90)[0], [])

    def test_filtro_de_destinos_respeita_canais_e_contatos(self):
        from lwk_saude.bateria_service import filtrar_destinos

        a = SimpleNamespace(contato="A", contato_id=1, por_whatsapp=True, por_email=True)
        b = SimpleNamespace(contato="B", contato_id=2, por_whatsapp=False, por_email=True)
        saida = filtrar_destinos([a, b], {"canais": ["whatsapp"], "contato_ids": None})
        self.assertEqual([(s.contato, s.por_whatsapp, s.por_email) for s in saida], [("A", True, False)])
        saida = filtrar_destinos([a, b], {"canais": ["email"], "contato_ids": [2]})
        self.assertEqual([s.contato for s in saida], ["B"])


class RodadaRecarregaPessoaTests(SimpleTestCase):
    """A rodada de 1 min recarrega a pessoa dentro da trava (evita alerta repetido com estado velho)."""

    def test_refresh_dentro_da_trava(self):
        from contextlib import contextmanager

        from lwk_saude import alerta_service as al

        ordem = []
        pessoa = MagicMock(id=1, ativo=True)
        pessoa.refresh_from_db.side_effect = lambda: ordem.append("refresh")

        @contextmanager
        def trava(*a, **k):
            ordem.append("trava")
            yield True

        with patch.object(al.PessoaMonitorada, "objects") as objs, patch.object(al, "_trava_pessoa", trava), \
                patch.object(al, "verificar_pessoa", side_effect=lambda *a, **k: ordem.append("verificar") or []), \
                patch("lwk_saude.localizacao_service.limpar_antigas"), patch("lwk_saude.teste_service.revisar_modo_teste", return_value=0):
            objs.filter.return_value = [pessoa]
            al.verificar_loja(SimpleNamespace(id=19))
        self.assertEqual(ordem, ["trava", "refresh", "verificar"])


class AreaVigenteTests(SimpleTestCase):
    """Horário de cada área: dias, horário comum e que vira a meia-noite."""

    def _area(self, **kw):
        from datetime import time

        base = dict(ativo=True, dias=None, hora_inicio=None, hora_fim=None)
        base.update({k: (time(*v) if k.startswith("hora") and isinstance(v, tuple) else v) for k, v in kw.items()})
        return SimpleNamespace(**base)

    def _em(self, dia_semana, hh, mm=0):
        from datetime import datetime

        # 14/12/2026 é segunda-feira (weekday 0)
        local = datetime(2026, 12, 14 + dia_semana, hh, mm)
        return timezone.make_aware(local, timezone.get_current_timezone())

    def test_24h_e_pausada(self):
        from lwk_saude.area_service import vigente

        self.assertTrue(vigente(self._area(), self._em(2, 3)))
        self.assertFalse(vigente(self._area(ativo=False), self._em(2, 3)))

    def test_escola_seg_a_sex_7_12(self):
        from lwk_saude.area_service import vigente

        a = self._area(dias=[0, 1, 2, 3, 4], hora_inicio=(7, 0), hora_fim=(12, 0))
        self.assertTrue(vigente(a, self._em(0, 7, 0)))
        self.assertFalse(vigente(a, self._em(0, 12, 0)))  # fim do horário: deixa de valer (não é saída)
        self.assertFalse(vigente(a, self._em(5, 9, 0)))  # sábado

    def test_horario_que_vira_meia_noite(self):
        from lwk_saude.area_service import vigente

        a = self._area(dias=[0], hora_inicio=(22, 0), hora_fim=(6, 0))
        self.assertTrue(vigente(a, self._em(0, 23)))
        self.assertTrue(vigente(a, self._em(1, 5)))  # terça cedo, continuação da segunda
        self.assertFalse(vigente(a, self._em(1, 7)))


class VerificarAreaTests(SimpleTestCase):
    """Decisão dentro/fora: certeza, posição antiga, neutro sem aviso e transição atômica."""

    def setUp(self):
        self.agora = timezone.now()

    def _rodar(self, dist_m, precisao=10, estado="", estado_em=None, area_atual_id=None, atualizou=1, vigentes=True, pos_idade_s=30, **area_kw):
        from lwk_saude import area_service as ar

        area = SimpleNamespace(id=5, nome="CASA", latitude=-21.0, longitude=-48.0, raio_m=100, ativo=True, dias=None,
                               hora_inicio=None, hora_fim=None, avisar_saida=True, avisar_retorno=True, saida_individual=False,
                               reforco=False, dentro_desde=None)
        for k, v in area_kw.items():
            setattr(area, k, v)
        pessoa = SimpleNamespace(id=1, loja_id=19, localizacao_ativa=True, area_estado=estado, area_estado_em=estado_em,
                                 area_atual_id=area_atual_id, fora_da_area_desde=None, reforco_ligado=False)
        pos = SimpleNamespace(id=9, latitude=-21.0, longitude=-48.0, precisao_m=precisao, momento=self.agora - timedelta(seconds=pos_idade_s),
                              recebido_em=self.agora)
        areas_qs, pessoas_qs, locais, alertas = MagicMock(), MagicMock(), MagicMock(), MagicMock()
        areas_qs.filter.return_value = [area]
        pessoas_qs.filter.return_value.update.return_value = atualizou
        locais.filter.return_value.order_by.return_value = []
        alertas.filter.return_value.order_by.return_value.first.return_value = None
        alertas.filter.return_value.exists.return_value = False
        with patch.object(ar.AreaSegura, "objects", areas_qs), patch.object(ar.PessoaMonitorada, "objects", pessoas_qs), \
                patch.object(ar, "vigente", return_value=vigentes), \
                patch("lwk_saude.localizacao_service.ultima", return_value=pos), \
                patch("lwk_saude.localizacao_service.distancia_m", return_value=dist_m), \
                patch("lwk_saude.localizacao_service.endereco_em_cache", return_value=""), \
                patch("lwk_saude.models.Localizacao") as modelo_loc, \
                patch("lwk_saude.models.AlertaEnviado") as modelo_alerta, \
                patch.object(ar, "pedir_posicao") as pedir:
            modelo_loc.objects = locais
            modelo_alerta.objects = alertas
            cands = ar.verificar(pessoa, self.agora)
        return cands, pessoa, pedir

    def test_saida_com_certeza_avisa_uma_vez(self):
        cands, pessoa, _ = self._rodar(300, precisao=20, estado="dentro", estado_em=self.agora - timedelta(minutes=10), area_atual_id=5)
        self.assertEqual([c[0] for c in cands], ["fora_area"])
        self.assertEqual(cands[0][4]["distancia_m"], 300)
        self.assertEqual(pessoa.area_estado, "fora")

    def test_saida_clara_com_precisao_ruim_nao_espera(self):
        # Precisão de 80 m num raio de 100 m, mas a 400 m do centro: claramente fora.
        cands, _, pedir = self._rodar(400, precisao=80, estado="dentro", estado_em=self.agora - timedelta(minutes=10), area_atual_id=5)
        self.assertEqual([c[0] for c in cands], ["fora_area"])
        pedir.assert_not_called()

    def test_duvida_pede_posicao_nova(self):
        cands, _, pedir = self._rodar(120, precisao=60, estado="dentro", estado_em=self.agora - timedelta(minutes=10), area_atual_id=5)
        self.assertEqual(cands, [])
        pedir.assert_called_once()

    def test_outro_processo_ja_avisou(self):
        cands, _, _ = self._rodar(300, estado="dentro", estado_em=self.agora - timedelta(minutes=10), area_atual_id=5, atualizou=0)
        self.assertEqual(cands, [])  # UPDATE condicional não pegou: não avisa de novo

    def test_posicao_antiga_nao_muda_estado(self):
        cands, _, _ = self._rodar(300, estado="dentro", estado_em=self.agora, area_atual_id=5, pos_idade_s=60)
        self.assertEqual(cands, [])

    def test_neutro_nao_avisa_saida(self):
        cands, pessoa, _ = self._rodar(300, estado="neutro", estado_em=self.agora - timedelta(minutes=10))
        self.assertEqual(cands, [])
        self.assertEqual(pessoa.area_estado, "fora")

    def test_avisar_saida_desligado(self):
        cands, _, _ = self._rodar(300, estado="dentro", estado_em=self.agora - timedelta(minutes=10), area_atual_id=5, avisar_saida=False)
        self.assertEqual(cands, [])

    def test_retorno(self):
        cands, pessoa, _ = self._rodar(30, estado="fora", estado_em=self.agora - timedelta(minutes=10))
        self.assertEqual([c[0] for c in cands], ["voltou_area"])
        self.assertEqual(pessoa.area_estado, "dentro")

    def test_sem_area_vigente_neutraliza(self):
        from lwk_saude import area_service as ar

        with patch.object(ar, "neutralizar") as neutro:
            cands, _, _ = self._rodar(300, estado="dentro", estado_em=self.agora - timedelta(minutes=10), area_atual_id=5, vigentes=False)
        self.assertEqual(cands, [])
        neutro.assert_called()


class LinkMapaTests(SimpleTestCase):
    def test_posicao_abre_no_google_maps(self):
        from lwk_saude.localizacao_service import link_mapa

        self.assertEqual(
            link_mapa(-21.1234567, -48.9876543),
            "https://www.google.com/maps/search/?api=1&query=-21.123457,-48.987654",
        )


class MensagemSaidaAreaTests(SimpleTestCase):
    def test_campos_da_saida(self):
        from lwk_saude.mensagem_service import construir, texto_whatsapp

        agora = timezone.now()
        m = construir(SimpleNamespace(id=1, nome="P"), "fora_area", "", agora - timedelta(seconds=30), extra={
            "area": "CASA", "distancia": "350 m", "limite": "200 m", "precisao_m": 12, "mapa": "https://x",
            "endereco": "", "latitude": -21.1, "longitude": -48.2, "recebido_em": agora,
        })
        wa = texto_whatsapp(m)
        for trecho in ("Saída da área segura", "CASA", "Horário da detecção", "350 m", "Limite configurado", "cerca de 12 m", "-21.100000, -48.200000"):
            self.assertIn(trecho, wa)
        self.assertNotIn("sequestro", wa.lower())
        self.assertNotIn("desaparec", wa.lower())

    def test_saida_atrasada_avisa_mesmo_com_retorno_posterior(self):
        from lwk_saude.mensagem_service import construir, texto_whatsapp

        agora = timezone.now()
        m = construir(SimpleNamespace(id=1, nome="P"), "fora_area", "350 m de CASA", agora - timedelta(minutes=50), extra={
            "area": "CASA", "distancia": "350 m", "limite": "200 m", "precisao_m": 45, "mapa": "https://mapa",
            "endereco": "Rua Exemplo, 10", "latitude": -21.1, "longitude": -48.2,
            "recebido_em": agora, "atrasada": True, "ja_voltou": True,
        })
        wa = texto_whatsapp(m)
        self.assertIn("chegou atrasada", wa)
        self.assertIn("retorno à área segura", wa)
        self.assertIn("https://mapa", wa)
        self.assertIn("Rua Exemplo, 10", wa)

    def test_parada_fora_traz_mapa_e_e_prioritaria(self):
        from lwk_saude.entrega_service import PRIORITARIOS, grupo_prazo
        from lwk_saude.mensagem_service import construir, texto_whatsapp

        agora = timezone.now()
        m = construir(SimpleNamespace(id=1, nome="P"), "parou_fora", "CASA", agora - timedelta(minutes=6), extra={
            "area": "CASA", "distancia": "800 m", "parado_min": 8, "precisao_m": 15, "mapa": "https://mapa",
            "endereco": "Rua Nova, 20", "latitude": -21.2, "longitude": -48.3, "recebido_em": agora,
        })
        wa = texto_whatsapp(m)
        self.assertIn("Parada fora da área segura", wa)
        self.assertIn("outro endereço", wa)
        self.assertIn("https://mapa", wa)
        self.assertIn("Rua Nova, 20", wa)
        self.assertIn("parou_fora", PRIORITARIOS)
        self.assertEqual(grupo_prazo("parou_fora"), "seguranca")

    def test_teste_leva_o_link_da_posicao(self):
        from lwk_saude.mensagem_service import construir, texto_whatsapp

        m = construir(SimpleNamespace(id=1, nome="P"), "teste", extra={
            "contato": "Ana", "teste": True,
            "mapa": "https://www.google.com/maps/search/?api=1&query=-21.100000,-48.200000",
            "endereco": "Rua do teste", "precisao_m": 12,
            "latitude": -21.1, "longitude": -48.2,
        })
        wa = texto_whatsapp(m)
        self.assertIn("[TESTE]", wa)
        self.assertIn("Visualizar no mapa", wa)
        self.assertIn("google.com/maps", wa)
        self.assertIn("Rua do teste", wa)
        self.assertIn("não existe ocorrência real", wa.lower())

    def test_saida_e_prioritaria_depois_da_saude(self):
        from lwk_saude.entrega_service import CRITICOS, PRIORITARIOS, grupo_prazo

        self.assertIn("fora_area", PRIORITARIOS)
        self.assertNotIn("fora_area", CRITICOS)
        self.assertEqual(grupo_prazo("fora_area"), "seguranca")


class SaidaAtrasadaEParadaTests(SimpleTestCase):
    def _area(self):
        return SimpleNamespace(
            id=5, nome="CASA", latitude=-21.0, longitude=-48.0, raio_m=200, ativo=True,
            avisar_saida=True, avisar_retorno=True,
        )

    def test_posicao_atrasada_fora_avisa_sem_voltar_o_estado(self):
        from lwk_saude import area_service as ar

        agora = timezone.now()
        pessoa = SimpleNamespace(
            id=1, localizacao_ativa=True, area_estado="dentro",
            area_estado_em=agora - timedelta(minutes=5), fora_da_area_desde=None,
        )
        ponto = SimpleNamespace(
            id=3, latitude=-21.02, longitude=-48.02, precisao_m=45,
            momento=agora - timedelta(minutes=50), recebido_em=agora - timedelta(minutes=2),
        )
        locais, alertas = MagicMock(), MagicMock()
        locais.filter.return_value.order_by.return_value = [ponto]
        alertas.filter.return_value.exists.return_value = False
        with patch.object(ar.AreaSegura, "objects") as areas, \
                patch("lwk_saude.models.Localizacao") as modelo_loc, \
                patch("lwk_saude.models.AlertaEnviado") as modelo_alerta, \
                patch("lwk_saude.localizacao_service.distancia_m", return_value=400), \
                patch("lwk_saude.localizacao_service.endereco_em_cache", return_value="Rua Nova"), \
                patch("lwk_saude.localizacao_service.link_mapa", return_value="https://mapa"), \
                patch.object(ar, "vigente", return_value=True):
            areas.filter.return_value = [self._area()]
            modelo_loc.objects = locais
            modelo_alerta.objects = alertas
            cands = ar.saidas_atrasadas(pessoa, agora)
        self.assertEqual([c[0] for c in cands], ["fora_area"])
        self.assertTrue(cands[0][4]["atrasada"])
        self.assertTrue(cands[0][4]["ja_voltou"])
        self.assertEqual(cands[0][4]["mapa"], "https://mapa")
        self.assertEqual(pessoa.area_estado, "dentro")
        self.assertIsNone(pessoa.fora_da_area_desde)

    def test_parada_avisa_uma_vez_e_de_novo_so_em_outro_endereco(self):
        from lwk_saude import area_service as ar

        agora = timezone.now()
        pessoa = SimpleNamespace(
            id=1, localizacao_ativa=True, area_estado="fora",
            area_estado_em=agora - timedelta(minutes=20),
            fora_da_area_desde=agora - timedelta(minutes=20),
        )
        antigo = SimpleNamespace(latitude=-21.02, longitude=-48.02, precisao_m=15, momento=agora - timedelta(minutes=8), recebido_em=agora)
        atual = SimpleNamespace(id=9, latitude=-21.0201, longitude=-48.0201, precisao_m=15, momento=agora - timedelta(minutes=1), recebido_em=agora)

        def distancia(lat1, lon1, lat2, lon2):
            return 30 if abs(lat1 - lat2) < 0.01 else 800

        locais, alertas = MagicMock(), MagicMock()
        locais.filter.return_value.order_by.return_value = [atual, antigo]
        primeiro = MagicMock()
        primeiro.order_by.return_value.first.return_value = None
        alertas.filter.return_value = primeiro
        with patch.object(ar.AreaSegura, "objects") as areas, \
                patch("lwk_saude.models.Localizacao") as modelo_loc, \
                patch("lwk_saude.models.AlertaEnviado") as modelo_alerta, \
                patch("lwk_saude.localizacao_service.distancia_m", side_effect=distancia), \
                patch("lwk_saude.localizacao_service.endereco_em_cache", return_value=""), \
                patch("lwk_saude.localizacao_service.endereco_da_posicao", return_value="Rua Nova"), \
                patch("lwk_saude.localizacao_service.link_mapa", return_value="https://mapa"), \
                patch.object(ar, "vigente", return_value=True):
            areas.filter.return_value = [self._area()]
            modelo_loc.objects = locais
            modelo_alerta.objects = alertas
            cands = ar.parada_fora(pessoa, atual, agora)
        self.assertEqual([c[0] for c in cands], ["parou_fora"])
        self.assertGreaterEqual(cands[0][4]["parado_min"], 5)
        self.assertEqual(cands[0][4]["endereco"], "Rua Nova")

        mesmo_lugar = MagicMock()
        mesmo_lugar.contexto = {"localizacao": {"latitude": -21.0201, "longitude": -48.0201}}
        primeiro.order_by.return_value.first.return_value = mesmo_lugar
        with patch.object(ar.AreaSegura, "objects") as areas, \
                patch("lwk_saude.models.Localizacao") as modelo_loc, \
                patch("lwk_saude.models.AlertaEnviado") as modelo_alerta, \
                patch("lwk_saude.localizacao_service.distancia_m", side_effect=distancia), \
                patch.object(ar, "vigente", return_value=True):
            areas.filter.return_value = [self._area()]
            modelo_loc.objects = locais
            modelo_alerta.objects = alertas
            self.assertEqual(ar.parada_fora(pessoa, atual, agora), [])

        outro = SimpleNamespace(id=10, latitude=-21.08, longitude=-48.08, precisao_m=15, momento=agora - timedelta(minutes=1), recebido_em=agora)
        perto = SimpleNamespace(latitude=-21.0802, longitude=-48.0802, precisao_m=15, momento=agora - timedelta(minutes=8), recebido_em=agora)
        locais.filter.return_value.order_by.return_value = [outro, perto]
        with patch.object(ar.AreaSegura, "objects") as areas, \
                patch("lwk_saude.models.Localizacao") as modelo_loc, \
                patch("lwk_saude.models.AlertaEnviado") as modelo_alerta, \
                patch("lwk_saude.localizacao_service.distancia_m", side_effect=distancia), \
                patch("lwk_saude.localizacao_service.endereco_da_posicao", return_value="Outra rua"), \
                patch("lwk_saude.localizacao_service.link_mapa", return_value="https://mapa2"), \
                patch.object(ar, "vigente", return_value=True):
            areas.filter.return_value = [self._area()]
            modelo_loc.objects = locais
            modelo_alerta.objects = alertas
            de_novo = ar.parada_fora(pessoa, outro, agora)
        self.assertEqual([c[0] for c in de_novo], ["parou_fora"])
        self.assertEqual(de_novo[0][4]["endereco"], "Outra rua")

    def test_trajeto_manda_link_se_andou_e_calado_se_parou(self):
        from lwk_saude import area_service as ar

        agora = timezone.now()
        pessoa = SimpleNamespace(
            id=1, localizacao_ativa=True, area_estado="fora",
            area_estado_em=agora - timedelta(minutes=20),
            fora_da_area_desde=agora - timedelta(minutes=20),
        )
        pos = SimpleNamespace(
            id=9, latitude=-21.05, longitude=-48.05, precisao_m=15,
            momento=agora - timedelta(minutes=1), recebido_em=agora,
        )
        saida = MagicMock()
        saida.medido_em = agora - timedelta(minutes=12)
        saida.contexto = {"localizacao": {"latitude": -21.02, "longitude": -48.02}}

        def distancia(lat1, lon1, lat2, lon2):
            return 40 if abs(lat1 - lat2) < 0.01 else 800

        alertas = MagicMock()
        alertas.filter.return_value.order_by.return_value.first.return_value = saida
        with patch.object(ar.AreaSegura, "objects") as areas, \
                patch("lwk_saude.models.AlertaEnviado") as modelo_alerta, \
                patch("lwk_saude.localizacao_service.distancia_m", side_effect=distancia), \
                patch("lwk_saude.localizacao_service.endereco_em_cache", return_value=""), \
                patch("lwk_saude.localizacao_service.link_mapa", return_value="https://mapa"), \
                patch.object(ar, "vigente", return_value=True):
            areas.filter.return_value = [self._area()]
            modelo_alerta.objects = alertas
            andou = ar.trajeto_fora(pessoa, pos, agora, set())
        self.assertEqual([c[0] for c in andou], ["trajeto_fora"])
        self.assertEqual(andou[0][4]["mapa"], "https://mapa")

        saida.contexto = {"localizacao": {"latitude": -21.05, "longitude": -48.05}}
        with patch.object(ar.AreaSegura, "objects") as areas, \
                patch("lwk_saude.models.AlertaEnviado") as modelo_alerta, \
                patch("lwk_saude.localizacao_service.distancia_m", side_effect=distancia), \
                patch.object(ar, "vigente", return_value=True):
            areas.filter.return_value = [self._area()]
            modelo_alerta.objects = alertas
            self.assertEqual(ar.trajeto_fora(pessoa, pos, agora, set()), [])

        saida.medido_em = agora - timedelta(minutes=2)
        saida.contexto = {"localizacao": {"latitude": -21.02, "longitude": -48.02}}
        with patch.object(ar.AreaSegura, "objects") as areas, \
                patch("lwk_saude.models.AlertaEnviado") as modelo_alerta, \
                patch("lwk_saude.localizacao_service.distancia_m", side_effect=distancia), \
                patch.object(ar, "vigente", return_value=True):
            areas.filter.return_value = [self._area()]
            modelo_alerta.objects = alertas
            self.assertEqual(ar.trajeto_fora(pessoa, pos, agora, set()), [])

    def test_indisponivel_retorno_e_restabelecida_levam_o_link(self):
        from lwk_saude.mensagem_service import construir, texto_whatsapp

        agora = timezone.now()
        mapa = "https://www.google.com/maps/search/?api=1&query=-21.1,-48.2"
        for tipo, titulo in (
            ("sem_localizacao", "Localização indisponível"),
            ("voltou_area", "Retorno à área segura"),
            ("localizacao_ok", "Localização restabelecida"),
        ):
            wa = texto_whatsapp(construir(SimpleNamespace(id=1, nome="P"), tipo, "", agora, extra={
                "area": "CASA", "mapa": mapa, "endereco": "", "precisao_m": 20,
                "latitude": -21.1, "longitude": -48.2, "posicao_em": agora - timedelta(minutes=20),
                "posicao_antiga": tipo == "sem_localizacao", "desde": agora - timedelta(minutes=20),
                "prazo_min": 15, "modo": "Padrão",
            }))
            self.assertIn(titulo, wa)
            self.assertIn("google.com/maps", wa)

    def test_relogio_sem_sinal_leva_ultima_localizacao(self):
        from lwk_saude.mensagem_service import construir, texto_whatsapp

        agora = timezone.now()
        m = construir(SimpleNamespace(id=1, nome="P"), "relogio_sem_sinal", "", agora - timedelta(hours=1), extra={
            "bateria": "20% em 13:00", "outro": "comunicando normalmente",
            "mapa": "https://www.google.com/maps/search/?api=1&query=-21.1,-48.2",
            "endereco": "", "precisao_m": 18, "latitude": -21.1, "longitude": -48.2,
            "posicao_em": agora - timedelta(hours=1, minutes=5), "posicao_antiga": True,
        })
        wa = texto_whatsapp(m)
        self.assertIn("Relógio sem comunicação", wa)
        self.assertIn("Última localização conhecida", wa)
        self.assertIn("google.com/maps", wa)

    def test_saida_atrasada_nao_e_cancelada_no_envio(self):
        atrasada = _envio(1, tipo="fora_area")
        atrasada.alerta.contexto = {"atrasada": True}
        atrasada.alerta.pessoa.fora_da_area_desde = None
        self.assertEqual(es._situacao_resolvida(atrasada), "")

        atual = _envio(2, tipo="fora_area")
        atual.alerta.contexto = {}
        atual.alerta.pessoa.fora_da_area_desde = None
        self.assertIn("já tinha voltado", es._situacao_resolvida(atual))

        trajeto = _envio(3, tipo="trajeto_fora")
        trajeto.alerta.contexto = {}
        trajeto.alerta.pessoa.fora_da_area_desde = None
        self.assertIn("já tinha voltado", es._situacao_resolvida(trajeto))


@override_settings(CACHES=CACHE)
class PedirPosicaoIncertaTests(SimpleTestCase):
    def test_duvida_pede_outra_posicao_so_uma_vez(self):
        from django.core.cache import cache

        from lwk_saude import area_service as ar

        cache.clear()
        pessoa = SimpleNamespace(id=1, loja_id=19)
        pos = SimpleNamespace(precisao_m=80)
        with patch.object(ar, "precisao_insuficiente_agora", return_value=True):
            self.assertTrue(ar.pedir_se_incerta(pessoa, pos))
            self.assertFalse(ar.pedir_se_incerta(pessoa, pos))
        outra = SimpleNamespace(id=2, loja_id=19)
        with patch.object(ar, "precisao_insuficiente_agora", return_value=False):
            self.assertFalse(ar.pedir_se_incerta(outra, pos))
