"""Regras da ficha e da nota, sem reclassificar produto de consumo."""

from django.test import SimpleTestCase

from clinica_beleza.estoque_equipamento_service import (
    chave_locacao,
    disponibilidade_por_situacoes,
    normalizar_situacao,
    operacao_normalizada,
    propriedade_da_operacao,
)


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

    def test_chave_de_locacao_muda_com_a_competencia(self):
        janeiro = chave_locacao(15, "2026-01")
        fevereiro = chave_locacao(15, "2026-02")
        self.assertNotEqual(janeiro, fevereiro)
        self.assertTrue(janeiro.startswith("LOC"))
        self.assertLessEqual(len(janeiro), 44)

    def test_sem_ficha_o_produto_antigo_continua_disponivel(self):
        self.assertTrue(disponibilidade_por_situacoes([]))

    def test_manutencao_devolvido_e_baixa_saem_do_atendimento(self):
        self.assertFalse(disponibilidade_por_situacoes(["manutencao"]))
        self.assertFalse(disponibilidade_por_situacoes(["a_devolver"]))
        self.assertFalse(disponibilidade_por_situacoes(["devolvido"]))
        self.assertFalse(disponibilidade_por_situacoes(["baixado"]))

    def test_uma_unidade_em_uso_mantem_o_produto_disponivel(self):
        self.assertTrue(disponibilidade_por_situacoes(["manutencao", "em_uso"]))

    def test_disponivel_entra_no_atendimento_e_indisponivel_nao(self):
        self.assertTrue(disponibilidade_por_situacoes(["disponivel"]))
        self.assertFalse(disponibilidade_por_situacoes(["indisponivel"]))

    def test_proprio_nao_aceita_devolvido(self):
        with self.assertRaisesMessage(ValueError, "não vale para a propriedade"):
            normalizar_situacao("proprio", "devolvido")

    def test_terceiro_nao_aceita_baixado(self):
        with self.assertRaisesMessage(ValueError, "não vale para a propriedade"):
            normalizar_situacao("comodato", "baixado")

    def test_novo_equipamento_comeca_disponivel(self):
        self.assertEqual(normalizar_situacao("proprio", ""), "disponivel")

    def test_situacao_ja_gravada_permanece_se_for_reenviada(self):
        self.assertEqual(normalizar_situacao("proprio", "em_uso", "em_uso"), "em_uso")
