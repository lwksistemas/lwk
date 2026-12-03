"""Regras da ficha e da nota, sem reclassificar produto de consumo."""

from django.test import SimpleTestCase

from clinica_beleza.estoque_equipamento_service import operacao_normalizada, propriedade_da_operacao


class RegrasEquipamentoTests(SimpleTestCase):
    def test_remessa_nao_aceita_proprio(self):
        with self.assertRaisesMessage(ValueError, "alugado, comodato ou emprestado"):
            propriedade_da_operacao("remessa", "proprio")

    def test_remessa_aceita_comodato(self):
        self.assertEqual(propriedade_da_operacao("remessa", "comodato"), "comodato")

    def test_compra_de_equipamento_nasce_propria_se_nao_escolher(self):
        self.assertEqual(propriedade_da_operacao("equipamento", ""), "proprio")

    def test_operacao_desconhecida_pede_confirmacao(self):
        with self.assertRaisesMessage(ValueError, "Confirme"):
            operacao_normalizada("doacao")

    def test_omissao_continua_mercadoria(self):
        self.assertEqual(operacao_normalizada(""), "mercadoria")
