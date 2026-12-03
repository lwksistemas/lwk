"""Equipamento de uso em atendimento não altera o saldo."""
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from clinica_beleza.estoque_service import baixar_produtos_consulta, deve_baixar_quantidade


class DeveBaixarQuantidadeTests(SimpleTestCase):
    def test_consumo_e_registro_antigo_baixam(self):
        self.assertTrue(deve_baixar_quantidade(MagicMock(tipo_item="consumo")))
        antigo = MagicMock(spec=["nome"])
        self.assertTrue(deve_baixar_quantidade(antigo))

    def test_equipamento_nao_baixa(self):
        self.assertFalse(deve_baixar_quantidade(MagicMock(tipo_item="equipamento")))


class BaixaConsultaEquipamentoTests(SimpleTestCase):
    def _consulta(self):
        consulta = MagicMock()
        consulta.id = 15
        consulta.appointment_id = 4
        consulta.professional_id = 9
        return consulta

    def _qs(self, item):
        qs = MagicMock()
        qs.select_related.return_value = qs
        qs.exists.return_value = True
        qs.__iter__.return_value = iter([item])
        return qs

    @patch("clinica_beleza.estoque_equipamento_service.registrar_uso_da_consulta")
    @patch("clinica_beleza.estoque_service.tenant_atomic", return_value=MagicMock())
    @patch("clinica_beleza.estoque_service.movimentar_saida")
    @patch("clinica_beleza.estoque_service.ConsultaProdutoUtilizado")
    def test_equipamento_fica_registrado_sem_movimento(self, model, movimentar, _atomic, registrar):
        item = MagicMock()
        item.produto.tipo_item = "equipamento"
        item.finalidade = "uso"
        item.lote = ""
        model.objects.filter.return_value = self._qs(item)

        baixar_produtos_consulta(self._consulta())

        movimentar.assert_not_called()
        self.assertTrue(item.estoque_baixado)
        item.save.assert_called_once_with(update_fields=["estoque_baixado"])

    @patch("clinica_beleza.estoque_service.tenant_atomic", return_value=MagicMock())
    @patch("clinica_beleza.estoque_service.movimentar_saida")
    @patch("clinica_beleza.estoque_service.ConsultaProdutoUtilizado")
    def test_consumo_continua_baixando(self, model, movimentar, _atomic):
        item = MagicMock()
        item.produto.tipo_item = "consumo"
        item.produto.nome = "Creme"
        item.finalidade = "uso"
        item.lote = ""
        item.quantidade = 1
        model.objects.filter.return_value = self._qs(item)

        baixar_produtos_consulta(self._consulta())

        movimentar.assert_called_once()
        self.assertTrue(item.estoque_baixado)
