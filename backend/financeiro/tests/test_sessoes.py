from django.contrib.auth.models import User
from django.test import TestCase

from financeiro.aparelho import identificar_aparelho
from financeiro.sessao_service import (
    LIMITE_APARELHOS,
    criar_sessao,
    encerrar_outras,
    encerrar_sessao,
    listar_sessoes,
    revogar_sessao,
    rota_aceita_sessao_financeira,
    validar_sessao,
)
from financeiro.models import PermissaoUsuario
from financeiro.tests.schema_teste import garantir_schema_financeiro
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, SessaoFinanceiro, TipoLoja, UserSession
from tenants.middleware import set_current_loja_id, set_current_tenant_db
from superadmin.session_manager import SessionManager


def setUpModule():
    garantir_schema_financeiro()


class SessaoFinanceiroTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("financeiro-sessao", password="senha-inicial")
        tipo = TipoLoja.objects.create(nome="LWK Financeiro", slug="financeiro-teste-sessao", codigo="FINTST")
        plano = PlanoAssinatura.objects.create(nome="Plano", slug="plano-teste-sessao", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="LWK Financeiro",
            slug="lwkfinanceiro-teste-sessao",
            atalho="lwk-teste-sessao",
            database_name="loja_teste_sessao_fin",
            tipo_loja=tipo,
            plano=plano,
            owner=self.user,
            is_active=True,
            is_blocked=False,
            senha_foi_alterada=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def test_login_novo_encerra_a_sessao_anterior_do_mesmo_usuario(self):
        computador = criar_sessao(self.user.id, "token-computador", self.loja.id)
        celular = criar_sessao(self.user.id, "token-celular", self.loja.id)
        ativos = set(SessaoFinanceiro.objects.filter(user=self.user).values_list("session_id", flat=True))
        self.assertEqual(LIMITE_APARELHOS, 1)
        self.assertEqual(ativos, {celular})
        self.assertFalse(validar_sessao(self.user.id, computador, self.loja.id)["valid"])
        self.assertEqual(validar_sessao(self.user.id, computador, self.loja.id)["reason"], "DIFFERENT_SESSION")
        self.assertTrue(validar_sessao(self.user.id, celular, self.loja.id)["valid"])

    def test_usuarios_diferentes_da_mesma_loja_permanecem_conectados(self):
        outro = User.objects.create_user("financeiro-sessao-2", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=outro, loja=self.loja, professional_id=0, perfil="caixa", precisa_trocar_senha=False)
        PermissaoUsuario.objects.create(user_id=outro.id, perfil="operador", ativo=True, ver_lancamentos=True)
        sessao_a = criar_sessao(self.user.id, "token-a", self.loja.id)
        sessao_b = criar_sessao(outro.id, "token-b", self.loja.id)
        criar_sessao(self.user.id, "token-a2", self.loja.id)
        self.assertFalse(validar_sessao(self.user.id, sessao_a, self.loja.id)["valid"])
        self.assertTrue(validar_sessao(outro.id, sessao_b, self.loja.id)["valid"])

    def test_senha_alterada_ou_bloqueio_encerra_as_sessoes(self):
        sessao = criar_sessao(self.user.id, "token-a", self.loja.id)
        self.user.set_password("senha-nova")
        self.user.save()
        resultado = validar_sessao(self.user.id, sessao, self.loja.id)
        self.assertEqual(resultado["reason"], "PASSWORD_CHANGED")
        self.assertEqual(SessaoFinanceiro.objects.filter(user=self.user).count(), 0)

        outra = criar_sessao(self.user.id, "token-b", self.loja.id)
        self.user.is_active = False
        self.user.save()
        bloqueio = validar_sessao(self.user.id, outra, self.loja.id)
        self.assertEqual(bloqueio["reason"], "USER_BLOCKED")

    def test_sessao_de_outra_loja_nao_vale(self):
        sessao = criar_sessao(self.user.id, "token-c", self.loja.id)
        self.assertEqual(validar_sessao(self.user.id, sessao, self.loja.id + 99)["reason"], "OUTRA_LOJA")
        revogar_sessao(self.user.id, sessao)
        self.assertFalse(SessaoFinanceiro.objects.filter(session_id=sessao).exists())

    def test_os_outros_apps_continuam_com_uma_sessao(self):
        primeira = SessionManager.create_session(self.user.id, "token-clinica")
        segunda = SessionManager.create_session(self.user.id, "token-clinica-2")
        self.assertEqual(UserSession.objects.filter(user=self.user).count(), 1)
        self.assertEqual(UserSession.objects.get(user=self.user).session_id, segunda)
        self.assertNotEqual(primeira, segunda)

    def test_loja_bloqueada_invalida_a_sessao(self):
        sessao = criar_sessao(self.user.id, "token-d", self.loja.id)
        self.loja.is_blocked = True
        self.loja.save()
        self.assertEqual(validar_sessao(self.user.id, sessao, self.loja.id)["reason"], "LOJA_BLOQUEADA")

    def test_inatividade_expira_a_sessao(self):
        from datetime import timedelta

        from django.utils import timezone

        sessao = criar_sessao(self.user.id, "token-e", self.loja.id)
        SessaoFinanceiro.objects.filter(session_id=sessao).update(last_activity=timezone.now() - timedelta(minutes=61))
        self.assertEqual(validar_sessao(self.user.id, sessao, self.loja.id)["reason"], "TIMEOUT")

    def test_rota_do_financeiro_nao_aceita_o_restante_da_api(self):
        self.assertTrue(rota_aceita_sessao_financeira("/api/financeiro/painel/"))
        self.assertTrue(rota_aceita_sessao_financeira("/api/auth/logout/"))
        self.assertTrue(rota_aceita_sessao_financeira("/api/superadmin/lojas/21/alterar_senha_primeiro_acesso/"))
        self.assertFalse(rota_aceita_sessao_financeira("/api/clinica-beleza/me/"))
        self.assertFalse(rota_aceita_sessao_financeira("/api/superadmin/lojas/"))

    def test_lista_mostra_somente_a_sessao_atual(self):
        criar_sessao(self.user.id, "token-anterior", self.loja.id)
        atual = criar_sessao(
            self.user.id,
            "token-atual",
            self.loja.id,
            {"dispositivo": "Computador", "sistema": "Linux", "navegador": "Firefox"},
        )
        lista = listar_sessoes(self.user.id, self.loja.id, atual)
        self.assertEqual(lista["usadas"], 1)
        self.assertEqual(lista["limite"], 1)
        self.assertEqual(lista["sessoes"][0]["id"], atual)
        self.assertTrue(lista["sessoes"][0]["atual"])
        self.assertEqual(lista["sessoes"][0]["navegador"], "Firefox")
        self.assertEqual(encerrar_outras(self.user.id, self.loja.id, atual), 0)
        self.assertTrue(encerrar_sessao(self.user.id, self.loja.id, atual))
        self.assertEqual(SessaoFinanceiro.objects.filter(user=self.user).count(), 0)

    def test_user_agent_ausente_nao_inventa_aparelho(self):
        vazio = identificar_aparelho("")
        self.assertEqual(vazio, {"dispositivo": "", "sistema": "", "navegador": ""})
        conhecido = identificar_aparelho(
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        self.assertEqual(conhecido["dispositivo"], "Computador")
        self.assertEqual(conhecido["sistema"], "Linux")
        self.assertEqual(conhecido["navegador"], "Chrome")
