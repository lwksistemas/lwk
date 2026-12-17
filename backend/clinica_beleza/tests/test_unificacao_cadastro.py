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
    ConsultaEvolucao,
    DocumentoClinico,
    PacienteFotoAcompanhamento,
    Patient,
    PatientAnamnese,
    Payment,
    PermissaoUnificacao,
    ProcedimentoAnterior,
)
from clinica_beleza.models.financeiro import PaymentParcela
from clinica_beleza.codigo_cliente import formatar_codigo_cliente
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

        PermissaoUnificacao.objects.create(loja_id=self.loja.id, user_id=secretaria.id, pode_unificar=True, pode_reverter=True)
        ainda_negado = client.post(
            "/api/clinica-beleza/patients/unificacao/prever/",
            {"origem_id": origem.id, "principal_id": principal.id},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(ainda_negado.status_code, 403, ainda_negado.content)
        with self.assertRaises(UnificacaoErro):
            self._unir(
                origem_id=origem.id,
                principal_id=principal.id,
                motivo="Secretária não unifica pelo perfil",
                escolhas={},
                usuario=secretaria,
            )
        origem.refresh_from_db()
        self.assertIsNone(origem.unificado_em_id)
        concessao = client.put(
            "/api/clinica-beleza/patients/unificacao/permissoes/",
            {"user_id": secretaria.id, "pode_unificar": True, "pode_reverter": True},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(concessao.status_code, 403, concessao.content)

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

    def test_duas_anamneses_observacoes_e_ids_antigos_sobrevivem_a_reversao(self):
        origem = Patient.objects.create(
            nome="ELIANA EXEMPLO",
            telefone="(16) 99999-0000",
            cpf="",
            observacoes="ID antigo: 4717160 | Origem: Cliente- | Cadastro antigo: 01/02/2020",
            loja_id=self.loja.id,
        )
        principal = Patient.objects.create(
            nome="ELIANA CRISTINA EXEMPLO",
            telefone="5516999990000",
            cpf=gerar_cpf_valido(),
            data_nascimento="1980-03-04",
            observacoes="ID antigo: 15888559 | Origem: Cliente- | Cadastro antigo: 03/04/2021",
            loja_id=self.loja.id,
        )
        ficha_origem = PatientAnamnese.objects.create(
            patient=origem, loja_id=self.loja.id, queixa_principal="Queixa da origem", alergias="Dipirona",
        )
        ficha_principal = PatientAnamnese.objects.create(
            patient=principal, loja_id=self.loja.id, queixa_principal="Queixa do principal",
        )
        _, consulta_origem, pagamento_origem = self._agenda(origem, numero=124, valor="200.00")
        consulta_origem.retorno_gratuito = True
        consulta_origem.save(update_fields=["retorno_gratuito"])
        _, consulta_principal, pagamento_principal = self._agenda(principal, numero=2163, valor="990.00")
        ConsultaEvolucao.objects.create(
            consulta=consulta_origem, patient=origem, descricao="Evolução da origem", loja_id=self.loja.id,
        )
        ConsultaEvolucao.objects.create(
            consulta=consulta_principal, patient=principal, descricao="Evolução do principal", loja_id=self.loja.id,
        )
        PacienteFotoAcompanhamento.objects.create(
            patient=origem, consulta=consulta_origem, url="https://example.test/origem.jpg", loja_id=self.loja.id,
        )
        PacienteFotoAcompanhamento.objects.create(
            patient=principal, consulta=consulta_principal, url="https://example.test/principal.jpg", loja_id=self.loja.id,
        )
        PaymentParcela.objects.create(
            payment=pagamento_origem,
            valor=Decimal("200.00"),
            payment_method="PIX",
            status="PAID",
            payment_date=timezone.localdate(),
            loja_id=self.loja.id,
        )
        pagamentos_antes = Payment.objects.count()
        parcelas_antes = PaymentParcela.objects.count()
        consulta_principal.retorno_gratuito = True
        consulta_principal.valor_consulta = Decimal("10.00")
        consulta_principal.save(update_fields=["retorno_gratuito", "valor_consulta"])

        previa = prever(origem.id, principal.id)
        isentos = next(item for item in previa["registros"] if item["chave"] == "retornos_isentos")
        com_valor = next(item for item in previa["registros"] if item["chave"] == "retornos_com_valor")
        self.assertEqual((isentos["origem"], isentos["principal"], isentos["apos"]), (1, 0, 1))
        self.assertEqual((com_valor["origem"], com_valor["principal"], com_valor["apos"]), (0, 1, 1))
        telefone = next(item for item in previa["campos"] if item["campo"] == "telefone")
        self.assertFalse(telefone["diferente"])
        self.assertEqual(telefone["origem"], "(16) 99999-0000")
        nascimento = next(item for item in previa["campos"] if item["campo"] == "data_nascimento")
        self.assertEqual(nascimento["principal"], "04/03/1980")
        antigo = next(item for item in previa["campos"] if item["campo"] == "id_sistema_anterior")
        self.assertEqual(antigo["origem"], "4717160")
        self.assertEqual(antigo["principal"], "15888559")
        self.assertTrue(antigo["preserva_ambos"])
        self.assertNotIn("Anamneses", " ".join(previa["avisos"]))
        anamneses = next(item for item in previa["registros"] if item["chave"] == "patientanamnese")
        self.assertEqual((anamneses["origem"], anamneses["principal"], anamneses["apos"]), (1, 1, 2))
        self.assertEqual(previa["financeiro_origem"]["valor_pagamentos"], "200.00")
        self.assertEqual(previa["financeiro_principal"]["valor_pagamentos"], "990.00")
        self.assertEqual(previa["financeiro_resultado"]["valor_pagamentos"], "1190.00")

        resultado = self._unir(
            origem_id=origem.id,
            principal_id=principal.id,
            motivo="Mesma pessoa na conferência fictícia",
            escolhas={},
            usuario=self.owner,
        )
        ficha_origem.refresh_from_db()
        ficha_principal.refresh_from_db()
        principal.refresh_from_db()
        pagamento_origem.refresh_from_db()
        self.assertEqual(ficha_origem.patient_id, principal.id)
        self.assertEqual(ficha_origem.cadastro_origem_id, origem.id)
        self.assertEqual(ficha_origem.queixa_principal, "Queixa da origem")
        self.assertEqual(ficha_origem.alergias, "Dipirona")
        self.assertEqual(ficha_principal.queixa_principal, "Queixa do principal")
        self.assertIsNone(ficha_principal.cadastro_origem_id)
        self.assertEqual(PatientAnamnese.objects.filter(patient_id=principal.id).count(), 2)
        self.assertEqual(principal.ids_sistema_anterior, ["15888559", "4717160"])
        self.assertIn("4717160", principal.observacoes)
        self.assertIn("15888559", principal.observacoes)
        self.assertIn(f"Observações do {formatar_codigo_cliente(origem.id)}", principal.observacoes)
        self.assertEqual(pagamento_origem.appointment_id, consulta_origem.appointment_id)
        self.assertEqual(pagamento_origem.amount, Decimal("200.00"))
        self.assertEqual(Payment.objects.count(), pagamentos_antes)
        self.assertEqual(PaymentParcela.objects.count(), parcelas_antes)

        from clinica_beleza.models import UnificacaoCadastro

        registro = UnificacaoCadastro.objects.get(pk=resultado["id"])
        self.assertIn("4717160", registro.dados_antes["origem"]["valores"]["observacoes"])
        self.assertIn("15888559", registro.dados_antes["principal"]["valores"]["observacoes"])

        from clinica_beleza.dados_cadastro import historico_cadastros, montar_dados_cadastro
        from clinica_beleza.unificacao_service import mensagem_bloqueio_lancamento

        observacoes_unificadas = principal.observacoes
        dados = montar_dados_cadastro(principal)
        self.assertEqual(dados["data_cadastro_original"], "03/04/2021")
        self.assertEqual(dados["id_sistema_anterior"], "15888559")
        self.assertNotIn("4717160", dados["data_cadastro_original"])
        historico = historico_cadastros(principal)
        self.assertEqual(historico["primeiro_cadastro"], "01/02/2020")
        por_situacao = {linha["situacao"]: linha for linha in historico["linhas"]}
        self.assertEqual(por_situacao["Principal"]["data_cadastro_original"], "03/04/2021")
        self.assertEqual(por_situacao["Principal"]["id_sistema_anterior"], "15888559")
        self.assertEqual(por_situacao["Unificado"]["codigo"], formatar_codigo_cliente(origem.id))
        self.assertEqual(por_situacao["Unificado"]["data_cadastro_original"], "01/02/2020")
        self.assertEqual(por_situacao["Unificado"]["id_sistema_anterior"], "4717160")
        self.assertIn("unificado", mensagem_bloqueio_lancamento(origem))
        with self.assertRaises(ValidationError):
            Appointment.objects.create(
                date=timezone.now(),
                status="SCHEDULED",
                patient=origem,
                loja_id=self.loja.id,
            )
        principal.refresh_from_db()
        origem.refresh_from_db()
        self.assertEqual(principal.observacoes, observacoes_unificadas)
        self.assertEqual(origem.unificado_em_id, principal.id)

        reverter(unificacao_id=resultado["id"], motivo="Conferir a reversão fictícia", usuario=self.owner)
        ficha_origem.refresh_from_db()
        principal.refresh_from_db()
        origem.refresh_from_db()
        self.assertEqual(ficha_origem.patient_id, origem.id)
        self.assertIsNone(ficha_origem.cadastro_origem_id)
        self.assertEqual(ficha_origem.queixa_principal, "Queixa da origem")
        self.assertEqual(origem.observacoes, "ID antigo: 4717160 | Origem: Cliente- | Cadastro antigo: 01/02/2020")
        self.assertEqual(principal.observacoes, "ID antigo: 15888559 | Origem: Cliente- | Cadastro antigo: 03/04/2021")
        self.assertEqual(principal.ids_sistema_anterior, [])
        self.assertEqual(Payment.objects.count(), pagamentos_antes)

    def test_restricao_so_libera_o_usuario_a_loja_e_o_par(self):
        origem, principal = self._par()
        outro = User.objects.create_user(username=f"outro-{uuid4().hex[:8]}", password="x")
        ProfissionalUsuario.objects.create(
            user=outro,
            loja=self.loja,
            professional_id=1,
            perfil=ProfissionalUsuario.PERFIL_ADMINISTRADOR,
        )
        regra = {
            "usuario_ids": [self.owner.id],
            "loja_ids": [self.loja.id],
            "pares": [[origem.id, principal.id]],
            "maximo": 1,
        }
        with override_settings(UNIFICACAO_EXECUCAO_RESTRICAO=regra):
            previa_outro = prever(origem.id, principal.id, usuario=outro)
            self.assertFalse(previa_outro["execucao_habilitada"])
            self.assertIn("usuário", previa_outro["mensagem_execucao"])
            with self.assertRaises(UnificacaoErro) as bloqueado:
                self._unir(
                    origem_id=origem.id,
                    principal_id=principal.id,
                    motivo="Tentativa de outro usuário",
                    escolhas={},
                    usuario=outro,
                )
            self.assertTrue(bloqueado.exception.pausada)

            with override_settings(UNIFICACAO_EXECUCAO_RESTRICAO={**regra, "loja_ids": [self.loja.id + 999]}):
                with self.assertRaises(UnificacaoErro) as outra_loja:
                    self._unir(
                        origem_id=origem.id,
                        principal_id=principal.id,
                        motivo="Outra clínica",
                        escolhas={},
                        usuario=self.owner,
                    )
                self.assertIn("clínica", str(outra_loja.exception))

            previa = prever(origem.id, principal.id, usuario=self.owner)
            self.assertTrue(previa["execucao_habilitada"])
            self.assertEqual(previa["mensagem_execucao"], "")
            resultado = self._unir(
                origem_id=origem.id,
                principal_id=principal.id,
                motivo="Par autorizado",
                escolhas={},
                usuario=self.owner,
            )
            self.assertEqual(resultado["principal_id"], principal.id)

            extra_origem, extra_principal = self._par(nome_origem="OUTRA ORIGEM")
            with override_settings(UNIFICACAO_EXECUCAO_RESTRICAO={
                **regra,
                "pares": [[origem.id, principal.id], [extra_origem.id, extra_principal.id]],
            }):
                with self.assertRaises(UnificacaoErro) as segundo:
                    self._unir(
                        origem_id=extra_origem.id,
                        principal_id=extra_principal.id,
                        motivo="Segundo par bloqueado",
                        escolhas={},
                        usuario=self.owner,
                    )
                self.assertTrue(segundo.exception.pausada)
                self.assertIn("conferência", str(segundo.exception))

            reverter(unificacao_id=resultado["id"], motivo="Desfazer o par autorizado", usuario=self.owner)
            origem.refresh_from_db()
            self.assertIsNone(origem.unificado_em_id)

    def test_api_libera_outros_pares_so_para_o_usuario_e_a_loja(self):
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import RefreshToken

        from superadmin.authentication import invalidate_session_cache
        from superadmin.models import ProfissionalUsuario
        from superadmin.session_manager import SessionManager

        regra = {"usuario_ids": [self.owner.id], "loja_ids": [self.loja.id]}
        outro = User.objects.create_user(username=f"admin-{uuid4().hex[:8]}", password="x")
        ProfissionalUsuario.objects.create(
            user=outro,
            loja=self.loja,
            professional_id=1,
            perfil=ProfissionalUsuario.PERFIL_ADMINISTRADOR,
        )
        origem, principal = self._par()
        segunda_origem, segunda_principal = self._par(
            nome_origem="SEGUNDA ORIGEM",
            telefone_principal="11977770002",
        )
        self.activate_loja(self.loja_b)
        fora_origem = Patient.objects.create(nome="FORA ORIGEM", telefone="11966660001", loja_id=self.loja_b.id)
        fora_principal = Patient.objects.create(nome="FORA PRINCIPAL", telefone="11966660002", loja_id=self.loja_b.id)
        self.activate_loja(self.loja)

        def cliente(usuario):
            invalidate_session_cache(usuario.id)
            client = APIClient()
            token = str(RefreshToken.for_user(usuario).access_token)
            sid = SessionManager.create_session(usuario.id, token)
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_SESSION_ID=sid)
            return client

        def confirmar_api(client, loja, o, p, motivo):
            previa = client.post(
                "/api/clinica-beleza/patients/unificacao/prever/",
                {"origem_id": o.id, "principal_id": p.id},
                format="json",
                **self.tenant_headers(loja),
            )
            self.assertEqual(previa.status_code, 200, previa.content)
            return client.post(
                "/api/clinica-beleza/patients/unificacao/confirmar/",
                {
                    "origem_id": o.id,
                    "principal_id": p.id,
                    "motivo": motivo,
                    "confirmado": True,
                    "revisao": previa.json()["revisao"],
                },
                format="json",
                **self.tenant_headers(loja),
            ), previa.json()

        with override_settings(UNIFICACAO_EXECUCAO_RESTRICAO=regra):
            dono = cliente(self.owner)
            sem_ciencia = dono.post(
                "/api/clinica-beleza/patients/unificacao/confirmar/",
                {
                    "origem_id": origem.id,
                    "principal_id": principal.id,
                    "motivo": "Ainda sem confirmar a identidade",
                    "confirmado": False,
                    "revisao": {"origem": "", "principal": ""},
                },
                format="json",
                **self.tenant_headers(),
            )
            self.assertEqual(sem_ciencia.status_code, 400, sem_ciencia.content)
            origem.refresh_from_db()
            self.assertIsNone(origem.unificado_em_id)

            negado, _previa_outro = confirmar_api(
                cliente(outro), self.loja, origem, principal, "Outro administrador da mesma clínica",
            )
            self.assertEqual(negado.status_code, 403, negado.content)
            self.assertIn("usuário", negado.json()["detail"])
            origem.refresh_from_db()
            self.assertIsNone(origem.unificado_em_id)

            outra_clinica, _previa_fora = confirmar_api(
                dono, self.loja_b, fora_origem, fora_principal, "Cadastros de outra clínica",
            )
            self.assertEqual(outra_clinica.status_code, 403, outra_clinica.content)
            self.assertIn("clínica", outra_clinica.json()["detail"])
            fora_origem.refresh_from_db()
            self.assertIsNone(fora_origem.unificado_em_id)

            primeiro, _previa = confirmar_api(dono, self.loja, origem, principal, "Primeiro par autorizado")
            self.assertEqual(primeiro.status_code, 200, primeiro.content)
            segundo, previa_segundo = confirmar_api(
                dono, self.loja, segunda_origem, segunda_principal, "Segundo par sem liberação individual",
            )
            self.assertEqual(segundo.status_code, 200, segundo.content)
            self.assertTrue(previa_segundo["execucao_habilitada"])
            segunda_origem.refresh_from_db()
            self.assertEqual(segunda_origem.unificado_em_id, segunda_principal.id)

            reversao = dono.post(
                f"/api/clinica-beleza/patients/unificacao/{segundo.json()['id']}/reverter/",
                {"motivo": "Desfazer somente o segundo par"},
                format="json",
                **self.tenant_headers(),
            )
            self.assertEqual(reversao.status_code, 200, reversao.content)
            segunda_origem.refresh_from_db()
            origem.refresh_from_db()
            self.assertIsNone(segunda_origem.unificado_em_id)
            self.assertEqual(origem.unificado_em_id, principal.id)

    def test_perfil_administrador_autoriza_por_loja_e_os_demais_perfis_nao(self):
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import RefreshToken

        from clinica_beleza.models import Professional
        from superadmin.authentication import invalidate_session_cache
        from superadmin.session_manager import SessionManager

        def cliente(usuario):
            invalidate_session_cache(usuario.id)
            api = APIClient()
            token = str(RefreshToken.for_user(usuario).access_token)
            sid = SessionManager.create_session(usuario.id, token)
            api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_SESSION_ID=sid)
            return api

        def vinculo(usuario, loja, perfil, professional_id=1):
            return ProfissionalUsuario.objects.create(
                user=usuario,
                loja=loja,
                professional_id=professional_id,
                perfil=perfil,
            )

        def confirmar_api(api, loja, origem, principal, motivo):
            previa = api.post(
                "/api/clinica-beleza/patients/unificacao/prever/",
                {"origem_id": origem.id, "principal_id": principal.id},
                format="json",
                **self.tenant_headers(loja),
            )
            self.assertEqual(previa.status_code, 200, previa.content)
            return api.post(
                "/api/clinica-beleza/patients/unificacao/confirmar/",
                {
                    "origem_id": origem.id,
                    "principal_id": principal.id,
                    "motivo": motivo,
                    "confirmado": True,
                    "revisao": previa.json()["revisao"],
                },
                format="json",
                **self.tenant_headers(loja),
            )

        atendente = Professional.objects.create(
            nome="ADMIN QUE ATENDE",
            telefone="11955550001",
            especialidade="ESTETICISTA",
            loja_id=self.loja.id,
            is_profissional=True,
        )
        admin = User.objects.create_user(username=f"adm-{uuid4().hex[:8]}", password="x")
        ligacao = vinculo(admin, self.loja, ProfissionalUsuario.PERFIL_ADMINISTRADOR, atendente.id)
        perfis_sem_acesso = [
            ProfissionalUsuario.PERFIL_PROFISSIONAL,
            ProfissionalUsuario.PERFIL_RECEPCIONISTA,
            ProfissionalUsuario.PERFIL_CAIXA,
            ProfissionalUsuario.PERFIL_ESTOQUE,
        ]
        bloqueados = []
        for perfil in perfis_sem_acesso:
            usuario = User.objects.create_user(username=f"{perfil}-{uuid4().hex[:6]}", password="x")
            vinculo(usuario, self.loja, perfil)
            bloqueados.append(cliente(usuario))

        origem, principal = self._par(nome_origem="ORIGEM PERFIL", telefone_principal="11955550002")
        for api in bloqueados:
            negado = api.post(
                "/api/clinica-beleza/patients/unificacao/confirmar/",
                {
                    "origem_id": origem.id,
                    "principal_id": principal.id,
                    "motivo": "Perfil sem administração",
                    "confirmado": True,
                    "revisao": {"origem": "", "principal": ""},
                },
                format="json",
                **self.tenant_headers(),
            )
            self.assertEqual(negado.status_code, 403, negado.content)
        origem.refresh_from_db()
        self.assertIsNone(origem.unificado_em_id)

        api_admin = cliente(admin)
        primeiro = confirmar_api(api_admin, self.loja, origem, principal, "Administrador que também atende")
        self.assertEqual(primeiro.status_code, 200, primeiro.content)
        ficha = api_admin.get(f"/api/clinica-beleza/patients/{origem.id}/", **self.tenant_headers())
        self.assertEqual(ficha.status_code, 200, ficha.content)
        self.assertEqual(ficha.json()["unificacao_id"], primeiro.json()["id"])
        atendente.refresh_from_db()
        self.assertTrue(atendente.is_profissional)

        ligacao.perfil = ProfissionalUsuario.PERFIL_PROFISSIONAL
        ligacao.save(update_fields=["perfil"])
        sem_perfil = api_admin.post(
            f"/api/clinica-beleza/patients/unificacao/{primeiro.json()['id']}/reverter/",
            {"motivo": "Perfil deixou de ser administrador"},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(sem_perfil.status_code, 403, sem_perfil.content)
        origem.refresh_from_db()
        self.assertEqual(origem.unificado_em_id, principal.id)

        ligacao.perfil = ProfissionalUsuario.PERFIL_ADMINISTRADOR
        ligacao.save(update_fields=["perfil"])
        revertida = api_admin.post(
            f"/api/clinica-beleza/patients/unificacao/{primeiro.json()['id']}/reverter/",
            {"motivo": "Administrador reverte sem conflito"},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(revertida.status_code, 200, revertida.content)
        origem.refresh_from_db()
        self.assertIsNone(origem.unificado_em_id)

        segunda_origem, segunda_principal = self._par(nome_origem="ANTES DE REMOVER", telefone_principal="11955550003")
        segundo = confirmar_api(api_admin, self.loja, segunda_origem, segunda_principal, "Antes de remover o perfil")
        self.assertEqual(segundo.status_code, 200, segundo.content)
        ligacao.delete()
        removido = api_admin.post(
            f"/api/clinica-beleza/patients/unificacao/{segundo.json()['id']}/reverter/",
            {"motivo": "Vínculo de administrador removido"},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(removido.status_code, 403, removido.content)
        segunda_origem.refresh_from_db()
        self.assertEqual(segunda_origem.unificado_em_id, segunda_principal.id)
        vinculo(admin, self.loja, ProfissionalUsuario.PERFIL_ADMINISTRADOR, atendente.id)

        self.activate_loja(self.loja_b)
        fora_origem = Patient.objects.create(nome="OUTRA CLINICA ORIGEM", telefone="11944440001", loja_id=self.loja_b.id)
        fora_principal = Patient.objects.create(nome="OUTRA CLINICA PRINCIPAL", telefone="11944440002", loja_id=self.loja_b.id)
        self.activate_loja(self.loja)
        cruzada = api_admin.post(
            "/api/clinica-beleza/patients/unificacao/prever/",
            {"origem_id": origem.id, "principal_id": fora_principal.id},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(cruzada.status_code, 400, cruzada.content)
        self.assertIn("clínica", cruzada.json()["detail"])
        direta = api_admin.post(
            "/api/clinica-beleza/patients/unificacao/confirmar/",
            {
                "origem_id": origem.id,
                "principal_id": fora_principal.id,
                "motivo": "Cadastros de clínicas diferentes",
                "confirmado": True,
                "revisao": {"origem": "x", "principal": "y"},
            },
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(direta.status_code, 400, direta.content)
        origem.refresh_from_db()
        self.assertIsNone(origem.unificado_em_id)

        admin_b = User.objects.create_user(username=f"admb-{uuid4().hex[:8]}", password="x")
        vinculo(admin_b, self.loja_b, ProfissionalUsuario.PERFIL_ADMINISTRADOR)
        uniao_b = confirmar_api(cliente(admin_b), self.loja_b, fora_origem, fora_principal, "Administrador da própria clínica")
        self.assertEqual(uniao_b.status_code, 200, uniao_b.content)
        invasao = api_admin.post(
            f"/api/clinica-beleza/patients/unificacao/{uniao_b.json()['id']}/reverter/",
            {"motivo": "Administrador de outra clínica"},
            format="json",
            **self.tenant_headers(self.loja_b),
        )
        self.assertEqual(invasao.status_code, 403, invasao.content)
        self.activate_loja(self.loja_b)
        fora_origem.refresh_from_db()
        self.assertEqual(fora_origem.unificado_em_id, fora_principal.id)
        self.activate_loja(self.loja)

        misto = User.objects.create_user(username=f"misto-{uuid4().hex[:8]}", password="x")
        vinculo(misto, self.loja, ProfissionalUsuario.PERFIL_ADMINISTRADOR)
        vinculo(misto, self.loja_b, ProfissionalUsuario.PERFIL_PROFISSIONAL, professional_id=2)
        terceira_origem, terceira_principal = self._par(nome_origem="MISTO ORIGEM", telefone_principal="11955550004")
        na_loja_admin = confirmar_api(cliente(misto), self.loja, terceira_origem, terceira_principal, "Administrador só nesta loja")
        self.assertEqual(na_loja_admin.status_code, 200, na_loja_admin.content)
        self.activate_loja(self.loja_b)
        par_b_origem = Patient.objects.create(nome="PAR B ORIGEM", telefone="11944440003", loja_id=self.loja_b.id)
        par_b_principal = Patient.objects.create(nome="PAR B PRINCIPAL", telefone="11944440004", loja_id=self.loja_b.id)
        self.activate_loja(self.loja)
        na_outra = cliente(misto).post(
            "/api/clinica-beleza/patients/unificacao/confirmar/",
            {
                "origem_id": par_b_origem.id,
                "principal_id": par_b_principal.id,
                "motivo": "Nesta loja o perfil é profissional",
                "confirmado": True,
                "revisao": {"origem": "", "principal": ""},
            },
            format="json",
            **self.tenant_headers(self.loja_b),
        )
        self.assertEqual(na_outra.status_code, 403, na_outra.content)
        self.activate_loja(self.loja_b)
        par_b_origem.refresh_from_db()
        self.assertIsNone(par_b_origem.unificado_em_id)
        self.activate_loja(self.loja)

        dono = self.api_client_as_owner()
        recusa = dono.put(
            "/api/clinica-beleza/patients/unificacao/permissoes/",
            {"user_id": admin.id, "pode_unificar": False, "pode_reverter": False},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(recusa.status_code, 400, recusa.content)
        self.assertIn("Administrador", recusa.json()["detail"])
        self.assertFalse(PermissaoUnificacao.objects.filter(user_id=admin.id).exists())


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
