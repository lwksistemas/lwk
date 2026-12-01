"""Omissão de campos financeiros na serialização para perfil sem acesso."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from clinica_beleza.permissions import CAMPOS_FINANCEIROS_CONSULTA, request_pode_ver_financeiro


class RequestPodeVerFinanceiroTests(TestCase):
    def test_sem_request_nega(self):
        self.assertFalse(request_pode_ver_financeiro(None))

    @patch("clinica_beleza.permissions.IsClinicaFinanceiro")
    def test_delega_para_permissao_financeiro(self, perm_cls):
        perm_cls.return_value.has_permission.return_value = True
        request = SimpleNamespace()
        self.assertTrue(request_pode_ver_financeiro(request))
        perm_cls.return_value.has_permission.assert_called_once_with(request, None)


class CamposFinanceirosConsultaTests(TestCase):
    def test_lista_contem_valores_monetarios(self):
        self.assertIn("valor_pago", CAMPOS_FINANCEIROS_CONSULTA)
        self.assertIn("valor_restante", CAMPOS_FINANCEIROS_CONSULTA)
        self.assertIn("desconto", CAMPOS_FINANCEIROS_CONSULTA)
