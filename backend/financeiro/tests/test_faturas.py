from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from financeiro.cartao_service import atualizar, criar as criar_cartao, listar as listar_cartoes
from financeiro.compra_service import criar as criar_compra
from financeiro.conta_service import criar as criar_conta
from financeiro.fatura_service import detalhar, fechar, fechar_vencidas, listar
from financeiro.models import FaturaCartao
from financeiro.painel_service import montar_painel
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.views import _lancamentos_painel
from superadmin.models import Loja, PlanoAssinatura, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 22)


def setUpModule():
    garantir_schema_financeiro()


class FaturaCartaoTests(TestCase):
    def setUp(self):
        self.dono = User.objects.create_user("dono-fatura", password="senha-inicial")
        tipo = TipoLoja.objects.create(nome="Financeiro faturas", slug="financeiro-fat", codigo="FINFAT")
        plano = PlanoAssinatura.objects.create(nome="Plano faturas", slug="plano-faturas", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Familia faturas", slug="fin-fat", atalho="finfat", database_name="loja_teste_fat",
            tipo_loja=tipo, plano=plano, owner=self.dono, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        self.conta = criar_conta({
            "nome": "Conta corrente", "tipo": "corrente", "instituicao_codigo": "itau",
            "saldo_inicial": "1000,00", "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco",
            "considerar_disponivel": True,
        }, HOJE, self.dono.id)
        self.cartao = criar_cartao({
            "nome": "Itaú titular", "instituicao_codigo": "itau", "bandeira": "mastercard",
            "titular": "Felix", "final": "4582", "tipo": "principal", "limite_modo": "individual",
            "limite": "10000,00", "dia_fechamento": 25, "dia_vencimento": 5, "cor": "#EC7000",
            "conta_pagamento_id": self.conta.id, "ativo": True,
        }, HOJE, self.dono.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def test_parcelas_ficam_nas_faturas_e_limite_usa_o_total(self):
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Notebook", "valor_total": "1200,00",
            "tipo_compra": "parcelada", "parcelas": 6, "data_compra": "2026-12-22",
            "competencia": "12/2026", "primeira_fatura": "01/2027", "chave_idempotencia": "seis",
        }, HOJE, self.dono.id)
        resumo = listar_cartoes(HOJE, self.loja, True)
        self.assertEqual(resumo["indicadores"]["limite_utilizado"], "1200.00")
        janeiro = FaturaCartao.objects.get(competencia=date(2027, 1, 1))
        fevereiro = FaturaCartao.objects.get(competencia=date(2027, 2, 1))
        self.assertEqual(detalhar(janeiro, HOJE)["valor_total"], "200.00")
        self.assertEqual(detalhar(fevereiro, HOJE)["valor_total"], "200.00")
        self.assertEqual(detalhar(janeiro, HOJE)["compras"][0]["parcela"], "1/6")
        linha = detalhar(janeiro, HOJE)["compras"][0]
        self.assertEqual(linha["descricao"], "Notebook")
        self.assertEqual(linha["data_compra"], "2026-12-22")
        self.assertEqual(linha["cartao"], "Itaú titular")
        self.assertEqual(linha["valor"], "200.00")
        self.assertEqual(detalhar(janeiro, HOJE)["valor_pago"], "0.00")
        self.assertEqual(detalhar(janeiro, HOJE)["saldo_aberto"], "200.00")

    def test_fechamento_automatico_e_manual_sao_idempotentes(self):
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Mercado", "valor_total": "80,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "mercado",
        }, HOJE, self.dono.id)
        fatura = FaturaCartao.objects.get(competencia=date(2027, 1, 1))
        self.assertEqual(fechar_vencidas(date(2026, 12, 25)), 1)
        fatura.refresh_from_db()
        self.assertEqual(fatura.situacao, FaturaCartao.FECHADA)
        self.assertEqual(fechar_vencidas(date(2026, 12, 26)), 0)
        self.assertFalse(fechar(fatura, date(2026, 12, 26), self.dono.id, automatico=True))
        atrasada, _ = criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Outra", "valor_total": "10,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "depois",
        }, HOJE, self.dono.id)
        self.assertEqual(atrasada.parcelas.get().fatura.competencia, date(2027, 2, 1))
        fatura.refresh_from_db()
        self.assertEqual(detalhar(fatura, HOJE)["valor_total"], "80.00")

    def test_alterar_datas_nao_mexe_fatura_fechada(self):
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Mercado", "valor_total": "80,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "fecha",
        }, HOJE, self.dono.id)
        fatura = FaturaCartao.objects.get(competencia=date(2027, 1, 1))
        fechar(fatura, HOJE, self.dono.id, confirmar=True, confirmar_antecipado=True)
        fechamento = fatura.fechamento
        atualizar(self.cartao, {"dia_fechamento": 20, "dia_vencimento": 8, "versao": self.cartao.atualizado_em.isoformat(), "confirmar_limite": True}, HOJE, self.dono.id)
        fatura.refresh_from_db()
        self.assertEqual(fatura.fechamento, fechamento)
        self.assertEqual(fatura.situacao, FaturaCartao.FECHADA)

    def test_fluxo_usa_fatura_e_nao_duplica_compra(self):
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Notebook", "valor_total": "1200,00",
            "tipo_compra": "parcelada", "parcelas": 6, "data_compra": "2026-12-22",
            "competencia": "12/2026", "primeira_fatura": "01/2027", "chave_idempotencia": "fluxo",
        }, HOJE, self.dono.id)
        from financeiro.fatura_service import faturas_fluxo

        painel = montar_painel(HOJE, "mes_atual", _lancamentos_painel(), [{
            "id": self.conta.id, "nome": "Conta corrente", "tipo": "corrente",
            "saldo_inicial": "1000.00", "data_saldo": HOJE, "ativa": True, "considerar_disponivel": True,
        }], faturas=faturas_fluxo(HOJE))
        self.assertEqual(painel["aberto"]["pagar"], "0.00")
        self.assertEqual(painel["aberto"]["cartao"], "1200.00")
        self.assertEqual(painel["fluxo"]["pagamentos"], "200.00")
        self.assertEqual(painel["saldo"], "1000.00")
        lista = listar(HOJE, {"cartao_id": self.cartao.id})
        self.assertTrue(any(item["competencia"] == "01/2027" for item in lista["faturas"]))
        self.assertEqual(lista["faturas"][0]["bandeira_rotulo"], "Mastercard")

    def test_mes_curto_e_fatura_vencida_ficam_separados_no_fluxo(self):
        from financeiro.cartao_service import ciclo_aberto
        from financeiro.fatura_service import faturas_fluxo

        ciclo = ciclo_aberto(date(2027, 2, 10), 31, 10)
        self.assertEqual(ciclo["fechamento"], date(2027, 2, 28))
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Mercado", "valor_total": "90,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "vencida",
        }, HOJE, self.dono.id)
        janeiro = FaturaCartao.objects.get(competencia=date(2027, 1, 1))
        janeiro.vencimento = date(2026, 12, 10)
        janeiro.save(update_fields=["vencimento"])
        painel = montar_painel(HOJE, "mes_atual", _lancamentos_painel(), [{
            "id": self.conta.id, "nome": "Conta corrente", "tipo": "corrente",
            "saldo_inicial": "1000.00", "data_saldo": HOJE, "ativa": True, "considerar_disponivel": True,
        }], faturas=faturas_fluxo(HOJE))
        self.assertEqual(painel["fluxo"]["faturas_vencidas"], "90.00")
        self.assertEqual(painel["fluxo"]["pagamentos"], "0.00")
        self.assertEqual(painel["saldo"], "1000.00")

    def test_fechamento_antecipado_fatura_zerada_e_indicadores(self):
        from financeiro.fatura_service import FaturaProtegida, garantir_fatura_atual, listar as listar_faturas

        vazia = garantir_fatura_atual(self.cartao, HOJE)
        with self.assertRaises(FaturaProtegida) as pendente:
            fechar(vazia, HOJE, self.dono.id, confirmar=True)
        self.assertTrue(pendente.exception.detalhe.get("antecipado"))
        self.assertTrue(fechar(vazia, HOJE, self.dono.id, confirmar=True, confirmar_antecipado=True))
        vazia.refresh_from_db()
        self.assertEqual(vazia.situacao, FaturaCartao.FECHADA)
        self.assertFalse(fechar(vazia, HOJE, self.dono.id, confirmar=True, confirmar_antecipado=True))
        from financeiro.fatura_service import faturas_fluxo
        self.assertEqual(faturas_fluxo(HOJE), [])
        from financeiro.lancamento_service import listar as listar_lancamentos
        from financeiro.models import Lancamento
        pagar = listar_lancamentos(HOJE, {"tipo": "despesa", "sem_cartao": "1", "periodo": "mes_atual"})
        self.assertEqual(pagar["lancamentos"], [])
        self.assertEqual(pagar["obrigacoes"]["a_vencer"], "0.00")
        self.assertEqual(Lancamento.objects.filter(valor=0).count(), 0)
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Mercado", "valor_total": "80,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "ind",
        }, HOJE, self.dono.id)
        lista = listar_faturas(HOJE, {})
        ids = [item["id"] for item in lista["faturas"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(lista["indicadores"]["total_aberto"], "80.00")
        self.assertIn("base_periodo", lista["indicadores"])
        self.assertIn("base_obrigacoes", lista["indicadores"])
        self.assertEqual(lista["indicadores"]["mes_referencia"], "12/2026")
        self.assertIn("mês civil", lista["indicadores"]["base_periodo"])
        self.assertIn("fatura atualmente aberta", lista["indicadores"]["base_periodo"])

    def test_fatura_consolidada_identifica_origem_e_nao_duplica(self):
        from financeiro.cartao_service import criar as criar_cartao
        from financeiro.fatura_service import detalhar, faturas_fluxo, listar as listar_faturas

        virtual = criar_cartao({
            "nome": "Itaú virtual", "instituicao_codigo": "itau", "bandeira": "mastercard",
            "titular": "Felix", "final": "0123", "tipo": "virtual", "principal_id": self.cartao.id,
            "limite_modo": "compartilhado", "sublimite": "2500,00", "ativo": True,
        }, HOJE, self.dono.id)
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Principal", "valor_total": "60,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "cons-p",
        }, HOJE, self.dono.id)
        criar_compra({
            "cartao_id": virtual.id, "descricao": "Virtual", "valor_total": "20,00",
            "data_compra": "2026-12-11", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "cons-v",
        }, HOJE, self.dono.id)
        lista = listar_faturas(HOJE, {})
        atuais = [item for item in lista["faturas"] if item["competencia"] == "01/2027"]
        self.assertEqual(len(atuais), 1)
        self.assertEqual(atuais[0]["valor_total"], "80.00")
        self.assertTrue(atuais[0]["consolidada"])
        self.assertEqual(atuais[0]["obrigacao_rotulo"], "Obrigação consolidada")
        detalhe = detalhar(FaturaCartao.objects.get(pk=atuais[0]["id"]), HOJE)
        origens = {(item["descricao"], item["cartao"], item["cartao_final"]) for item in detalhe["compras"]}
        self.assertEqual(origens, {("Principal", "Itaú titular", "4582"), ("Virtual", "Itaú virtual", "0123")})
        self.assertEqual(lista["indicadores"]["total_aberto"], "80.00")
        self.assertEqual(lista["indicadores"]["faturas_mes"], "0.00")
        fluxo = faturas_fluxo(HOJE)
        self.assertEqual(len(fluxo), 1)
        self.assertEqual(fluxo[0]["saldo"], Decimal("80.00"))
        painel = montar_painel(HOJE, "mes_atual", _lancamentos_painel(), [{
            "id": self.conta.id, "nome": "Conta corrente", "tipo": "corrente",
            "saldo_inicial": "1000.00", "data_saldo": HOJE, "ativa": True, "considerar_disponivel": True,
        }], faturas=fluxo)
        self.assertEqual(painel["aberto"]["cartao"], "80.00")
        self.assertEqual(painel["fluxo"]["pagamentos"], "80.00")
        self.assertEqual(len(painel["vencimentos"]), 1)
        self.assertEqual(painel["vencimentos"][0]["tipo"], "fatura")
        self.assertEqual(painel["vencimentos"][0]["valor"], "80.00")
        self.assertIn("Itaú", painel["vencimentos"][0]["descricao"])
        self.assertIn("01/2027", painel["vencimentos"][0]["categoria"])
        from financeiro.cartao_service import listar as listar_cartoes
        from financeiro.compra_service import listar as listar_compras
        cartoes = {item["final"]: item for item in listar_cartoes(HOJE, self.loja, True)["cartoes"]}
        self.assertEqual(cartoes["4582"]["fatura_atual"], "80.00")
        self.assertEqual(cartoes["0123"]["fatura_atual"], "20.00")
        self.assertEqual(cartoes["0123"]["limite_utilizado"], "20.00")
        self.assertEqual(cartoes["4582"]["limite_utilizado"], "80.00")
        self.assertEqual(cartoes["0123"]["principal_nome"], "Itaú titular")
        proprias = listar_compras(virtual.id)["compras"]
        grupo = [item for item in listar_compras()["compras"] if item["cartao_id"] in {self.cartao.id, virtual.id}]
        self.assertEqual([item["descricao"] for item in proprias], ["Virtual"])
        self.assertEqual({item["descricao"] for item in grupo}, {"Principal", "Virtual"})

    def test_fechamento_automatico_registra_recupera_e_nao_duplica(self):
        from financeiro.fatura_service import fechar_loja, fechar_vencidas
        from financeiro.models import GeracaoFechamento

        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Mercado", "valor_total": "80,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "job",
        }, HOJE, self.dono.id)
        fatura = FaturaCartao.objects.get(competencia=date(2027, 1, 1))
        self.assertEqual(fatura.situacao, FaturaCartao.ABERTA)
        resultado = fechar_loja(date(2026, 12, 26))
        self.assertEqual(resultado["fechadas"], 1)
        fatura.refresh_from_db()
        self.assertEqual(fatura.situacao, FaturaCartao.FECHADA)
        fechada_em = fatura.fechada_em
        self.assertEqual(fechar_vencidas(date(2026, 12, 27)), 0)
        fatura.refresh_from_db()
        self.assertEqual(fatura.fechada_em, fechada_em)
        self.assertEqual(GeracaoFechamento.objects.filter(situacao="ok").count(), 1)
        self.assertEqual(fechar_loja(date(2026, 12, 27))["fechadas"], 0)
        self.assertEqual(GeracaoFechamento.objects.filter(situacao="ok").count(), 2)

    def test_fechamento_automatico_de_fatura_zerada_nao_cria_obrigacao(self):
        from financeiro.fatura_service import faturas_fluxo, garantir_fatura_atual
        from financeiro.lancamento_service import listar as listar_lancamentos
        from financeiro.models import Lancamento

        vazia = garantir_fatura_atual(self.cartao, HOJE)
        self.assertEqual(fechar_vencidas(date(2026, 12, 26)), 1)
        vazia.refresh_from_db()
        self.assertEqual(vazia.situacao, FaturaCartao.FECHADA)
        self.assertEqual(faturas_fluxo(date(2026, 12, 26)), [])
        pagar = listar_lancamentos(date(2026, 12, 26), {"tipo": "despesa", "sem_cartao": "1", "periodo": "todos"})
        self.assertEqual(pagar["lancamentos"], [])
        self.assertEqual(Lancamento.objects.count(), 0)

    def test_limite_utilizado_separa_fatura_atual_e_parcelas_futuras(self):
        from financeiro.cartao_service import listar as listar_cartoes

        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Notebook", "valor_total": "1200,00",
            "tipo_compra": "parcelada", "parcelas": 6, "data_compra": "2026-12-22",
            "competencia": "12/2026", "primeira_fatura": "01/2027", "chave_idempotencia": "comp-1200",
        }, HOJE, self.dono.id)
        cartao = listar_cartoes(HOJE, self.loja, True)["cartoes"][0]
        self.assertEqual(cartao["limite_utilizado"], "1200.00")
        self.assertEqual(cartao["fatura_atual"], "200.00")
        self.assertEqual(cartao["limite_composicao"]["fatura_atual"], "200.00")
        self.assertEqual(cartao["limite_composicao"]["parcelas_futuras"], "1000.00")
        self.assertEqual(cartao["limite_composicao"]["faturas_anteriores"], "0.00")

    def test_composicao_separa_fatura_atual_de_faturas_anteriores(self):
        from financeiro.cartao_service import listar as listar_cartoes

        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Anterior", "valor_total": "1120,00",
            "data_compra": "2026-11-10", "competencia": "11/2026", "primeira_fatura": "12/2026",
            "chave_idempotencia": "ant-1120",
        }, HOJE, self.dono.id)
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Atual", "valor_total": "80,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "atu-80",
        }, HOJE, self.dono.id)
        cartao = listar_cartoes(HOJE, self.loja, True)["cartoes"][0]
        self.assertEqual(cartao["limite_utilizado"], "1200.00")
        self.assertEqual(cartao["fatura_atual"], "80.00")
        self.assertEqual(cartao["limite_composicao"]["fatura_atual"], "80.00")
        self.assertEqual(cartao["limite_composicao"]["parcelas_futuras"], "0.00")
        self.assertEqual(cartao["limite_composicao"]["faturas_anteriores"], "1120.00")

    def test_fatura_aberta_entra_na_previsao_junto_com_aluguel_sem_duplicar_compra(self):
        from financeiro.fatura_service import faturas_fluxo, fechar
        from financeiro.lancamento_service import criar as criar_lancamento
        from financeiro.models import Lancamento

        criar_lancamento({
            "tipo": "despesa", "descricao": "Aluguel", "valor": "2047,70", "situacao": "previsto",
            "data_competencia": "2027-01-05", "data_vencimento": "2027-01-10",
            "conta_id": self.conta.id, "forma": "boleto",
        }, HOJE, self.dono.id)
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Farmácia", "valor_total": "80,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "prev-80",
        }, HOJE, self.dono.id)
        fluxo = faturas_fluxo(HOJE)
        painel = montar_painel(HOJE, "mes_atual", _lancamentos_painel(), [{
            "id": self.conta.id, "nome": "Conta corrente", "tipo": "corrente",
            "saldo_inicial": "1000.00", "data_saldo": HOJE, "ativa": True, "considerar_disponivel": True,
        }], faturas=fluxo)
        self.assertEqual(painel["aberto"]["pagar"], "2047.70")
        self.assertEqual(painel["aberto"]["cartao"], "80.00")
        self.assertEqual(painel["fluxo"]["pagamentos"], "2127.70")
        self.assertEqual(painel["saldo"], "1000.00")
        fatura = FaturaCartao.objects.get(competencia=date(2027, 1, 1))
        fechar(fatura, HOJE, self.dono.id, confirmar=True, confirmar_antecipado=True)
        depois = montar_painel(HOJE, "mes_atual", _lancamentos_painel(), [{
            "id": self.conta.id, "nome": "Conta corrente", "tipo": "corrente",
            "saldo_inicial": "1000.00", "data_saldo": HOJE, "ativa": True, "considerar_disponivel": True,
        }], faturas=faturas_fluxo(HOJE))
        self.assertEqual(depois["aberto"]["cartao"], "80.00")
        self.assertEqual(depois["fluxo"]["pagamentos"], "2127.70")
        self.assertEqual(Lancamento.objects.filter(forma="cartao_credito").count(), 1)
        self.assertEqual(depois["saldo"], "1000.00")
