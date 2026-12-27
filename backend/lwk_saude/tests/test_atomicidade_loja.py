"""Atomicidade no schema da loja. A reversão no alias default não desfaz a gravação do tenant."""
import inspect
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.db import connections, transaction
from django.test import SimpleTestCase, TransactionTestCase

from lwk_saude.atomicidade import apos_commit, atomic_loja, banco_da_gravacao
from tenants.middleware import set_current_tenant_db


class BancoDaGravacaoTests(SimpleTestCase):
    def tearDown(self):
        set_current_tenant_db("default")

    def test_savepoint_sem_alias_aponta_para_default(self):
        padrao = inspect.signature(transaction.savepoint).parameters["using"].default
        self.assertIn(padrao, (None, "default", transaction.DEFAULT_DB_ALIAS))

    def test_alias_vem_do_objeto_ou_do_contexto_da_loja(self):
        set_current_tenant_db("loja_48664516880")
        self.assertEqual(banco_da_gravacao(), "loja_48664516880")
        obj = SimpleNamespace(_state=SimpleNamespace(db="loja_48664516880"))
        self.assertEqual(banco_da_gravacao(obj), "loja_48664516880")

    def test_atomic_loja_abre_transacao_no_alias_da_loja(self):
        set_current_tenant_db("loja_48664516880")
        with patch("lwk_saude.atomicidade.transaction.atomic") as atomic:
            atomic_loja()
        atomic.assert_called_once_with(using="loja_48664516880")

    def test_apos_commit_espera_o_bloco_atomico_da_loja(self):
        set_current_tenant_db("loja_48664516880")
        chamado = []
        conexao = SimpleNamespace(in_atomic_block=True)
        with patch("lwk_saude.atomicidade.transaction.get_connection", return_value=conexao) as get_conn, \
                patch("lwk_saude.atomicidade.transaction.on_commit") as on_commit:
            apos_commit(lambda: chamado.append(1))
        get_conn.assert_called_with(using="loja_48664516880")
        on_commit.assert_called_once()
        self.assertEqual(on_commit.call_args.kwargs.get("using") or on_commit.call_args[1].get("using"), "loja_48664516880")
        self.assertEqual(chamado, [])

    def test_apos_commit_roda_na_hora_fora_de_transacao(self):
        set_current_tenant_db("loja_48664516880")
        chamado = []
        conexao = SimpleNamespace(in_atomic_block=False)
        with patch("lwk_saude.atomicidade.transaction.get_connection", return_value=conexao):
            apos_commit(lambda: chamado.append(1))
        self.assertEqual(chamado, [1])


class FalhaNaGravacaoTests(SimpleTestCase):
    def tearDown(self):
        set_current_tenant_db("default")

    def test_falha_ao_criar_envio_nao_despacha(self):
        from lwk_saude import alerta_service as als

        pessoa = SimpleNamespace(id=1, loja_id=19, _state=SimpleNamespace(db="loja_48664516880"), nome="TESTE")
        loja = SimpleNamespace(id=19, nome="X", database_name="loja_48664516880")
        alerta = MagicMock()
        with patch.object(als, "DestinoAlerta") as Destino, \
                patch.object(als, "AlertaEnviado", return_value=alerta), \
                patch("lwk_saude.mensagem_service.construir", return_value={}), \
                patch("lwk_saude.mensagem_service.texto_whatsapp", return_value="t"), \
                patch("lwk_saude.mensagem_service.html_email", return_value=""), \
                patch("lwk_saude.entrega_service.criar_envios", side_effect=RuntimeError("falha envio")), \
                patch("lwk_saude.entrega_service.despachar") as despachar, \
                patch("lwk_saude.atomicidade.atomic_loja") as atomic:
            atomic.return_value.__enter__.return_value = None
            atomic.return_value.__exit__.return_value = False
            Destino.objects.filter.return_value.select_related.return_value = []
            with self.assertRaises(RuntimeError):
                als.disparar(loja, pessoa, "fc_alta", "140", destinos=[], extra={"teste": True})
        despachar.assert_not_called()
        atomic.assert_called()

    def test_falha_ao_gravar_alerta_nao_cria_envio_nem_despacha(self):
        from lwk_saude import alerta_service as als

        pessoa = SimpleNamespace(id=1, loja_id=19, _state=SimpleNamespace(db="loja_48664516880"), nome="TESTE")
        loja = SimpleNamespace(id=19, nome="X", database_name="loja_48664516880")
        alerta = MagicMock()
        alerta.save.side_effect = RuntimeError("falha alerta")
        with patch.object(als, "DestinoAlerta") as Destino, \
                patch.object(als, "AlertaEnviado", return_value=alerta), \
                patch("lwk_saude.mensagem_service.construir", return_value={}), \
                patch("lwk_saude.mensagem_service.texto_whatsapp", return_value="t"), \
                patch("lwk_saude.mensagem_service.html_email", return_value=""), \
                patch("lwk_saude.entrega_service.criar_envios") as criar, \
                patch("lwk_saude.entrega_service.despachar") as despachar, \
                patch("lwk_saude.atomicidade.atomic_loja") as atomic:
            atomic.return_value.__enter__.return_value = None
            atomic.return_value.__exit__.return_value = False
            Destino.objects.filter.return_value.select_related.return_value = []
            with self.assertRaises(RuntimeError):
                als.disparar(loja, pessoa, "fc_alta", "140", destinos=[], extra={"teste": True})
        criar.assert_not_called()
        despachar.assert_not_called()

    def test_agendar_verificacao_nao_enfileira_durante_transacao_aberta(self):
        from lwk_saude.alerta_service import agendar_verificacao

        pessoa = SimpleNamespace(id=1, loja_id=19, _state=SimpleNamespace(db="loja_48664516880"))
        conexao = SimpleNamespace(in_atomic_block=True)
        with patch("lwk_saude.atomicidade.transaction.get_connection", return_value=conexao), \
                patch("lwk_saude.atomicidade.transaction.on_commit") as on_commit, \
                patch("lwk_saude.filas.enfileirar") as enfileirar:
            agendar_verificacao(pessoa)
        on_commit.assert_called_once()
        enfileirar.assert_not_called()

    def test_receber_medicoes_usa_atomic_da_loja(self):
        from lwk_saude import dispositivo_service as ds

        dispositivo = SimpleNamespace(
            pessoa=SimpleNamespace(id=1, localizacao_ativa=False),
            tipo="relogio", loja_id=19, _state=SimpleNamespace(db="loja_48664516880"),
            ultimo_contato_em=None, ultima_medicao_em=None, versao_app="", nome="", modelo="",
        )
        with patch.object(ds, "_medicao_valida", return_value=None), \
                patch.object(ds, "_resumir_fc_relogio", return_value=[]), \
                patch.object(ds, "_gravar_medicoes", return_value=(0, 0)) as gravar, \
                patch.object(ds, "_apagar_fc_solta"), \
                patch.object(ds, "_aceitas_persistidas", return_value=[]), \
                patch.object(ds, "limites_da_pessoa", return_value={}), \
                patch("lwk_saude.atomicidade.atomic_loja") as atomic:
            atomic.return_value.__enter__.return_value = None
            atomic.return_value.__exit__.return_value = False
            ds.receber_medicoes(dispositivo, [])
        atomic.assert_called()
        gravar.assert_called_once()

    def test_falha_ao_gravar_medicao_nao_segue_para_aceite(self):
        from lwk_saude import dispositivo_service as ds

        dispositivo = SimpleNamespace(
            pessoa=SimpleNamespace(id=1, localizacao_ativa=False),
            tipo="relogio", loja_id=19, _state=SimpleNamespace(db="loja_48664516880"),
        )
        with patch.object(ds, "_medicao_valida", return_value=None), \
                patch.object(ds, "_resumir_fc_relogio", return_value=[]), \
                patch.object(ds, "_gravar_medicoes", side_effect=RuntimeError("falha medicao")), \
                patch.object(ds, "_aceitas_persistidas") as aceitas, \
                patch("lwk_saude.atomicidade.atomic_loja") as atomic:
            atomic.return_value.__enter__.return_value = None
            atomic.return_value.__exit__.return_value = False
            with self.assertRaises(RuntimeError):
                ds.receber_medicoes(dispositivo, [])
        aceitas.assert_not_called()


