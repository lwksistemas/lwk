from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from financeiro.conta_service import (
    AjustePendente,
    ContaInvalida,
    ContaProtegida,
    atualizar,
    criar,
    excluir,
    ler_conta,
    situacao,
)
from financeiro.models import AuditoriaConta, Conta, Lancamento, Serie
from financeiro.painel_service import montar_painel
from financeiro.permissao import pode
from superadmin.models import Loja, PlanoAssinatura, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db


HOJE = date(2026, 12, 20)


def base(**extra):
    dados = {
        "nome": "Conta principal",
        "tipo": "corrente",
        "instituicao_codigo": "itau",
        "titular": "Família",
        "saldo_inicial": "100,00",
        "data_saldo": "2026-01-02",
        "cor": "#0B1F3A",
        "icone": "banco",
        "considerar_disponivel": True,
        "ativa": True,
    }
    dados.update(extra)
    return dados


class LeituraContaTests(SimpleTestCase):
    def test_aceita_saldo_negativo_zerado_e_data_anterior(self):
        negativo = ler_conta(base(saldo_inicial="-10,50", data_saldo="2020-05-01"), HOJE)
        self.assertEqual(negativo["saldo_inicial"], Decimal("-10.50"))
        self.assertEqual(negativo["data_saldo"], date(2020, 5, 1))
        self.assertEqual(ler_conta(base(saldo_inicial="0"), HOJE)["saldo_inicial"], Decimal("0.00"))

    def test_rejeita_data_futura_e_instituicao_vazia(self):
        with self.assertRaises(ContaInvalida) as futura:
            ler_conta(base(data_saldo="2026-12-21"), HOJE)
        self.assertIn("data_saldo", futura.exception.erros)
        with self.assertRaises(ContaInvalida) as sem_banco:
            ler_conta(base(instituicao_codigo="", instituicao=""), HOJE)
        self.assertIn("instituicao", sem_banco.exception.erros)

    def test_investimento_fica_fora_do_disponivel_e_carteira_dispensa_agencia(self):
        investimento = ler_conta(base(tipo="investimento", considerar_disponivel=True, icone="investimento"), HOJE)
        self.assertFalse(investimento["considerar_disponivel"])
        carteira = ler_conta(base(tipo="carteira", instituicao_codigo="itau", instituicao="Itaú", agencia="1234", numero="99"), HOJE)
        self.assertEqual(carteira["agencia"], "")
        self.assertEqual(carteira["numero"], "")
        self.assertEqual(carteira["instituicao"], "")
        self.assertEqual(carteira["instituicao_codigo"], "")
        sem_banco = ler_conta(base(tipo="carteira", instituicao_codigo="naoexiste", instituicao="Ignorada"), HOJE)
        self.assertEqual(sem_banco["instituicao_codigo"], "")
        self.assertEqual(sem_banco["instituicao"], "")

    def test_outros_guarda_o_nome_informado(self):
        outra = ler_conta(base(instituicao_codigo="outros", instituicao="Cooperativa Local"), HOJE)
        self.assertEqual(outra["instituicao"], "Cooperativa Local")
        itau = ler_conta(base(instituicao="Nome ignorado"), HOJE)
        self.assertEqual(itau["instituicao"], "Itaú")


class PainelContaTests(SimpleTestCase):
    def test_saldo_inicial_nao_entra_como_receita_e_investimento_nao_duplica(self):
        hoje = date(2026, 12, 20)
        contas = [
            {"id": 1, "nome": "Corrente", "tipo": "corrente", "saldo_inicial": Decimal("-20.00"), "ativa": True, "considerar_disponivel": True},
            {"id": 2, "nome": "Aplicação", "tipo": "investimento", "saldo_inicial": Decimal("200.00"), "ativa": True, "considerar_disponivel": False},
            {"id": 3, "nome": "Antiga", "tipo": "poupanca", "saldo_inicial": Decimal("40.00"), "ativa": False, "considerar_disponivel": True},
        ]
        lancamentos = [{
            "tipo": "receita", "status": "realizado", "valor": Decimal("5.00"), "valor_pago": Decimal("5.00"),
            "pagamento": date(2026, 12, 2), "vencimento": date(2026, 12, 2), "categoria": "Salário",
            "descricao": "Salário", "conta_id": 1, "conta_destino_id": None,
        }, {
            "tipo": "transferencia", "status": "realizado", "valor": Decimal("15.00"), "valor_pago": Decimal("15.00"),
            "pagamento": date(2026, 12, 3), "vencimento": date(2026, 12, 3), "categoria": "",
            "descricao": "Para a aplicação", "conta_id": 1, "conta_destino_id": 2,
        }]
        painel = montar_painel(hoje, "mes_atual", lancamentos, contas)
        self.assertEqual(painel["receitas"], "5.00")
        self.assertEqual(painel["despesas"], "0.00")
        self.assertEqual(painel["saldo"], "-30.00")
        self.assertEqual(painel["saldo_investimentos"], "215.00")
        self.assertEqual(painel["patrimonio"], "225.00")
        self.assertEqual(painel["contas"], 1)
        self.assertEqual([item["id"] for item in painel["saldos"]], [1])
        self.assertEqual(painel["saldos"][0]["saldo"], "-30.00")


