"""Serializers POST/PATCH de orçamento."""
from django.test import SimpleTestCase

from clinica_beleza.serializers import OrcamentoCreateSerializer, OrcamentoStatusSerializer


class OrcamentoCreateSerializerTest(SimpleTestCase):
    def test_exige_ao_menos_um_item(self):
        serializer = OrcamentoCreateSerializer(data={"consulta_id": 1, "itens": []})
        self.assertFalse(serializer.is_valid())
        self.assertIn("itens", serializer.errors)

    def test_exige_consulta_ou_cliente(self):
        serializer = OrcamentoCreateSerializer(
            data={"itens": [{"procedure_id": 3, "quantidade": 1}]},
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("non_field_errors", serializer.errors)

    def test_aceita_cliente_sem_consulta(self):
        serializer = OrcamentoCreateSerializer(
            data={
                "patient_id": 8,
                "itens": [{"procedure_id": 3, "quantidade": 1}],
            },
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["patient_id"], 8)
        self.assertIsNone(serializer.validated_data.get("consulta_id"))

    def test_payload_valido(self):
        serializer = OrcamentoCreateSerializer(
            data={
                "consulta_id": 10,
                "observacoes": "Pix",
                "validade_dias": 15,
                "itens": [
                    {"procedure_id": 3, "valor_customizado": "120.50", "quantidade": 2},
                ],
            },
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["consulta_id"], 10)
        self.assertEqual(len(serializer.validated_data["itens"]), 1)

    def test_aceita_valor_original_negociado(self):
        serializer = OrcamentoCreateSerializer(
            data={
                "patient_id": 8,
                "itens": [
                    {
                        "procedure_id": 3,
                        "valor_original": "130.00",
                        "valor_customizado": "104.37",
                        "quantidade": 1,
                    },
                ],
            },
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        item = serializer.validated_data["itens"][0]
        self.assertEqual(str(item["valor_original"]), "130.00")
        self.assertEqual(str(item["valor_customizado"]), "104.37")


class OrcamentoStatusSerializerTest(SimpleTestCase):
    def test_aceita_aceito_e_recusado(self):
        for status in ("ACEITO", "RECUSADO"):
            serializer = OrcamentoStatusSerializer(data={"status": status})
            self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_rejeita_enviado_e_rascunho(self):
        for status in ("ENVIADO", "RASCUNHO", "pago"):
            serializer = OrcamentoStatusSerializer(data={"status": status})
            self.assertFalse(serializer.is_valid())
