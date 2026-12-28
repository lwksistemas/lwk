"""Integridade das medições cardíacas: lote comum não apaga minuto já gravado."""
import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.db import connection
from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.alerta_service import candidatos_fc, fc_confirmada
from lwk_saude.dispositivo_service import (
    _apagar_fc_solta,
    _e_leitura_fc_solta,
    _mesclar_fc_minuto,
    _resumir_fc_relogio,
    receber_medicoes,
)
from lwk_saude.frequencia_service import serie_canonica
from lwk_saude.models import Dispositivo, Medicao, PessoaMonitorada
from tenants.middleware import set_current_loja_id, set_current_tenant_db


def _pessoa(maxima=125, minima=40):
    return SimpleNamespace(fc_maxima=maxima, fc_minima=minima, localizacao_ativa=False)


def _fc(inicio, valor, chave="relogio-fc-x", valor_min=None, valor_max=None, detalhe="", gravado=None):
    return {
        "tipo": "frequencia_cardiaca",
        "chave": chave,
        "inicio": inicio,
        "fim": inicio,
        "valor": valor,
        "valor_min": valor_min,
        "valor_max": valor_max,
        "detalhe": detalhe,
        "observacao": "",
        "origem": "LWK Saúde (relógio)",
        "aparelho": "relógio",
        "gravado_no_hc": gravado or inicio,
        "momento": inicio,
        "lido_em": inicio,
        "enviado_em": inicio,
        "fonte": "relogio",
        "importacao": False,
        "valor2": None,
    }


class IntegridadeResumoTests(SimpleTestCase):
    def setUp(self):
        self.pessoa = _pessoa()
        self.minuto = timezone.now().replace(second=0, microsecond=0)

    def test_consolidacao_preserva_extremos_diferentes(self):
        saida = _resumir_fc_relogio(
            [
                _fc(self.minuto + timedelta(seconds=5), 80, valor_min=72, valor_max=84),
                _fc(self.minuto + timedelta(seconds=40), 110, valor_min=104, valor_max=127),
            ],
            self.pessoa,
        )
        self.assertEqual(len(saida), 1)
        self.assertEqual(saida[0]["valor_min"], 72)
        self.assertEqual(saida[0]["valor_max"], 127)
        self.assertEqual(saida[0]["valor"], 110)

    def test_frequencia_abaixo_do_minimo_permanece_no_minuto(self):
        saida = _resumir_fc_relogio(
            [
                _fc(self.minuto + timedelta(seconds=8), 38),
                _fc(self.minuto + timedelta(seconds=50), 72),
            ],
            self.pessoa,
        )
        self.assertEqual(saida[0]["valor"], 38)
        self.assertEqual(saida[0]["valor_min"], 38)
        self.assertEqual(saida[0]["valor_max"], 72)

    def test_qualidade_invalida_nao_substitui_medicao_valida(self):
        saida = _resumir_fc_relogio(
            [
                _fc(self.minuto + timedelta(seconds=10), 88, detalhe=""),
                _fc(self.minuto + timedelta(seconds=40), 140, detalhe="NO_CONTACT"),
            ],
            self.pessoa,
        )
        self.assertEqual(saida[0]["valor"], 88)
        self.assertEqual(saida[0]["valor_max"], 88)
        self.assertFalse(fc_confirmada(140, "NO_CONTACT"))

    def test_mescla_nao_fica_sempre_com_o_maior_valor(self):
        atual = _fc(self.minuto + timedelta(seconds=50), 82, valor_min=70, valor_max=90)
        nova = _fc(self.minuto + timedelta(seconds=10), 78, valor_min=74, valor_max=80)
        mescla = _mesclar_fc_minuto(atual, nova, self.pessoa)
        self.assertEqual(mescla["valor"], 82)
        self.assertEqual(mescla["valor_min"], 70)
        self.assertEqual(mescla["valor_max"], 90)

    def test_linha_consolidada_nao_e_leitura_solta(self):
        self.assertTrue(_e_leitura_fc_solta("relogio-fc-1798421751"))
        self.assertFalse(_e_leitura_fc_solta("relogio-fc-m-1798421700"))

    def test_relatorio_canonico_usa_extremos_do_minuto(self):
        ponto = SimpleNamespace(
            id=1,
            momento=self.minuto,
            valor=110,
            valor_min=104,
            valor_max=127,
            fonte="relogio",
            origem="LWK Saúde (relógio)",
            aparelho="relógio",
            detalhe="",
            recebido_em=self.minuto,
        )
        canon = serie_canonica([ponto])
        self.assertEqual(len(canon), 1)
        self.assertEqual(canon[0].valor_max, 127)
        self.assertEqual(canon[0].valor_min, 104)
        candidatos = candidatos_fc(self.pessoa, canon)
        self.assertEqual(candidatos[0][2], 127)


