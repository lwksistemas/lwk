"""Schema loja_* só aceita apps do tipo da loja — não recria legado."""
from unittest.mock import patch

from django.test import SimpleTestCase

from config.db_router import MultiTenantRouter, _apps_permitidos_schema_loja


class TenantAllowMigrateTest(SimpleTestCase):
    def setUp(self):
        self.r = MultiTenantRouter()

    def test_apps_do_crm_podem_migrar_no_tenant(self):
        for app in ("crm_vendas", "whatsapp", "nfse_integration", "auth"):
            self.assertTrue(self.r.allow_migrate("loja_felix", app), app)
        self.assertFalse(self.r.allow_migrate("loja_felix", "stores"))
        self.assertFalse(self.r.allow_migrate("loja_felix", "products"))

    def test_clinica_beleza_pode_migrar_no_tenant(self):
        self.assertTrue(self.r.allow_migrate("loja_clinica", "clinica_beleza"))

    def test_asaas_admin_e_blacklist_nao_migram_no_tenant(self):
        for app in ("asaas_integration", "admin", "sessions", "token_blacklist"):
            self.assertFalse(self.r.allow_migrate("loja_felix", app), app)

    def test_asaas_continua_no_default(self):
        self.assertTrue(self.r.allow_migrate("default", "asaas_integration"))

    def test_allowlist_inclui_todos_os_tipos(self):
        permitidos = _apps_permitidos_schema_loja()
        self.assertIn("clinica_beleza", permitidos)
        self.assertIn("crm_vendas", permitidos)
        self.assertIn("salao_cabeleireiro", permitidos)
        self.assertIn("lwk_saude", permitidos)
        self.assertNotIn("stores", permitidos)
        self.assertNotIn("products", permitidos)
        self.assertNotIn("asaas_integration", permitidos)

    @patch("config.db_router._tipo_slug_para_db", return_value="crm-vendas")
    def test_clinica_nao_migra_em_schema_crm(self, _mock):
        self.assertFalse(self.r.allow_migrate("loja_41449198000172", "clinica_beleza"))
        self.assertTrue(self.r.allow_migrate("loja_41449198000172", "crm_vendas"))
