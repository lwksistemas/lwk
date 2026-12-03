"""Busca e indicadores da listagem de atendimentos."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from clinica_beleza.consultas_lista_service import (
    aplicar_busca_consultas,
    filtrar_consultas_lista,
    resumo_indicadores_consultas,
)
from clinica_beleza.models import Appointment, Consulta, Patient, Procedure, Professional
from clinica_beleza.tests.tenant_test_case import ClinicaBelezaIntegrationTestCase
from clinica_beleza.views_consultas.helpers import q_consultas_aguardando_inicio


class ConsultasListaBuscaResumoTest(ClinicaBelezaIntegrationTestCase):
    def setUp(self):
        super().setUp()
        self.prof = Professional.objects.create(
            nome="PROF TESTE",
            loja_id=self.loja.id,
            is_active=True,
            is_profissional=True,
        )
        self.proc = Procedure.objects.create(
            nome="BOTOX TESTE",
            loja_id=self.loja.id,
            is_active=True,
            preco=Decimal("100.00"),
            duracao_minutos=30,
        )
        self.paciente = Patient.objects.create(
            nome="GISELE LISTA",
            telefone="16988887777",
            cpf="529.982.247-25",
            loja_id=self.loja.id,
            is_active=True,
            allow_whatsapp=True,
        )
        agora = timezone.now()
        appt = Appointment.objects.create(
            patient=self.paciente,
            professional=self.prof,
            procedure=self.proc,
            date=agora,
            status="CONFIRMED",
            loja_id=self.loja.id,
        )
        self.consulta_fila = Consulta.objects.create(
            patient=self.paciente,
            professional=self.prof,
            procedure=self.proc,
            appointment=appt,
            status="SCHEDULED",
            loja_id=self.loja.id,
        )
        appt2 = Appointment.objects.create(
            patient=self.paciente,
            professional=self.prof,
            procedure=self.proc,
            date=agora - timedelta(days=2),
            status="COMPLETED",
            loja_id=self.loja.id,
        )
        self.consulta_fim = Consulta.objects.create(
            patient=self.paciente,
            professional=self.prof,
            procedure=self.proc,
            appointment=appt2,
            status="COMPLETED",
            data_inicio=agora - timedelta(days=2),
            data_fim=agora - timedelta(days=2) + timedelta(hours=1),
            loja_id=self.loja.id,
        )

    def test_busca_por_nome_e_procedimento(self):
        qs = aplicar_busca_consultas(Consulta.objects.all(), "gisele")
        self.assertIn(self.consulta_fila.id, qs.values_list("id", flat=True))
        qs2 = aplicar_busca_consultas(Consulta.objects.all(), "botox")
        self.assertIn(self.consulta_fila.id, qs2.values_list("id", flat=True))

    def test_resumo_indicadores_conta_fila_e_finalizados(self):
        qs = Consulta.objects.exclude(status="CANCELLED")
        dados = resumo_indicadores_consultas(qs)
        self.assertGreaterEqual(dados["para_iniciar"], 1)
        self.assertGreaterEqual(dados["finalizados"], 1)
        self.assertIn("total_pago", dados)
        self.assertIn("a_receber", dados)

    def test_filtrar_fila_iniciar(self):
        qs = filtrar_consultas_lista(Consulta.objects.all(), {"fila": "iniciar"})
        ids = set(qs.values_list("id", flat=True))
        self.assertIn(self.consulta_fila.id, ids)
        self.assertNotIn(self.consulta_fim.id, ids)
        self.assertTrue(
            Consulta.objects.filter(pk=self.consulta_fila.id)
            .filter(q_consultas_aguardando_inicio())
            .exists()
        )

    def test_ordem_finalizados_mais_recente_primeiro(self):
        agora = timezone.now()
        appt_recente = Appointment.objects.create(
            patient=self.paciente,
            professional=self.prof,
            procedure=self.proc,
            date=agora - timedelta(hours=1),
            status="COMPLETED",
            loja_id=self.loja.id,
        )
        consulta_recente = Consulta.objects.create(
            patient=self.paciente,
            professional=self.prof,
            procedure=self.proc,
            appointment=appt_recente,
            status="COMPLETED",
            data_inicio=agora - timedelta(hours=1),
            data_fim=agora,
            loja_id=self.loja.id,
        )
        qs = filtrar_consultas_lista(Consulta.objects.all(), {"status": "COMPLETED"})
        ids = list(qs.values_list("id", flat=True))
        self.assertEqual(ids[0], consulta_recente.id)
        self.assertIn(self.consulta_fim.id, ids)
        self.assertLess(ids.index(consulta_recente.id), ids.index(self.consulta_fim.id))

    def test_busca_por_cpf_e_telefone(self):
        qs_cpf = aplicar_busca_consultas(Consulta.objects.all(), "52998224725")
        self.assertIn(self.consulta_fila.id, qs_cpf.values_list("id", flat=True))
        qs_tel = aplicar_busca_consultas(Consulta.objects.all(), "16988887777")
        self.assertIn(self.consulta_fila.id, qs_tel.values_list("id", flat=True))
