"""Duas Evolutions: cada conta usa uma só; o webhook só aceita eventos da Evolution da conta."""
from unittest.mock import patch

from django.test import RequestFactory, SimpleTestCase, override_settings

from whatsapp import evolution_client as ec
from whatsapp.views_evolution_webhook import EvolutionWebhookView

CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "roteamento"}}
BASE = dict(
    EVOLUTION_API_URL="http://comercial", EVOLUTION_API_KEY="k-com",
    EVOLUTION_SAUDE_API_URL="http://saude", EVOLUTION_SAUDE_API_KEY="k-sau", CACHES=CACHE,
)


def _eh_saude(lojas_saude):
    def f(loja_id):
        return "saude" if loja_id in lojas_saude else "comercial"
    return f


class RoteamentoTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    @override_settings(**BASE, EVOLUTION_SAUDE_LOJAS="")
    def test_sem_liberacao_tudo_na_comercial(self):
        self.assertEqual(ec.servico_da_instancia("lwk_loja_19_1"), "comercial")

    @override_settings(**BASE, EVOLUTION_SAUDE_LOJAS="19")
    def test_conta_liberada_e_do_tipo_saude(self):
        with patch("lwk_saude.permissions.loja_e_saude", return_value=True), \
                patch("superadmin.models.Loja.objects") as lojas:
            lojas.using.return_value.select_related.return_value.filter.return_value.first.return_value = object()
            self.assertEqual(ec.servico_da_instancia("lwk_loja_19_1"), "saude")
            self.assertEqual(ec.servico_da_instancia("lwk_loja_6_1"), "comercial")

    @override_settings(**BASE, EVOLUTION_SAUDE_LOJAS="todas")
    def test_loja_nao_saude_fica_na_comercial_mesmo_com_todas(self):
        with patch("lwk_saude.permissions.loja_e_saude", return_value=False), \
                patch("superadmin.models.Loja.objects"):
            self.assertEqual(ec.servico_da_instancia("lwk_loja_4_1"), "comercial")

    @override_settings(**BASE)
    def test_request_vai_para_a_evolution_da_instancia(self):
        with patch.object(ec, "servico_da_loja", side_effect=_eh_saude({19})), \
                patch.object(ec.requests, "request") as req:
            req.return_value.ok = True
            req.return_value.headers = {}
            ec._request("POST", "/message/sendText/lwk_loja_19_1", {})
            self.assertTrue(req.call_args.args[1].startswith("http://saude/"))
            self.assertEqual(req.call_args.kwargs["headers"]["apikey"], "k-sau")
            ec._request("POST", "/instance/create", {"instanceName": "lwk_loja_6_1"})
            self.assertTrue(req.call_args.args[1].startswith("http://comercial/"))
            ec._request("GET", "/instance/fetchInstances")
            self.assertTrue(req.call_args.args[1].startswith("http://comercial/"))
            with ec.evolution_target("saude"):
                ec._request("GET", "/instance/fetchInstances")
            self.assertTrue(req.call_args.args[1].startswith("http://saude/"))


@override_settings(**BASE)
class WebhookPorServicoTests(SimpleTestCase):
    def _post(self, chave, instancia):
        import json

        req = RequestFactory().post(
            "/api/whatsapp/evolution/webhook/",
            data=json.dumps({"event": "connection.update", "instance": instancia, "data": {"state": "open"}}),
            content_type="application/json", HTTP_APIKEY=chave,
        )
        with patch.object(ec, "servico_da_loja", side_effect=_eh_saude({19})), \
                patch.object(EvolutionWebhookView, "_handle_event") as h:
            resp = EvolutionWebhookView.as_view()(req)
        return resp.status_code, h.call_count

    def test_chave_desconhecida_401(self):
        self.assertEqual(self._post("errada", "lwk_loja_19_1")[0], 401)

    def test_evento_da_evolution_certa_e_processado(self):
        self.assertEqual(self._post("k-sau", "lwk_loja_19_1"), (200, 1))
        self.assertEqual(self._post("k-com", "lwk_loja_6_1"), (200, 1))

    def test_instancia_antiga_na_outra_evolution_e_ignorada(self):
        # Conta já na Evolution Saúde: a instância antiga, ainda vinculada na comercial, não processa.
        self.assertEqual(self._post("k-com", "lwk_loja_19_9"), (200, 0))
        # Chave da Saúde não vale para contas comerciais.
        self.assertEqual(self._post("k-sau", "lwk_loja_6_1"), (200, 0))
