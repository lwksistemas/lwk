from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase

from financeiro.eu_service import iniciais, perfil_acesso
from financeiro.painel_service import montar_painel
from superadmin.management.commands.ensure_all import ENSURES
from superadmin.services.database_schema_service import apps_permitidos_para_tipo


class EuTests(SimpleTestCase):
    def test_iniciais_e_perfil_do_administrador(self):
        self.assertEqual(iniciais("Ana Souza"), "AS")
        self.assertEqual(iniciais("Ana"), "AN")
        usuario = type("U", (), {
            "is_authenticated": True,
            "is_superuser": True,
            "id": 1,
        })()
        loja = type("L", (), {"is_active": True, "owner_id": 9})()
        self.assertEqual(perfil_acesso(usuario, loja), "Administrador")

    def test_ensure_do_tipo_financeiro_entra_no_deploy(self):
        self.assertIn(("ensure_tipo_financeiro", {}), ENSURES)


class IsolamentoTipoTests(SimpleTestCase):
    def test_financeiro_nao_entra_no_schema_da_clinica_nem_do_crm(self):
        self.assertIn("financeiro", apps_permitidos_para_tipo("financeiro"))
        self.assertNotIn("financeiro", apps_permitidos_para_tipo("clinica-beleza"))
        self.assertNotIn("financeiro", apps_permitidos_para_tipo("crm-vendas"))
        self.assertNotIn("financeiro", apps_permitidos_para_tipo("lwk-saude"))
        self.assertIn("clinica_beleza", apps_permitidos_para_tipo("clinica-beleza"))


