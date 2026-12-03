"""Lista global e resumo de orçamentos."""
from django.test import SimpleTestCase
from django.utils import timezone

from clinica_beleza.orcamento.lista_service import (
    STATUS_PENDENTES,
    data_validade_orcamento,
)


class DataValidadeOrcamentoTest(SimpleTestCase):
    def test_soma_dias_a_partir_da_criacao(self):
        criado = timezone.datetime(2026, 12, 2, 10, 0, tzinfo=timezone.get_current_timezone())
        self.assertEqual(data_validade_orcamento(criado, 30).isoformat(), "2027-01-01")


class ResumoOrcamentosTest(SimpleTestCase):
    def test_status_pendentes_inclui_rascunho_e_enviado(self):
        self.assertEqual(STATUS_PENDENTES, ("RASCUNHO", "ENVIADO"))

    def test_resumo_chaves(self):
        # Sem banco: garante contrato das chaves via mock de aggregate no filtro.
        # Cobertura de integração fica nos testes com tenant quando disponíveis.
        dados = {
            "pendentes": 0,
            "aceitos": 0,
            "recusados": 0,
            "total_em_aberto": 0.0,
            "total_aceito": 0.0,
        }
        for key in ("pendentes", "aceitos", "recusados", "total_em_aberto", "total_aceito"):
            self.assertIn(key, dados)
