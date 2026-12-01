"""Classificação de prescrições Memed nas abas do prontuário."""

from types import SimpleNamespace
from unittest import TestCase

from clinica_beleza.memed_classificacao import (
    classificar_secao_prescricao_memed,
    titulo_prescricao_memed,
)


class MemedClassificacaoTests(TestCase):
    def test_receituario_medicamento(self):
        presc = SimpleNamespace(itens=[{"tipo": "medicamento", "nome": "Dipirona"}], resumo="Dipirona")
        self.assertEqual(classificar_secao_prescricao_memed(presc), "receituario")
        self.assertEqual(titulo_prescricao_memed(presc), "Receituário")

    def test_sem_classificacao_confiavel_fica_na_aba_receitas_com_titulo_receituario(self):
        presc = SimpleNamespace(itens=[{"nome": "Item sem tipo"}], resumo="Item sem tipo")
        self.assertEqual(classificar_secao_prescricao_memed(presc), "receituario")
        self.assertEqual(titulo_prescricao_memed(presc), "Receituário")

    def test_pedido_exame_por_tipo(self):
        presc = SimpleNamespace(itens=[{"tipo": "exame", "nome": "Hemograma"}], resumo="Hemograma")
        self.assertEqual(classificar_secao_prescricao_memed(presc), "pedido_exame")
        self.assertEqual(titulo_prescricao_memed(presc), "Pedido de Exame")

    def test_pedido_exame_por_tuss(self):
        presc = SimpleNamespace(itens=[{"nome": "TSH", "tuss": "40304361"}], resumo="")
        self.assertEqual(classificar_secao_prescricao_memed(presc), "pedido_exame")

    def test_atestado_por_resumo(self):
        presc = SimpleNamespace(itens=[], resumo="Declaração de comparecimento")
        self.assertEqual(classificar_secao_prescricao_memed(presc), "atestado")
        self.assertEqual(titulo_prescricao_memed(presc), "Atestado / Declaração")