def setUpModule():
    from financeiro.tests.schema_teste import garantir_schema_financeiro

    garantir_schema_financeiro()


class ContaPersistidaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("contas-financeiras", password="senha-inicial")
        self.outro = User.objects.create_user("contas-sem-acesso", password="senha-inicial")
        tipo = TipoLoja.objects.create(nome="LWK Financeiro", slug="financeiro-teste-contas", codigo="FINCTA")
        plano = PlanoAssinatura.objects.create(nome="Plano", slug="plano-teste-contas", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="LWK Financeiro",
            slug="lwkfinanceiro-teste-contas",
            atalho="lwk-teste-contas",
            database_name="loja_teste_contas_fin",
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

    def test_permissao_separa_o_administrador_de_quem_nao_tem_acesso(self):
        self.assertTrue(pode(self.user, self.loja, "configurar"))
        self.assertFalse(pode(self.outro, self.loja, "configurar"))
        self.assertFalse(pode(self.outro, self.loja, "ver_painel"))

    def test_saldo_inicial_alterado_com_movimento_exige_confirmacao_e_fica_auditado(self):
        conta = criar(base(), HOJE, self.user.id)
        Lancamento.objects.create(
            tipo="despesa", status="realizado", descricao="Mercado", valor=Decimal("10.00"),
            valor_pago=Decimal("10.00"), data_competencia=HOJE, data_vencimento=HOJE,
            data_pagamento=HOJE, conta=conta,
        )
        with self.assertRaises(AjustePendente):
            atualizar(conta, base(saldo_inicial="80,00"), HOJE, self.user.id)
        self.assertEqual(conta.saldo_inicial, Decimal("100.00"))
        atualizar(conta, base(saldo_inicial="80,00", confirmar_ajuste=True), HOJE, self.user.id)
        conta.refresh_from_db()
        self.assertEqual(conta.saldo_inicial, Decimal("80.00"))
        registro = AuditoriaConta.objects.get(acao="saldo_inicial")
        self.assertEqual(registro.antes["saldo_inicial"], "100.00")
        self.assertEqual(registro.depois["saldo_inicial"], "80.00")
        self.assertEqual(registro.usuario_id, self.user.id)

    def test_conta_com_pagamento_realizado_nao_e_excluida_e_inativa_permanece(self):
        conta = criar(base(nome="Poupança", tipo="poupanca", icone="poupanca"), HOJE, self.user.id)
        Lancamento.objects.create(
            tipo="receita", status="realizado", descricao="Recebido", valor=Decimal("5.00"),
            valor_pago=Decimal("5.00"), data_competencia=HOJE, data_vencimento=HOJE,
            data_pagamento=HOJE, conta=conta,
        )
        with self.assertRaises(ContaProtegida):
            excluir(conta, self.user.id)
        self.assertTrue(conta.pk)
        situacao(conta, False, self.user.id)
        conta.refresh_from_db()
        self.assertFalse(conta.ativa)
        self.assertEqual(conta.saldo_inicial, Decimal("100.00"))

    def test_conta_sem_movimento_pode_ser_excluida(self):
        conta = criar(base(nome="Vazia"), HOJE, self.user.id)
        excluir(conta, self.user.id)
        self.assertFalse(Conta.objects.filter(pk=conta.id).exists())
        self.assertTrue(AuditoriaConta.objects.filter(acao="excluida", conta_nome="Vazia").exists())

    def test_conta_errada_com_previsto_passa_os_lancamentos_para_a_conta_certa(self):
        errada = criar(base(nome="Conta errada"), HOJE, self.user.id)
        certa = criar(base(nome="Conta certa"), HOJE, self.user.id)
        previsto = Lancamento.objects.create(
            tipo="despesa", status="previsto", descricao="Aluguel", valor=Decimal("10.00"),
            data_competencia=HOJE, data_vencimento=HOJE, conta=errada,
        )
        serie = Serie.objects.create(
            modalidade=Serie.RECORRENTE, tipo="despesa", descricao="Aluguel", valor=Decimal("10.00"),
            frequencia="mensal", competencia_inicial=HOJE, primeiro_vencimento=HOJE, conta=errada,
        )
        from financeiro.conta_service import situacao_exclusao

        self.assertTrue(situacao_exclusao(errada)["pode_excluir"])
        self.assertTrue(situacao_exclusao(errada)["exige_substituta"])
        excluir(errada, self.user.id, certa.id)
        previsto.refresh_from_db()
        serie.refresh_from_db()
        self.assertFalse(Conta.objects.filter(pk=errada.id).exists())
        self.assertEqual(previsto.conta_id, certa.id)
        self.assertEqual(serie.conta_id, certa.id)

    def test_conta_prevista_sem_outra_conta_solta_o_lancamento_e_sai(self):
        conta = criar(base(nome="Única"), HOJE, self.user.id)
        previsto = Lancamento.objects.create(
            tipo="despesa", status="previsto", descricao="Luz", valor=Decimal("8.00"),
            data_competencia=HOJE, data_vencimento=HOJE, conta=conta,
        )
        excluir(conta, self.user.id)
        previsto.refresh_from_db()
        self.assertIsNone(previsto.conta_id)
        self.assertFalse(Conta.objects.filter(pk=conta.id).exists())
