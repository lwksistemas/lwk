from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.cartao_service import CartaoInvalido, CartaoProtegido, atualizar, ciclo_aberto, criar, excluir, historico, listar
from financeiro.conta_service import criar as criar_conta
from financeiro.conta_service import listar as listar_contas
from financeiro.models import Cartao, Lancamento, PermissaoUsuario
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
        zeros = criar(base(nome="Zeros", final="0123"), HOJE, self.dono.id)
        self.assertEqual(zeros.final, "0123")
        with self.assertRaises(CartaoInvalido):
            criar(base(nome="Numero", final=123), HOJE, self.dono.id)

    def test_limite_compartilhado_nao_duplica_o_total(self):
        principal = criar(base(), HOJE, self.dono.id)
        with self.assertRaises(CartaoInvalido) as cruzado:
            criar(base(
                nome="Nubank adicional", instituicao_codigo="nubank", titular="Ana Silva", final="7821",
                tipo="adicional", principal_id=principal.id, limite_modo="compartilhado", sublimite="3000,00",
                cor="#820AD1",
            ), HOJE, self.dono.id)
        self.assertIn("principal_id", cruzado.exception.erros)
        criar(base(
            nome="Itaú adicional", titular="Ana Silva", final="7821",
            tipo="adicional", principal_id=principal.id, limite_modo="compartilhado", sublimite="3000,00",
        ), HOJE, self.dono.id)
        resumo = listar(HOJE, self.loja, True)
        self.assertEqual(resumo["indicadores"]["limite_total"], "10000.00")
        adicional = next(item for item in resumo["cartoes"] if item["tipo"] == "adicional")
        self.assertEqual(adicional["limite"], "10000.00")
        self.assertEqual(adicional["limite_compartilhado"], "10000.00")
        self.assertEqual(adicional["sublimite"], "3000.00")
        self.assertEqual(adicional["sublimite_disponivel"], "3000.00")
        self.assertEqual(adicional["limite_disponivel"], "3000.00")
        self.assertEqual(adicional["limite_disponivel_grupo"], "10000.00")
        self.assertEqual(adicional["principal_nome"], "Itaú titular")
        self.assertEqual(adicional["principal_final"], "4582")

    def test_vinculado_individual_nao_duplica_o_limite_consolidado(self):
        principal = criar(base(limite="20000,00"), HOJE, self.dono.id)
        criar(base(
            nome="Itaú virtual", titular="Ana Silva", final="3662",
            tipo="virtual", principal_id=principal.id, limite_modo="individual", limite="1000,00",
        ), HOJE, self.dono.id)
        resumo = listar(HOJE, self.loja, True)
        self.assertEqual(resumo["indicadores"]["limite_total"], "20000.00")
        independente = criar(base(
            nome="Itaú virtual solto", titular="Ana Silva", final="3663",
            tipo="virtual", limite_modo="individual", limite="1000,00",
        ), HOJE, self.dono.id)
        self.assertIsNone(independente.principal_id)
        depois = listar(HOJE, self.loja, True)
        self.assertEqual(depois["indicadores"]["limite_total"], "21000.00")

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

    def test_virtual_vinculado_e_independente(self):
        principal = criar(base(), HOJE, self.dono.id)
        virtual = criar(base(
            nome="Virtual", tipo="virtual", principal_id=principal.id, limite_modo="compartilhado",
            sublimite="2500,00", final="1111",
        ), HOJE, self.dono.id)
        self.assertEqual(virtual.principal_id, principal.id)
        independente = criar(base(
            nome="Virtual próprio", tipo="virtual", limite_modo="individual",
            limite="1500,00", final="2222", dia_fechamento=10, dia_vencimento=20,
        ), HOJE, self.dono.id)
        self.assertIsNone(independente.principal_id)
        self.assertEqual(independente.limite, Decimal("1500.00"))
        resumo = listar(HOJE, self.loja, True)
        self.assertEqual(resumo["indicadores"]["limite_total"], "11500.00")
        linha = next(item for item in resumo["cartoes"] if item["nome"] == "Virtual")
        self.assertEqual(linha["limite"], "10000.00")
        self.assertEqual(linha["sublimite"], "2500.00")
        self.assertEqual(linha["limite_modo_rotulo"], "Compartilhado")
        with self.assertRaises(CartaoInvalido) as erro:
            criar(base(nome="Virtual compartilhado solto", tipo="virtual", limite_modo="compartilhado", final="3333"), HOJE, self.dono.id)
        self.assertIn("limite_modo", erro.exception.erros)

    def test_vinculo_recusa_bandeira_diferente_e_loja_alheia(self):
        principal = criar(base(), HOJE, self.dono.id)
        with self.assertRaises(CartaoInvalido) as bandeira:
            criar(base(
                nome="Visa adicional", bandeira="visa", tipo="adicional",
                principal_id=principal.id, final="4444",
            ), HOJE, self.dono.id)
        self.assertIn("bandeira", bandeira.exception.erros)
        set_current_loja_id(self.vizinha.id)
        with self.assertRaises(CartaoInvalido) as loja:
            criar(base(
                nome="Outra loja", tipo="adicional", principal_id=principal.id, final="5555",
            ), HOJE, self.dono.id)
        self.assertIn("principal_id", loja.exception.erros)
        set_current_loja_id(self.loja.id)

    def test_cartao_sem_movimento_pode_ser_excluido(self):
        cartao = criar(base(nome="Temporário", final="9999"), HOJE, self.dono.id)
        from financeiro.fatura_service import garantir_fatura_atual
        garantir_fatura_atual(cartao, HOJE)
        excluir(cartao, self.dono.id)
        self.assertFalse(Cartao.objects.filter(nome="Temporário").exists())

    def test_historico_registra_alteracao_de_limite(self):
        cartao = criar(base(), HOJE, self.dono.id)
        atualizar(
            cartao, {"limite": "8000,00", "confirmar_limite": True, "versao": cartao.atualizado_em.isoformat()},
            HOJE, self.dono.id,
        )
        acoes = [item["acao"] for item in historico(cartao)]
        self.assertIn("limite", acoes)
        self.assertIn("criado", acoes)

    def test_fechamento_e_vencimento_em_mes_curto(self):
        fevereiro = ciclo_aberto(date(2027, 2, 10), 31, 10)
        self.assertEqual(fevereiro["fechamento"], date(2027, 2, 28))
        self.assertEqual(fevereiro["vencimento"], date(2027, 3, 10))
        self.assertEqual(fevereiro["melhor_dia"], date(2027, 3, 1))
        self.assertEqual(fevereiro["fatura"], "03/2027")
        abril = ciclo_aberto(date(2027, 4, 10), 31, 5)
        self.assertEqual(abril["fechamento"], date(2027, 4, 30))
        self.assertEqual(abril["vencimento"], date(2027, 5, 5))
        self.assertEqual(abril["fatura"], "05/2027")

    def test_cadastro_nao_altera_saldo_receita_despesa_nem_patrimonio(self):
        antes = listar_contas()
        criar(base(conta_pagamento_id=self.conta.id), HOJE, self.dono.id)
        depois = listar_contas()
        self.assertEqual(antes["contas"][0]["saldo_atual"], depois["contas"][0]["saldo_atual"])
        self.assertEqual(antes["saldo_disponivel"], depois["saldo_disponivel"])
        self.assertEqual(antes["patrimonio"], depois["patrimonio"])
        self.assertEqual(Lancamento.objects.count(), 0)

    def test_rotulos_de_limite_e_fatura_compartilhada(self):
        from financeiro.categoria_service import criar as criar_categoria
        from financeiro.compra_service import criar as criar_compra

        principal = criar(base(), HOJE, self.dono.id)
        sozinho = criar(base(nome="Sozinho", final="7777"), HOJE, self.dono.id)
        virtual = criar(base(
            nome="Virtual", tipo="virtual", principal_id=principal.id, limite_modo="compartilhado",
            sublimite="2500,00", final="0123",
        ), HOJE, self.dono.id)
        independente = criar(base(
            nome="Virtual próprio", tipo="virtual", limite_modo="individual",
            limite="1500,00", final="2222", dia_fechamento=10, dia_vencimento=20,
        ), HOJE, self.dono.id)
        categoria = criar_categoria({"nome": "Mercado", "tipo": "despesa", "cor": "#0B1F3A", "icone": "doc"}, self.dono.id)
        criar_compra({
            "cartao_id": principal.id, "descricao": "Principal", "valor_total": "60,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "categoria_id": categoria.id, "chave_idempotencia": "rotulo-p",
        }, HOJE, self.dono.id)
        criar_compra({
            "cartao_id": virtual.id, "descricao": "Virtual", "valor_total": "20,00",
            "data_compra": "2026-12-11", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "categoria_id": categoria.id, "chave_idempotencia": "rotulo-v",
        }, HOJE, self.dono.id)
        resumo = listar(HOJE, self.loja, True)
        por_nome = {item["nome"]: item for item in resumo["cartoes"]}
        self.assertEqual(por_nome["Itaú titular"]["limite_rotulo"], "Limite do grupo")
        self.assertEqual(por_nome["Itaú titular"]["fatura_rotulo"], "Fatura consolidada")
        self.assertEqual(por_nome["Itaú titular"]["fatura_atual"], "80.00")
        self.assertEqual(por_nome["Virtual"]["limite_rotulo"], "Limite compartilhado")
        self.assertEqual(por_nome["Virtual"]["fatura_rotulo"], "Compras na fatura atual")
        self.assertEqual(por_nome["Virtual"]["fatura_atual"], "20.00")
        self.assertEqual(por_nome["Virtual"]["limite_utilizado"], "20.00")
        self.assertEqual(por_nome["Virtual"]["principal_nome"], "Itaú titular")
        self.assertEqual(por_nome["Virtual"]["sublimite"], "2500.00")
        self.assertEqual(por_nome["Virtual"]["sublimite_disponivel"], "2480.00")
        self.assertEqual(por_nome["Itaú titular"]["limite_utilizado"], "80.00")
        self.assertEqual(por_nome["Sozinho"]["limite_rotulo"], "Limite individual")
        self.assertEqual(por_nome["Virtual próprio"]["limite_rotulo"], "Limite individual")
        self.assertEqual(resumo["indicadores"]["faturas_aberto"], "80.00")
        self.assertEqual(resumo["indicadores"]["mes_faturas"], "12/2026")
        self.assertIn("mês civil", resumo["indicadores"]["base_faturas_mes"])

    def test_vinculo_antigo_incompativel_nao_quebra_listagem(self):
        principal = criar(base(), HOJE, self.dono.id)
        antigo = Cartao.objects.create(
            nome="TESTE 2", instituicao="Nubank", instituicao_codigo="nubank", bandeira="visa",
            titular="Felix", final="3662", tipo=Cartao.VIRTUAL, principal=principal,
            limite_modo=Cartao.COMPARTILHADO, limite=principal.limite, dia_fechamento=principal.dia_fechamento,
            dia_vencimento=principal.dia_vencimento, cor="#820AD1", ativo=True,
        )
        resumo = listar(HOJE, self.loja, True)
        linha = next(item for item in resumo["cartoes"] if item["id"] == antigo.id)
        self.assertTrue(linha["vinculo_incompativel"])
        self.assertEqual(linha["limite_rotulo"], "Limite compartilhado")
        self.assertEqual(linha["fatura_rotulo"], "Compras na fatura atual")
        with self.assertRaises(CartaoInvalido) as erro:
            criar(base(
                nome="Novo incompatível", instituicao_codigo="nubank", bandeira="visa",
                tipo="virtual", principal_id=principal.id, limite_modo="compartilhado", final="3663",
            ), HOJE, self.dono.id)
        self.assertTrue("principal_id" in erro.exception.erros or "bandeira" in erro.exception.erros)

    def test_recusa_numero_completo_cvv_e_senha(self):
        with self.assertRaises(CartaoInvalido) as erro:
            criar(base(numero="4111111111111111", cvv="123", senha="9999"), HOJE, self.dono.id)
        self.assertIn("numero", erro.exception.erros)
        self.assertIn("cvv", erro.exception.erros)
        self.assertIn("senha", erro.exception.erros)
        self.assertEqual(Cartao.objects.count(), 0)
