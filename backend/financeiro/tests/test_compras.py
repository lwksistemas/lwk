from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.cartao_service import CartaoProtegido, criar as criar_cartao, excluir, listar as listar_cartoes
from financeiro.categoria_service import criar as criar_categoria
from financeiro.compra_service import criar, dividir_parcelas, previa, sugerir
from financeiro.conta_service import criar as criar_conta
from financeiro.conta_service import listar as listar_contas
from financeiro.lancamento_service import LancamentoProtegido, confirmar, criar as criar_lancamento, listar as listar_lancamentos
from financeiro.painel_service import montar_painel
from financeiro.views import _lancamentos_painel
from financeiro.models import Cartao, CompraCartao, FaturaCartao, Lancamento, ParcelaCompra, PermissaoUsuario
from financeiro.permissao import marcas_do_perfil, pode
from financeiro.sessao_service import criar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.views import ComprasCartaoView
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 22)


def setUpModule():
    garantir_schema_financeiro()


def cartao_base(**extra):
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


class CompraCartaoTests(TestCase):
    def setUp(self):
        self.dono = User.objects.create_user("dono-compra", email="dono-compra@example.com", password="senha-inicial")
        self.tipo = TipoLoja.objects.create(nome="Financeiro compras", slug="financeiro-compras", codigo="FINCOM")
        plano = PlanoAssinatura.objects.create(nome="Plano compras", slug="plano-compras", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Familia compras", slug="fin-com", atalho="fincom", database_name="loja_teste_com",
            tipo_loja=self.tipo, plano=plano, owner=self.dono, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        self.vizinha = Loja.objects.create(
            nome="Outra compras", slug="fin-com-b", atalho="fincomb", database_name="loja_teste_comb",
            tipo_loja=self.tipo, plano=plano, owner=User.objects.create_user("outro-compra", password="senha-inicial"),
            is_active=True, is_blocked=False, senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        self.conta = criar_conta({
            "nome": "Conta corrente", "tipo": "corrente", "instituicao_codigo": "itau",
            "saldo_inicial": "1000,00", "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco",
            "considerar_disponivel": True,
        }, HOJE, self.dono.id)
        self.cartao = criar_cartao(cartao_base(conta_pagamento_id=self.conta.id), HOJE, self.dono.id)
        self.categoria = criar_categoria({"nome": "Mercado", "tipo": "despesa", "cor": "#0B1F3A", "icone": "doc"}, self.dono.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def compra(self, **extra):
        dados = {
            "cartao_id": self.cartao.id,
            "descricao": "Supermercado",
            "estabelecimento": "Mercado Central",
            "data_compra": "2026-12-22",
            "competencia": "12/2026",
            "valor_total": "150,00",
            "categoria_id": self.categoria.id,
            "tipo_compra": "avista",
            "chave_idempotencia": extra.pop("chave", "compra-1"),
        }
        dados.update(extra)
        return criar(dados, HOJE, self.dono.id)

    def test_ultima_parcela_absorve_centavos(self):
        valores = dividir_parcelas(Decimal("100.00"), 3)
        self.assertEqual(valores, [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")])
        self.assertEqual(sum(valores), Decimal("100.00"))

    def test_compra_a_vista_nao_altera_saldo_e_grava_despesa_uma_vez(self):
        antes = listar_contas()
        compra, repetida = self.compra()
        self.assertFalse(repetida)
        self.assertEqual(compra.competencia, date(2026, 12, 1))
        self.assertEqual(Lancamento.objects.count(), 1)
        item = Lancamento.objects.get()
        self.assertEqual(item.forma, "cartao_credito")
        self.assertIsNone(item.conta_id)
        self.assertEqual(item.status, Lancamento.PREVISTO)
        self.assertEqual(item.data_competencia, date(2026, 12, 1))
        self.assertEqual(item.categoria_id, self.categoria.id)
        depois = listar_contas()
        self.assertEqual(antes["contas"][0]["saldo_atual"], depois["contas"][0]["saldo_atual"])
        self.assertEqual(antes["patrimonio"], depois["patrimonio"])
        with self.assertRaises(LancamentoProtegido):
            confirmar(item, {"data_pagamento": "2026-12-22", "conta_id": self.conta.id}, HOJE, self.dono.id)
        self.assertEqual(Lancamento.objects.filter(categoria=self.categoria).count(), 1)
        painel = montar_painel(HOJE, "mes_atual", _lancamentos_painel(), [{
            "id": self.conta.id, "nome": "Conta corrente", "tipo": "corrente",
            "saldo_inicial": "1000.00", "data_saldo": HOJE, "ativa": True, "considerar_disponivel": True,
        }])
        self.assertEqual(painel["aberto"]["pagar"], "0.00")
        self.assertEqual(painel["aberto"]["cartao"], "150.00")
        self.assertEqual(painel["fluxo"]["pagamentos"], "0.00")
        from financeiro.fatura_service import faturas_fluxo
        com_fatura = montar_painel(HOJE, "mes_atual", _lancamentos_painel(), [{
            "id": self.conta.id, "nome": "Conta corrente", "tipo": "corrente",
            "saldo_inicial": "1000.00", "data_saldo": HOJE, "ativa": True, "considerar_disponivel": True,
        }], faturas=faturas_fluxo(HOJE))
        self.assertEqual(com_fatura["aberto"]["pagar"], "0.00")
        self.assertEqual(com_fatura["fluxo"]["pagamentos"], "150.00")
        self.assertEqual(com_fatura["saldo"], "1000.00")
        pagar = listar_lancamentos(HOJE, {"tipo": "despesa", "sem_cartao": "1", "periodo": "mes_atual"})
        self.assertEqual(pagar["lancamentos"], [])
        self.assertEqual(pagar["obrigacoes"]["a_vencer"], "0.00")

    def test_lancamento_com_cartao_usa_o_mesmo_servico(self):
        item, repetida = criar_lancamento({
            "tipo": "despesa",
            "descricao": "Farmácia",
            "valor": "80,00",
            "forma": "cartao_credito",
            "cartao_id": self.cartao.id,
            "data_compra": "2026-12-22",
            "data_competencia": "2026-12-01",
            "categoria_id": self.categoria.id,
            "chave_idempotencia": "via-lancamento",
        }, HOJE, self.dono.id)
        self.assertFalse(repetida)
        self.assertEqual(item.forma, "cartao_credito")
        self.assertEqual(CompraCartao.objects.count(), 1)
        self.assertEqual(Lancamento.objects.count(), 1)
        de_novo, repetida = criar_lancamento({
            "tipo": "despesa", "descricao": "Farmácia", "valor": "80,00", "forma": "cartao_credito",
            "cartao_id": self.cartao.id, "chave_idempotencia": "via-lancamento",
        }, HOJE, self.dono.id)
        self.assertTrue(repetida)
        self.assertEqual(CompraCartao.objects.count(), 1)
        self.assertEqual(de_novo.id, item.id)

    def test_parcelada_compromete_o_total_e_distribui_competencia(self):
        compra, _ = self.compra(
            descricao="Notebook", valor_total="100,00", tipo_compra="parcelada", parcelas=3,
            competencia="12/2026", primeira_fatura="01/2027", chave="parcela-1",
        )
        parcelas = list(compra.parcelas.order_by("numero"))
        self.assertEqual([item.valor for item in parcelas], [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")])
        self.assertEqual([item.competencia for item in parcelas], [date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1)])
        self.assertEqual(parcelas[0].fatura.competencia, date(2027, 1, 1))
        self.assertEqual(parcelas[2].fatura.competencia, date(2027, 3, 1))
        self.assertEqual(Lancamento.objects.count(), 3)
        self.assertEqual(sum(Lancamento.objects.values_list("valor", flat=True)), Decimal("100.00"))
        resumo = listar_cartoes(HOJE, self.loja, True)
        self.assertEqual(resumo["indicadores"]["limite_utilizado"], "100.00")
        self.assertEqual(resumo["cartoes"][0]["limite_utilizado"], "100.00")
        self.assertEqual(resumo["cartoes"][0]["fatura_atual"], "33.33")

    def test_previa_mostra_fatura_vencimento_e_valor(self):
        corpo = previa({
            "cartao_id": self.cartao.id, "descricao": "Notebook", "valor_total": "100,00",
            "tipo_compra": "parcelada", "parcelas": 3, "data_compra": "2026-12-22",
            "competencia": "12/2026", "primeira_fatura": "01/2027",
        }, HOJE)
        self.assertEqual(len(corpo["parcelas"]), 3)
        self.assertEqual(corpo["parcelas"][0]["fatura"], "01/2027")
        self.assertEqual(corpo["parcelas"][0]["vencimento"], "2027-01-05")
        self.assertEqual(corpo["parcelas"][-1]["valor"], "33.34")
        self.assertEqual(corpo["limites"]["limite_apos"], "9900.00")
        self.assertTrue(corpo["compromete_limite"])

    def test_compra_no_fechamento_sugere_proxima_fatura(self):
        sugestao = sugerir(self.cartao, date(2026, 12, 25))
        self.assertEqual(sugestao["fatura"], "02/2027")
        compra, _ = self.compra(data_compra="2026-12-25", chave="fechamento")
        self.assertEqual(compra.parcelas.get().fatura.competencia, date(2027, 2, 1))

    def test_fatura_fechada_nao_recebe_compra_automatica(self):
        compra, _ = self.compra()
        fatura = compra.parcelas.get().fatura
        fatura.situacao = FaturaCartao.FECHADA
        fatura.save(update_fields=["situacao"])
        atrasada, _ = self.compra(descricao="Outra", chave="fechada")
        self.assertNotEqual(atrasada.parcelas.get().fatura_id, fatura.id)
        self.assertEqual(fatura.parcelas.count(), 1)
        self.assertEqual(fatura.situacao, FaturaCartao.FECHADA)

    def test_recorrente_futura_nao_compromete_limite(self):
        compra, _ = self.compra(
            descricao="Streaming", valor_total="39,90", tipo_compra="recorrente",
            data_compra="2027-01-10", competencia="01/2027", chave="rec-futura",
        )
        self.assertFalse(compra.realizada)
        self.assertEqual(Lancamento.objects.count(), 0)
        resumo = listar_cartoes(HOJE, self.loja, True)
        self.assertEqual(resumo["indicadores"]["limite_utilizado"], "0.00")

    def test_vinculado_individual_respeita_limite_do_grupo(self):
        from financeiro.compra_service import limites_projetados

        virtual = criar_cartao({
            **cartao_base(), "nome": "Itaú virtual", "final": "0123", "tipo": "virtual",
            "principal_id": self.cartao.id, "limite_modo": "individual", "limite": "1000,00",
        }, HOJE, self.dono.id)
        self.compra(valor_total="9500,00", chave="grupo-cheio")
        projetado = limites_projetados(virtual, Decimal("600.00"))
        self.assertEqual(projetado["limite_disponivel_grupo"], "500.00")
        self.assertEqual(projetado["limite_disponivel"], "500.00")
        self.assertEqual(projetado["limite_apos"], "-100.00")
        resumo = listar_cartoes(HOJE, self.loja, True)
        linha = next(item for item in resumo["cartoes"] if item["id"] == virtual.id)
        self.assertEqual(linha["limite_utilizado"], "0.00")
        self.assertEqual(linha["limite_disponivel"], "500.00")
        self.assertEqual(linha["principal_nome"], "Itaú titular")

    def test_idempotencia_e_identificacao_externa(self):
        primeira, _ = self.compra(chave="mesma")
        segunda, repetida = self.compra(chave="mesma")
        self.assertTrue(repetida)
        self.assertEqual(primeira.id, segunda.id)
        externa, _ = self.compra(chave="ext-1", identificacao_externa="FAT-99", origem="importacao")
        outra, repetida = self.compra(chave="ext-2", identificacao_externa="FAT-99", origem="importacao")
        self.assertTrue(repetida)
        self.assertEqual(externa.id, outra.id)
        self.assertEqual(externa.origem, CompraCartao.IMPORTACAO)
        self.assertEqual(CompraCartao.objects.count(), 2)

    def test_cartao_com_compra_nao_e_excluido(self):
        self.compra()
        with self.assertRaises(CartaoProtegido):
            excluir(self.cartao, self.dono.id)
        self.assertTrue(Cartao.objects.filter(pk=self.cartao.id).exists())

    def test_isolamento_e_permissao_na_api(self):
        self.compra()
        consulta = User.objects.create_user("consulta-compra", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=consulta, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("consulta")
        PermissaoUsuario.objects.create(user_id=consulta.id, perfil="consulta", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        self.assertTrue(pode(consulta, self.loja, "ver_cartoes"))
        self.assertFalse(pode(consulta, self.loja, "registrar_compras"))
        sessao = criar_sessao(consulta.id, "token-consulta-compra", self.loja.id)
        pedido = APIRequestFactory().get("/api/financeiro/compras-cartao/", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=consulta)
        resposta = ComprasCartaoView.as_view()(pedido)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.data["compras"]), 0)
        criar_pedido = APIRequestFactory().post("/api/financeiro/compras-cartao/", {
            "cartao_id": self.cartao.id, "descricao": "Negada", "valor_total": "10,00", "data_compra": "2026-12-22",
        }, format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(criar_pedido, user=consulta)
        self.assertEqual(ComprasCartaoView.as_view()(criar_pedido).status_code, 403)
        set_current_loja_id(self.vizinha.id)
        self.assertEqual(CompraCartao.objects.count(), 0)
        self.assertEqual(ParcelaCompra.objects.count(), 0)
        self.assertEqual(Lancamento.objects.count(), 0)
