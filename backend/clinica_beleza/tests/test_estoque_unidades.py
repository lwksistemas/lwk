"""Equivalência de unidades e bloqueio de troca com saldo/movimentação."""
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from clinica_beleza.estoque_unidades import (
    familia_unidade,
    unidades_equivalentes,
)


class EquivalenciaUnidadesTests(SimpleTestCase):
    def test_aliases_unidade(self):
        self.assertEqual(familia_unidade("UN"), "unidade")
        self.assertEqual(familia_unidade("und"), "unidade")
        self.assertTrue(unidades_equivalentes("un", "unidade"))
        self.assertTrue(unidades_equivalentes("mL", "mililitro"))
        self.assertFalse(unidades_equivalentes("ml", "mg"))


class SerializerUnidadeUpdateTests(SimpleTestCase):
    def test_bloqueia_troca_com_saldo(self):
        from rest_framework.exceptions import ValidationError

        from clinica_beleza.serializers.estoque import ProdutoEstoqueSerializer

        instance = MagicMock()
        instance.unidade_medida = "unidade"
        instance.quantidade_atual = Decimal("10")
        instance.pk = 1

        ser = ProdutoEstoqueSerializer()
        with patch(
            "clinica_beleza.estoque_unidades.produto_tem_movimentacao_ou_saldo",
            return_value=True,
        ):
            with self.assertRaises(ValidationError) as ctx:
                ser.update(instance, {"unidade_medida": "ml"})
            self.assertIn("unidade_medida", ctx.exception.detail)

    def test_alias_equivalente_preserva_cadastro(self):
        from clinica_beleza.serializers.estoque import ProdutoEstoqueSerializer

        instance = MagicMock()
        instance.unidade_medida = "un"
        instance.quantidade_atual = Decimal("5")
        instance.pk = 2
        ser = ProdutoEstoqueSerializer()
        with patch(
            "rest_framework.serializers.ModelSerializer.update",
            return_value=instance,
        ) as mock_super:
            ser.update(instance, {"nome": "X", "unidade_medida": "unidade"})
        kwargs = mock_super.call_args[0][1]
        self.assertNotIn("unidade_medida", kwargs)
        self.assertEqual(kwargs.get("nome"), "X")