class PainelTests(SimpleTestCase):
    def test_transferencia_nao_vira_receita_nem_despesa(self):
        hoje = date(2026, 12, 20)
        contas = [
            {"id": 1, "nome": "Itaú", "tipo": "banco", "saldo_inicial": Decimal("100.00"), "ativa": True},
            {"id": 2, "nome": "Caixa", "tipo": "caixa", "saldo_inicial": Decimal("0"), "ativa": True},
        ]
        lancamentos = [
            {
                "tipo": "receita", "status": "realizado", "valor": Decimal("50.00"), "valor_pago": Decimal("50.00"),
                "pagamento": date(2026, 12, 2), "vencimento": date(2026, 12, 2), "categoria": "Serviços",
                "descricao": "Consulta", "conta_id": 1, "conta_destino_id": None,
            },
            {
                "tipo": "transferencia", "status": "realizado", "valor": Decimal("30.00"), "valor_pago": Decimal("30.00"),
                "pagamento": date(2026, 12, 3), "vencimento": date(2026, 12, 3), "categoria": "",
                "descricao": "Para o caixa", "conta_id": 1, "conta_destino_id": 2,
            },
            {
                "tipo": "despesa", "status": "previsto", "valor": Decimal("10.00"), "valor_pago": Decimal("4.00"),
                "pagamento": None, "vencimento": date(2026, 12, 1), "categoria": "Aluguel",
                "descricao": "Aluguel", "conta_id": 1, "conta_destino_id": None,
            },
        ]
        painel = montar_painel(hoje, "mes_atual", lancamentos, contas)
        self.assertEqual(painel["receitas"], "50.00")
        self.assertEqual(painel["despesas"], "0.00")
        self.assertEqual(painel["resultado"], "50.00")
        self.assertEqual(painel["saldo"], "150.00")
        self.assertEqual(painel["aberto"]["pagar"], "6.00")
        self.assertEqual(painel["aberto"]["vencido"], "6.00")
        self.assertEqual(painel["demonstracao"], False)

    def test_fluxo_ignora_o_filtro_e_cobre_os_proximos_30_dias(self):
        hoje = date(2026, 12, 20)
        previsto = {
            "tipo": "despesa", "status": "previsto", "valor": Decimal("10.00"), "valor_pago": Decimal("0"),
            "pagamento": None, "vencimento": date(2026, 11, 2), "categoria": "Aluguel",
            "descricao": "Mês passado", "conta_id": 1, "conta_destino_id": None,
        }
        futuro = montar_painel(hoje, "ano_anterior", [previsto], [])
        atual = montar_painel(hoje, "mes_atual", [previsto], [])
        datas = [ponto["data"] for ponto in futuro["fluxo"]["pontos"]]
        self.assertEqual(datas[0], "2026-12-20")
        self.assertEqual(datas[-1], "2027-01-19")
        self.assertTrue(all(data >= "2026-12-20" for data in datas))
        self.assertEqual([ponto["data"] for ponto in atual["fluxo"]["pontos"]], datas)
        self.assertEqual(futuro["fluxo"]["pagamentos"], "0.00")

    def test_compra_cartao_nao_entra_em_pagar_nem_no_fluxo(self):
        hoje = date(2026, 12, 22)
        contas = [{"id": 1, "nome": "Itaú", "tipo": "banco", "saldo_inicial": Decimal("100.00"), "ativa": True}]
        compra = {
            "tipo": "despesa", "status": "previsto", "valor": Decimal("150.00"), "valor_pago": Decimal("0"),
            "pagamento": None, "vencimento": date(2027, 1, 5), "categoria": "Mercado",
            "descricao": "Supermercado", "conta_id": None, "conta_destino_id": None, "forma": "cartao_credito",
        }
        painel = montar_painel(hoje, "mes_atual", [compra], contas)
        self.assertEqual(painel["saldo"], "100.00")
        self.assertEqual(painel["patrimonio"], "100.00")
        self.assertEqual(painel["aberto"]["pagar"], "0.00")
        self.assertEqual(painel["aberto"]["cartao"], "150.00")
        self.assertEqual(painel["fluxo"]["pagamentos"], "0.00")
        self.assertEqual(painel["despesas"], "0.00")
        com_fatura = montar_painel(hoje, "mes_atual", [compra], contas, faturas=[{
            "vencimento": date(2027, 1, 5), "saldo": Decimal("150.00"),
        }])
        self.assertEqual(com_fatura["aberto"]["pagar"], "0.00")
        self.assertEqual(com_fatura["fluxo"]["pagamentos"], "150.00")
        self.assertEqual(com_fatura["saldo"], "100.00")
        self.assertEqual(com_fatura["aberto"]["cartao"], "150.00")
        self.assertEqual(len(com_fatura["vencimentos"]), 1)
        self.assertEqual(com_fatura["vencimentos"][0]["tipo"], "fatura")

    def test_evolucao_e_composicao_acompanham_o_periodo(self):
        hoje = date(2026, 12, 22)
        lancamentos = [
            {
                "tipo": "receita", "status": "realizado", "valor": Decimal("200.00"), "valor_pago": Decimal("200.00"),
                "pagamento": date(2026, 12, 10), "vencimento": date(2026, 12, 10), "categoria": "Serviços",
                "descricao": "Receita", "conta_id": 1, "conta_destino_id": None,
            },
            {
                "tipo": "despesa", "status": "realizado", "valor": Decimal("167.40"), "valor_pago": Decimal("167.40"),
                "pagamento": date(2026, 12, 20), "vencimento": date(2026, 12, 20), "categoria": "Mercado",
                "descricao": "Mercado", "conta_id": 1, "conta_destino_id": None,
            },
        ]
        painel = montar_painel(hoje, "mes_atual", lancamentos, [])
        self.assertEqual(painel["receitas"], "200.00")
        self.assertEqual(painel["despesas"], "167.40")
        self.assertEqual(painel["resultado"], "32.60")
        dezembro = next(item for item in painel["evolucao"] if item["mes"] == "2026-12")
        self.assertEqual(dezembro["receitas"], painel["receitas"])
        self.assertEqual(dezembro["despesas"], painel["despesas"])
        self.assertEqual(dezembro["resultado"], painel["resultado"])
        self.assertEqual(len(painel["composicao"]), 1)
        self.assertEqual(painel["composicao"][0]["categoria"], "Mercado")
        self.assertEqual(painel["composicao"][0]["percentual"], "100.0")
        vazio = montar_painel(hoje, "mes_atual", [], [])
        self.assertEqual(vazio["composicao"], [])
        duas = montar_painel(hoje, "mes_atual", lancamentos + [{
            "tipo": "despesa", "status": "realizado", "valor": Decimal("32.60"), "valor_pago": Decimal("32.60"),
            "pagamento": date(2026, 12, 21), "vencimento": date(2026, 12, 21), "categoria": "Farmácia",
            "descricao": "Farmácia", "conta_id": 1, "conta_destino_id": None,
        }], [])
        self.assertEqual(len(duas["composicao"]), 2)

    def test_fluxo_padrao_permanece_30_dias_e_aceita_outros_horizontes(self):
        hoje = date(2026, 12, 22)
        painel = montar_painel(hoje, "mes_atual", [], [{"id": 1, "nome": "Caixa", "tipo": "caixa", "saldo_inicial": Decimal("100.00"), "ativa": True}])
        self.assertEqual(painel["fluxo"]["dias"], 30)
        self.assertEqual(painel["fluxo"]["pontos"][0]["data"], "2026-12-22")
        self.assertEqual(painel["fluxo"]["pontos"][-1]["data"], "2027-01-21")
        curto = montar_painel(hoje, "ano_anterior", [], [], fluxo_dias=7)
        self.assertEqual(curto["fluxo"]["periodo"], "7")
        self.assertEqual(curto["fluxo"]["pontos"][-1]["data"], "2026-12-29")
        longo = montar_painel(hoje, "mes_atual", [], [], fluxo_dias=60)
        self.assertEqual(longo["fluxo"]["pontos"][-1]["data"], "2027-02-20")
        custom = montar_painel(
            hoje, "mes_atual", [], [],
            fluxo_inicio=date(2026, 12, 22), fluxo_fim=date(2027, 1, 5),
        )
        self.assertEqual(custom["fluxo"]["periodo"], "personalizado")
        self.assertEqual(custom["fluxo"]["fim"], "2027-01-05")

    def test_fluxo_informa_menor_saldo_e_nao_duplica_compra_do_cartao(self):
        hoje = date(2026, 12, 22)
        contas = [{"id": 1, "nome": "Itaú", "tipo": "banco", "saldo_inicial": Decimal("100.00"), "ativa": True}]
        lancamentos = [
            {
                "id": 1, "tipo": "despesa", "status": "previsto", "valor": Decimal("180.00"), "valor_pago": Decimal("0"),
                "pagamento": None, "vencimento": date(2026, 12, 25), "categoria": "Aluguel",
                "descricao": "Aluguel fictício", "conta_id": 1, "conta_destino_id": None,
            },
            {
                "id": 2, "tipo": "despesa", "status": "previsto", "valor": Decimal("40.00"), "valor_pago": Decimal("0"),
                "pagamento": None, "vencimento": date(2026, 12, 25), "categoria": "Mercado",
                "descricao": "Compra cartão", "conta_id": None, "conta_destino_id": None, "forma": "cartao_credito",
            },
        ]
        painel = montar_painel(hoje, "mes_atual", lancamentos, contas, faturas=[{
            "id": 9, "vencimento": date(2026, 12, 28), "saldo": Decimal("40.00"), "cartao": "Final 1234", "instituicao": "Nubank",
        }])
        self.assertEqual(painel["fluxo"]["pagamentos"], "220.00")
        self.assertEqual(painel["fluxo"]["menor_saldo"], "-120.00")
        self.assertEqual(painel["fluxo"]["menor_saldo_data"], "2026-12-28")
        dia = next(ponto for ponto in painel["fluxo"]["pontos"] if ponto["data"] == "2026-12-25")
        self.assertEqual([item["descricao"] for item in dia["itens"]], ["Aluguel fictício"])
        fatura = next(ponto for ponto in painel["fluxo"]["pontos"] if ponto["data"] == "2026-12-28")
        self.assertEqual(fatura["itens"][0]["tipo"], "fatura")

    def test_vencimentos_priorizam_atraso_e_informam_os_dias(self):
        hoje = date(2026, 12, 22)
        lancamentos = [
            {
                "id": 1, "tipo": "despesa", "status": "previsto", "valor": Decimal("10.00"), "valor_pago": Decimal("0"),
                "pagamento": None, "vencimento": date(2026, 12, 31), "categoria": "Moradia", "subcategoria": "Casa",
                "descricao": "Condomínio", "conta_id": 1,
            },
            {
                "id": 2, "tipo": "receita", "status": "previsto", "valor": Decimal("20.00"), "valor_pago": Decimal("0"),
                "pagamento": None, "vencimento": date(2026, 12, 19), "categoria": "Serviços",
                "descricao": "Honorários", "conta_id": 1,
            },
        ]
        painel = montar_painel(hoje, "mes_atual", lancamentos, [])
        self.assertEqual(painel["vencimentos"][0]["descricao"], "Honorários")
        self.assertTrue(painel["vencimentos"][0]["vencido"])
        self.assertEqual(painel["vencimentos"][0]["dias"], -3)
        self.assertEqual(painel["vencimentos"][1]["dias"], 9)
        self.assertEqual(painel["vencimentos"][1]["subcategoria"], "Casa")
        self.assertIsNone(painel["receitas_variacao"])

    def test_fluxo_sem_movimentacao_mantem_o_saldo_ate_o_fim(self):
        hoje = date(2026, 12, 22)
        contas = [{"id": 1, "nome": "Caixa", "tipo": "caixa", "saldo_inicial": Decimal("12980.00"), "ativa": True}]
        for dias, fim in (("7", "2026-12-29"), ("15", "2027-01-06"), ("30", "2027-01-21"), ("60", "2027-02-20"), ("90", "2027-03-22"), ("180", "2027-06-20")):
            painel = montar_painel(hoje, "mes_atual", [], contas, fluxo_dias=dias)
            pontos = painel["fluxo"]["pontos"]
            self.assertEqual(pontos[0]["data"], "2026-12-22")
            self.assertEqual(pontos[-1]["data"], fim)
            self.assertTrue(all(ponto["saldo"] == "12980.00" for ponto in pontos))
            self.assertEqual(painel["fluxo"]["saldo_projetado"], "12980.00")
        custom = montar_painel(hoje, "mes_atual", [], contas, fluxo_inicio=hoje, fluxo_fim=date(2027, 1, 5))
        self.assertEqual(custom["fluxo"]["pontos"][-1]["data"], "2027-01-05")
        self.assertTrue(all(ponto["saldo"] == "12980.00" for ponto in custom["fluxo"]["pontos"]))

    def test_fluxo_degrau_intermediario_negativo_e_ultimo_dia(self):
        hoje = date(2026, 12, 22)
        contas = [{"id": 1, "nome": "Caixa", "tipo": "caixa", "saldo_inicial": Decimal("100.00"), "ativa": True}]
        lancamentos = [
            {"id": 1, "tipo": "despesa", "status": "previsto", "valor": Decimal("40.00"), "valor_pago": Decimal("0"), "pagamento": None, "vencimento": date(2026, 12, 25), "descricao": "Meio", "conta_id": 1},
            {"id": 2, "tipo": "despesa", "status": "previsto", "valor": Decimal("80.00"), "valor_pago": Decimal("0"), "pagamento": None, "vencimento": date(2026, 12, 29), "descricao": "Fim", "conta_id": 1},
        ]
        painel = montar_painel(hoje, "mes_atual", lancamentos, contas, fluxo_dias=7)
        pontos = {ponto["data"]: ponto["saldo"] for ponto in painel["fluxo"]["pontos"]}
        self.assertEqual(pontos["2026-12-22"], "100.00")
        self.assertEqual(pontos["2026-12-24"], "100.00")
        self.assertEqual(pontos["2026-12-25"], "60.00")
        self.assertEqual(pontos["2026-12-28"], "60.00")
        self.assertEqual(pontos["2026-12-29"], "-20.00")
        self.assertEqual(painel["fluxo"]["menor_saldo"], "-20.00")
        self.assertEqual(painel["fluxo"]["saldo_projetado"], "-20.00")

    def test_evolucao_do_mes_fecha_com_os_indicadores(self):
        hoje = date(2026, 12, 22)
        contas = [{"id": 1, "nome": "Caixa", "tipo": "caixa", "saldo_inicial": Decimal("100.00"), "ativa": True}]
        lancamentos = [
            {"id": 1, "tipo": "receita", "status": "realizado", "valor": Decimal("8400.00"), "valor_pago": Decimal("8400.00"), "pagamento": date(2026, 12, 5), "vencimento": date(2026, 12, 5), "descricao": "Receitas", "conta_id": 1},
            {"id": 2, "tipo": "despesa", "status": "realizado", "valor": Decimal("2100.00"), "valor_pago": Decimal("2100.00"), "pagamento": date(2026, 12, 8), "vencimento": date(2026, 12, 8), "descricao": "Despesas", "conta_id": 1},
        ]
        painel = montar_painel(hoje, "mes_atual", lancamentos, contas)
        dezembro = next(ponto for ponto in painel["evolucao"] if ponto["mes"] == "2026-12")
        self.assertEqual(painel["receitas"], "8400.00")
        self.assertEqual(painel["despesas"], "2100.00")
        self.assertEqual(painel["resultado"], "6300.00")
        self.assertEqual(dezembro["receitas"], painel["receitas"])
        self.assertEqual(dezembro["despesas"], painel["despesas"])
        self.assertEqual(dezembro["resultado"], painel["resultado"])
