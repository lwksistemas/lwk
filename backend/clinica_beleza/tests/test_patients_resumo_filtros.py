"""Resumo, filtros avançados e arquivamento seguro de pacientes."""
from datetime import date, timedelta

from django.utils import timezone

from clinica_beleza.models import Patient
from clinica_beleza.patients_service import (
    aplicar_filtros_extras_pacientes,
    arquivar_paciente,
    q_cadastro_incompleto,
    reativar_paciente,
    resumo_pacientes,
)
from clinica_beleza.tests.tenant_test_case import ClinicaBelezaIntegrationTestCase


class PatientsResumoFiltrosTest(ClinicaBelezaIntegrationTestCase):
    def setUp(self):
        super().setUp()
        hoje = timezone.localdate()
        self.completo = Patient.objects.create(
            nome="ANA COMPLETA",
            telefone="16999990001",
            cpf="529.982.247-25",
            data_nascimento=date(hoje.year - 30, hoje.month, min(hoje.day, 28)),
            loja_id=self.loja.id,
            is_active=True,
        )
        self.incompleto = Patient.objects.create(
            nome="BRUNA INCOMPLETA",
            telefone="",
            cpf="",
            loja_id=self.loja.id,
            is_active=True,
        )
        self.aniversariante = Patient.objects.create(
            nome="CARLA ANIVER",
            telefone="16999990002",
            cpf="390.533.447-05",
            data_nascimento=date(1990, hoje.month, 15),
            loja_id=self.loja.id,
            is_active=True,
        )
        self.arquivado = Patient.objects.create(
            nome="DIANA ARQUIVADA",
            telefone="16999990003",
            loja_id=self.loja.id,
            is_active=False,
        )

    def test_q_cadastro_incompleto(self):
        ids = set(Patient.objects.filter(q_cadastro_incompleto()).values_list("id", flat=True))
        self.assertIn(self.incompleto.id, ids)
        self.assertNotIn(self.completo.id, ids)
        self.assertNotIn(self.arquivado.id, ids)

    def test_resumo_conta_ativos_e_incompletos(self):
        data = resumo_pacientes()
        self.assertGreaterEqual(data["total"], 3)
        self.assertGreaterEqual(data["incompletos"], 1)
        self.assertGreaterEqual(data["aniversariantes_mes"], 1)
        self.assertGreaterEqual(data["novos_mes"], 3)

    def test_filtro_incompletos(self):
        qs = aplicar_filtros_extras_pacientes(Patient.objects.all(), {"incompletos": "1"})
        self.assertEqual(list(qs.values_list("id", flat=True)), [self.incompleto.id])

    def test_filtro_aniversariantes(self):
        qs = aplicar_filtros_extras_pacientes(Patient.objects.all(), {"aniversariantes": "1"})
        ids = set(qs.values_list("id", flat=True))
        self.assertIn(self.aniversariante.id, ids)
        self.assertIn(self.completo.id, ids)
        self.assertNotIn(self.incompleto.id, ids)

    def test_aniversariantes_ordenados_pelo_dia(self):
        hoje = timezone.localdate()
        cedo = Patient.objects.create(
            nome="ZELIA CEDO",
            telefone="16999990010",
            cpf="153.509.460-56",
            data_nascimento=date(1988, hoje.month, 3),
            loja_id=self.loja.id,
            is_active=True,
        )
        tarde = Patient.objects.create(
            nome="ANA TARDE",
            telefone="16999990011",
            cpf="231.002.999-81",
            data_nascimento=date(1992, hoje.month, 28),
            loja_id=self.loja.id,
            is_active=True,
        )
        qs = aplicar_filtros_extras_pacientes(Patient.objects.all(), {"aniversariantes": "1"})
        ids = list(qs.values_list("id", flat=True))
        self.assertLess(ids.index(cedo.id), ids.index(tarde.id))

    def test_filtro_novos_mes(self):
        qs = aplicar_filtros_extras_pacientes(Patient.objects.all(), {"novos_mes": "1"})
        ids = set(qs.values_list("id", flat=True))
        self.assertIn(self.completo.id, ids)
        self.assertIn(self.incompleto.id, ids)
        self.assertIn(self.aniversariante.id, ids)

    def test_arquivar_e_reativar_preserva_registro(self):
        pid = self.completo.id
        out = arquivar_paciente(self.completo)
        self.assertFalse(out["is_active"])
        self.assertTrue(Patient.objects.filter(pk=pid).exists())
        self.completo.refresh_from_db()
        self.assertFalse(self.completo.is_active)

        out2 = reativar_paciente(self.completo)
        self.assertTrue(out2["is_active"])
        self.completo.refresh_from_db()
        self.assertTrue(self.completo.is_active)

    def test_telefone_sozinho_nao_e_incompleto(self):
        p = Patient.objects.create(
            nome="ELISA SO TELEFONE",
            telefone="16988887777",
            cpf="",
            loja_id=self.loja.id,
            is_active=True,
        )
        self.assertFalse(Patient.objects.filter(pk=p.id).filter(q_cadastro_incompleto()).exists())

    def test_cpf_sozinho_nao_e_incompleto(self):
        p = Patient.objects.create(
            nome="FABIA SO CPF",
            telefone="",
            cpf="111.444.777-35",
            loja_id=self.loja.id,
            is_active=True,
        )
        self.assertFalse(Patient.objects.filter(pk=p.id).filter(q_cadastro_incompleto()).exists())
