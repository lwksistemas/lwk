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
from superadmin.models import Loja, PlanoAssinatura, SessaoFinanceiro, TipoLoja, UserSession
from superadmin.session_manager import SessionManager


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

    def test_limite_de_tres_aparelhos_encerra_o_mais_antigo(self):
        identificadores = [criar_sessao(self.user.id, f"token-{indice}", self.loja.id) for indice in range(LIMITE_APARELHOS + 1)]
        ativos = set(SessaoFinanceiro.objects.filter(user=self.user).values_list("session_id", flat=True))
        self.assertEqual(len(ativos), LIMITE_APARELHOS)
        self.assertNotIn(identificadores[0], ativos)
        self.assertTrue(validar_sessao(self.user.id, identificadores[-1], self.loja.id)["valid"])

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

    def test_lista_marca_a_sessao_atual_e_encerra_so_as_outras(self):
        atual = criar_sessao(
            self.user.id,
            "token-atual",
            self.loja.id,
            {"dispositivo": "Computador", "sistema": "Linux", "navegador": "Firefox"},
        )
        outra = criar_sessao(self.user.id, "token-outra", self.loja.id)
        lista = listar_sessoes(self.user.id, self.loja.id, atual)
        self.assertEqual(lista["usadas"], 2)
        self.assertEqual(lista["limite"], 3)
        por_id = {item["id"]: item for item in lista["sessoes"]}
        self.assertTrue(por_id[atual]["atual"])
        self.assertEqual(por_id[atual]["navegador"], "Firefox")
        self.assertEqual(por_id[outra]["dispositivo"], "")
        self.assertFalse(por_id[outra]["atual"])
        self.assertEqual(encerrar_outras(self.user.id, self.loja.id, atual), 1)
        self.assertTrue(SessaoFinanceiro.objects.filter(session_id=atual).exists())
        self.assertFalse(SessaoFinanceiro.objects.filter(session_id=outra).exists())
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