class IntegridadeGravacaoTests(unittest.TestCase):
    """Gravação real. Roda com as tabelas de lwk_saude já migradas no banco default de teste."""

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
        self.minuto = self.agora.replace(second=0, microsecond=0) - timedelta(minutes=5)
        self.pessoa = PessoaMonitorada.objects.create(
            nome="TESTE INTEGRIDADE",
            fc_maxima=125,
            fc_minima=40,
            loja_id=1,
        )
        self.relogio = Dispositivo.objects.create(
            pessoa=self.pessoa,
            tipo="relogio",
            nome="Relógio teste",
            token_hash="a" * 64,
            loja_id=1,
        )
        self.celular = Dispositivo.objects.create(
            pessoa=self.pessoa,
            tipo="celular",
            nome="Celular teste",
            token_hash="b" * 64,
            loja_id=1,
        )

    def tearDown(self):
        self._loja_ok.stop()
        set_current_loja_id(None)
        set_current_tenant_db("default")
        Medicao.objects.all_without_filter().all().delete()
        Dispositivo.objects.all_without_filter().all().delete()
        PessoaMonitorada.objects.all_without_filter().all().delete()

    def _iso(self, dt):
        return dt.isoformat()

    def _item(self, inicio, valor, chave, **extra):
        item = {
            "tipo": "frequencia_cardiaca",
            "chave": chave,
            "inicio": self._iso(inicio),
            "fim": self._iso(inicio),
            "valor": valor,
            "gravado_no_hc": self._iso(extra.pop("gravado", inicio + timedelta(seconds=2))),
            "lido_em": self._iso(extra.pop("lido", inicio + timedelta(seconds=3))),
            "origem": extra.pop("origem", "LWK Saúde (relógio)"),
            "aparelho": extra.pop("aparelho", "relógio"),
        }
        item.update(extra)
        return item

    def _chave_minuto(self, inicio):
        minuto = inicio.replace(second=0, microsecond=0)
        return f"relogio-fc-m-{int(minuto.timestamp())}"

    def _fc_minuto(self, inicio):
        return Medicao.objects.filter(
            pessoa=self.pessoa,
            tipo="frequencia_cardiaca",
            chave=self._chave_minuto(inicio),
        ).first()

    def _receber(self, dispositivo, itens):
        return receber_medicoes(dispositivo, itens, "0.4.14", enviado_em=self._iso(timezone.now()))

    def test_prioritaria_127_sobrevive_a_lote_comum_sem_aquele_minuto(self):
        captura = self.minuto.replace(second=51, microsecond=7000)
        self._receber(self.relogio, [self._item(captura, 127, self._chave_minuto(captura), valor_min=127, valor_max=127)])
        outro = self.minuto + timedelta(minutes=1)
        self._receber(
            self.relogio,
            [self._item(outro.replace(second=12), 80, self._chave_minuto(outro), valor_min=78, valor_max=82)],
        )
        gravada = self._fc_minuto(captura)
        self.assertIsNotNone(gravada)
        self.assertEqual(gravada.valor, 127)
        self.assertEqual(Medicao.objects.filter(pessoa=self.pessoa, tipo="frequencia_cardiaca").count(), 2)

    def test_prioritaria_seguida_de_consolidacao_do_mesmo_minuto(self):
        captura = self.minuto.replace(second=51, microsecond=7000)
        self._receber(self.relogio, [self._item(captura, 127, self._chave_minuto(captura))])
        self._receber(
            self.relogio,
            [self._item(
                self.minuto.replace(second=59),
                110,
                self._chave_minuto(self.minuto),
                valor_min=104,
                valor_max=123,
                gravado=self.minuto + timedelta(seconds=70),
            )],
        )
        gravada = self._fc_minuto(captura)
        self.assertEqual(gravada.valor, 127)
        self.assertEqual(gravada.valor_min, 104)
        self.assertEqual(gravada.valor_max, 127)

    def test_lote_incompleto_nao_apaga_minutos_ausentes(self):
        m1 = self.minuto
        m2 = self.minuto + timedelta(minutes=1)
        m3 = self.minuto + timedelta(minutes=2)
        self._receber(self.relogio, [
            self._item(m1.replace(second=10), 80, self._chave_minuto(m1)),
            self._item(m2.replace(second=10), 81, self._chave_minuto(m2)),
            self._item(m3.replace(second=10), 82, self._chave_minuto(m3)),
        ])
        self._receber(self.relogio, [self._item(m2.replace(second=40), 83, self._chave_minuto(m2))])
        self.assertEqual(Medicao.objects.filter(pessoa=self.pessoa, tipo="frequencia_cardiaca").count(), 3)
        self.assertEqual(self._fc_minuto(m1).valor, 80)
        self.assertEqual(self._fc_minuto(m3).valor, 82)

    def test_lotes_sobrepostos_unem_extremos(self):
        m = self.minuto
        self._receber(self.relogio, [self._item(m.replace(second=10), 80, self._chave_minuto(m), valor_min=76, valor_max=84)])
        self._receber(self.relogio, [
            self._item(m.replace(second=40), 90, self._chave_minuto(m), valor_min=88, valor_max=95, gravado=m + timedelta(seconds=50)),
            self._item((m + timedelta(minutes=1)).replace(second=10), 70, self._chave_minuto(m + timedelta(minutes=1))),
        ])
        gravada = self._fc_minuto(m)
        self.assertEqual(gravada.valor_min, 76)
        self.assertEqual(gravada.valor_max, 95)
        self.assertIsNotNone(self._fc_minuto(m + timedelta(minutes=1)))

    def test_lote_fora_de_ordem_nao_substitui_informacao_mais_completa(self):
        m = self.minuto
        self._receber(self.relogio, [self._item(
            m.replace(second=50), 88, self._chave_minuto(m), valor_min=80, valor_max=96,
            gravado=m + timedelta(seconds=55),
        )])
        self._receber(self.relogio, [self._item(
            m.replace(second=5), 70, f"relogio-fc-{int((m.replace(second=5)).timestamp())}",
            gravado=m + timedelta(seconds=6),
        )])
        gravada = self._fc_minuto(m)
        self.assertEqual(gravada.valor, 88)
        self.assertEqual(gravada.valor_min, 70)
        self.assertEqual(gravada.valor_max, 96)

    def test_reenvio_do_mesmo_lote_nao_duplica(self):
        m = self.minuto
        lote = [self._item(m.replace(second=10), 80, self._chave_minuto(m), valor_min=78, valor_max=82)]
        self._receber(self.relogio, lote)
        self._receber(self.relogio, lote)
        self.assertEqual(Medicao.objects.filter(pessoa=self.pessoa, tipo="frequencia_cardiaca").count(), 1)
        self.assertEqual(self._fc_minuto(m).valor_max, 82)

    def test_envio_simultaneo_pelas_duas_rotas_nao_perde_extremos(self):
        m = self.minuto
        direta = [self._item(m.replace(second=20), 127, self._chave_minuto(m), valor_min=120, valor_max=127)]
        bluetooth = [self._item(
            m.replace(second=40), 110, self._chave_minuto(m), valor_min=104, valor_max=118,
            gravado=m + timedelta(seconds=45),
        )]
        self._receber(self.relogio, direta)
        self._receber(self.celular, bluetooth)
        gravada = self._fc_minuto(m)
        self.assertEqual(Medicao.objects.filter(pessoa=self.pessoa, chave=self._chave_minuto(m)).count(), 1)
        self.assertEqual(gravada.valor, 127)
        self.assertEqual(gravada.valor_min, 104)
        self.assertEqual(gravada.valor_max, 127)

    def test_qualidade_invalida_nao_apaga_nem_confirma_alerta(self):
        m = self.minuto
        self._receber(self.relogio, [self._item(m.replace(second=10), 88, self._chave_minuto(m))])
        self._receber(self.relogio, [self._item(
            m.replace(second=40), 140, self._chave_minuto(m), detalhe="NO_CONTACT",
            gravado=m + timedelta(seconds=45),
        )])
        gravada = self._fc_minuto(m)
        self.assertEqual(gravada.valor, 88)
        self.assertEqual(candidatos_fc(self.pessoa, [gravada]), [])

    def test_falha_na_gravacao_nao_apaga_medicao_anterior(self):
        m = self.minuto
        self._receber(self.relogio, [self._item(m.replace(second=10), 127, self._chave_minuto(m))])
        outro = m + timedelta(minutes=1)
        with patch("lwk_saude.dispositivo_service.Medicao.objects.bulk_create", side_effect=RuntimeError("falha teste")):
            with self.assertRaises(RuntimeError):
                self._receber(self.relogio, [self._item(outro.replace(second=10), 80, self._chave_minuto(outro))])
        self.assertEqual(self._fc_minuto(m).valor, 127)
        self.assertIsNone(self._fc_minuto(outro))

    def test_reprocessamento_apos_falha_grava_o_lote(self):
        m = self.minuto
        self._receber(self.relogio, [self._item(m.replace(second=10), 127, self._chave_minuto(m))])
        outro = m + timedelta(minutes=1)
        lote = [self._item(outro.replace(second=10), 80, self._chave_minuto(outro))]
        with patch("lwk_saude.dispositivo_service.Medicao.objects.bulk_create", side_effect=RuntimeError("falha teste")):
            with self.assertRaises(RuntimeError):
                self._receber(self.relogio, lote)
        self._receber(self.relogio, lote)
        self.assertEqual(self._fc_minuto(m).valor, 127)
        self.assertEqual(self._fc_minuto(outro).valor, 80)

    def test_apagar_solta_nao_remove_minuto_consolidado_ausente_do_lote(self):
        m = self.minuto
        outro = m + timedelta(minutes=2)
        Medicao.objects.create(
            pessoa=self.pessoa, dispositivo=self.relogio, loja_id=1,
            tipo="frequencia_cardiaca", chave=self._chave_minuto(m),
            inicio=m.replace(second=51), fim=m.replace(second=51), momento=m.replace(second=51),
            valor=127, fonte="relogio",
        )
        Medicao.objects.create(
            pessoa=self.pessoa, dispositivo=self.relogio, loja_id=1,
            tipo="frequencia_cardiaca", chave=self._chave_minuto(outro),
            inicio=outro.replace(second=10), fim=outro.replace(second=10), momento=outro.replace(second=10),
            valor=80, fonte="relogio",
        )
        _apagar_fc_solta(self.pessoa, [{
            "chave": self._chave_minuto(outro),
            "inicio": outro.replace(second=10),
        }])
        self.assertIsNotNone(self._fc_minuto(m))
        self.assertEqual(self._fc_minuto(m).valor, 127)

    def test_solta_so_sai_se_a_consolidacao_representa_o_valor(self):
        m = self.minuto
        Medicao.objects.create(
            pessoa=self.pessoa, dispositivo=self.relogio, loja_id=1,
            tipo="frequencia_cardiaca", chave=self._chave_minuto(m),
            inicio=m.replace(second=50), fim=m.replace(second=50), momento=m.replace(second=50),
            valor=80, valor_min=78, valor_max=82, fonte="relogio",
        )
        Medicao.objects.create(
            pessoa=self.pessoa, dispositivo=self.relogio, loja_id=1,
            tipo="frequencia_cardiaca", chave=f"relogio-fc-{int(m.replace(second=10).timestamp())}",
            inicio=m.replace(second=10), fim=m.replace(second=10), momento=m.replace(second=10),
            valor=80, fonte="relogio",
        )
        Medicao.objects.create(
            pessoa=self.pessoa, dispositivo=self.relogio, loja_id=1,
            tipo="frequencia_cardiaca", chave=f"relogio-fc-{int(m.replace(second=51).timestamp())}",
            inicio=m.replace(second=51), fim=m.replace(second=51), momento=m.replace(second=51),
            valor=127, fonte="relogio",
        )
        _apagar_fc_solta(self.pessoa, [{
            "chave": self._chave_minuto(m),
            "inicio": m.replace(second=50),
        }])
        restantes = set(
            Medicao.objects.filter(pessoa=self.pessoa, tipo="frequencia_cardiaca")
            .exclude(chave__startswith="relogio-fc-m-")
            .values_list("valor", flat=True)
        )
        self.assertEqual(restantes, {127})
        self.assertEqual(self._fc_minuto(m).valor, 80)

    def test_alerta_consegue_identificar_a_medicao_usada(self):
        from lwk_saude.alerta_service import verificar_pessoa

        m = self.minuto
        self.pessoa.alertas_verificados_ate = m - timedelta(minutes=1)
        self.pessoa.save(update_fields=["alertas_verificados_ate"])
        self._receber(self.relogio, [self._item(m.replace(second=51), 127, self._chave_minuto(m))])
        gravada = self._fc_minuto(m)
        loja = SimpleNamespace(id=1, nome="TESTE")
        with patch("lwk_saude.alerta_service.disparar") as disparar:
            disparar.side_effect = lambda *a, **k: SimpleNamespace(tipo=a[2] if len(a) > 2 else k.get("tipo"))
            verificar_pessoa(loja, self.pessoa, agora=timezone.now())
        self.assertTrue(disparar.called)
        extra = disparar.call_args[0][7]
        self.assertEqual(extra.get("medicao_id"), gravada.id)
        self.assertEqual(extra.get("medicao_chave"), gravada.chave)
        self.assertEqual(self._fc_minuto(m).valor, 127)


def executar_gravacao():
    """Roda os testes de gravação no banco default já migrado, sem o migrate completo do projeto."""
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(IntegridadeGravacaoTests)
    resultado = unittest.TextTestRunner(verbosity=2).run(suite)
    if not resultado.wasSuccessful():
        raise SystemExit(1)
    return resultado
