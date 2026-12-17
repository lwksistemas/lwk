"""Código do cliente, CPF e prévia da importação. Não unifica nem altera produção."""
from django.test import SimpleTestCase

from clinica_beleza.codigo_cliente import formatar_codigo_cliente, id_da_busca_por_codigo
from clinica_beleza.cpf_paciente import cpf_valido, mensagem_cpf_existente
from clinica_beleza.dados_cadastro import (
    analisar_endereco,
    aplicar_migracao_no_paciente,
    avaliar_observacoes,
    montar_dados_cadastro,
    restaurar_observacoes_do_cadastro,
)
from clinica_beleza.models import ClinicaCadastroConfig, Patient, Payment
from clinica_beleza.patient_search import apply_patient_search
from clinica_beleza.serializers import PatientSerializer
from clinica_beleza.tests.tenant_test_case import ClinicaBelezaIntegrationTestCase
from core.validators import gerar_cpf_valido


BLOCO = "ID antigo: 5374211 | Origem: Cliente- | CEP: 14015-000 | Bairro: Centro | Cadastro antigo: 19/09/2022 | Ult. compra: 02/01/2024 | Valor ult. compra: 150,00 | Ticket medio: 80,00"


class CodigoClienteTest(SimpleTestCase):
    def test_preenche_seis_digitos_e_nao_corta_o_resto(self):
        self.assertEqual(formatar_codigo_cliente(220), "Cliente 000220")
        self.assertEqual(formatar_codigo_cliente(1_000_000), "Cliente 1000000")
        self.assertEqual(id_da_busca_por_codigo("000220"), 220)
        self.assertEqual(id_da_busca_por_codigo("220"), 220)
        self.assertIsNone(id_da_busca_por_codigo("220a"))

    def test_bloco_inteiro_pode_sair_das_observacoes(self):
        avaliacao = avaliar_observacoes(BLOCO)
        self.assertTrue(avaliacao["seguro"])
        self.assertEqual(avaliacao["restante"], "")

    def test_texto_livre_permanece(self):
        avaliacao = avaliar_observacoes(f"Prefere manhã. | {BLOCO}")
        self.assertFalse(avaliacao["seguro"])
        self.assertIn("Prefere", avaliacao["restante"])

    def test_cep_vazio_pode_ser_sugerido_e_cep_diferente_nao(self):
        vazio = analisar_endereco("", "14015-000", "Centro")
        self.assertTrue(vazio["sugestao_cep"])
        self.assertTrue(vazio["sugestao_bairro"])
        diferente = analisar_endereco("Rua A, Jardim, CEP 01000-000", "14015-000", "Centro")
        self.assertFalse(diferente["sugestao_cep"])
        self.assertIn("cep", diferente["divergencias"])


