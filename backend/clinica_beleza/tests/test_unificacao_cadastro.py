"""Unificação manual. Dados fictícios. Não mexe em produção."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.test import override_settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from clinica_beleza.models import (
    Appointment,
    Consulta,
    ConsultaAssinaturaTermo,
    DocumentoClinico,
    PacienteFotoAcompanhamento,
    Patient,
    Payment,
    PermissaoUnificacao,
    ProcedimentoAnterior,
)
from clinica_beleza.patients_service import resumo_pacientes
from clinica_beleza.tests.tenant_test_case import ClinicaBelezaIntegrationTestCase
from clinica_beleza.unificacao_service import UnificacaoErro, confirmar, prever, reverter
from clinica_beleza.views_pacientes import aplicar_situacao_pacientes
from core.validators import gerar_cpf_valido
from superadmin.models import ProfissionalUsuario
from django.contrib.auth.models import User


@override_settings(UNIFICACAO_EXECUCAO_HABILITADA=True)
class UnificacaoCadastroTest(ClinicaBelezaIntegrationTestCase):
    def _unir(self, **kwargs):
        origem = Patient.objects.get(pk=kwargs["origem_id"])
        principal = Patient.objects.get(pk=kwargs["principal_id"])
        kwargs["revisao"] = {
            "origem": origem.updated_at.isoformat() if origem.updated_at else "",
            "principal": principal.updated_at.isoformat() if principal.updated_at else "",
        }
        return confirmar(**kwargs)

    def _par(self, *, cpf_origem="", cpf_principal="", nome_origem="ORIGEM SILVA", telefone_principal="11988880002"):
        origem = Patient.objects.create(
            nome=nome_origem,
            telefone="11988880001",
            cpf=cpf_origem,
            email="origem@example.com",
            loja_id=self.loja.id,
            id_sistema_anterior="ANTIGO-1",
        )
        principal = Patient.objects.create(
            nome="PRINCIPAL SILVA",
            telefone=telefone_principal,
            cpf=cpf_principal,
            cidade="Ribeirão Preto",
            loja_id=self.loja.id,
        )
        return origem, principal

    def _agenda(self, paciente, *, numero, valor, quando=None, status="COMPLETED"):
        quando = quando or timezone.now() - timedelta(days=1)
        agenda = Appointment.objects.create(
            date=quando,
            status=status,
            patient=paciente,
            loja_id=self.loja.id,
        )
        consulta = Consulta.objects.create(
            appointment=agenda,
            numero=numero,
            patient=paciente,
            status="COMPLETED",
            loja_id=self.loja.id,
        )
        pagamento = Payment.objects.create(
            appointment=agenda,
            amount=Decimal(valor),
            payment_method="PIX",
            status="PAID",
            loja_id=self.loja.id,
        )
        return agenda, consulta, pagamento

    def test_transfere_vinculos_sem_copiar_nem_gerar_lancamento(self):
        origem, principal = self._par()
        agenda, consulta, pagamento = self._agenda(origem, numero=649, valor="150.00")
        futuro = Appointment.objects.create(
            date=timezone.now() + timedelta(days=3),
            status="SCHEDULED",
            patient=origem,
            loja_id=self.loja.id,
        )
        documento = DocumentoClinico.objects.create(
            patient=origem,
            consulta=consulta,
            tipo="atestado",
            conteudo="Atestado original",
            loja_id=self.loja.id,
        )
        foto = PacienteFotoAcompanhamento.objects.create(
            patient=origem,
            consulta=consulta,
            url="https://example.test/foto.jpg",
            loja_id=self.loja.id,
        )
        assinatura = ConsultaAssinaturaTermo.objects.create(
            consulta=consulta,
            tipo="paciente",
            nome_assinante="Origem Silva",
            email_assinante="origem@example.com",
            token=uuid4().hex,
            token_expira_em=timezone.now() + timedelta(days=1),
            assinado=True,
            loja_id=self.loja.id,
        )
        ProcedimentoAnterior.objects.create(
            patient=origem,
            data_procedimento=timezone.localdate(),
            nome="Procedimento antigo",
            valor=Decimal("80.00"),
            valor_pago=Decimal("30.00"),
            loja_id=self.loja.id,
        )
        _, consulta_principal, pagamento_principal = self._agenda(principal, numero=700, valor="40.00")
        antes = Payment.objects.count()

        previa = prever(origem.id, principal.id)
        self.assertIn("150.00", previa["financeiro_origem"]["valor_pagamentos"])
        self.assertEqual(previa["financeiro_resultado"]["valor_pagamentos"], "190.00")

        resultado = self._unir(
            origem_id=origem.id,
            principal_id=principal.id,
            motivo="Mesma pessoa, conferido na recepção",
            escolhas={"email": "origem", "cidade": "principal"},
            usuario=self.owner,
        )
        origem.refresh_from_db()
        principal.refresh_from_db()
        agenda.refresh_from_db()
        consulta.refresh_from_db()
        pagamento.refresh_from_db()
        futuro.refresh_from_db()
        documento.refresh_from_db()
        foto.refresh_from_db()
        assinatura.refresh_from_db()

        self.assertEqual(origem.unificado_em_id, principal.id)
        self.assertFalse(origem.is_active)
        self.assertEqual(origem.id_sistema_anterior, "ANTIGO-1")
        self.assertTrue(principal.is_active)
        self.assertIsNone(principal.unificado_em_id)
        self.assertEqual(principal.email, "origem@example.com")
        self.assertEqual(principal.cidade, "Ribeirão Preto")
        self.assertEqual(principal.telefone, "11988880002")
        self.assertEqual(agenda.patient_id, principal.id)
        self.assertEqual(futuro.patient_id, principal.id)
        self.assertEqual(futuro.status, "SCHEDULED")
        self.assertEqual(consulta.numero, 649)
        self.assertEqual(consulta.patient_id, principal.id)
        self.assertEqual(pagamento.amount, Decimal("150.00"))
        self.assertEqual(pagamento.appointment_id, agenda.id)
        self.assertEqual(documento.conteudo, "Atestado original")
        self.assertEqual(documento.patient_id, principal.id)
        self.assertEqual(foto.patient_id, principal.id)
        self.assertEqual(assinatura.consulta_id, consulta.id)
        self.assertTrue(assinatura.assinado)
        self.assertEqual(Payment.objects.count(), antes)
        self.assertEqual(consulta_principal.patient_id, principal.id)
        self.assertEqual(pagamento_principal.amount, Decimal("40.00"))
        self.assertIn("permanece ativo", resultado["mensagem"])

        with self.assertRaises(UnificacaoErro):
            self._unir(
                origem_id=origem.id,
                principal_id=principal.id,
                motivo="Tentativa repetida",
                escolhas={},
                usuario=self.owner,
            )
        with self.assertRaises(ValidationError):
            Appointment.objects.create(
                date=timezone.now() + timedelta(days=4),
                status="SCHEDULED",
                patient=origem,
                loja_id=self.loja.id,
            )

    def test_nao_troca_campo_preenchido_por_vazio_e_bloqueia_cpfs_diferentes(self):
        origem, principal = self._par(telefone_principal="11977776666")
        origem.telefone = ""
        origem.save(update_fields=["telefone"])
        self._unir(
            origem_id=origem.id,
            principal_id=principal.id,
            motivo="Telefone vazio na origem",
            escolhas={"telefone": "origem"},
            usuario=self.owner,
        )
        principal.refresh_from_db()
        self.assertEqual(principal.telefone, "11977776666")

        outro_origem, outro_principal = self._par(
            cpf_origem=gerar_cpf_valido(),
            cpf_principal=gerar_cpf_valido(),
            nome_origem="OUTRA PESSOA",
        )
        with self.assertRaises(UnificacaoErro):
            self._unir(
                origem_id=outro_origem.id,
                principal_id=outro_principal.id,
                motivo="CPFs diferentes",
                escolhas={},
                usuario=self.owner,
            )
        outro_origem.refresh_from_db()
        self.assertIsNone(outro_origem.unificado_em_id)

    def test_cpf_unificado_aponta_para_o_principal(self):
        from clinica_beleza.cpf_paciente import localizar_cpf

        cpf = gerar_cpf_valido()
        origem, principal = self._par(cpf_origem=cpf)
        self._unir(
            origem_id=origem.id,
            principal_id=principal.id,
            motivo="CPF fica no histórico da origem",
            escolhas={},
            usuario=self.owner,
        )
        info = localizar_cpf(cpf)
        self.assertEqual(info["situacao"], "unificado")
        self.assertEqual(info["principal_id"], principal.id)

    def test_lojas_diferentes_e_o_mesmo_cadastro(self):
        origem, _principal = self._par()
        self.activate_loja(self.loja_b)
        de_outra = Patient.objects.create(nome="OUTRA LOJA", telefone="11900000000", loja_id=self.loja_b.id)
        self.activate_loja(self.loja)
        with self.assertRaises(UnificacaoErro):
            prever(origem.id, de_outra.id)
        with self.assertRaises(UnificacaoErro):
            prever(origem.id, origem.id)

    def test_falha_desfaz_a_operacao(self):
        origem, principal = self._par()
        agenda, _consulta, _pagamento = self._agenda(origem, numero=11, valor="10.00")
        with patch("clinica_beleza.unificacao_service._mover_vinculos", side_effect=RuntimeError("falha")):
            with self.assertRaises(RuntimeError):
                self._unir(
                    origem_id=origem.id,
                    principal_id=principal.id,
                    motivo="Vai falhar no meio",
                    escolhas={"email": "origem"},
                    usuario=self.owner,
                )
        origem.refresh_from_db()
        principal.refresh_from_db()
        agenda.refresh_from_db()
        self.assertIsNone(origem.unificado_em_id)
        self.assertTrue(origem.is_active)
        self.assertEqual(agenda.patient_id, origem.id)
        self.assertNotEqual(principal.email, "origem@example.com")

    def test_reversao_devolve_e_bloqueia_se_houver_movimento_novo(self):
        origem, principal = self._par()
        agenda, consulta, _pagamento = self._agenda(origem, numero=12, valor="20.00")
        registro = self._unir(
            origem_id=origem.id,
            principal_id=principal.id,
            motivo="União para testar a volta",
            escolhas={"email": "origem"},
            usuario=self.owner,
        )
        novo = Appointment.objects.create(
            date=timezone.now() + timedelta(days=2),
            status="SCHEDULED",
            patient=principal,
            loja_id=self.loja.id,
        )
        Appointment.objects.filter(pk=novo.id).update(created_at=timezone.now() + timedelta(minutes=5))
        with self.assertRaises(UnificacaoErro) as bloqueio:
            reverter(unificacao_id=registro["id"], motivo="Não pode voltar", usuario=self.owner)
        self.assertTrue(bloqueio.exception.conflitos)
        novo.delete()

        reverter(unificacao_id=registro["id"], motivo="Volta conferida", usuario=self.owner)
        origem.refresh_from_db()
        agenda.refresh_from_db()
        consulta.refresh_from_db()
        principal.refresh_from_db()
        self.assertIsNone(origem.unificado_em_id)
        self.assertTrue(origem.is_active)
        self.assertEqual(agenda.patient_id, origem.id)
        self.assertEqual(consulta.numero, 12)
        self.assertFalse(principal.email)

    def test_lista_pesquisa_e_resumo_separam_unificados(self):
        origem, principal = self._par()
        self._unir(
            origem_id=origem.id,
            principal_id=principal.id,
            motivo="Some da carteira ativa",
            escolhas={},
            usuario=self.owner,
        )
        ativos = aplicar_situacao_pacientes(Patient.objects.all(), "ativos")
        unificados = aplicar_situacao_pacientes(Patient.objects.all(), "unificados")
        arquivados = aplicar_situacao_pacientes(Patient.objects.all(), "inativos")
        self.assertFalse(ativos.filter(pk=origem.id).exists())
        self.assertTrue(unificados.filter(pk=origem.id).exists())
        self.assertFalse(arquivados.filter(pk=origem.id).exists())
        self.assertEqual(resumo_pacientes()["total"], 1)

        client = self.api_client_as_owner()
        resposta = client.get(
            "/api/clinica-beleza/patients/",
            {"search": f"{origem.id:06d}", "situacao": "ativos"},
            **self.tenant_headers(),
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        ids = [item["id"] for item in resposta.json()["results"]]
        self.assertIn(origem.id, ids)
        achado = next(item for item in resposta.json()["results"] if item["id"] == origem.id)
        self.assertEqual(achado["situacao_cadastro"], "unificado")
        self.assertIn(f"{principal.id:06d}", achado["principal_codigo"])

    def test_secretaria_sem_permissao_nao_unifica_e_a_reversao_e_separada(self):
        origem, principal = self._par()
        secretaria = User.objects.create_user(username=f"sec-{origem.id}", password="pass12345")
        ProfissionalUsuario.objects.create(
            user=secretaria,
            loja=self.loja,
            professional_id=1,
            perfil=ProfissionalUsuario.PERFIL_RECEPCIONISTA,
        )
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import RefreshToken
        from superadmin.session_manager import SessionManager

        client = APIClient()
        token = str(RefreshToken.for_user(secretaria).access_token)
        sid = SessionManager.create_session(secretaria.id, token)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_SESSION_ID=sid)
        negado = client.post(
            "/api/clinica-beleza/patients/unificacao/prever/",
            {"origem_id": origem.id, "principal_id": principal.id},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(negado.status_code, 403)

        PermissaoUnificacao.objects.create(loja_id=self.loja.id, user_id=secretaria.id, pode_unificar=True)
        permitido = client.post(
            "/api/clinica-beleza/patients/unificacao/prever/",
            {"origem_id": origem.id, "principal_id": principal.id},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(permitido.status_code, 200, permitido.content)
        self.assertFalse(permitido.json()["bloqueio_cpf"])

        registro = self._unir(
            origem_id=origem.id,
            principal_id=principal.id,
            motivo="Secretária autorizada",
            escolhas={},
            usuario=secretaria,
        )
        volta = client.post(
            f"/api/clinica-beleza/patients/unificacao/{registro['id']}/reverter/",
            {"motivo": "Secretária não reverte"},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(volta.status_code, 403)

    def test_cadeia_aponta_para_o_principal_ativo_e_a_primeira_reversao_trava(self):
        from clinica_beleza.serializers import PatientSerializer
        from clinica_beleza.unificacao_service import principal_ativo_id

        primeiro, segundo = self._par(nome_origem="PRIMEIRO")
        terceiro = Patient.objects.create(nome="TERCEIRO", telefone="11988880003", loja_id=self.loja.id)
        primeira = self._unir(
            origem_id=primeiro.id,
            principal_id=segundo.id,
            motivo="Primeira união da cadeia",
            escolhas={},
            usuario=self.owner,
        )
        self._unir(
            origem_id=segundo.id,
            principal_id=terceiro.id,
            motivo="Segunda união da cadeia",
            escolhas={},
            usuario=self.owner,
        )
        self.assertEqual(principal_ativo_id(primeiro.id), terceiro.id)
        self.assertEqual(principal_ativo_id(segundo.id), terceiro.id)
        self.assertEqual(PatientSerializer(primeiro).data["principal_id"], terceiro.id)
        with self.assertRaises(UnificacaoErro) as bloqueio:
            reverter(unificacao_id=primeira["id"], motivo="A primeira não volta sozinha", usuario=self.owner)
        self.assertTrue(bloqueio.exception.conflitos)
        primeiro.refresh_from_db()
        self.assertEqual(primeiro.unificado_em_id, terceiro.id)

    def test_conferencia_velha_nao_grava_e_whatsapp_recusado_permanece(self):
        origem, principal = self._par()
        principal.allow_whatsapp = False
        principal.save(update_fields=["allow_whatsapp", "updated_at"])
        origem.allow_whatsapp = True
        origem.save(update_fields=["allow_whatsapp", "updated_at"])
        with self.assertRaises(UnificacaoErro) as exc:
            confirmar(
                origem_id=origem.id,
                principal_id=principal.id,
                motivo="Conferência desatualizada",
                escolhas={},
                usuario=self.owner,
                revisao={"origem": "2000-01-01T00:00:00", "principal": "2000-01-01T00:00:00"},
            )
        self.assertIn("conferência", str(exc.exception))
        origem.refresh_from_db()
        self.assertIsNone(origem.unificado_em_id)
        self._unir(
            origem_id=origem.id,
            principal_id=principal.id,
            motivo="Não concede o WhatsApp recusado",
            escolhas={"allow_whatsapp": "origem"},
            usuario=self.owner,
        )
        principal.refresh_from_db()
        self.assertFalse(principal.allow_whatsapp)


class UnificacaoPausadaTest(ClinicaBelezaIntegrationTestCase):
    def test_proprietario_tambem_nao_executa_enquanto_a_pausa_estiver_ligada(self):
        origem = Patient.objects.create(nome="ORIGEM PAUSA", telefone="11911110001", loja_id=self.loja.id)
        principal = Patient.objects.create(nome="PRINCIPAL PAUSA", telefone="11911110002", loja_id=self.loja.id)
        client = self.api_client_as_owner()
        resposta = client.post(
            "/api/clinica-beleza/patients/unificacao/confirmar/",
            {
                "origem_id": origem.id,
                "principal_id": principal.id,
                "motivo": "Não pode gravar ainda",
                "confirmado": True,
                "revisao": {"origem": "", "principal": ""},
            },
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(resposta.status_code, 403, resposta.content)
        self.assertIn("pausada", resposta.json()["detail"])
        origem.refresh_from_db()
        self.assertIsNone(origem.unificado_em_id)
        from clinica_beleza.management.commands.importar_pacientes_relatorio_xlsx import reimportacao_deve_ignorar

        origem.unificado_em_id = principal.id
        self.assertTrue(reimportacao_deve_ignorar(origem))
        self.assertFalse(reimportacao_deve_ignorar(principal))
