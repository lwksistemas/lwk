"""A migration 0024 só entra nas lojas LWK Saúde."""
from types import SimpleNamespace

from django.test import SimpleTestCase

from superadmin.services.database_schema_service import get_apps_esperados_para_loja
from superadmin.tenant_deploy import filtrar_apps_loja, slugs_tipo_que_usam_app


def _loja(slug):
    return SimpleNamespace(tipo_loja=SimpleNamespace(slug=slug))


class SchemaTransicaoTecnicaTests(SimpleTestCase):
    def test_saude_recebe_lwk_saude(self):
        apps = get_apps_esperados_para_loja(_loja("lwk-saude"))
        self.assertIn("lwk_saude", apps)
        self.assertEqual(filtrar_apps_loja(_loja("lwk-saude"), ["lwk_saude"]), ["lwk_saude"])

    def test_clinica_e_crm_nao_recebem_lwk_saude(self):
        self.assertNotIn("lwk_saude", get_apps_esperados_para_loja(_loja("clinica-beleza")))
        self.assertNotIn("lwk_saude", get_apps_esperados_para_loja(_loja("crm-vendas")))
        self.assertEqual(filtrar_apps_loja(_loja("clinica-beleza"), ["lwk_saude"]), [])
        self.assertEqual(filtrar_apps_loja(_loja("crm-vendas"), ["lwk_saude"]), [])

    def test_deploy_pontual_escolhe_so_tipo_saude(self):
        self.assertEqual(slugs_tipo_que_usam_app("lwk_saude"), ["lwk-saude"])
