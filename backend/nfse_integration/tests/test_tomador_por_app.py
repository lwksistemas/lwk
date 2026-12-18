"""A busca do tomador não cruza o cadastro do outro app."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from crm_vendas.nfse_tomador import _payload_from_conta
from nfse_integration import tomador_busca


class TomadorPorAppTest(SimpleTestCase):
    def test_clinica_nao_consulta_cliente_do_crm(self):
        with (
            patch.object(tomador_busca, "_loja_emite_nota_da_clinica", return_value=True),
            patch("clinica_beleza.nfse_tomador.buscar", return_value=None) as paciente,
            patch("crm_vendas.nfse_tomador.buscar") as crm,
            patch.object(tomador_busca, "_buscar_nfse_por_documento", return_value=None),
        ):
            self.assertIsNone(tomador_busca.buscar_tomador_nfse_loja(6, "12345678901"))
        paciente.assert_called_once()
        crm.assert_not_called()

    def test_crm_nao_consulta_paciente(self):
        with (
            patch.object(tomador_busca, "_loja_emite_nota_da_clinica", return_value=False),
            patch("crm_vendas.nfse_tomador.buscar", return_value={"fonte": "conta"}) as crm,
            patch("clinica_beleza.nfse_tomador.buscar") as paciente,
        ):
            self.assertEqual(
                tomador_busca.buscar_tomador_nfse_loja(4, "123.456.789-01"),
                {"fonte": "conta"},
            )
        crm.assert_called_once()
        paciente.assert_not_called()

    def test_conta_leva_atividade_municipal_padrao(self):
        conta = SimpleNamespace(
            id=273,
            cnpj="03432472000101",
            razao_social="ANADEM S.A.",
            nome="ANADEM",
            email="",
            logradouro="",
            numero="",
            complemento="",
            bairro="",
            cidade="",
            uf="",
            cep="",
            nfse_atividade_padrao="170601",
        )
        payload = _payload_from_conta(conta, "03432472000101")
        self.assertEqual(payload["nfse_atividade_padrao"], "170601")
        self.assertEqual(payload["conta_id"], 273)
