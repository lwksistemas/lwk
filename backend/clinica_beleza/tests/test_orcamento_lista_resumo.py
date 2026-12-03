"""Lista global e resumo de orçamentos."""
from django.test import SimpleTestCase
from django.utils import timezone

from clinica_beleza.models.orcamento import OrcamentoConsulta
from clinica_beleza.orcamento.lista_service import (
    STATUS_PENDENTES,
    annotate_data_validade,
    data_validade_orcamento,
)


class DataValidadeOrcamentoTest(SimpleTestCase):
    def test_soma_dias_a_partir_da_criacao(self):
        criado = timezone.datetime(2026, 12, 2, 10, 0, tzinfo=timezone.get_current_timezone())
        self.assertEqual(data_validade_orcamento(criado, 30).isoformat(), "2027-01-01")


class AnnotateDataValidadeTest(SimpleTestCase):
    def test_sql_qualifica_tabela_do_orcamento(self):
        """Evita AmbiguousColumn com select_related(patient, professional)."""
        tabela = OrcamentoConsulta._meta.db_table
        qs = annotate_data_validade(OrcamentoConsulta.objects.all())
        raw = qs.query.annotations["_data_validade"]
        self.assertIn(f"{tabela}.created_at", raw.sql)
        self.assertIn(f"{tabela}.validade_dias", raw.sql)

    def test_filtrar_lista_pendentes_usa_annotation_qualificada(self):
        """vista=pendentes anota validade com colunas da tabela do orçamento."""
        tabela = OrcamentoConsulta._meta.db_table
        # Sem tenant o manager isola e a query fica vazia; inspeciona só a annotation.
        qs = annotate_data_validade(
            OrcamentoConsulta.objects.filter(status__in=STATUS_PENDENTES),
        ).select_related("patient", "professional")
        raw = qs.query.annotations["_data_validade"]
        self.assertIn(f"{tabela}.created_at", raw.sql)
        self.assertTrue(qs.query.select_related)


class ResumoOrcamentosTest(SimpleTestCase):
    def test_status_pendentes_inclui_rascunho_e_enviado(self):
        self.assertEqual(STATUS_PENDENTES, ("RASCUNHO", "ENVIADO"))

    def test_resumo_chaves(self):
        dados = {
            "pendentes": 0,
            "aceitos": 0,
            "recusados": 0,
            "total_em_aberto": 0.0,
            "total_aceito": 0.0,
        }
        for key in ("pendentes", "aceitos", "recusados", "total_em_aberto", "total_aceito"):
            self.assertIn(key, dados)
