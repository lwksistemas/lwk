from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.lancamento_service import LancamentoInvalido, LancamentoProtegido, atualizar, confirmar, criar, detalhar
from financeiro.models import AuditoriaAcesso, Lancamento, PermissaoUsuario
from financeiro.permissao import pode
from financeiro.sessao_service import criar_sessao, validar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.usuario_service import UsuarioProtegido, criar as criar_usuario, listar, redefinir_senha, situacao
from financeiro.views import LancamentoConfirmarView, LancamentosView, UsuariosView
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, SessaoFinanceiro, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 21)


def setUpModule():
    garantir_schema_financeiro()


class UsuariosFinanceiroTests(TestCase):
    def setUp(self):
        self.dono = User.objects.create_user("dono-fin-u", email="dono-fin-u@example.com", password="senha-inicial")
        self.tipo = TipoLoja.objects.create(nome="Financeiro usuarios", slug="financeiro-usuarios", codigo="FINUSR")
        plano = PlanoAssinatura.objects.create(nome="Plano usuarios", slug="plano-usuarios", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Família", slug="fin-usr", atalho="finusr", database_name="loja_teste_usr",
            tipo_loja=self.tipo, plano=plano, owner=self.dono, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        self.vizinha = Loja.objects.create(
            nome="Outra", slug="fin-usr-b", atalho="finusrb", database_name="loja_teste_usrb",
            tipo_loja=self.tipo, plano=plano, owner=User.objects.create_user("outro-fin-u", password="senha-inicial"),
            is_active=True, is_blocked=False, senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def test_dois_usuarios_na_mesma_loja_e_consulta_nao_grava(self):
        with patch("financeiro.usuario_service._enviar"):
            criada = criar_usuario(self.loja, {
                "nome": "Ana Silva", "email": "ana-fin-u@example.com", "perfil": "consulta", "celular": "",
            }, self.dono, self.dono.id)
        esposa = User.objects.get(pk=criada["id"])
        self.assertEqual(ProfissionalUsuario.objects.get(user=esposa, loja=self.loja).precisa_trocar_senha, True)
        self.assertNotIn("senha", criada)
        self.assertTrue(pode(self.dono, self.loja, "gerenciar_usuarios"))
        self.assertTrue(pode(esposa, self.loja, "ver_lancamentos"))
        self.assertFalse(pode(esposa, self.loja, "cadastrar_despesas"))
        self.assertFalse(pode(esposa, self.loja, "estornar"))
        sessao_dono = criar_sessao(self.dono.id, "token-dono", self.loja.id)
        sessao_esposa = criar_sessao(esposa.id, "token-esposa", self.loja.id)
        self.assertTrue(validar_sessao(self.dono.id, sessao_dono, self.loja.id)["valid"])
        self.assertTrue(validar_sessao(esposa.id, sessao_esposa, self.loja.id)["valid"])
        fabrica = APIRequestFactory()
        pedido = fabrica.post("/api/financeiro/lancamentos/", {
            "tipo": "despesa", "descricao": "Mercado", "valor": "10,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22",
        }, format="json", HTTP_X_SESSION_ID=sessao_esposa)
        force_authenticate(pedido, user=esposa)
        self.assertEqual(LancamentosView.as_view()(pedido).status_code, 403)
        set_current_loja_id(self.vizinha.id)
        self.assertFalse(PermissaoUsuario.objects.filter(user_id=esposa.id).exists())

    def test_inativar_derruba_a_sessao_e_protege_o_proprietario(self):
        with patch("financeiro.usuario_service._enviar"):
            criada = criar_usuario(self.loja, {
                "nome": "Bruno Lima", "email": "bruno-fin-u@example.com", "perfil": "operador",
            }, self.dono, self.dono.id)
        usuario = User.objects.get(pk=criada["id"])
        sessao = criar_sessao(usuario.id, "token-bruno", self.loja.id)
        self.assertTrue(pode(usuario, self.loja, "confirmar_pagamentos"))
        self.assertFalse(pode(usuario, self.loja, "estornar"))
        self.assertFalse(pode(usuario, self.loja, "gerenciar_usuarios"))
        situacao(self.loja, usuario.id, False, self.dono.id)
        self.assertFalse(validar_sessao(usuario.id, sessao, self.loja.id)["valid"])
        self.assertFalse(pode(usuario, self.loja, "confirmar_pagamentos"))
        with self.assertRaises(UsuarioProtegido):
            situacao(self.loja, self.dono.id, False, usuario.id)
        self.assertTrue(AuditoriaAcesso.objects.filter(usuario_alvo_id=usuario.id, acao="inativado").exists())
        usuario.refresh_from_db()
        self.assertTrue(usuario.is_active)

    def test_alterar_permissao_vale_na_sessao_existente_e_nao_passa_do_teto(self):
        with patch("financeiro.usuario_service._enviar"):
            gestora = criar_usuario(self.loja, {
                "nome": "Carla Souza", "email": "carla-fin-u@example.com", "perfil": "gestor",
            }, self.dono, self.dono.id)
            limitada = criar_usuario(self.loja, {
                "nome": "Dora Nunes", "email": "dora-fin-u@example.com", "perfil": "consulta",
            }, self.dono, self.dono.id)
        gestora_user = User.objects.get(pk=gestora["id"])
        sessao = criar_sessao(gestora_user.id, "token-carla", self.loja.id)
        from financeiro.usuario_service import atualizar
        atualizar(self.loja, gestora_user.id, {"perfil": "consulta", "nome": "Carla Souza"}, self.dono, self.dono.id)
        self.assertTrue(validar_sessao(gestora_user.id, sessao, self.loja.id)["valid"])
        self.assertFalse(pode(gestora_user, self.loja, "cadastrar_despesas"))
        with self.assertRaises(UsuarioProtegido):
            criar_usuario(self.loja, {
                "nome": "Eva", "email": "eva-fin-u@example.com", "perfil": "administrador",
            }, User.objects.get(pk=limitada["id"]), limitada["id"])

    def test_pagamento_simultaneo_nao_duplica_e_a_versao_avisa_conflito(self):
        from financeiro.conta_service import criar as criar_conta
        conta = criar_conta({
            "nome": "Corrente", "tipo": "corrente", "instituicao_codigo": "bb", "saldo_inicial": "3000,00",
            "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco", "considerar_disponivel": True,
        }, HOJE, self.dono.id)
        despesa, _ = criar({
            "tipo": "despesa", "descricao": "Escola", "valor": "1000,00", "situacao": "previsto",
            "data_competencia": "2026-12-01", "data_vencimento": "2026-12-22", "conta_id": conta.id,
        }, HOJE, self.dono.id)
        confirmar(despesa, {"data_efetiva": "2026-12-21", "valor_efetivo": "1000,00"}, HOJE, self.dono.id)
        with self.assertRaises(LancamentoProtegido):
            confirmar(despesa, {"data_efetiva": "2026-12-21", "valor_efetivo": "1000,00"}, HOJE, self.dono.id)
        self.assertEqual(despesa.baixas.count(), 1)
        self.assertEqual(Lancamento.objects.filter(descricao="Escola").count(), 1)
        parcial, _ = criar({
            "tipo": "despesa", "descricao": "Obra", "valor": "1000,00", "situacao": "previsto",
            "data_competencia": "2026-12-01", "data_vencimento": "2026-12-22", "conta_id": conta.id,
        }, HOJE, self.dono.id)
        confirmar(parcial, {"data_efetiva": "2026-12-21", "valor_efetivo": "800,00"}, HOJE, self.dono.id)
        with self.assertRaises(LancamentoInvalido):
            confirmar(parcial, {"data_efetiva": "2026-12-21", "valor_efetivo": "800,00"}, HOJE, self.dono.id)
        self.assertEqual(parcial.baixas.count(), 1)
        parcial.refresh_from_db()
        self.assertEqual(parcial.valor_pago, Decimal("800.00"))
        versao = detalhar(parcial)["versao"]
        atualizar(parcial, {"descricao": "Obra revisada", "versao": versao}, HOJE, self.dono.id)
        with self.assertRaises(LancamentoProtegido) as conflito:
            atualizar(parcial, {"descricao": "Outra", "versao": versao}, HOJE, self.dono.id)
        self.assertTrue(conflito.exception.detalhe.get("conflito"))
        with patch("financeiro.usuario_service._enviar"):
            redefinir_senha(self.loja, criar_usuario(self.loja, {
                "nome": "Felix Extra", "email": "extra-fin-u@example.com", "perfil": "operador",
            }, self.dono, self.dono.id)["id"], self.dono.id)

    def test_a_mesma_pessoa_fica_com_uma_sessao(self):
        identificadores = [criar_sessao(self.dono.id, f"token-{indice}", self.loja.id) for indice in range(2)]
        ativos = set(SessaoFinanceiro.objects.filter(user=self.dono, loja_id=self.loja.id).values_list("session_id", flat=True))
        self.assertNotIn(identificadores[0], ativos)
        self.assertEqual(ativos, {identificadores[-1]})
        fabrica = APIRequestFactory()
        pedido = fabrica.get("/api/financeiro/usuarios/", HTTP_X_SESSION_ID=identificadores[-1])
        force_authenticate(pedido, user=self.dono)
        self.assertEqual(UsuariosView.as_view()(pedido).status_code, 200)
        consulta = User.objects.create_user("leitura-usr", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=consulta, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        PermissaoUsuario.objects.create(user_id=consulta.id, ver_lancamentos=True, lancar=False)
        sessao = criar_sessao(consulta.id, "token-leitura", self.loja.id)
        pedido = fabrica.get("/api/financeiro/usuarios/", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=consulta)
        self.assertEqual(UsuariosView.as_view()(pedido).status_code, 403)
        pedido = fabrica.post("/api/financeiro/lancamentos/1/confirmar/", {"valor_efetivo": "1,00"}, format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=consulta)
        self.assertEqual(LancamentoConfirmarView.as_view()(pedido, pk=1).status_code, 403)

    def test_lista_traz_permissoes_do_perfil_e_criterio_de_conectados(self):
        dados = listar(self.loja)
        operador = next(item for item in dados["perfis"] if item["id"] == "operador")
        self.assertTrue(operador["permissoes"]["ver_lancamentos"])
        self.assertTrue(operador["permissoes"]["cadastrar_despesas"])
        self.assertFalse(operador["permissoes"]["transferir"])
        self.assertFalse(operador["permissoes"]["gerenciar_usuarios"])
        self.assertIn("60 minutos", dados["conectados_criterio"])
        self.assertIn("Não indica presença em tempo real", dados["conectados_criterio"])