class ReversaoDuasConexoesTests(TransactionTestCase):
    """Reproduz o procedimento da homologação: savepoint no default e gravação em outro alias."""

    databases = {"default", "suporte"}
    alias = "suporte"

    def setUp(self):
        with connections[self.alias].cursor() as cursor:
            cursor.execute("CREATE TABLE IF NOT EXISTS lwk_atomic_t (id integer primary key, v text)")
            cursor.execute("DELETE FROM lwk_atomic_t")

    def _contar(self) -> int:
        with connections[self.alias].cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM lwk_atomic_t")
            return cursor.fetchone()[0]

    def test_savepoint_no_default_nao_desfaz_gravacao_no_alias_da_loja(self):
        sid = transaction.savepoint()
        with connections[self.alias].cursor() as cursor:
            cursor.execute("INSERT INTO lwk_atomic_t (v) VALUES ('medicao')")
        transaction.savepoint_rollback(sid)
        self.assertEqual(self._contar(), 1)

    def test_atomic_no_alias_da_loja_desfaz_medicao_alerta_e_envio(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic(using=self.alias):
                with connections[self.alias].cursor() as cursor:
                    cursor.execute("INSERT INTO lwk_atomic_t (v) VALUES ('medicao')")
                    cursor.execute("INSERT INTO lwk_atomic_t (v) VALUES ('alerta')")
                    cursor.execute("INSERT INTO lwk_atomic_t (v) VALUES ('envio')")
                raise RuntimeError("falha na gravacao")
        self.assertEqual(self._contar(), 0)

    def test_on_commit_da_loja_nao_dispara_quando_a_transacao_reverte(self):
        chamado = []
        with self.assertRaises(RuntimeError):
            with transaction.atomic(using=self.alias):
                with connections[self.alias].cursor() as cursor:
                    cursor.execute("INSERT INTO lwk_atomic_t (v) VALUES ('envio')")
                transaction.on_commit(lambda: chamado.append("despachar"), using=self.alias)
                raise RuntimeError("falha no envio")
        self.assertEqual(chamado, [])
        self.assertEqual(self._contar(), 0)

    def test_on_commit_da_loja_dispara_depois_da_confirmacao(self):
        chamado = []
        with transaction.atomic(using=self.alias):
            with connections[self.alias].cursor() as cursor:
                cursor.execute("INSERT INTO lwk_atomic_t (v) VALUES ('envio')")
            transaction.on_commit(lambda: chamado.append("despachar"), using=self.alias)
            self.assertEqual(chamado, [])
        self.assertEqual(chamado, ["despachar"])
        self.assertEqual(self._contar(), 1)
