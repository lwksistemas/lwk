"""Atalho duplicado no cadastro público deve falhar com mensagem clara."""
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from superadmin.serializers.loja import LojaCreateSerializer


class LojaCreateAtalhoTests(SimpleTestCase):
    @patch("superadmin.serializers.loja.Loja.objects")
    def test_atalho_ja_usado(self, mock_objects):
        mock_objects.filter.return_value.exists.return_value = True
        ser = LojaCreateSerializer()
        with self.assertRaises(ValidationError) as ctx:
            ser.validate_atalho("felix")
        self.assertIn("já está em uso", str(ctx.exception).lower())
        self.assertIn("felix", str(ctx.exception).lower())

    @patch("superadmin.serializers.loja.Loja.objects")
    def test_atalho_livre(self, mock_objects):
        mock_objects.filter.return_value.exists.return_value = False
        ser = LojaCreateSerializer()
        self.assertEqual(ser.validate_atalho("clinica-felix"), "clinica-felix")


class ContratacaoInativaTests(SimpleTestCase):
    def test_tipo_inativo_nao_entra_no_cadastro(self):
        ser = LojaCreateSerializer()
        tipo = type("Tipo", (), {"is_active": False})()
        with self.assertRaises(ValidationError) as ctx:
            ser._recusar_contratacao_inativa({"tipo_loja": tipo})
        self.assertIn("não está disponível", str(ctx.exception).lower())

    def test_plano_inativo_nao_entra_no_cadastro(self):
        ser = LojaCreateSerializer()
        plano = type("Plano", (), {"is_active": False})()
        with self.assertRaises(ValidationError) as ctx:
            ser._recusar_contratacao_inativa({"plano": plano})
        self.assertIn("não está disponível", str(ctx.exception).lower())

    def test_tipo_e_plano_ativos_seguem(self):
        ser = LojaCreateSerializer()
        tipo = type("Tipo", (), {"is_active": True})()
        plano = type("Plano", (), {"is_active": True})()
        ser._recusar_contratacao_inativa({"tipo_loja": tipo, "plano": plano})
