"""Limpar legado não pode apagar django_migrations — senão o migrate recria as tabelas."""
import inspect

from django.test import SimpleTestCase

from clinica_beleza.schema_ensure import queryset_lojas_clinica_beleza
from superadmin.services.database_schema_service import apps_permitidos_para_tipo, tipo_usa_app
from superadmin.services.schema_audit_service import limpar_tabelas_extras_loja


class LimparExtrasHistoricoTest(SimpleTestCase):
    def test_nao_apaga_linhas_de_django_migrations(self):
        src = inspect.getsource(limpar_tabelas_extras_loja)
        self.assertNotIn("DELETE FROM django_migrations", src)
        self.assertIn("legacy_removed", src)

    def test_crm_nao_recebe_tabela_de_clinica(self):
        self.assertFalse(tipo_usa_app("crm-vendas", "clinica_beleza"))
        self.assertTrue(tipo_usa_app("clinica-beleza", "clinica_beleza"))
        self.assertNotIn("clinica_beleza", apps_permitidos_para_tipo("crm-vendas"))

    def test_clinica_nao_espera_crm_nem_salao(self):
        self.assertFalse(tipo_usa_app("clinica-beleza", "crm_vendas"))
        self.assertNotIn("crm_vendas", apps_permitidos_para_tipo("clinica-beleza"))
        self.assertTrue(tipo_usa_app("salao-cabeleireiro", "salao_cabeleireiro"))
        self.assertNotIn("clinica_beleza", apps_permitidos_para_tipo("salao-cabeleireiro"))
        self.assertNotIn("crm_vendas", apps_permitidos_para_tipo("salao-cabeleireiro"))

    def test_nenhum_tipo_cria_catalogo_sem_uso(self):
        for tipo in ("clinica-beleza", "crm-vendas", "salao-cabeleireiro", "lwk-saude"):
            permitidos = apps_permitidos_para_tipo(tipo)
            self.assertNotIn("stores", permitidos)
            self.assertNotIn("products", permitidos)
            self.assertIn("auth", permitidos)

    def test_cada_app_fica_no_proprio_tipo(self):
        self.assertTrue(tipo_usa_app("lwk-saude", "lwk_saude"))
        self.assertTrue(tipo_usa_app("lwk-saude", "whatsapp"))
        self.assertFalse(tipo_usa_app("lwk-saude", "clinica_beleza"))
        self.assertFalse(tipo_usa_app("lwk-saude", "crm_vendas"))
        self.assertFalse(tipo_usa_app("crm-vendas", "lwk_saude"))
        self.assertFalse(tipo_usa_app("clinica-beleza", "lwk_saude"))

    def test_ensure_so_lista_loja_clinica(self):
        src = inspect.getsource(queryset_lojas_clinica_beleza)
        self.assertIn("tipo_loja__slug__in", src)
        self.assertIn("clinica_beleza", src)
