"""A lista de consultas não pode fazer uma query a mais por consulta (N+1)."""
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from clinica_beleza.models import (
    AgendaRetornoConfig,
    Appointment,
    AppointmentProcedure,
    Consulta,
    LocalAtendimento,
    Patient,
    Procedure,
    Professional,
    RetornoProcedimentoRegra,
)

from .tenant_test_case import ClinicaBelezaIntegrationTestCase


class ConsultaListaQueriesTest(ClinicaBelezaIntegrationTestCase):
    def setUp(self):
        super().setUp()
        self.prof = Professional.objects.create(nome="Dr. Lista", loja_id=self.loja.id)
        self.proc = Procedure.objects.create(
            nome="Proc Lista", preco=Decimal("100.00"), duracao_minutos=30, loja_id=self.loja.id,
        )
        self.local = LocalAtendimento.objects.create(
            nome="Sala 1", valor_consulta=Decimal("80.00"), loja_id=self.loja.id,
        )
        # Retorno ativo: é o caminho que lia config, regras e procedimentos por item.
        AgendaRetornoConfig.objects.create(
            loja_id=self.loja.id, retorno_procedimento_ativo=True, retorno_consulta_ativo=True,
            dias_retorno_consulta=30, cobrar_taxa_com_procedimento=True,
        )
        RetornoProcedimentoRegra.objects.create(
            loja_id=self.loja.id, procedure=self.proc, dias_retorno=15, is_active=True,
        )
        self.client_api = self.api_client_as_owner()

    def _criar(self, n):
        for i in range(n):
            pac = Patient.objects.create(nome=f"Paciente {i}", loja_id=self.loja.id)
            ap = Appointment.objects.create(
                date=timezone.now(), status="CONFIRMED", patient=pac, professional=self.prof,
                local_atendimento=self.local, loja_id=self.loja.id,
            )
            AppointmentProcedure.objects.create(
                appointment=ap, procedure=self.proc, valor=Decimal("100.00"), loja_id=self.loja.id,
            )
            Consulta.objects.create(
                appointment=ap, patient=pac, professional=self.prof, procedure=self.proc,
                status="SCHEDULED", valor_consulta=Decimal("100"), local_atendimento=self.local,
                loja_id=self.loja.id,
            )

    def _listar(self):
        self.client_api.get("/api/clinica-beleza/consultas/", **self.tenant_headers())  # caches de sessão
        with CaptureQueriesContext(connection) as ctx:
            resposta = self.client_api.get(
                "/api/clinica-beleza/consultas/", {"page_size": 50}, **self.tenant_headers(),
            )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        return resposta.json()["results"], len(ctx)

    def test_queries_nao_crescem_com_a_quantidade_de_consultas(self):
        self._criar(3)
        itens_poucos, queries_poucos = self._listar()
        self._criar(6)
        itens_muitos, queries_muitos = self._listar()
        self.assertEqual((len(itens_poucos), len(itens_muitos)), (3, 9))
        self.assertEqual(
            queries_muitos, queries_poucos,
            f"{queries_poucos} queries com 3 consultas e {queries_muitos} com 9 (N+1)",
        )

    def test_campos_de_retorno_continuam_preenchidos(self):
        self._criar(2)
        itens, _ = self._listar()
        for item in itens:
            self.assertEqual(item["retorno_dias_prazo"], 15)
            self.assertEqual(item["local_atendimento_valor_consulta"], 80.0)
            self.assertIn("15 dias", item["retorno_aviso_recibo"])
