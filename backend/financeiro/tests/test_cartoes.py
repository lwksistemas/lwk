from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.cartao_service import CartaoInvalido, CartaoProtegido, atualizar, ciclo_aberto, criar, excluir, listar
from financeiro.conta_service import criar as criar_conta
from financeiro.models import Cartao, PermissaoUsuario
from financeiro.permissao import marcas_do_perfil, pode
from financeiro.sessao_service import criar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.views import CartoesView
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 22)


def setUpModule():
    garantir_schema_financeiro()


def base(**extra):
    dados = {
        "nome": "Itaú titular",
        "instituicao_codigo": "itau",
        "bandeira": "mastercard",
        "titular": "Felix",
        "final": "4582",
        "tipo": "principal",
        "limite_modo": "individual",
        "limite": "10000,00",
        "dia_fechamento": 25,
        "dia_vencimento": 5,
        "cor": "#EC7000",
        "ativo": True,
    }
    dados.update(extra)
    return dados


class CartaoCadastroTests(TestCase):
    def setUp(self):
        self.dono = User.objects.create_user("dono-cartao", email="dono-cartao@example.com", password="senha-inicial")
        self.tipo = TipoLoja.objects.create(nome="Financeiro cartoes", slug="financeiro-cartoes", codigo="FINCAR")
        plano = PlanoAssinatura.objects.create(nome="Plano cartoes", slug="plano-cartoes", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Familia", slug="fin-car", atalho="fincar", database_name="loja_teste_car",
            tipo_loja=self.tipo, plano=plano, owner=self.dono, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        self.vizinha = Loja.objects.create(
            nome="Outra", slug="fin-car-b", atalho="fincarb", database_name="loja_teste_carb",
            tipo_loja=self.tipo, plano=plano, owner=User.objects.create_user("outro-cartao", password="senha-inicial"),
            is_active=True, is_blocked=False, senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        self.conta = criar_conta({
            "nome": "Conta corrente", "tipo": "corrente", "instituicao_codigo": "itau",
            "saldo_inicial": "1000,00", "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco",
            "considerar_disponivel": True,
        }, HOJE, self.dono.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def test_ciclo_usa_mes_do_vencimento_e_melhor_dia_seguinte(self):
        ciclo = ciclo_aberto(HOJE, 25, 5)
        self.assertEqual(ciclo["fechamento"], date(2026, 12, 25))
        self.assertEqual(ciclo["vencimento"], date(2027, 1, 5))
        self.assertEqual(ciclo["melhor_dia"], date(2026, 12, 26))
        self.assertEqual(ciclo["fatura"], "01/2027")
        depois = ciclo_aberto(date(2026, 12, 25), 25, 5)
        self.assertEqual(depois["fatura"], "02/2027")
        self.assertEqual(depois["melhor_dia"], date(2027, 1, 26))

    def test_cadastro_guarda_so_os_quatro_digitos(self):
        cartao = criar(base(conta_pagamento_id=self.conta.id, final="4582"), HOJE, self.dono.id)
        self.assertEqual(cartao.final, "4582")
        self.assertFalse(hasattr(cartao, "numero"))
        with self.assertRaises(CartaoInvalido):
            criar(base(final="123"), HOJE, self.dono.id)
        with self.assertRaises(CartaoInvalido):
            criar(base(final="12345"), HOJE, self.dono.id)

    def test_limite_compartilhado_nao_duplica_o_total(self):
        principal = criar(base(), HOJE, self.dono.id)
        criar(base(
            nome="Nubank adicional", instituicao_codigo="nubank", titular="Ana Silva", final="7821",
            tipo="adicional", principal_id=principal.id, limite_modo="compartilhado", sublimite="3000,00",
            cor="#820AD1",
        ), HOJE, self.dono.id)
        resumo = listar(HOJE, self.loja, True)
        self.assertEqual(resumo["indicadores"]["limite_total"], "10000.00")
        adicional = next(item for item in resumo["cartoes"] if item["tipo"] == "adicional")
        self.assertEqual(adicional["limite"], "3000.00")
        self.assertEqual(adicional["limite_disponivel"], "3000.00")

    def test_adicional_exige_principal_ativo(self):
        with self.assertRaises(CartaoInvalido) as erro:
            criar(base(tipo="adicional", limite_modo="compartilhado"), HOJE, self.dono.id)
        self.assertIn("principal_id", erro.exception.erros)

    def test_alteracao_de_limite_exige_confirmacao(self):
        cartao = criar(base(), HOJE, self.dono.id)
        with self.assertRaises(CartaoProtegido) as pendente:
            atualizar(cartao, {"limite": "8000,00", "versao": cartao.atualizado_em.isoformat()}, HOJE, self.dono.id)
        self.assertTrue(pendente.exception.detalhe["exige_confirmacao"])
        atualizado = atualizar(
            cartao, {"limite": "8000,00", "confirmar_limite": True, "versao": cartao.atualizado_em.isoformat()},
            HOJE, self.dono.id,
        )
        self.assertEqual(atualizado.limite, Decimal("8000.00"))
        self.assertTrue(atualizado.auditorias.filter(acao="limite").exists())

    def test_cartao_com_vinculo_nao_e_excluido(self):
        principal = criar(base(), HOJE, self.dono.id)
        criar(base(nome="Virtual", tipo="virtual", principal_id=principal.id, limite_modo="compartilhado", final="1111"), HOJE, self.dono.id)
        with self.assertRaises(CartaoProtegido):
            excluir(principal, self.dono.id)
        self.assertTrue(Cartao.objects.filter(pk=principal.id).exists())

    def test_isolamento_e_permissao_na_api(self):
        criar(base(), HOJE, self.dono.id)
        consulta = User.objects.create_user("consulta-cartao", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=consulta, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("consulta")
        PermissaoUsuario.objects.create(user_id=consulta.id, perfil="consulta", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        self.assertTrue(pode(consulta, self.loja, "ver_cartoes"))
        self.assertFalse(pode(consulta, self.loja, "gerenciar_cartoes"))
        sessao = criar_sessao(consulta.id, "token-consulta-cartao", self.loja.id)
        pedido = APIRequestFactory().get("/api/financeiro/cartoes/", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=consulta)
        resposta = CartoesView.as_view()(pedido)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.data["cartoes"]), 1)
        criar_pedido = APIRequestFactory().post("/api/financeiro/cartoes/", base(nome="Outro"), format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(criar_pedido, user=consulta)
        self.assertEqual(CartoesView.as_view()(criar_pedido).status_code, 403)
        set_current_loja_id(self.vizinha.id)
        self.assertEqual(Cartao.objects.count(), 0)