class PrevencaoCpfTest(ClinicaBelezaIntegrationTestCase):
    def test_busca_pelo_codigo_com_e_sem_zeros(self):
        paciente = Patient.objects.create(nome="LUIZ FELIX", telefone="11988887777", loja_id=self.loja.id)
        codigo = f"{paciente.id:06d}"
        nomes = list(apply_patient_search(Patient.objects.all(), codigo).values_list("nome", flat=True))
        self.assertEqual(nomes[0], "LUIZ FELIX")
        nomes_curtos = list(apply_patient_search(Patient.objects.all(), str(paciente.id)).values_list("nome", flat=True))
        self.assertIn("LUIZ FELIX", nomes_curtos)

    def test_cpf_invalido_novo_e_recusado_e_o_antigo_permanece(self):
        paciente = Patient.objects.create(
            nome="ANTIGO",
            telefone="11911112222",
            cpf="123",
            loja_id=self.loja.id,
        )
        edicao = PatientSerializer(paciente, data={"nome": "ANTIGO SILVA"}, partial=True)
        self.assertTrue(edicao.is_valid(), edicao.errors)
        self.assertEqual(edicao.save().cpf, "123")

        novo = PatientSerializer(data={"nome": "NOVO", "cpf": "123.456.789-00"})
        self.assertFalse(novo.is_valid())
        self.assertIn("cpf", novo.errors)

    def test_cpf_valido_repetido_bloqueia_inclusive_arquivado(self):
        cpf = gerar_cpf_valido(11)
        arquivado = Patient.objects.create(
            nome="ARQUIVADO",
            telefone="11933334444",
            cpf=cpf,
            is_active=False,
            loja_id=self.loja.id,
        )
        outro = PatientSerializer(data={"nome": "OUTRO", "cpf": cpf})
        self.assertFalse(outro.is_valid())
        self.assertIn(formatar_codigo_cliente(arquivado.id), str(outro.errors["cpf"]))
        self.assertIn("arquivado", str(outro.errors["cpf"]).lower())

    def test_configuracao_de_cpf_nasce_desligada_e_o_admin_liga(self):
        client = self.api_client_as_owner()
        leitura = client.get("/api/clinica-beleza/cadastro-config/", **self.tenant_headers())
        self.assertEqual(leitura.status_code, 200)
        self.assertFalse(leitura.json()["exigir_cpf_novos_clientes"])
        gravado = client.put(
            "/api/clinica-beleza/cadastro-config/",
            {"exigir_cpf_novos_clientes": True},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(gravado.status_code, 200)
        self.assertTrue(ClinicaCadastroConfig.objects.get().exigir_cpf_novos_clientes)
        sem_cpf = client.post(
            "/api/clinica-beleza/patients/",
            {"nome": "SEM CPF", "telefone": "11955556666"},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(sem_cpf.status_code, 400)
        com_motivo = client.post(
            "/api/clinica-beleza/patients/",
            {"nome": "COM MOTIVO", "telefone": "11955557777", "cpf_dispensa_motivo": "Estrangeiro sem CPF"},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(com_motivo.status_code, 201, com_motivo.content)
        corpo = com_motivo.json()
        self.assertEqual(corpo["cpf_dispensa_motivo"], "Estrangeiro sem CPF")
        self.assertEqual(corpo["cpf_dispensa_usuario_id"], self.owner.id)
        self.assertTrue(corpo["cpf_dispensa_em"])
        self.assertTrue(corpo["cpf_dispensa_usuario_nome"])

    def test_migracao_preserva_texto_e_nao_cria_pagamento(self):
        paciente = Patient.objects.create(
            nome="IMPORTADO",
            telefone="11900001111",
            observacoes=BLOCO,
            endereco="",
            loja_id=self.loja.id,
        )
        self.assertEqual(aplicar_migracao_no_paciente(paciente), "seguro")
        paciente.save()
        paciente.refresh_from_db()
        self.assertEqual(paciente.id_sistema_anterior, "5374211")
        self.assertEqual(paciente.observacoes, "")
        self.assertEqual(paciente.observacoes_importacao_original, BLOCO)
        self.assertEqual(paciente.ultima_compra_valor, "150,00")
        self.assertEqual(Payment.objects.count(), 0)
        self.assertEqual(aplicar_migracao_no_paciente(paciente), "ja_migrado")
        paciente.save()
        self.assertEqual(paciente.observacoes_importacao_original, BLOCO)
        dados = montar_dados_cadastro(paciente)
        self.assertEqual(dados["origem"], "Importação")
        self.assertEqual(dados["id_sistema_anterior"], "5374211")
        self.assertEqual(dados["ticket_medio"], "80,00")
        self.assertEqual(dados["endereco_importado"]["sugestao_cep"], True)
        self.assertTrue(restaurar_observacoes_do_cadastro(paciente))
        self.assertEqual(paciente.observacoes, BLOCO)
        self.assertEqual(paciente.observacoes_importacao_original, BLOCO)
        self.assertEqual(aplicar_migracao_no_paciente(paciente), "seguro")
        self.assertEqual(paciente.observacoes, "")
        self.assertEqual(paciente.observacoes_importacao_original, BLOCO)
        self.assertTrue(cpf_valido(gerar_cpf_valido(3)))
        self.assertIn("arquivado", mensagem_cpf_existente({
            "situacao": "arquivado",
            "codigo": "Cliente 000001",
            "nome": "A",
            "principal_codigo": "Cliente 000001",
            "principal_nome": "A",
        }).lower())

    def test_segundo_cadastro_falha_mesmo_depois_da_validacao(self):
        from rest_framework.exceptions import ValidationError

        cpf = gerar_cpf_valido(8)
        segundo = PatientSerializer(data={"nome": "SEGUNDO", "telefone": "11910000002", "cpf": cpf})
        self.assertTrue(segundo.is_valid(), segundo.errors)
        Patient.objects.create(nome="PRIMEIRO", telefone="11910000001", cpf=cpf, loja_id=self.loja.id)
        with self.assertRaises(ValidationError):
            segundo.save()
        self.assertEqual(Patient.objects.filter(loja_id=self.loja.id).count(), 1)

    def test_mascara_diferente_e_alteracao_para_cpf_usado(self):
        from core.cpf_utils import formatar_cpf

        cpf = gerar_cpf_valido(4)
        Patient.objects.create(
            nome="COM MASCARA",
            telefone="11910000003",
            cpf=formatar_cpf(cpf),
            loja_id=self.loja.id,
        )
        repetido = PatientSerializer(data={"nome": "SEM MASCARA", "telefone": "11910000004", "cpf": cpf})
        self.assertFalse(repetido.is_valid())

        outro = gerar_cpf_valido(5)
        paciente = Patient.objects.create(nome="TROCA", telefone="11910000005", cpf=outro, loja_id=self.loja.id)
        troca = PatientSerializer(paciente, data={"cpf": cpf}, partial=True)
        self.assertFalse(troca.is_valid())
        self.assertIn("cpf", troca.errors)

    def test_mesmo_cpf_em_lojas_diferentes(self):
        cpf = gerar_cpf_valido(6)
        Patient.objects.create(nome="LOJA A", telefone="11910000006", cpf=cpf, loja_id=self.loja.id)
        self.activate_loja(self.loja_b)
        outra = PatientSerializer(data={"nome": "LOJA B", "telefone": "11910000007", "cpf": cpf})
        self.assertTrue(outra.is_valid(), outra.errors)
        self.assertEqual(outra.save().loja_id, self.loja_b.id)

    def test_cpf_obrigatorio_desligado_e_excecao_sem_permissao(self):
        from django.contrib.auth.models import User
        from rest_framework.test import APIRequestFactory

        livre = PatientSerializer(data={"nome": "SEM EXIGENCIA", "telefone": "11910000008"})
        self.assertTrue(livre.is_valid(), livre.errors)

        ClinicaCadastroConfig.objects.create(exigir_cpf_novos_clientes=True, loja_id=self.loja.id)
        usuario = User.objects.create_user("recepcao", password="teste")
        request = APIRequestFactory().post("/")
        request.user = usuario
        sem_permissao = PatientSerializer(
            data={"nome": "SEM PERMISSAO", "telefone": "11910000009", "cpf_dispensa_motivo": "Motivo"},
            context={"request": request},
        )
        self.assertFalse(sem_permissao.is_valid())
        self.assertIn("cpf", sem_permissao.errors)

    def test_telefone_igual_nao_bloqueia(self):
        from clinica_beleza.cpf_paciente import sugerir_duplicidades

        Patient.objects.create(nome="MAE SILVA", telefone="11988880000", loja_id=self.loja.id)
        aviso = sugerir_duplicidades(nome="FILHA SILVA", telefone="11988880000")
        self.assertIsNone(aviso["cpf"])
        self.assertTrue(any("telefone" in item["motivos"] for item in aviso["semelhantes"]))
        novo = PatientSerializer(data={"nome": "FILHA SILVA", "telefone": "11988880000"})
        self.assertTrue(novo.is_valid(), novo.errors)

    def test_agendamento_publico_nao_expoe_o_outro_cadastro(self):
        from datetime import date

        from clinica_beleza.agendamento_online_service import (
            AgendamentoOnlineError,
            buscar_ou_criar_paciente_seguro,
        )

        cpf = gerar_cpf_valido(21)
        oculto = Patient.objects.create(
            nome="PACIENTE OCULTO",
            telefone="11977776666",
            cpf=cpf,
            is_active=False,
            loja_id=self.loja.id,
        )
        with self.assertRaises(AgendamentoOnlineError) as ctx:
            buscar_ou_criar_paciente_seguro(
                loja_id=self.loja.id,
                cpf=cpf,
                nome="Outra Pessoa",
                telefone="11966665555",
                email="outra@exemplo.com",
                data_nascimento=date(1990, 1, 1),
            )
        self.assertNotIn("OCULTO", ctx.exception.message)
        self.assertNotIn(cpf, ctx.exception.message)
        self.assertNotIn(str(oculto.id), ctx.exception.message)

        ativo = Patient.objects.create(
            nome="PACIENTE ATIVO",
            telefone="11955554444",
            cpf=gerar_cpf_valido(22),
            loja_id=self.loja.id,
        )
        achado = buscar_ou_criar_paciente_seguro(
            loja_id=self.loja.id,
            cpf=ativo.cpf,
            nome="Nome Informado",
            telefone="11955550000",
            email="informado@exemplo.com",
            data_nascimento=date(1991, 2, 2),
        )
        self.assertEqual(achado.id, ativo.id)
        self.assertEqual(Patient.objects.filter(cpf=ativo.cpf).count(), 1)

    def test_importacao_recusa_cpf_ja_cadastrado(self):
        from django.core.management.base import CommandError

        from clinica_beleza.management.commands.importar_pacientes_relatorio_xlsx import (
            Command,
            normalizar_cpf,
        )

        self.assertIsNone(normalizar_cpf("123.456.789-00"))
        cpf = gerar_cpf_valido(9)
        self.assertEqual("".join(ch for ch in normalizar_cpf(cpf) if ch.isdigit()), cpf)
        Patient.objects.create(nome="JA EXISTE", telefone="11910000010", cpf=cpf, loja_id=self.loja.id)
        novo = Patient(loja_id=self.loja.id, nome="REPETIDO", telefone="11910000011", cpf=cpf)
        with self.assertRaises(CommandError):
            Command()._gravar_lote([novo], self.loja.id)
        self.assertEqual(Patient.objects.filter(cpf=cpf).count(), 1)

    def test_loja_nao_enxerga_paciente_da_outra(self):
        paciente = Patient.objects.create(nome="SO DA A", telefone="11910000012", loja_id=self.loja.id)
        self.activate_loja(self.loja_b)
        self.assertFalse(Patient.objects.filter(pk=paciente.id).exists())
