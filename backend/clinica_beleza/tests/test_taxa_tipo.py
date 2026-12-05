from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase

from clinica_beleza.taxa_tipo import (
    decidir_copia_taxa,
    modo_cobranca_tipo,
    resolver_snapshot_agendamento,
    taxa_snapshot_efetiva,
    valor_unico_dos_locais,
)


class TaxaTipoTests(SimpleTestCase):
    def test_precos_diferentes_nao_escolhem_sozinhos(self):
        self.assertIsNone(valor_unico_dos_locais([Decimal("150"), Decimal("200")]))
        self.assertEqual(valor_unico_dos_locais([Decimal("150"), Decimal("150")]), Decimal("150"))
        self.assertIsNone(valor_unico_dos_locais([Decimal("0")]))

    def test_copia_so_entra_em_consulta_e_tipo_personalizado(self):
        self.assertEqual(
            decidir_copia_taxa("Consulta", Decimal("150"), None, True)["valor_taxa"],
            Decimal("150"),
        )
        self.assertIsNone(decidir_copia_taxa("Retorno", Decimal("150"), None, True))
        self.assertIsNone(decidir_copia_taxa("Pacote", Decimal("150"), None, True))
        self.assertIsNone(decidir_copia_taxa("Protocolo", Decimal("150"), None, True))
        self.assertEqual(modo_cobranca_tipo("Avaliação"), "taxa")

    def test_agendamento_novo_de_consulta_guarda_a_taxa_do_tipo(self):
        tipo = SimpleNamespace(nome="Consulta", cobra_taxa=True, valor_taxa=Decimal("150"), cobra_taxa_com_procedimento=True)
        ap = SimpleNamespace(protocolo_contrato_id=None, nome_agenda=tipo, loja_id=6)
        self.assertEqual(resolver_snapshot_agendamento(ap)["valor"], Decimal("150"))

    def test_protocolo_nao_gera_taxa(self):
        ap = SimpleNamespace(protocolo_contrato_id=9, nome_agenda=None, loja_id=6)
        self.assertEqual(resolver_snapshot_agendamento(ap)["valor"], Decimal("0"))

    def test_taxa_marcada_nao_volta_para_o_local(self):
        ap = SimpleNamespace(
            taxa_tipo_aplicada=True,
            valor_taxa_tipo=Decimal("150"),
            cobra_taxa_junto=True,
        )
        self.assertEqual(taxa_snapshot_efetiva(ap), Decimal("150"))

    def test_sem_taxa_fica_zero(self):
        ap = SimpleNamespace(
            taxa_tipo_aplicada=True,
            valor_taxa_tipo=Decimal("0"),
            cobra_taxa_junto=False,
        )
        self.assertEqual(taxa_snapshot_efetiva(ap), Decimal("0"))
