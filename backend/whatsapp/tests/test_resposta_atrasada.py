"""Respostas antigas, duplicadas ou de outro pedido não confirmam nem cancelam agendamentos."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from clinica_beleza import agenda_confirmacao_service as svc
from clinica_beleza.agenda_confirmacao_service import RespostaConfirmacao, _Pedido
from whatsapp.mensagem_recebida import MensagemRecebida, extrair, horario_original

LOJA = 6
INSTANCIA = "lwk_loja_6_123"
TEL = "5516999990000"
CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "resposta-atrasada"}}


def _ag(pk, *, status="SCHEDULED", geracao=1, tel=TEL, dias=2):
    return SimpleNamespace(
        id=pk, status=status, confirmacao_generation=geracao,
        date=timezone.now() + timedelta(days=dias),
        patient=SimpleNamespace(telefone=tel, phone=""),
    )


def _msg(*, atraso=timedelta(minutes=1), msg_id="ABC1", citada="", original=True, tel=TEL):
    agora = timezone.now()
    return MensagemRecebida(
        instancia=INSTANCIA, msg_id=msg_id, remote_jid=f"{tel}@s.whatsapp.net", telefone=tel,
        original_em=(agora - atraso) if original else None, recebida_em=agora, citada_id=citada,
    )


def _pedido(ap_id, *, antes=timedelta(hours=1), geracao=1, registro=True):
    reg = MagicMock() if registro else None
    return _Pedido(ap_id, timezone.now() - antes, geracao if registro else None, reg)


@override_settings(CACHES=CACHE)
class RespostaAtrasadaTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.patches = [
            patch.object(svc, "_loja_elegivel_confirmacao_agenda", return_value=True),
            patch.object(svc, "_configurar_tenant", return_value=None),
            patch.object(svc, "_instancia_da_loja", return_value=True),
        ]
        for p in self.patches:
            p.start()
        self.confirmar = patch.object(
            svc, "processar_resposta_confirmacao",
            side_effect=lambda token, acao: RespostaConfirmacao(True, "ok", status="CLIENT_CONFIRMED", appointment_id=0),
        ).start()
        self.token = patch.object(svc, "gerar_token_confirmacao", return_value="tok").start()

    def tearDown(self):
        patch.stopall()

    def _cenario(self, pedidos, agendamentos, citado=None):
        patch.object(svc, "_pedidos_recentes", return_value=pedidos).start()
        patch.object(svc, "_pedido_citado", return_value=citado).start()
        patch.object(svc, "_carregar_agendamentos", return_value={a.id: a for a in agendamentos}).start()

    def test_confirmacao_valida_aplica_no_agendamento_do_pedido(self):
        self._cenario([_pedido(10, geracao=2)], [_ag(10, geracao=2)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(), texto="Sim")
        self.assertTrue(r.ok)
        self.confirmar.assert_called_once_with("tok", "confirmar")
        self.assertEqual(self.token.call_args.args[1], 10)
        self.assertEqual(self.token.call_args.kwargs["generation"], 2)

    def test_confirmacao_antiga_nao_aplica(self):
        self._cenario([_pedido(10, antes=timedelta(days=2))], [_ag(10)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(atraso=timedelta(hours=6, minutes=1)), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_ATRASADA)
        self.confirmar.assert_not_called()

    def test_cancelamento_antigo_nao_aplica(self):
        self._cenario([_pedido(10, antes=timedelta(days=2))], [_ag(10)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(atraso=timedelta(hours=30)), texto="cancelar")
        self.assertEqual(r.codigo, svc.MOTIVO_ATRASADA)
        self.confirmar.assert_not_called()

    def test_paciente_demorou_para_responder_mas_chegou_na_hora_aplica(self):
        # Pedido há 2 dias, resposta enviada agora: o prazo é de atraso na entrega, não de resposta.
        self._cenario([_pedido(10, antes=timedelta(days=2))], [_ag(10)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(atraso=timedelta(seconds=5)), texto="confirmo")
        self.assertTrue(r.ok)

    def test_limite_configuravel(self):
        self._cenario([_pedido(10, antes=timedelta(days=1))], [_ag(10)])
        with override_settings(CONFIRMACAO_AGENDA_ATRASO_MAX_HORAS=2):
            r = svc.processar_resposta_whatsapp(LOJA, _msg(atraso=timedelta(hours=3)), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_ATRASADA)

    def test_resposta_anterior_ao_pedido(self):
        self._cenario([_pedido(10, antes=timedelta(minutes=5))], [_ag(10)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(atraso=timedelta(minutes=30)), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_ANTERIOR)
        self.confirmar.assert_not_called()

    def test_horario_ausente_nao_aplica(self):
        self._cenario([_pedido(10)], [_ag(10)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(original=False), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_HORARIO)

    def test_mensagem_duplicada_aplica_uma_vez(self):
        self._cenario([_pedido(10)], [_ag(10)])
        primeira = svc.processar_resposta_whatsapp(LOJA, _msg(msg_id="DUP"), texto="sim")
        segunda = svc.processar_resposta_whatsapp(LOJA, _msg(msg_id="DUP"), texto="sim")
        self.assertTrue(primeira.ok)
        self.assertEqual(segunda.codigo, svc.MOTIVO_DUPLICADA)
        self.assertEqual(self.confirmar.call_count, 1)

    def test_mensagem_sem_id_nao_aplica(self):
        self._cenario([_pedido(10)], [_ag(10)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(msg_id=""), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_DUPLICADA)

    def test_paciente_com_varios_agendamentos_pendentes_fica_aguardando(self):
        self._cenario(
            [_pedido(10, antes=timedelta(hours=3)), _pedido(11, antes=timedelta(hours=2))],
            [_ag(10), _ag(11, dias=5)],
        )
        r = svc.processar_resposta_whatsapp(LOJA, _msg(), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_VARIOS)
        self.confirmar.assert_not_called()

    def test_resposta_ao_pedido_de_outro_agendamento_nao_confirma_o_proximo(self):
        # Último pedido foi do agendamento 11 (já confirmado pelo link); o "sim" não vale para o 10.
        self._cenario(
            [_pedido(10, antes=timedelta(days=1)), _pedido(11, antes=timedelta(hours=1))],
            [_ag(10, dias=3), _ag(11, status="CLIENT_CONFIRMED")],
        )
        r = svc.processar_resposta_whatsapp(LOJA, _msg(), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_OUTRO_PEDIDO)
        self.confirmar.assert_not_called()

    def test_resposta_citando_o_pedido_resolve_varios_agendamentos(self):
        citado = MagicMock(appointment_id=11, enviado_em=timezone.now() - timedelta(hours=2), geracao=1)
        self._cenario([], [_ag(10), _ag(11, dias=5)], citado=citado)
        r = svc.processar_resposta_whatsapp(LOJA, _msg(citada="PEDIDO11"), texto="sim")
        self.assertTrue(r.ok)
        self.assertEqual(self.token.call_args.args[1], 11)
        self.assertEqual(citado.resultado, "aplicada")

    def test_resposta_citando_outra_mensagem_nao_aplica(self):
        self._cenario([_pedido(10)], [_ag(10)], citado=None)
        r = svc.processar_resposta_whatsapp(LOJA, _msg(citada="OUTRA"), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_CITOU_OUTRA)

    def test_citacao_de_pedido_de_outro_paciente_nao_aplica(self):
        citado = MagicMock(appointment_id=10, enviado_em=timezone.now() - timedelta(hours=1), geracao=1)
        self._cenario([], [_ag(10, tel="5511988887777")], citado=citado)
        r = svc.processar_resposta_whatsapp(LOJA, _msg(citada="P10"), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_SEM_PEDIDO)
        citado.save.assert_not_called()

    def test_pedido_de_geracao_antiga_nao_aplica(self):
        self._cenario([_pedido(10, geracao=1)], [_ag(10, geracao=2)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_SUBSTITUIDO)

    def test_agendamento_ja_cancelado_nao_aplica(self):
        self._cenario([_pedido(10)], [_ag(10, status="CANCELLED")])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_ENCERRADO)

    def test_agendamento_ja_realizado_nao_aplica(self):
        self._cenario([_pedido(10)], [_ag(10, dias=-1)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_ENCERRADO)

    def test_sem_pedido_para_o_telefone_nao_aplica(self):
        self._cenario([_pedido(10)], [_ag(10, tel="5511988887777")])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(), texto="sim")
        self.assertEqual(r.codigo, svc.MOTIVO_SEM_PEDIDO)

    def test_envio_antigo_sem_registro_ainda_vale(self):
        self._cenario([_pedido(10, registro=False)], [_ag(10, geracao=3)])
        r = svc.processar_resposta_whatsapp(LOJA, _msg(), texto="sim")
        self.assertTrue(r.ok)
        self.assertEqual(self.token.call_args.kwargs["generation"], 3)

    def test_texto_que_nao_e_confirmacao_retorna_none(self):
        self.assertIsNone(svc.processar_resposta_whatsapp(LOJA, _msg(), texto="bom dia, tudo bem?"))

    def test_ignorada_anota_o_pedido(self):
        p = _pedido(10)
        self._cenario([p], [_ag(10, status="CANCELLED")])
        svc.processar_resposta_whatsapp(LOJA, _msg(msg_id="X9"), texto="sim")
        self.assertEqual(p.registro.resultado, "ignorada")
        self.assertEqual(p.registro.motivo, svc.MOTIVO_ENCERRADO)
        self.assertEqual(p.registro.resposta_msg_id, "X9")


class InstanciaDaLojaTests(SimpleTestCase):
    def _config(self, nome):
        qs = MagicMock()
        qs.filter.return_value.only.return_value.first.return_value = SimpleNamespace(evolution_instance_name=nome)
        return patch("whatsapp.models.WhatsAppConfig.objects", qs)

    def test_instancia_igual(self):
        with self._config(INSTANCIA):
            self.assertTrue(svc._instancia_da_loja(LOJA, INSTANCIA))

    def test_instancia_de_outra_conta(self):
        with self._config("lwk_loja_6_999"):
            self.assertFalse(svc._instancia_da_loja(LOJA, INSTANCIA))

    def test_loja_sem_instancia(self):
        with self._config(""):
            self.assertFalse(svc._instancia_da_loja(LOJA, INSTANCIA))


class MensagemRecebidaTests(SimpleTestCase):
    def test_horario_em_segundos_long_e_milissegundos(self):
        agora = timezone.now()
        s = int(agora.timestamp()) - 60
        for valor in (s, str(s), {"low": s, "high": 0}, s * 1000):
            self.assertIsNotNone(horario_original({"messageTimestamp": valor}, agora=agora), valor)

    def test_horario_invalido(self):
        agora = timezone.now()
        for valor in (None, 0, "abc", 1000, int(agora.timestamp()) + 3600):
            self.assertIsNone(horario_original({"messageTimestamp": valor}, agora=agora), valor)

    def test_lid_sem_telefone_alternativo(self):
        m = extrair(INSTANCIA, {"key": {"remoteJid": "105527531024609@lid", "id": "A"}})
        self.assertEqual(m.telefone, "")

    def test_lid_com_telefone_alternativo(self):
        m = extrair(INSTANCIA, {"key": {
            "remoteJid": "105527531024609@lid", "remoteJidAlt": "5516997438862@s.whatsapp.net", "id": "A",
        }})
        self.assertEqual(m.telefone, "5516997438862")

    def test_mensagem_citada(self):
        data = {
            "key": {"remoteJid": f"{TEL}@s.whatsapp.net", "id": "R1"},
            "message": {"extendedTextMessage": {"text": "sim", "contextInfo": {"stanzaId": "PEDIDO1"}}},
        }
        self.assertEqual(extrair(INSTANCIA, data).citada_id, "PEDIDO1")
        self.assertEqual(extrair(INSTANCIA, {"contextInfo": {"stanzaId": "P2"}, "key": {}}).citada_id, "P2")


class WebhookMensagemAntigaTests(SimpleTestCase):
    """Fluxo do webhook com a mensagem antiga reentregue depois da atualização."""

    def test_webhook_nao_confirma_mensagem_de_dois_dias(self):
        from whatsapp.views_evolution_webhook import EvolutionWebhookView

        antigo = int((timezone.now() - timedelta(days=2)).timestamp())
        data = {
            "key": {"remoteJid": f"{TEL}@s.whatsapp.net", "fromMe": False, "id": "OLD1"},
            "message": {"conversation": "Sim"},
            "messageTimestamp": antigo,
        }
        with patch.object(svc, "_loja_elegivel_confirmacao_agenda", return_value=True), \
                patch.object(svc, "_configurar_tenant") as tenant, \
                patch.object(svc, "processar_resposta_confirmacao") as confirmar:
            EvolutionWebhookView()._processar_mensagem_whatsapp(
                LOJA, {"instance": INSTANCIA, "event": "messages.upsert"}, data,
            )
        confirmar.assert_not_called()
        tenant.assert_not_called()


class RegistroPedidoTests(SimpleTestCase):
    def test_envio_grava_id_da_mensagem_e_geracao(self):
        from whatsapp import services

        ag = SimpleNamespace(id=10, loja_id=LOJA, confirmacao_generation=4, whatsapp_modulo=None)

        def enviar(*a, **k):
            services.ultima_resposta_evolution.set({"instancia": INSTANCIA, "resposta": {"key": {"id": "MSG123"}}})
            return True, None

        manager = MagicMock()
        from clinica_beleza import confirmacao_whatsapp

        with patch.object(confirmacao_whatsapp, "_enviar_confirmacao_agendamento", side_effect=enviar), \
                patch.object(services, "_whatsapp_log_db", return_value="loja_x"), \
                patch("whatsapp.models.WhatsAppConfirmacaoPedido.objects", manager):
            ok, _ = confirmacao_whatsapp.enviar_confirmacao_agendamento(ag, config=MagicMock(), origem="regra")
        self.assertTrue(ok)
        manager.using.assert_called_once_with("loja_x")
        kwargs = manager.using.return_value.create.call_args.kwargs
        self.assertEqual(kwargs["provedor_id"], "MSG123")
        self.assertEqual(kwargs["geracao"], 4)
        self.assertEqual(kwargs["origem"], "regra")
        self.assertEqual(kwargs["instancia"], INSTANCIA)

    def test_falha_no_envio_nao_registra(self):
        from whatsapp import services

        manager = MagicMock()
        from clinica_beleza import confirmacao_whatsapp

        with patch.object(confirmacao_whatsapp, "_enviar_confirmacao_agendamento", return_value=(False, "erro")), \
                patch("whatsapp.models.WhatsAppConfirmacaoPedido.objects", manager):
            ok, _ = confirmacao_whatsapp.enviar_confirmacao_agendamento(SimpleNamespace(id=1), config=MagicMock())
        self.assertFalse(ok)
        manager.using.assert_not_called()
