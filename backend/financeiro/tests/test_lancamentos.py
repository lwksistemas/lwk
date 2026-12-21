from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from financeiro.conta_service import criar as criar_conta
from financeiro.lancamento_service import (
    LancamentoInvalido,
    LancamentoProtegido,
    cancelar,
    confirmar,
    criar,
    duplicar,
    estornar,
    indicadores,
    listar,
    _saldo_da,
)
from financeiro.models import AuditoriaLancamento, Estorno, Lancamento, PermissaoUsuario
from financeiro.painel_service import saldo_calculado, totais_contas
from financeiro.permissao import pode
from financeiro.tests.schema_teste import garantir_schema_financeiro
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 21)


def setUpModule():
    garantir_schema_financeiro()


def conta(nome, saldo="1000,00", referencia="2026-12-01", tipo="corrente"):
    return criar_conta({
        "nome": nome,
        "tipo": tipo,
        "instituicao_codigo": "bb" if tipo != "carteira" else "",
        "saldo_inicial": saldo,
        "data_saldo": referencia,
        "cor": "#0B1F3A",
        "icone": "banco",
        "considerar_disponivel": True,
    }, HOJE, None)


class LancamentoRegrasTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("lancamentos-fin", password="senha-inicial")
        self.leitura = User.objects.create_user("lancamentos-leitura", password="senha-inicial")
        tipo = TipoLoja.objects.create(nome="Financeiro lan", slug="financeiro-lan", codigo="FINLAN")
        plano = PlanoAssinatura.objects.create(nome="Plano lan", slug="plano-lan", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Conta lan", slug="fin-lan", atalho="finlan", database_name="loja_teste_lan",
            tipo_loja=tipo, plano=plano, owner=self.user, is_active=True, is_blocked=False, senha_foi_alterada=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        ProfissionalUsuario.objects.create(user=self.leitura, loja=self.loja, professional_id=1, perfil=ProfissionalUsuario.PERFIL_CAIXA)
        PermissaoUsuario.objects.create(user_id=self.leitura.id, ver_lancamentos=True)
        self.origem = conta("Corrente")
        self.destino = conta("Poupança", tipo="poupanca")

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def receita(self, **extra):
        dados = {
            "tipo": "receita", "descricao": "Salário", "valor": "500,00", "situacao": "recebido",
            "data_competencia": "2026-12-05", "data_vencimento": "2026-12-05", "data_pagamento": "2026-12-05",
            "conta_id": self.origem.id, "forma": "pix", "chave_idempotencia": extra.pop("chave", ""),
        }
        dados.update(extra)
        return criar(dados, HOJE, self.user.id)

    def test_previsto_nao_altera_saldo_e_realizado_entra_pela_data_efetiva(self):
        criar({
            "tipo": "despesa", "descricao": "Mercado", "valor": "80,00", "situacao": "previsto",
            "data_competencia": "2026-12-20", "data_vencimento": "2026-12-21", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        painel = indicadores(HOJE, "mes_atual", None, None)
        self.assertEqual(painel["despesas_realizadas"]["valor"], "0.00")
        self.assertEqual(painel["despesas_previstas"]["valor"], "80.00")
        self.assertEqual(painel["despesas_previstas"]["quantidade"], 1)
        item, _ = self.receita()
        painel = indicadores(HOJE, "mes_atual", None, None)
        self.assertEqual(painel["receitas_realizadas"]["valor"], "500.00")
        self.assertEqual(painel["resultado"]["valor"], "500.00")
        saldos = totais_contas(
            [{"id": self.origem.id, "tipo": "corrente", "saldo_inicial": Decimal("1000.00"), "data_saldo": date(2026, 12, 1), "ativa": True, "considerar_disponivel": True}],
            [{"tipo": "receita", "status": "realizado", "valor": Decimal("500.00"), "valor_pago": Decimal("500.00"), "pagamento": date(2026, 12, 5), "conta_id": self.origem.id}],
        )
        self.assertEqual(saldos["disponivel"], Decimal("1500.00"))

    def test_transferencia_nao_entra_no_resultado_e_so_realizada_move_os_dois_saldos(self):
        programada, _ = criar({
            "tipo": "transferencia", "descricao": "Reserva", "valor": "200,00", "situacao": "programada",
            "data": "2026-12-18", "conta_id": self.origem.id, "conta_destino_id": self.destino.id,
        }, HOJE, self.user.id)
        self.assertEqual(programada.status, "previsto")
        self.assertIsNone(programada.data_pagamento)
        painel = indicadores(HOJE, "mes_atual", None, None)
        self.assertEqual(painel["transferencias_realizadas"]["quantidade"], 0)
        self.assertEqual(painel["receitas_realizadas"]["valor"], "0.00")
        confirmar(programada, {"data_efetiva": "2026-12-18"}, HOJE, self.user.id)
        painel = indicadores(HOJE, "mes_atual", None, None)
        self.assertEqual(painel["transferencias_realizadas"]["valor"], "200.00")
        self.assertEqual(painel["resultado"]["valor"], "0.00")
        self.assertEqual(listar(HOJE, {"periodo": "mes_atual", "tipo": "transferencia"})["lancamentos"].__len__(), 1)

    def test_origem_igual_ao_destino_e_valor_divergente_sao_recusados(self):
        with self.assertRaises(LancamentoInvalido):
            criar({
                "tipo": "transferencia", "descricao": "Mesma", "valor": "10,00", "situacao": "programada",
                "data": "2026-12-18", "conta_id": self.origem.id, "conta_destino_id": self.origem.id,
            }, HOJE, self.user.id)
        previsto, _ = criar({
            "tipo": "despesa", "descricao": "Conta", "valor": "40,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        with self.assertRaises(LancamentoInvalido):
            confirmar(previsto, {"data_efetiva": "2026-12-21", "valor_efetivo": "30,00"}, HOJE, self.user.id)

    def test_saldo_negativo_exige_confirmacao_explicita(self):
        with self.assertRaises(LancamentoProtegido):
            criar({
                "tipo": "transferencia", "descricao": "Acima", "valor": "1500,00", "situacao": "realizada",
                "data": "2026-12-18", "conta_id": self.origem.id, "conta_destino_id": self.destino.id,
            }, HOJE, self.user.id)
        item, _ = criar({
            "tipo": "transferencia", "descricao": "Acima", "valor": "1500,00", "situacao": "realizada",
            "data": "2026-12-18", "conta_id": self.origem.id, "conta_destino_id": self.destino.id,
            "confirmar_negativo": True,
        }, HOJE, self.user.id)
        self.assertEqual(item.status, "realizado")

    def test_estorno_reabre_a_obrigacao_e_nao_duplica(self):
        item, _ = self.receita()
        estornar(item, {"motivo": "Valor conferido", "data_efetiva": "2026-12-21"}, HOJE, self.user.id)
        item.refresh_from_db()
        self.assertEqual(item.status, "previsto")
        self.assertIsNone(item.data_pagamento)
        self.assertEqual(item.valor, Decimal("500.00"))
        self.assertEqual(Lancamento.objects.count(), 1)
        self.assertEqual(Estorno.objects.count(), 1)
        with self.assertRaises(LancamentoProtegido):
            estornar(item, {"motivo": "De novo", "data_efetiva": "2026-12-21"}, HOJE, self.user.id)
        painel = indicadores(HOJE, "mes_atual", None, None)
        self.assertEqual(painel["receitas_realizadas"]["valor"], "0.00")
        self.assertEqual(painel["receitas_previstas"]["valor"], "500.00")

    def test_estorno_de_transferencia_reverte_os_dois_lados(self):
        item, _ = criar({
            "tipo": "transferencia", "descricao": "Reserva", "valor": "100,00", "situacao": "realizada",
            "data": "2026-12-18", "conta_id": self.origem.id, "conta_destino_id": self.destino.id,
        }, HOJE, self.user.id)
        estornar(item, {"motivo": "Conta errada", "data_efetiva": "2026-12-21"}, HOJE, self.user.id)
        registro = Estorno.objects.get()
        self.assertEqual(registro.efeito_origem, Decimal("100.00"))
        self.assertEqual(registro.efeito_destino, Decimal("-100.00"))
        item.refresh_from_db()
        self.assertEqual(item.status, "previsto")
        self.assertEqual(AuditoriaLancamento.objects.filter(acao="estornada").count(), 1)

    def test_data_anterior_a_referencia_nao_altera_o_saldo_e_o_mesmo_dia_altera(self):
        tardia = conta("Nova", saldo="300,00", referencia="2026-12-20")
        criar({
            "tipo": "receita", "descricao": "Antes", "valor": "50,00", "situacao": "recebido",
            "data_pagamento": "2026-12-10", "conta_id": tardia.id,
        }, HOJE, self.user.id)
        contas = [{"id": tardia.id, "tipo": "corrente", "saldo_inicial": Decimal("300.00"), "data_saldo": date(2026, 12, 20), "ativa": True, "considerar_disponivel": True}]
        anterior = [{"tipo": "receita", "status": "realizado", "valor": Decimal("50"), "valor_pago": Decimal("50"), "pagamento": date(2026, 12, 10), "conta_id": tardia.id}]
        mesmo_dia = [{"tipo": "receita", "status": "realizado", "valor": Decimal("50"), "valor_pago": Decimal("50"), "pagamento": date(2026, 12, 20), "conta_id": tardia.id}]
        self.assertEqual(saldo_calculado(contas[0], *totais_partes(contas, anterior)), Decimal("300.00"))
        self.assertEqual(saldo_calculado(contas[0], *totais_partes(contas, mesmo_dia)), Decimal("350.00"))

    def test_transferencia_respeita_a_referencia_de_cada_conta(self):
        antiga = conta("Antiga", referencia="2026-12-01")
        nova = conta("Nova referência", referencia="2026-12-21")
        contas = [
            {"id": antiga.id, "tipo": "corrente", "saldo_inicial": Decimal("1000"), "data_saldo": date(2026, 12, 1), "ativa": True, "considerar_disponivel": True},
            {"id": nova.id, "tipo": "poupanca", "saldo_inicial": Decimal("1000"), "data_saldo": date(2026, 12, 21), "ativa": True, "considerar_disponivel": True},
        ]
        movimento = [{
            "tipo": "transferencia", "status": "realizado", "valor": Decimal("80"), "valor_pago": Decimal("80"),
            "pagamento": date(2026, 12, 18), "conta_id": antiga.id, "conta_destino_id": nova.id,
        }]
        entradas, saidas = totais_partes(contas, movimento)
        self.assertEqual(saidas.get(antiga.id), Decimal("80"))
        self.assertNotIn(nova.id, entradas)

    def test_requisicao_repetida_devolve_o_mesmo_lancamento(self):
        primeiro, repetido = self.receita(chave="chave-unica")
        segundo, de_novo = self.receita(chave="chave-unica")
        self.assertFalse(repetido)
        self.assertTrue(de_novo)
        self.assertEqual(primeiro.id, segundo.id)
        self.assertEqual(Lancamento.objects.filter(descricao="Salário").count(), 1)

    def test_cancelar_previsto_e_leitura_nao_lanca(self):
        item, _ = criar({
            "tipo": "receita", "descricao": "Freelance", "valor": "90,00", "situacao": "previsto",
            "data_vencimento": "2026-12-30", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        cancelar(item, self.user.id)
        item.refresh_from_db()
        self.assertEqual(item.status, "cancelado")
        copia = duplicar(item, HOJE, self.user.id)
        self.assertEqual(copia.status, "previsto")
        self.assertNotEqual(copia.id, item.id)
        self.assertTrue(pode(self.user, self.loja, "lancar"))
        self.assertFalse(pode(self.leitura, self.loja, "lancar"))
        self.assertTrue(pode(self.leitura, self.loja, "ver_lancamentos"))

    def test_previsto_do_fim_do_mes_aparece_no_mes_atual_sem_mexer_no_saldo(self):
        from financeiro.painel_service import intervalo_periodo

        antes = _saldo_da(self.origem)
        item, _ = criar({
            "tipo": "receita", "descricao": "Representações", "valor": "6750,00", "situacao": "previsto",
            "data_competencia": "2026-12-01", "data_vencimento": "2026-12-31", "conta_id": self.origem.id, "forma": "pix",
        }, HOJE, self.user.id)
        self.assertEqual(item.status, "previsto")
        self.assertIsNone(item.data_pagamento)
        self.assertEqual(_saldo_da(self.origem), antes)
        self.assertEqual(intervalo_periodo(HOJE, "mes_atual")[1], HOJE)
        pagina = listar(HOJE, {"periodo": "mes_atual"})
        self.assertEqual(pagina["periodo"]["fim"], "2026-12-31")
        self.assertEqual([linha["descricao"] for linha in pagina["lancamentos"]], ["Representações"])
        self.assertEqual(pagina["indicadores"]["receitas_previstas"]["valor"], "6750.00")
        self.assertEqual(pagina["indicadores"]["receitas_previstas"]["quantidade"], 1)
        self.assertEqual(pagina["indicadores"]["receitas_realizadas"]["valor"], "0.00")
        self.assertEqual(pagina["indicadores"]["resultado"]["valor"], "0.00")
        realizada = listar(HOJE, {"periodo": "mes_atual", "tipo_data": "realizacao"})
        self.assertEqual(realizada["lancamentos"], [])
        self.assertEqual(realizada["indicadores"]["receitas_previstas"]["valor"], "6750.00")
        with self.assertRaises(LancamentoInvalido):
            criar({
                "tipo": "receita", "descricao": "Automático", "valor": "10,00", "situacao": "previsto",
                "data_vencimento": "2026-12-31", "conta_id": self.origem.id, "forma": "debito_automatico",
            }, HOJE, self.user.id)

    def test_indicador_previsto_nao_segue_o_filtro_de_realizacao_da_lista(self):
        criar({
            "tipo": "despesa", "descricao": "Amanhã", "valor": "15,00", "situacao": "previsto",
            "data_vencimento": "2026-12-21", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        pagina = listar(HOJE, {"periodo": "mes_atual", "tipo_data": "realizacao"})
        self.assertEqual(pagina["lancamentos"], [])
        self.assertEqual(pagina["indicadores"]["despesas_previstas"]["valor"], "15.00")


def totais_partes(contas, lancamentos):
    from financeiro.painel_service import _partes, _referencias

    return _partes(lancamentos, _referencias(contas))
