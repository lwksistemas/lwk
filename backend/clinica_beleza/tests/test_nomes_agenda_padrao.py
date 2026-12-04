"""Tipos de agenda padrão: Consulta, Retorno, Protocolo e Pacote."""
from django.test import SimpleTestCase

from clinica_beleza.procedimentos_catalogo import (
    is_tipo_agenda_sistema,
    nomes_agenda_faltando,
)


class NomesAgendaPadraoTests(SimpleTestCase):
    def test_nao_duplica_consulta_em_caixa_diferente(self):
        self.assertEqual(nomes_agenda_faltando(["CONSULTA"]), ["Retorno", "Protocolo", "Pacote"])

    def test_loja_nova_recebe_os_quatro_tipos_nativos(self):
        self.assertEqual(nomes_agenda_faltando([]), ["Consulta", "Retorno", "Protocolo", "Pacote"])

    def test_nao_recria_protocolo_ja_cadastrado(self):
        self.assertEqual(nomes_agenda_faltando(["consulta", "retorno", "protocolo"]), ["Pacote"])

    def test_sistema_reconhece_os_quatro_tipos_e_preserva_os_personalizados(self):
        self.assertTrue(is_tipo_agenda_sistema("consulta"))
        self.assertTrue(is_tipo_agenda_sistema("RETORNO"))
        self.assertTrue(is_tipo_agenda_sistema("Protocolo"))
        self.assertTrue(is_tipo_agenda_sistema("pacote"))
        self.assertFalse(is_tipo_agenda_sistema("Estética"))
