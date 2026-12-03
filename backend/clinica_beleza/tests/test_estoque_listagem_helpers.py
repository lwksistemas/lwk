"""Helpers da listagem de estoque: rastreabilidade e último fornecedor."""
from datetime import date
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from clinica_beleza.views_estoque_helpers import (
    _enrich_ultimo_fornecedor,
    _produto_values_row,
)


class ProdutoValuesRowTests(SimpleTestCase):
    def test_rastreabilidade_pendente_quando_exige_lote_sem_dados(self):
        row = _produto_values_row(
            {
                "id": 1,
                "nome": "Injetável",
                "categoria_id": None,
                "quantidade_atual": 10,
                "quantidade_minima": 1,
                "exige_lote": True,
                "lote": "",
                "validade": None,
                "dias_alerta_validade": 90,
            }
        )
        self.assertTrue(row["rastreabilidade_pendente"])
        self.assertFalse(row["validade_proxima"])

    def test_rastreabilidade_ok_com_lote_e_validade(self):
        row = _produto_values_row(
            {
                "id": 2,
                "nome": "Injetável",
                "categoria_id": None,
                "quantidade_atual": 10,
                "quantidade_minima": 1,
                "exige_lote": True,
                "lote": "L-99",
                "validade": date(2027, 6, 1),
                "dias_alerta_validade": 90,
            }
        )
        self.assertFalse(row["rastreabilidade_pendente"])


class EnrichUltimoFornecedorTests(SimpleTestCase):
    @patch("clinica_beleza.models.Fornecedor")
    @patch("clinica_beleza.models.VinculoProdutoFornecedor")
    @patch("clinica_beleza.models.CompraFornecedorEstoque")
    def test_usa_nome_da_ultima_compra_nao_marca(self, MockCompra, MockVinculo, MockForn):
        def compra_filter(**kwargs):
            chain = MagicMock()
            if "produto_id__in" in kwargs:
                chain.order_by.return_value.values.return_value = [
                    {
                        "produto_id": 10,
                        "fornecedor_nome": "EXACTA FARMA LTDA",
                        "documento": "12345678000190",
                    },
                ]
            else:
                chain.exclude.return_value.order_by.return_value.values.return_value = []
            return chain

        MockCompra.objects.filter.side_effect = compra_filter
        MockVinculo.objects.filter.return_value.exclude.return_value.order_by.return_value.values.return_value = []
        MockForn.objects.values.return_value = []

        results = [
            {"id": 10, "marca": "TIRZEPATIDA 60MG", "ultimo_fornecedor": ""},
        ]
        out = _enrich_ultimo_fornecedor(results)
        self.assertEqual(out[0]["ultimo_fornecedor"], "EXACTA FARMA LTDA")
        self.assertEqual(out[0]["marca"], "TIRZEPATIDA 60MG")


class SerializerSaldoUpdateTests(SimpleTestCase):
    def test_update_ignora_quantidade_atual(self):
        from clinica_beleza.serializers.estoque import ProdutoEstoqueSerializer

        instance = MagicMock()
        ser = ProdutoEstoqueSerializer()
        validated = {"nome": "X", "quantidade_atual": 999}
        with patch(
            "rest_framework.serializers.ModelSerializer.update",
            return_value=instance,
        ) as mock_super:
            ser.update(instance, validated)
        self.assertNotIn("quantidade_atual", validated)
        mock_super.assert_called_once()
        self.assertEqual(mock_super.call_args[0][1].get("nome"), "X")
