"""Botões do WhatsApp no LWK Saúde: troca o link, não duplica e cai no texto se o botão falhar."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from lwk_saude.interativa_service import enviar_whatsapp_saude, preparar

TEXTO_TESTE = """🧪 *LWK Saúde — [TESTE] Teste de notificação*

Olá, Luiz Henrique Felix!

📍 *Última localização conhecida:*
Rua Maria Helena Guindalini Fechetia · Jardim Paulista · Pradópolis - SP · CEP 14851-006

*Visualizar no mapa:*
https://www.google.com/maps/search/?api=1&query=-21.358346,-48.085101

*Conta:* MONITORAMENTO LFL
"""

TEXTO_ALERTA = """❤️ *LWK Saúde — Frequência cardíaca alta*

*Pessoa:* Luiz Henrique Felix

*Visualizar no mapa:*
https://www.google.com/maps/search/?api=1&query=-21.3,-48.0

✅ *Confirmar recebimento do alerta:*
https://api.lwksistemas.com.br/api/c/j.abc123/

*Conta:* MONITORAMENTO LFL
"""


class PrepararBotoesTests(SimpleTestCase):
    def test_teste_troca_o_link_do_mapa_pelo_botao(self):
        corpo, botoes = preparar(TEXTO_TESTE)
        self.assertEqual(botoes, [{"displayText": "Ver localização", "url": "https://www.google.com/maps/search/?api=1&query=-21.358346,-48.085101"}])
        self.assertNotIn("https://www.google.com/maps", corpo)
        self.assertNotIn("Visualizar no mapa", corpo)
        self.assertIn("Pradópolis", corpo)
        self.assertIn("MONITORAMENTO LFL", corpo)

    def test_alerta_usa_confirmar_e_localizacao(self):
        corpo, botoes = preparar(TEXTO_ALERTA)
        self.assertEqual([b["displayText"] for b in botoes], ["Confirmar recebimento", "Ver localização"])
        self.assertNotIn("https://", corpo)
        self.assertIn("Luiz Henrique Felix", corpo)


class EnvioInterativoTests(SimpleTestCase):
    def setUp(self):
        self.config = SimpleNamespace(loja_id=19, whatsapp_ativo=True)
        self.cfg = SimpleNamespace(mensagens_interativas=True, banner=True, somente_teste=False)

    def test_teste_manda_botao_e_nao_manda_o_link_no_texto(self):
        with patch("lwk_saude.interativa_service.ler_config", return_value=self.cfg), \
                patch("whatsapp.services._get_provider", return_value="evolution"), \
                patch("lwk_saude.interativa_service._enviar_botoes", return_value=(True, "")) as botoes, \
                patch("lwk_saude.interativa_service._texto") as texto:
            ok, erro = enviar_whatsapp_saude(self.config, "5516999990000", TEXTO_TESTE, teste=True)
        self.assertTrue(ok)
        self.assertEqual(erro, "")
        texto.assert_not_called()
        corpo = botoes.call_args.args[2]
        self.assertNotIn("google.com/maps", corpo)
        self.assertEqual(botoes.call_args.args[3][0]["displayText"], "Ver localização")

    def test_alerta_real_usa_botoes_de_confirmar_e_localizacao(self):
        with patch("lwk_saude.interativa_service.ler_config", return_value=self.cfg), \
                patch("whatsapp.services._get_provider", return_value="evolution"), \
                patch("lwk_saude.interativa_service._enviar_botoes", return_value=(True, "")) as botoes, \
                patch("lwk_saude.interativa_service._texto") as texto:
            ok, _ = enviar_whatsapp_saude(self.config, "5516999990000", TEXTO_ALERTA, teste=False)
        self.assertTrue(ok)
        texto.assert_not_called()
        corpo = botoes.call_args.args[2]
        self.assertNotIn("https://", corpo)
        self.assertEqual([b["displayText"] for b in botoes.call_args.args[3]], ["Confirmar recebimento", "Ver localização"])

    def test_somente_teste_mantem_o_link_no_alerta_real(self):
        cfg = SimpleNamespace(mensagens_interativas=True, banner=True, somente_teste=True)
        with patch("lwk_saude.interativa_service.ler_config", return_value=cfg), \
                patch("whatsapp.services._get_provider", return_value="evolution"), \
                patch("lwk_saude.interativa_service._enviar_botoes") as botoes, \
                patch("lwk_saude.interativa_service._texto", return_value=(True, "")) as texto:
            ok, _ = enviar_whatsapp_saude(self.config, "5516999990000", TEXTO_ALERTA, teste=False)
        self.assertTrue(ok)
        botoes.assert_not_called()
        texto.assert_called_once()
        self.assertIn("google.com/maps", texto.call_args.args[2])

    def test_falha_definitiva_cai_no_texto_com_link(self):
        with patch("lwk_saude.interativa_service.ler_config", return_value=self.cfg), \
                patch("whatsapp.services._get_provider", return_value="evolution"), \
                patch("lwk_saude.interativa_service._enviar_botoes", return_value=(False, "Bad Request")), \
                patch("lwk_saude.interativa_service._texto", return_value=(True, "")) as texto:
            ok, _ = enviar_whatsapp_saude(self.config, "5516999990000", TEXTO_TESTE, teste=True)
        self.assertTrue(ok)
        self.assertEqual(texto.call_count, 1)
        self.assertIn("google.com/maps", texto.call_args.args[2])

    def test_tempo_esgotado_nao_reenvia(self):
        incerto = "Tempo esgotado aguardando a Evolution: resultado incerto (a mensagem pode ter saído)."
        with patch("lwk_saude.interativa_service.ler_config", return_value=self.cfg), \
                patch("whatsapp.services._get_provider", return_value="evolution"), \
                patch("lwk_saude.interativa_service._enviar_botoes", return_value=(False, incerto)) as botoes, \
                patch("lwk_saude.interativa_service._texto") as texto:
            ok, erro = enviar_whatsapp_saude(self.config, "5516999990000", TEXTO_TESTE, teste=True)
        self.assertFalse(ok)
        self.assertIn("resultado incerto", erro)
        self.assertEqual(botoes.call_count, 1)
        texto.assert_not_called()
