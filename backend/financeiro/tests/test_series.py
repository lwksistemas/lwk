from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from financeiro.conta_service import criar as criar_conta
from financeiro.lancamento_service import confirmar, detalhar, estornar_baixa, indicadores, listar
from financeiro.models import Lancamento, PermissaoUsuario, Serie
from financeiro.painel_service import montar_painel
from financeiro.serie_service import (
    competencia_da,
    criar_serie,
    editar,
    encerrar,
    historico_serie,
    ocorrencias,
    pausar,
    reativar,
    vencimento_da,
)
from financeiro.tests.schema_teste import garantir_schema_financeiro
from superadmin.models import Loja, PlanoAssinatura, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 21)


def setUpModule():
    garantir_schema_financeiro()


class SerieRegrasTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("series-fin", password="senha-inicial")
        tipo = TipoLoja.objects.create(nome="Financeiro ser", slug="financeiro-ser", codigo="FINSER")
        plano = PlanoAssinatura.objects.create(nome="Plano ser", slug="plano-ser", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Conta ser", slug="fin-ser", atalho="finser", database_name="loja_teste_ser",
            tipo_loja=tipo, plano=plano, owner=self.user, is_active=True, is_blocked=False, senha_foi_alterada=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        PermissaoUsuario.objects.create(user_id=self.user.id, ver_lancamentos=True, lancar=True)
        self.conta = criar_conta({
            "nome": "Corrente", "tipo": "corrente", "instituicao_codigo": "bb", "saldo_inicial": "240,00", "data_saldo": "2026-12-01",
            "cor": "#0B1F3A", "icone": "banco", "considerar_disponivel": True,
        }, HOJE, self.user.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def test_competencia_grava_o_primeiro_dia_e_mostra_o_mes(self):
        from financeiro.lancamento_service import criar

        item, _ = criar({
            "tipo": "despesa", "descricao": "Casa", "valor": "1800,00", "situacao": "previsto",
            "data_competencia": "2027-01-15", "data_vencimento": "2027-01-05", "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        self.assertEqual(item.data_competencia, date(2027, 1, 1))
        self.assertEqual(detalhar(item)["competencia"], "01/2027")

    def test_vencimento_31_recua_no_mes_curto_e_volta_depois(self):
        serie = Serie(primeiro_vencimento=date(2024, 1, 31), dia_vencimento=31, frequencia="mensal", ultimo_dia_mes=False)
        self.assertEqual(vencimento_da(serie, 1), date(2024, 2, 29))
        self.assertEqual(vencimento_da(serie, 2), date(2024, 3, 31))
        comum = Serie(primeiro_vencimento=date(2023, 1, 31), dia_vencimento=31, frequencia="mensal")
        self.assertEqual(vencimento_da(comum, 1), date(2023, 2, 28))
        self.assertEqual(vencimento_da(comum, 2), date(2023, 3, 31))

    def test_competencia_pode_ficar_um_mes_antes_do_vencimento(self):
        serie = Serie(
            primeiro_vencimento=date(2027, 1, 5), competencia_inicial=date(2026, 12, 1),
            dia_vencimento=5, frequencia="mensal",
        )
        self.assertEqual(competencia_da(serie, date(2027, 1, 5)), date(2026, 12, 1))
        self.assertEqual(competencia_da(serie, date(2027, 2, 5)), date(2027, 1, 1))
        virada = Serie(primeiro_vencimento=date(2026, 12, 5), dia_vencimento=5, frequencia="mensal", competencia_inicial=date(2026, 12, 1))
        self.assertEqual(vencimento_da(virada, 1), date(2027, 1, 5))

    def test_recorrencia_mensal_sem_fim_nao_repete_nem_gera_infinito(self):
        criada = criar_serie({
            "previa_confirmada": True, "modalidade": "recorrente", "tipo": "despesa", "descricao": "FINANCIAMENTO CASA",
            "valor": "1800,00", "valor_modo": "fixo", "frequencia": "mensal",
            "competencia_inicial": "2027-01-01", "primeiro_vencimento": "2027-01-05",
            "termino": "sem_fim", "conta_id": self.conta.id, "chave_idempotencia": "casa-1",
        }, HOJE, self.user.id)
        linhas = list(Lancamento.objects.filter(serie_id=criada["id"]).order_by("ocorrencia"))
        self.assertGreaterEqual(len(linhas), 12)
        self.assertLess(len(linhas), 40)
        self.assertEqual(linhas[0].data_competencia, date(2027, 1, 1))
        self.assertEqual(linhas[0].data_vencimento, date(2027, 1, 5))
        self.assertEqual(linhas[3].data_vencimento, date(2027, 4, 5))
        self.assertEqual(linhas[0].id != linhas[1].id, True)
        de_novo = criar_serie({
            "previa_confirmada": True, "modalidade": "recorrente", "tipo": "despesa", "descricao": "FINANCIAMENTO CASA",
            "valor": "1800,00", "frequencia": "mensal", "competencia_inicial": "2027-01-01",
            "primeiro_vencimento": "2027-01-05", "termino": "sem_fim", "conta_id": self.conta.id,
            "chave_idempotencia": "casa-1",
        }, HOJE, self.user.id)
        self.assertEqual(de_novo["id"], criada["id"])
        self.assertEqual(Lancamento.objects.filter(serie_id=criada["id"]).count(), len(linhas))

    def test_frequencias_e_personalizada(self):
        base = dict(primeiro_vencimento=date(2027, 1, 5), dia_vencimento=5, competencia_inicial=date(2027, 1, 1))
        self.assertEqual(vencimento_da(Serie(frequencia="diaria", **base), 10), date(2027, 1, 15))
        self.assertEqual(vencimento_da(Serie(frequencia="semanal", **base), 2), date(2027, 1, 19))
        self.assertEqual(vencimento_da(Serie(frequencia="quinzenal", **base), 2), date(2027, 2, 2))
        self.assertEqual(vencimento_da(Serie(frequencia="anual", **base), 2), date(2029, 1, 5))
        cada = Serie(frequencia="personalizada", intervalo=2, unidade="meses", **base)
        self.assertEqual(vencimento_da(cada, 3), date(2027, 7, 5))

    def test_parcelas_fecham_os_centavos_sem_lancamento_pai(self):
        criada = criar_serie({
            "previa_confirmada": True, "modalidade": "parcelado", "tipo": "despesa", "descricao": "Equipamento",
            "valor_total": "100,00", "quantidade": 3, "frequencia": "mensal",
            "competencia_inicial": "2027-01-01", "primeiro_vencimento": "2027-01-10",
            "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        linhas = list(Lancamento.objects.filter(serie_id=criada["id"]).order_by("ocorrencia"))
        self.assertEqual(len(linhas), 3)
        self.assertEqual(sum(item.valor for item in linhas), Decimal("100.00"))
        self.assertEqual(linhas[-1].valor, Decimal("33.34"))
        self.assertEqual(linhas[1].parcelas, 3)
        self.assertEqual(Serie.objects.get(pk=criada["id"]).ocorrencias.count(), 3)

    def test_valor_variavel_altera_so_a_ocorrencia(self):
        criada = criar_serie({
            "previa_confirmada": True, "modalidade": "recorrente", "tipo": "despesa", "descricao": "Energia", "valor": "200,00",
            "valor_modo": "variavel", "frequencia": "mensal", "termino": "quantidade", "quantidade": 3,
            "competencia_inicial": "2027-01-01", "primeiro_vencimento": "2027-01-10", "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        primeira = Lancamento.objects.get(serie_id=criada["id"], ocorrencia=1)
        editar(primeira, {"valor": "240,00", "alcance": "somente"}, HOJE, self.user.id)
        valores = list(Lancamento.objects.filter(serie_id=criada["id"]).order_by("ocorrencia").values_list("valor", flat=True))
        self.assertEqual(valores, [Decimal("240.00"), Decimal("200.00"), Decimal("200.00")])

    def test_pausa_reativacao_e_encerramento_nao_apagam(self):
        criada = criar_serie({
            "previa_confirmada": True, "modalidade": "recorrente", "tipo": "despesa", "descricao": "Internet", "valor": "100,00",
            "frequencia": "mensal", "termino": "quantidade", "quantidade": 4,
            "competencia_inicial": "2026-12-01", "primeiro_vencimento": "2026-12-25", "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        serie = Serie.objects.get(pk=criada["id"])
        primeira = Lancamento.objects.get(serie=serie, ocorrencia=1)
        editar(primeira, {"alcance": "serie", "descricao": "Internet", "valor": "110,00"}, HOJE, self.user.id)
        serie.refresh_from_db()
        pausar(serie, HOJE, self.user.id)
        self.assertEqual(Lancamento.objects.filter(serie=serie).count(), 4)
        self.assertTrue(Lancamento.objects.filter(serie=serie, suspensa=True).exists())
        self.assertEqual(listar(HOJE, {"periodo": "anual", "busca": "Internet"})["lancamentos"], [])
        reativar(serie, {"data_retomada": "2027-02-01"}, HOJE, self.user.id)
        self.assertFalse(Lancamento.objects.filter(serie=serie, data_vencimento__gte=date(2027, 2, 1), suspensa=True).exists())
        encerrar(serie, HOJE, self.user.id)
        self.assertEqual(Serie.objects.get(pk=serie.id).situacao, "encerrada")
        self.assertTrue(Lancamento.objects.filter(serie=serie, status="cancelado").exists())
        self.assertEqual(Lancamento.objects.filter(serie=serie).count(), 4)
        historico = historico_serie(serie)
        operacoes = [item["operacao"] for item in historico]
        self.assertEqual(operacoes, ["Encerramento", "Reativação", "Pausa", "Alteração", "Criação"])
        self.assertEqual(len(historico), serie.auditorias.count())
        self.assertTrue(all(item["usuario"] for item in historico))
        serie.auditorias.filter(acao="criada").delete()
        self.assertNotIn("Criação", [item["operacao"] for item in historico_serie(serie)])

    def test_baixa_parcial_estorno_e_quitacao(self):
        from financeiro.lancamento_service import criar

        item, _ = criar({
            "tipo": "despesa", "descricao": "Parcial", "valor": "1800,00", "situacao": "previsto",
            "data_vencimento": "2027-01-05", "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        confirmar(item, {"data_efetiva": "2026-12-21", "valor_efetivo": "800,00"}, HOJE, self.user.id)
        item.refresh_from_db()
        self.assertEqual(item.status, "previsto")
        self.assertEqual(detalhar(item)["situacao"], "Parcial")
        self.assertEqual(detalhar(item)["restante"], "1000.00")
        painel = indicadores(HOJE, "mes_atual", None, None)
        self.assertEqual(painel["despesas_realizadas"]["valor"], "800.00")
        self.assertEqual(painel["despesas_previstas"]["valor"], "0.00")
        baixa = item.baixas.get()
        estornar_baixa(item, baixa.id, {"motivo": "Valor errado"}, HOJE, self.user.id)
        item.refresh_from_db()
        self.assertEqual(item.valor_pago, Decimal("0"))
        self.assertTrue(item.baixas.get().estornada)
        confirmar(item, {"data_efetiva": "2026-12-21", "valor_efetivo": "1800,00"}, HOJE, self.user.id)
        item.refresh_from_db()
        self.assertEqual(item.status, "realizado")
        self.assertEqual(detalhar(item)["situacao"], "Pago")

    def test_fluxo_muda_so_na_data_do_vencimento(self):
        from financeiro.lancamento_service import criar

        criar({
            "tipo": "receita", "descricao": "Salário", "valor": "6750,00", "situacao": "previsto",
            "data_vencimento": "2026-12-31", "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        criar({
            "tipo": "despesa", "descricao": "Casa", "valor": "1800,00", "situacao": "previsto",
            "data_vencimento": "2027-01-05", "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        contas = [{
            "id": self.conta.id, "nome": "Corrente", "tipo": "corrente", "saldo_inicial": Decimal("240.00"),
            "ativa": True, "considerar_disponivel": True, "data_saldo": date(2026, 12, 1),
        }]
        movimentos = [
            {
                "tipo": item.tipo, "status": item.status, "valor": item.valor, "valor_pago": item.valor_pago,
                "pagamento": item.data_pagamento, "vencimento": item.data_vencimento, "conta_id": item.conta_id,
                "descricao": item.descricao, "categoria": "",
            }
            for item in Lancamento.objects.all()
        ]
        pontos = {ponto["data"]: ponto["saldo"] for ponto in montar_painel(HOJE, "mes_atual", movimentos, contas)["fluxo"]["pontos"]}
        self.assertEqual(pontos["2026-12-21"], "240.00")
        self.assertEqual(pontos["2026-12-31"], "6990.00")
        self.assertEqual(pontos["2027-01-05"], "5190.00")

    def test_aviso_interno_nao_repete_e_ignora_liquidado(self):
        from financeiro.aviso_service import listar_avisos, salvar_preferencia
        from financeiro.lancamento_service import criar
        from financeiro.models import Aviso

        salvar_preferencia({"ativo": True, "no_dia": True, "um_dia": False, "tres_dias": False}, self.user.id)
        item, _ = criar({
            "tipo": "despesa", "descricao": "Conta de luz", "valor": "150,00", "situacao": "previsto",
            "data_vencimento": HOJE.isoformat(), "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        self.assertEqual(len(listar_avisos(HOJE, self.user)["avisos"]), 1)
        self.assertEqual(len(listar_avisos(HOJE, self.user)["avisos"]), 1)
        self.assertEqual(Aviso.objects.count(), 1)
        confirmar(item, {"data_efetiva": HOJE.isoformat(), "valor_efetivo": "150,00"}, HOJE, self.user.id)
        self.assertEqual(listar_avisos(HOJE, self.user)["avisos"], [])

    def test_ocorrencias_da_previa_somam_o_total(self):
        serie = Serie(
            modalidade=Serie.PARCELADO, tipo="despesa", descricao="Curso", valor=Decimal("3600.00"),
            frequencia="mensal", competencia_inicial=date(2027, 1, 1), primeiro_vencimento=date(2027, 1, 10),
            dia_vencimento=10, termino=Serie.QUANTIDADE, quantidade=6,
        )
        linhas = ocorrencias(serie, date(2027, 12, 31), 20)
        self.assertEqual(len(linhas), 6)
        self.assertEqual(sum(Decimal(linha["valor"]) for linha in linhas), Decimal("3600.00"))
        self.assertEqual(linhas[0]["competencia"], "2027-01-01")
        self.assertEqual(linhas[5]["vencimento"], "2027-06-10")
