from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from financeiro.conta_service import criar as criar_conta, extrato
from financeiro.lancamento_service import (
    LancamentoInvalido,
    LancamentoProtegido,
    _banco_da_loja,
    cancelar,
    confirmar,
    criar,
    detalhar,
    duplicar,
    estornar,
    estornar_baixa,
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
            confirmar(previsto, {"data_efetiva": "2026-12-21", "valor_efetivo": "50,00"}, HOJE, self.user.id)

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
        saldo = _saldo_da(self.origem)
        with self.assertRaises(LancamentoInvalido):
            cancelar(item, {}, self.user.id)
        cancelar(item, {"motivo": "Combinado com o cliente"}, self.user.id)
        item.refresh_from_db()
        self.assertEqual(item.status, "cancelado")
        self.assertEqual(item.valor, Decimal("90.00"))
        self.assertEqual(_saldo_da(self.origem), saldo)
        evento = AuditoriaLancamento.objects.get(lancamento=item, acao="cancelada")
        self.assertEqual(evento.depois["motivo"], "Combinado com o cliente")
        self.assertEqual(evento.usuario_id, self.user.id)
        pagina = listar(HOJE, {"periodo": "mes_atual"})
        self.assertEqual(pagina["indicadores"]["receitas_previstas"]["valor"], "0.00")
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

    def test_cancelado_fica_oculto_e_a_busca_acha_o_numero(self):
        aberto, _ = criar({
            "tipo": "receita", "descricao": "Aula", "valor": "100,00", "situacao": "previsto",
            "data_vencimento": "2026-12-21", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        encerrado, _ = criar({
            "tipo": "receita", "descricao": "Aula antiga", "valor": "40,00", "situacao": "previsto",
            "data_vencimento": "2026-12-18", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        cancelar(encerrado, {"motivo": "Não aconteceu"}, self.user.id)
        pagina = listar(HOJE, {"periodo": "mes_atual"})
        self.assertEqual([linha["id"] for linha in pagina["lancamentos"]], [aberto.id])
        self.assertEqual(pagina["indicadores"]["receitas_previstas"]["valor"], "100.00")
        visivel = listar(HOJE, {"periodo": "mes_atual", "exibir_cancelados": "1"})
        self.assertEqual({linha["id"] for linha in visivel["lancamentos"]}, {aberto.id, encerrado.id})
        self.assertEqual(visivel["indicadores"]["receitas_previstas"]["valor"], "100.00")
        self.assertEqual(listar(HOJE, {"periodo": "mes_atual", "exibir_cancelados": "1", "busca": f"nº {encerrado.id}"})["lancamentos"][0]["situacao"], "Cancelado")
        vencido = listar(HOJE, {"periodo": "mes_atual", "situacao": "Vencido"})
        self.assertEqual(vencido["lancamentos"], [])
        atrasado, _ = criar({
            "tipo": "despesa", "descricao": "Conta atrasada", "valor": "12,00", "situacao": "previsto",
            "data_vencimento": "2026-12-10", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        self.assertEqual(listar(HOJE, {"periodo": "mes_atual", "situacao": "Vencido"})["lancamentos"][0]["id"], atrasado.id)
        feita, _ = criar({
            "tipo": "transferencia", "descricao": "Reserva feita", "valor": "8,00", "situacao": "realizada",
            "data_vencimento": "2026-12-21", "data_pagamento": "2026-12-21", "conta_id": self.origem.id, "conta_destino_id": self.destino.id,
        }, HOJE, self.user.id)
        self.assertEqual(detalhar(feita)["situacao"], "Transferido")

    def test_transacao_acompanha_o_banco_da_loja(self):
        self.assertEqual(_banco_da_loja(), "default")
        set_current_tenant_db("loja_isolada")
        self.assertEqual(_banco_da_loja(), "loja_isolada")
        set_current_tenant_db("default")

    def test_duplicar_abre_previsto_sem_gravar_a_realizacao(self):
        item, _ = criar({
            "tipo": "receita", "descricao": "Honorários", "valor": "200,00", "situacao": "recebido",
            "data_competencia": "2026-12-10", "data_vencimento": "2026-12-10", "data_pagamento": "2026-12-10",
            "conta_id": self.origem.id, "forma": "pix", "observacoes": "Nota original",
        }, HOJE, self.user.id)
        antes = _saldo_da(self.origem)
        copia, repetido = criar({
            "tipo": "receita", "descricao": "Honorários revisados", "valor": "180,00", "situacao": "recebido",
            "data_competencia": "2026-12-20", "data_vencimento": "2026-12-28", "data_pagamento": "2026-12-20",
            "conta_id": self.origem.id, "forma": "boleto", "observacoes": "Cópia ajustada",
            "origem_id": item.id, "chave_idempotencia": "copia-honorarios",
            "comprovantes": [{"nome": "nota.pdf", "tipo": "application/pdf", "conteudo": "YQ=="}],
        }, HOJE, self.user.id)
        de_novo, repetiu = criar({
            "tipo": "receita", "descricao": "Honorários revisados", "valor": "180,00", "situacao": "previsto",
            "data_vencimento": "2026-12-28", "conta_id": self.origem.id, "origem_id": item.id,
            "chave_idempotencia": "copia-honorarios",
        }, HOJE, self.user.id)
        self.assertFalse(repetido)
        self.assertTrue(repetiu)
        self.assertEqual(copia.id, de_novo.id)
        self.assertEqual(copia.status, "previsto")
        self.assertIsNone(copia.data_pagamento)
        self.assertEqual(copia.valor_pago, Decimal("0"))
        self.assertEqual(copia.comprovantes.count(), 0)
        self.assertEqual(_saldo_da(self.origem), antes)
        historia = detalhar(copia)["historico"]
        self.assertEqual(historia[0]["acao"], "duplicada")
        self.assertEqual(historia[0]["origem"], item.id)
        self.assertEqual(Lancamento.objects.filter(descricao="Honorários revisados").count(), 1)

    def test_cancelar_despesa_e_transferencia_programada_preserva_o_saldo(self):
        saldo = _saldo_da(self.origem)
        despesa, _ = criar({
            "tipo": "despesa", "descricao": "Aluguel", "valor": "40,00", "situacao": "previsto",
            "data_vencimento": "2026-12-25", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        transferencia, _ = criar({
            "tipo": "transferencia", "descricao": "Reserva", "valor": "25,00", "situacao": "programada",
            "data_vencimento": "2026-12-26", "conta_id": self.origem.id, "conta_destino_id": self.destino.id,
        }, HOJE, self.user.id)
        cancelar(despesa, {"motivo": "Conta errada"}, self.user.id)
        cancelar(transferencia, {"motivo": "Data errada"}, self.user.id)
        despesa.refresh_from_db()
        transferencia.refresh_from_db()
        self.assertEqual(despesa.status, "cancelado")
        self.assertEqual(transferencia.status, "cancelado")
        self.assertEqual(despesa.descricao, "Aluguel")
        self.assertEqual(_saldo_da(self.origem), saldo)
        self.assertEqual(_saldo_da(self.destino), saldo)
        pagina = listar(HOJE, {"periodo": "mes_atual"})
        self.assertEqual(pagina["indicadores"]["despesas_previstas"]["valor"], "0.00")
        outra = Loja.objects.create(
            nome="Outra lan", slug="fin-lan-2", atalho="finlan2", database_name="loja_teste_lan_2",
            tipo_loja=self.loja.tipo_loja, plano=self.loja.plano, owner=self.user, is_active=True,
        )
        set_current_loja_id(outra.id)
        self.assertFalse(Lancamento.objects.filter(pk=despesa.id).exists())
        set_current_loja_id(self.loja.id)

    def test_ciclo_de_confirmacao_e_estorno_atualiza_indicadores(self):
        saldo = _saldo_da(self.origem)
        receita, _ = criar({
            "tipo": "receita", "descricao": "Consulta", "valor": "70,00", "situacao": "previsto",
            "data_vencimento": "2026-12-21", "conta_id": self.origem.id, "forma": "pix",
        }, HOJE, self.user.id)
        confirmar(receita, {"data_efetiva": "2026-12-21", "valor_efetivo": "70,00", "forma": "dinheiro"}, HOJE, self.user.id)
        self.assertEqual(_saldo_da(self.origem), saldo + Decimal("70"))
        pagina = listar(HOJE, {"periodo": "mes_atual"})
        self.assertEqual(pagina["indicadores"]["receitas_realizadas"]["valor"], "70.00")
        self.assertEqual(pagina["indicadores"]["receitas_previstas"]["valor"], "0.00")
        estornar(receita, {"motivo": "Valor lançado na conta errada", "data_efetiva": "2026-12-21"}, HOJE, self.user.id)
        receita.refresh_from_db()
        self.assertEqual(receita.status, "previsto")
        self.assertEqual(_saldo_da(self.origem), saldo)
        historia = detalhar(receita)["historico"]
        self.assertEqual([evento["acao"] for evento in historia], ["criada", "confirmada", "estornada"])
        self.assertEqual(historia[-1]["motivo"], "Valor lançado na conta errada")
        outra_loja = set_current_loja_id
        outra_loja(None)
        self.assertFalse(Lancamento.objects.filter(pk=receita.id).exists())
        set_current_loja_id(self.loja.id)


    def test_despesa_pagamento_estorno_e_tres_comprovantes(self):
        saldo = _saldo_da(self.origem)
        despesa, _ = criar({
            "tipo": "despesa", "descricao": "Mercado", "valor": "30,00", "situacao": "previsto",
            "data_vencimento": "2026-12-21", "conta_id": self.origem.id, "forma": "pix",
            "comprovantes": [
                {"nome": "nota.pdf", "tipo": "application/pdf", "conteudo": "YQ=="},
                {"nome": "foto.jpg", "tipo": "image/jpeg", "conteudo": "Yg=="},
                {"nome": "cupom.png", "tipo": "image/png", "conteudo": "Yw=="},
            ],
        }, HOJE, self.user.id)
        self.assertEqual(_saldo_da(self.origem), saldo)
        self.assertEqual(despesa.comprovantes.count(), 3)
        nomes = [anexo["nome"] for anexo in detalhar(despesa)["comprovantes"]]
        self.assertEqual(nomes, ["nota.pdf", "foto.jpg", "cupom.png"])
        confirmar(despesa, {
            "data_efetiva": "2026-12-21", "valor_efetivo": "30,00", "forma": "debito",
            "comprovantes": [{"nome": "extra.pdf", "tipo": "application/pdf", "conteudo": "ZA=="}],
        }, HOJE, self.user.id)
        baixa = despesa.baixas.get()
        self.assertEqual([anexo.nome for anexo in baixa.comprovantes.all()], ["extra.pdf"])
        self.assertEqual(despesa.comprovantes.filter(baixa__isnull=True).count(), 3)
        with self.assertRaises(LancamentoInvalido):
            from financeiro.lancamento_service import _anexar
            _anexar(despesa, [
                {"nome": "a.pdf", "tipo": "application/pdf", "conteudo": "YQ=="},
                {"nome": "b.pdf", "tipo": "application/pdf", "conteudo": "Yg=="},
                {"nome": "c.pdf", "tipo": "application/pdf", "conteudo": "Yw=="},
            ], self.user.id, baixa=baixa)
        self.assertEqual(_saldo_da(self.origem), saldo - Decimal("30"))
        painel = indicadores(HOJE, "mes_atual", None, None)
        self.assertEqual(painel["despesas_realizadas"]["valor"], "30.00")
        self.assertEqual(painel["despesas_previstas"]["valor"], "0.00")
        self.assertEqual(painel["receitas_realizadas"]["valor"], "0.00")
        estornar(despesa, {"motivo": "Compra cancelada", "data_efetiva": "2026-12-21"}, HOJE, self.user.id)
        despesa.refresh_from_db()
        self.assertEqual(despesa.status, "previsto")
        self.assertEqual(despesa.valor, Decimal("30.00"))
        self.assertEqual(_saldo_da(self.origem), saldo)
        self.assertEqual(despesa.comprovantes.count(), 4)
        baixa.refresh_from_db()
        self.assertEqual(baixa.comprovantes.count(), 1)
        self.assertTrue(baixa.estornada)
        historia = [evento["acao"] for evento in detalhar(despesa)["historico"]]
        self.assertEqual(historia, ["criada", "confirmada", "estornada"])
        pagina = listar(HOJE, {"periodo": "mes_atual", "busca": f"nº {despesa.id}"})
        self.assertEqual(pagina["lancamentos"][0]["id"], despesa.id)

    def test_extrato_separa_baixas_e_mantem_uma_obrigacao(self):
        previsto, _ = criar({
            "tipo": "despesa", "descricao": "Financiamento", "valor": "1800,00", "situacao": "previsto",
            "data_competencia": "2027-01-01", "data_vencimento": "2027-01-05", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        self.assertEqual(extrato(self.origem)["itens"], [])
        self.assertEqual(extrato(self.origem)["saldo_atual"], "1000.00")
        for valor, dia in (("800,00", "2026-12-10"), ("500,00", "2026-12-12"), ("500,00", "2026-12-15")):
            confirmar(previsto, {"data_efetiva": dia, "valor_efetivo": valor}, HOJE, self.user.id)
        self.assertEqual(Lancamento.objects.filter(descricao="Financiamento").count(), 1)
        dados = extrato(self.origem)
        self.assertEqual([item["valor"] for item in dados["itens"]], ["800.00", "500.00", "500.00"])
        self.assertEqual([item["natureza"] for item in dados["itens"]], ["pagamento", "pagamento", "pagamento"])
        self.assertTrue(all(item["parcial"] and item["numero"] == previsto.id and item["baixa_id"] for item in dados["itens"]))
        self.assertEqual([item["data"] for item in dados["itens"]], ["2026-12-10", "2026-12-12", "2026-12-15"])
        self.assertEqual(dados["itens"][0]["saldo"], "200.00")
        self.assertEqual(dados["itens"][-1]["saldo"], "-800.00")
        self.assertEqual(dados["saldo_atual"], "-800.00")
        primeira = previsto.baixas.order_by("id").first()
        estornar_baixa(previsto, primeira.id, {"motivo": "Valor lançado a maior"}, HOJE, self.user.id)
        dados = extrato(self.origem)
        self.assertEqual(len(dados["itens"]), 4)
        estorno = dados["itens"][-1]
        self.assertEqual(estorno["natureza"], "estorno")
        self.assertEqual(estorno["sentido"], "entrada")
        self.assertEqual(estorno["valor"], "800.00")
        self.assertEqual(estorno["saldo"], "0.00")
        self.assertEqual(estorno["baixa_id"], primeira.id)
        self.assertEqual(dados["itens"][-1]["saldo"], dados["saldo_atual"])
        self.assertEqual(dados["saldo_atual"], "0.00")
        self.assertEqual(Lancamento.objects.filter(descricao="Financiamento").count(), 1)

    def test_extrato_de_transferencia_estorno_e_data_anterior(self):
        programada, _ = criar({
            "tipo": "transferencia", "descricao": "Reserva", "valor": "100,00", "situacao": "programada",
            "data": "2026-12-18", "conta_id": self.origem.id, "conta_destino_id": self.destino.id,
        }, HOJE, self.user.id)
        self.assertEqual(extrato(self.origem)["itens"], [])
        confirmar(programada, {"data_efetiva": "2026-12-18"}, HOJE, self.user.id)
        self.assertEqual(extrato(self.origem)["itens"][0]["sentido"], "saida")
        self.assertEqual(extrato(self.destino)["itens"][0]["sentido"], "entrada")
        self.assertEqual(extrato(self.origem)["itens"][0]["saldo"], "900.00")
        estornar(programada, {"motivo": "Conta errada", "data_efetiva": "2026-12-20"}, HOJE, self.user.id)
        origem = extrato(self.origem)
        self.assertEqual([item["natureza"] for item in origem["itens"]], ["transferencia", "estorno"])
        self.assertEqual(origem["itens"][1]["data"], "2026-12-20")
        self.assertEqual(origem["itens"][1]["saldo"], "1000.00")
        self.assertEqual(origem["saldo_atual"], "1000.00")
        self.assertEqual(extrato(self.destino)["saldo_atual"], "1000.00")
        antigo, _ = criar({
            "tipo": "despesa", "descricao": "Antes da referência", "valor": "50,00", "situacao": "previsto",
            "data_competencia": "2026-11-01", "data_vencimento": "2026-11-20", "conta_id": self.origem.id,
        }, HOJE, self.user.id)
        confirmar(antigo, {"data_efetiva": "2026-11-20", "valor_efetivo": "50,00"}, HOJE, self.user.id)
        dados = extrato(self.origem)
        anterior = next(item for item in dados["itens"] if "Antes" in item["descricao"])
        self.assertFalse(anterior["entra_no_saldo"])
        self.assertEqual(dados["saldo_atual"], "1000.00")
        self.assertEqual(dados["itens"][-1]["saldo"], "1000.00")
        recorte = extrato(self.origem, date(2026, 12, 18), date(2026, 12, 18))
        self.assertEqual([item["descricao"] for item in recorte["itens"]], ["Reserva"])
        self.assertEqual(recorte["saldo_periodo_inicial"], "1000.00")
        self.assertEqual(recorte["saldo_periodo_final"], "900.00")
        self.assertEqual(recorte["total_entradas"], "0.00")
        self.assertEqual(recorte["total_saidas"], "100.00")
        self.assertEqual(recorte["saldo_atual"], "1000.00")
        self.assertEqual(extrato(self.origem)["saldo_periodo_final"], extrato(self.origem)["saldo_atual"])

    def test_pago_no_periodo_considera_pagamento_integral_sem_baixa(self):
        criar({
            "tipo": "despesa", "descricao": "Carro Combustível", "valor": "167,40", "situacao": "pago",
            "data_competencia": "2026-12-01", "data_vencimento": "2026-12-22", "data_pagamento": "2026-12-22",
            "conta_id": self.origem.id, "forma": "pix",
        }, date(2026, 12, 22), self.user.id)
        pagina = listar(date(2026, 12, 22), {"tipo": "despesa", "periodo": "mes_atual"})
        self.assertEqual(pagina["indicadores"]["despesas_realizadas"]["valor"], "167.40")
        self.assertEqual(pagina["obrigacoes"]["realizado_periodo"], "167.40")
        fora = listar(date(2026, 12, 22), {"tipo": "despesa", "periodo": "mes_passado"})
        self.assertEqual(fora["obrigacoes"]["realizado_periodo"], "0.00")

    def test_recebido_no_periodo_considera_parcial_e_estorno_sem_duplicar(self):
        item, _ = criar({
            "tipo": "receita", "descricao": "Serviço", "valor": "100,00", "situacao": "previsto",
            "data_vencimento": "2026-12-20", "conta_id": self.origem.id, "forma": "pix",
        }, HOJE, self.user.id)
        confirmar(item, {"data_pagamento": "2026-12-21", "valor_efetivo": "40,00", "conta_id": self.origem.id}, HOJE, self.user.id)
        pagina = listar(HOJE, {"tipo": "receita", "periodo": "mes_atual"})
        self.assertEqual(pagina["obrigacoes"]["parcial"], "60.00")
        self.assertEqual(pagina["obrigacoes"]["realizado_periodo"], "40.00")
        confirmar(item, {"data_pagamento": "2026-12-21", "conta_id": self.origem.id}, HOJE, self.user.id)
        integral = listar(HOJE, {"tipo": "receita", "periodo": "mes_atual"})
        self.assertEqual(integral["obrigacoes"]["realizado_periodo"], "100.00")
        estornar(item, {"motivo": "Recebimento indevido", "data_efetiva": "2026-12-21"}, HOJE, self.user.id)
        depois = listar(HOJE, {"tipo": "receita", "periodo": "mes_atual"})
        self.assertEqual(depois["obrigacoes"]["realizado_periodo"], "0.00")

    def test_indicador_a_vencer_respeita_o_mes_e_todos_os_vencimentos(self):
        criar({
            "tipo": "despesa", "descricao": "Aluguel janeiro", "valor": "2047,70", "situacao": "previsto",
            "data_competencia": "2027-01-05", "data_vencimento": "2027-01-10", "conta_id": self.origem.id, "forma": "boleto",
        }, HOJE, self.user.id)
        criar({
            "tipo": "despesa", "descricao": "Mercado pago", "valor": "80,00", "situacao": "pago",
            "data_competencia": "2026-12-10", "data_vencimento": "2026-12-10", "data_pagamento": "2026-12-10",
            "conta_id": self.origem.id, "forma": "pix",
        }, HOJE, self.user.id)
        mes = listar(HOJE, {"tipo": "despesa", "periodo": "mes_atual", "sem_cartao": "1", "tipo_data": "vencimento"})
        self.assertEqual(mes["obrigacoes"]["a_vencer"], "0.00")
        self.assertEqual(mes["obrigacoes"]["total_aberto"], "0.00")
        self.assertEqual([item["descricao"] for item in mes["lancamentos"]], ["Mercado pago"])
        aberto = listar(HOJE, {"tipo": "despesa", "periodo": "mes_atual", "sem_cartao": "1", "obrigacao": "a_vencer"})
        self.assertEqual(aberto["lancamentos"], [])
        todos = listar(HOJE, {"tipo": "despesa", "periodo": "todos", "sem_cartao": "1", "obrigacao": "a_vencer"})
        self.assertEqual([item["descricao"] for item in todos["lancamentos"]], ["Aluguel janeiro"])
        self.assertEqual(todos["obrigacoes"]["a_vencer"], "2047.70")
        pago = listar(HOJE, {"tipo": "despesa", "periodo": "mes_atual", "sem_cartao": "1", "obrigacao": "realizado"})
        self.assertEqual([item["descricao"] for item in pago["lancamentos"]], ["Mercado pago"])


def totais_partes(contas, lancamentos):
    from financeiro.painel_service import _partes, _referencias

    return _partes(lancamentos, _referencias(contas))
