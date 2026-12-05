from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase

from clinica_beleza.retorno_service import nome_agenda_eh_avaliacao, resolver_taxa_atendimento


class TaxaAvaliacaoTests(SimpleTestCase):
    def test_reconhece_avaliacao_com_e_sem_acento(self):
        self.assertTrue(nome_agenda_eh_avaliacao("Avaliação"))
        self.assertTrue(nome_agenda_eh_avaliacao("AVALIACAO"))
        self.assertFalse(nome_agenda_eh_avaliacao("Consulta"))
        self.assertFalse(nome_agenda_eh_avaliacao("Consultório"))

    def test_avaliacao_usa_a_taxa_e_os_outros_tipos_usam_o_local(self):
        local = SimpleNamespace(valor_consulta=Decimal("150.00"))
        self.assertEqual(
            resolver_taxa_atendimento(local, "Avaliação", Decimal("200.00")),
            Decimal("200.00"),
        )
        self.assertEqual(
            resolver_taxa_atendimento(local, "Consulta", Decimal("200.00")),
            Decimal("150.00"),
        )

    def test_sem_taxa_gravada_a_avaliacao_continua_no_valor_do_local(self):
        local = SimpleNamespace(valor_consulta=Decimal("150.00"))
        self.assertEqual(resolver_taxa_atendimento(local, "Avaliação", None), Decimal("150.00"))

    def test_taxa_zero_nao_volta_para_o_local(self):
        local = SimpleNamespace(valor_consulta=Decimal("150.00"))
        self.assertEqual(resolver_taxa_atendimento(local, "Avaliação", Decimal("0")), Decimal("0"))
