"""Recuperação auditável de frequência cardíaca a partir de alerta comprovado."""
import unittest
from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.alerta_service import verificar_pessoa
from lwk_saude.dispositivo_service import receber_medicoes
from lwk_saude.frequencia_service import historico_item, serie_canonica
from lwk_saude.models import AlertaEnviado, AuditoriaMedicao, Dispositivo, EnvioNotificacao, Medicao, Ocorrencia, PessoaMonitorada
from lwk_saude.recuperacao_service import chave_recuperacao, recuperar_fc_do_alerta
from tenants.middleware import set_current_loja_id, set_current_tenant_db


class RecuperacaoCamposTests(SimpleTestCase):
    def test_chave_estavel_por_alerta(self):
        self.assertEqual(chave_recuperacao(1599), "recuperacao-fc-alerta-1599")


class RecuperacaoGravacaoTests(unittest.TestCase):
    databases = set()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import os

        if os.environ.get("LWK_SAUDE_TESTE_GRAVACAO") != "1":
            raise unittest.SkipTest("gravação isolada: execute lwk_saude/tests/executar_integridade_fc.py")
        tabelas = set(connection.introspection.table_names())
        if "lwk_saude_medicao" not in tabelas:
            raise unittest.SkipTest("tabelas de lwk_saude ausentes neste banco de teste")

    def setUp(self):
        set_current_loja_id(1)
        set_current_tenant_db("default")
        self._loja_ok = patch("superadmin.models.Loja.objects")
        loja_objects = self._loja_ok.start()
        loja_objects.using.return_value.filter.return_value.exists.return_value = True
        self.agora = timezone.now()
        self.captura = (self.agora - timedelta(hours=2)).replace(microsecond=7000)
        self.recebido = self.captura + timedelta(minutes=35, seconds=40)
        self.enviado = self.recebido - timedelta(milliseconds=394)
        self.pessoa = PessoaMonitorada.objects.create(
            nome="TESTE RECUPERACAO",
            fc_maxima=125,
            fc_minima=40,
            loja_id=1,
            alertas_verificados_ate=self.agora - timedelta(minutes=10),
        )
        self.relogio = Dispositivo.objects.create(
            pessoa=self.pessoa,
            tipo="relogio",
            nome="Relógio teste",
            token_hash="c" * 64,
            loja_id=1,
        )
        self.alerta = AlertaEnviado.objects.create(
            pessoa=self.pessoa,
            loja_id=1,
            tipo="fc_alta",
            valor="127 bpm",
            medido_em=self.captura,
            recebido_em=self.recebido,
            enviado_aparelho_em=self.enviado,
            mensagem="Frequência cardíaca alta: 127 bpm",
            contexto={"limites": {"fc_maxima": 125}, "dispositivo": "relógio"},
        )
        Medicao.objects.create(
            pessoa=self.pessoa, dispositivo=self.relogio, loja_id=1,
            tipo="frequencia_cardiaca", chave="relogio-fc-m-outro",
            inicio=self.captura + timedelta(minutes=12),
            fim=self.captura + timedelta(minutes=12),
            momento=self.captura + timedelta(minutes=12),
            valor=80, valor_min=78, valor_max=82, fonte="relogio",
        )

    def tearDown(self):
        self._loja_ok.stop()
        set_current_loja_id(None)
        set_current_tenant_db("default")
        AuditoriaMedicao.objects.all_without_filter().all().delete()
        EnvioNotificacao.objects.all_without_filter().all().delete()
        AlertaEnviado.objects.all_without_filter().all().delete()
        Ocorrencia.objects.all_without_filter().all().delete()
        Medicao.objects.all_without_filter().all().delete()
        Dispositivo.objects.all_without_filter().all().delete()
        PessoaMonitorada.objects.all_without_filter().all().delete()

    def _recuperar(self):
        return recuperar_fc_do_alerta(
            self.pessoa,
            self.alerta.id,
            responsavel="homologacao LWK Saude",
            motivo="lote comum apagou a medicao prioritaria depois do alerta",
        )

    def test_recupera_somente_campos_comprovados(self):
        resultado = self._recuperar()
        self.assertTrue(resultado["criada"])
        gravada = Medicao.objects.get(chave=chave_recuperacao(self.alerta.id))
        self.assertEqual(gravada.valor, 127)
        self.assertEqual(gravada.momento, self.captura)
        self.assertEqual(gravada.recebido_em, self.recebido)
        self.assertEqual(gravada.enviado_em, self.enviado)
        self.assertIsNone(gravada.valor_min)
        self.assertIsNone(gravada.valor_max)
        self.assertEqual(gravada.detalhe, "")
        self.assertTrue(gravada.importacao)
        self.assertEqual(gravada.origem, "recuperacao_historica")
        self.assertIn("recuperacao_historica=1", gravada.observacao)
        self.assertIn(f"alerta_id={self.alerta.id}", gravada.observacao)
        auditoria = AuditoriaMedicao.objects.get(medicao_id=gravada.id)
        self.assertEqual(auditoria.acao, "recuperado")
        self.assertEqual(auditoria.depois["valor_min"], None)
        self.assertEqual(auditoria.depois["qualidade"], None)
        self.assertEqual(auditoria.usuario_nome, "homologacao LWK Saude")

    def test_recuperacao_e_idempotente_e_nao_altera_o_alerta(self):
        primeiro = self._recuperar()
        segundo = self._recuperar()
        self.assertTrue(primeiro["criada"])
        self.assertFalse(segundo["criada"])
        self.assertEqual(Medicao.objects.filter(chave=chave_recuperacao(self.alerta.id)).count(), 1)
        self.alerta.refresh_from_db()
        self.assertEqual(self.alerta.valor, "127 bpm")
        self.assertEqual(self.alerta.mensagem, "Frequência cardíaca alta: 127 bpm")
        self.assertIsNone(self.alerta.ocorrencia_id)

    def test_nao_gera_alerta_ocorrencia_nem_envio(self):
        self._recuperar()
        loja = type("Loja", (), {"id": 1, "nome": "TESTE"})()
        with patch("lwk_saude.alerta_service.disparar") as disparar:
            verificar_pessoa(loja, self.pessoa, agora=timezone.now())
        self.assertFalse(disparar.called)
        self.assertEqual(AlertaEnviado.objects.filter(pessoa=self.pessoa).count(), 1)
        self.assertEqual(Ocorrencia.objects.filter(pessoa=self.pessoa).count(), 0)
        self.assertEqual(EnvioNotificacao.objects.filter(alerta__pessoa=self.pessoa).count(), 0)

    def test_historico_nao_inventa_extremos_nem_qualidade(self):
        self._recuperar()
        gravada = Medicao.objects.get(chave=chave_recuperacao(self.alerta.id))
        canon = serie_canonica([gravada])
        self.assertEqual(canon[0].valor, 127)
        self.assertIsNone(canon[0].minuto_min)
        self.assertIsNone(canon[0].minuto_max)
        item = historico_item(self.pessoa, canon[0], [], [])
        self.assertEqual(item["bpm"], 127)
        self.assertIsNone(item["bpm_min"])
        self.assertIsNone(item["bpm_max"])
        self.assertTrue(item["recuperada"])
        self.assertEqual(item["origem"], "Medição histórica recuperada")
        self.assertIn("medição histórica recuperada", item["situacao"])

    def test_lote_posterior_nao_apaga_a_recuperada(self):
        self._recuperar()
        minuto = (self.captura + timedelta(minutes=20)).replace(second=0, microsecond=0)
        receber_medicoes(
            self.relogio,
            [{
                "tipo": "frequencia_cardiaca",
                "chave": f"relogio-fc-m-{int(minuto.timestamp())}",
                "inicio": minuto.replace(second=10).isoformat(),
                "fim": minuto.replace(second=10).isoformat(),
                "valor": 76,
                "valor_min": 74,
                "valor_max": 78,
                "gravado_no_hc": (minuto + timedelta(seconds=12)).isoformat(),
                "lido_em": (minuto + timedelta(seconds=13)).isoformat(),
                "origem": "LWK Saúde (relógio)",
                "aparelho": "relógio",
            }],
            "0.4.14",
            enviado_em=timezone.now().isoformat(),
        )
        self.assertTrue(Medicao.objects.filter(chave=chave_recuperacao(self.alerta.id), valor=127).exists())
        self.assertTrue(Medicao.objects.filter(chave="relogio-fc-m-outro", valor=80).exists())

    def test_alerta_de_teste_nao_recupera(self):
        self.alerta.contexto = {"teste": True}
        self.alerta.valor = "175 bpm"
        self.alerta.mensagem = "TESTE FC"
        self.alerta.save(update_fields=["contexto", "valor", "mensagem"])
        with self.assertRaises(ValueError):
            self._recuperar()
        self.assertFalse(Medicao.objects.filter(chave=chave_recuperacao(self.alerta.id)).exists())

    def test_chave_teste_falsa_nao_bloqueia_alerta_real(self):
        self.alerta.contexto = {"teste": False, "limites": {"fc_maxima": 125}}
        self.alerta.save(update_fields=["contexto"])
        resultado = self._recuperar()
        self.assertTrue(resultado["criada"])
        self.assertTrue(Medicao.objects.filter(chave=chave_recuperacao(self.alerta.id), valor=127).exists())


def executar_recuperacao():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RecuperacaoGravacaoTests)
    resultado = unittest.TextTestRunner(verbosity=2).run(suite)
    if not resultado.wasSuccessful():
        raise SystemExit(1)
    return resultado
