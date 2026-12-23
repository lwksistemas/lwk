"""Indicadores e períodos de contas a pagar e a receber, só com dados fictícios."""
from datetime import date
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.conta_service import criar as criar_conta
from financeiro.lancamento_service import _intervalo, confirmar, criar, listar
from financeiro.models import Lancamento, PermissaoUsuario
from financeiro.permissao import marcas_do_perfil
from financeiro.serie_service import criar_serie
from financeiro.sessao_service import criar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.views import LancamentosView
from financeiro.visao_service import resolver
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 23)


def setUpModule():
    garantir_schema_financeiro()


class ObrigacoesPeriodoTests(TestCase):
    def setUp(self):
        self.felix = User.objects.create_user("felix-obrig", password="senha-inicial", first_name="Felix")
        self.marina = User.objects.create_user("marina-obrig", password="senha-inicial", first_name="Marina")
        tipo = TipoLoja.objects.create(nome="Financeiro obrig", slug="financeiro-obrig", codigo="FINOBR")
        plano = PlanoAssinatura.objects.create(nome="Plano obrig", slug="plano-obrig", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Casa obrig", slug="fin-obrig", atalho="finobrig", database_name="loja_teste_obrig",
            tipo_loja=tipo, plano=plano, owner=self.felix, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        self.vizinha = Loja.objects.create(
            nome="Outra obrig", slug="fin-obrig-b", atalho="finobrigb", database_name="loja_teste_obrig_b",
            tipo_loja=tipo, plano=plano, owner=User.objects.create_user("outro-obrig", password="senha-inicial"),
            is_active=True, is_blocked=False, senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        ProfissionalUsuario.objects.create(user=self.marina, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("gestor")
        PermissaoUsuario.objects.create(user_id=self.marina.id, perfil="gestor", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        self.conta = criar_conta({
            "nome": "Corrente fictícia", "tipo": "corrente", "instituicao_codigo": "bb",
            "saldo_inicial": "1000,00", "data_saldo": "2026-12-01", "cor": "#0B1F3A",
            "icone": "banco", "considerar_disponivel": True,
        }, HOJE, self.felix.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def _pagar(self, periodo, **extra):
        params = {"tipo": "despesa", "periodo": periodo, "sem_cartao": "1", "tipo_data": "vencimento"}
        params.update(extra)
        return listar(HOJE, params)

    def _receber(self, periodo, **extra):
        params = {"tipo": "receita", "periodo": periodo, "tipo_data": "vencimento"}
        params.update(extra)
        return listar(HOJE, params)

    def test_parcelas_futuras_nao_entram_no_mes_atual(self):
        criar_serie({
            "previa_confirmada": True, "modalidade": "parcelado", "tipo": "despesa",
            "descricao": "Notebook fictício", "valor_total": "3000,00", "valor_modo": "total",
            "frequencia": "mensal", "competencia_inicial": "2026-12-01", "primeiro_vencimento": "2027-01-10",
            "quantidade": 3, "termino": "quantidade", "conta_id": self.conta.id, "chave_idempotencia": "parc-1",
        }, HOJE, self.felix.id)
        mes = self._pagar("mes_atual")
        self.assertEqual(mes["obrigacoes"]["a_vencer"], "0.00")
        self.assertEqual(mes["obrigacoes"]["total_aberto"], "0.00")
        self.assertEqual(mes["lancamentos"], [])
        janeiro = self._pagar("proximo_mes")
        self.assertEqual(janeiro["obrigacoes"]["a_vencer"], "1000.00")
        self.assertEqual(janeiro["obrigacoes"]["total_aberto"], "1000.00")
        self.assertEqual(len(janeiro["lancamentos"]), 1)
        todos = self._pagar("todos")
        self.assertEqual(todos["obrigacoes"]["a_vencer"], "3000.00")
        self.assertEqual(todos["obrigacoes"]["total_aberto"], "3000.00")
        self.assertEqual(len(todos["lancamentos"]), 3)

    def test_receita_recorrente_respeita_o_periodo(self):
        criar_serie({
            "previa_confirmada": True, "modalidade": "recorrente", "tipo": "receita",
            "descricao": "Aluguel recebido fictício", "valor": "1500,00", "valor_modo": "fixo",
            "frequencia": "mensal", "competencia_inicial": "2026-12-01", "primeiro_vencimento": "2026-12-28",
            "termino": "quantidade", "quantidade": 3, "conta_id": self.conta.id, "chave_idempotencia": "rec-1",
        }, HOJE, self.felix.id)
        mes = self._receber("mes_atual")
        self.assertEqual(mes["obrigacoes"]["a_vencer"], "1500.00")
        self.assertEqual([item["descricao"] for item in mes["lancamentos"]], ["Aluguel recebido fictício"])
        janeiro = self._receber("proximo_mes")
        self.assertEqual(janeiro["obrigacoes"]["a_vencer"], "1500.00")
        todos = self._receber("todos")
        self.assertEqual(todos["obrigacoes"]["a_vencer"], "4500.00")

    def test_vencido_parcial_e_pago_usam_as_datas_certas(self):
        criar({
            "tipo": "despesa", "descricao": "Conta vencida fictícia", "valor": "200,00", "situacao": "previsto",
            "data_vencimento": "2026-12-10", "conta_id": self.conta.id, "forma": "boleto",
        }, HOJE, self.felix.id)
        parcial, _ = criar({
            "tipo": "despesa", "descricao": "Parcial fictícia", "valor": "100,00", "situacao": "previsto",
            "data_vencimento": "2026-12-18", "conta_id": self.conta.id, "forma": "pix",
        }, HOJE, self.felix.id)
        confirmar(parcial, {"data_pagamento": "2026-12-20", "valor_efetivo": "40,00", "conta_id": self.conta.id}, HOJE, self.felix.id)
        criar({
            "tipo": "despesa", "descricao": "Paga em dezembro", "valor": "80,00", "situacao": "pago",
            "data_vencimento": "2026-11-30", "data_pagamento": "2026-12-05", "conta_id": self.conta.id, "forma": "pix",
        }, HOJE, self.felix.id)
        mes = self._pagar("mes_atual")
        self.assertEqual(mes["obrigacoes"]["vencido"], "200.00")
        self.assertEqual(mes["obrigacoes"]["parcial"], "60.00")
        self.assertEqual(mes["obrigacoes"]["total_aberto"], "260.00")
        self.assertEqual(mes["obrigacoes"]["realizado_periodo"], "120.00")
        novembro = self._pagar("mes_anterior")
        self.assertEqual(novembro["obrigacoes"]["vencido"], "0.00")
        self.assertEqual(novembro["obrigacoes"]["realizado_periodo"], "0.00")
        pago = self._pagar("mes_atual", obrigacao="realizado")
        self.assertEqual({item["descricao"] for item in pago["lancamentos"]}, {"Parcial fictícia", "Paga em dezembro"})

    def test_periodos_moveis_personalizado_e_virada_de_ano(self):
        criar({
            "tipo": "despesa", "descricao": "Janeiro fictício", "valor": "90,00", "situacao": "previsto",
            "data_vencimento": "2027-01-02", "conta_id": self.conta.id,
        }, HOJE, self.felix.id)
        criar({
            "tipo": "despesa", "descricao": "Fim de dezembro", "valor": "50,00", "situacao": "previsto",
            "data_vencimento": "2026-12-30", "conta_id": self.conta.id,
        }, HOJE, self.felix.id)
        self.assertEqual(_intervalo(HOJE, "proximos_7", None, None), (date(2026, 12, 23), date(2026, 12, 29)))
        self.assertEqual(_intervalo(HOJE, "proximos_15", None, None)[1], date(2027, 1, 6))
        self.assertEqual(_intervalo(date(2026, 12, 31), "proximo_mes", None, None), (date(2027, 1, 1), date(2027, 1, 31)))
        self.assertEqual(_intervalo(date(2027, 1, 1), "mes_anterior", None, None), (date(2026, 12, 1), date(2026, 12, 31)))
        self.assertEqual(_intervalo(HOJE, "mes", date(2027, 1, 1), date(2027, 1, 31)), (date(2027, 1, 1), date(2027, 1, 31)))
        sete = self._pagar("proximos_7")
        self.assertEqual(sete["obrigacoes"]["a_vencer"], "0.00")
        quinze = self._pagar("proximos_15")
        self.assertEqual(quinze["obrigacoes"]["a_vencer"], "140.00")
        personalizado = self._pagar("personalizado", inicio="2027-01-01", fim="2027-01-31")
        self.assertEqual(personalizado["obrigacoes"]["a_vencer"], "90.00")
        self.assertEqual([item["descricao"] for item in personalizado["lancamentos"]], ["Janeiro fictício"])
        ano = self._pagar("ano_atual")
        self.assertEqual(ano["obrigacoes"]["a_vencer"], "50.00")
        self.assertEqual(ano["periodo"]["fim"], "2026-12-31")

    def test_visoes_e_isolamento_da_loja_vizinha(self):
        criar({
            "tipo": "despesa", "descricao": "Despesa Felix", "valor": "70,00", "situacao": "previsto",
            "data_vencimento": "2026-12-28", "conta_id": self.conta.id, "responsavel_usuario_id": self.felix.id,
        }, HOJE, self.felix.id)
        criar({
            "tipo": "despesa", "descricao": "Despesa casa", "valor": "30,00", "situacao": "previsto",
            "data_vencimento": "2026-12-29", "conta_id": self.conta.id, "compartilhado": True,
        }, HOJE, self.felix.id)
        minha = listar(HOJE, {"tipo": "despesa", "periodo": "mes_atual", "tipo_data": "vencimento"}, resolver(self.felix, self.loja, {"visao": "minha"}))
        compartilhada = listar(HOJE, {"tipo": "despesa", "periodo": "mes_atual", "tipo_data": "vencimento"}, resolver(self.felix, self.loja, {"visao": "compartilhada"}))
        global_ = listar(HOJE, {"tipo": "despesa", "periodo": "mes_atual", "tipo_data": "vencimento"}, resolver(self.felix, self.loja, {"visao": "global"}))
        self.assertEqual(minha["obrigacoes"]["a_vencer"], "70.00")
        self.assertEqual(compartilhada["obrigacoes"]["a_vencer"], "30.00")
        self.assertEqual(global_["obrigacoes"]["a_vencer"], "100.00")
        set_current_loja_id(self.vizinha.id)
        vazia = listar(HOJE, {"tipo": "despesa", "periodo": "todos"})
        self.assertEqual(vazia["lancamentos"], [])
        self.assertEqual(Lancamento.objects.count(), 0)
        set_current_loja_id(self.loja.id)

    def test_listagem_usa_a_data_local_de_brasilia(self):
        criar({
            "tipo": "despesa", "descricao": "Vence hoje fictícia", "valor": "25,00", "situacao": "previsto",
            "data_vencimento": "2026-12-23", "conta_id": self.conta.id,
        }, HOJE, self.felix.id)
        sessao = criar_sessao(self.felix.id, "token-obrig-hoje", self.loja.id)
        pedido = APIRequestFactory().get(
            "/api/financeiro/lancamentos/",
            {"tipo": "despesa", "periodo": "mes_atual"},
            HTTP_X_SESSION_ID=sessao,
        )
        force_authenticate(pedido, user=self.felix)
        with patch("financeiro.views.timezone.localdate", return_value=HOJE):
            resposta = LancamentosView.as_view()(pedido)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["obrigacoes"]["vence_hoje"], "25.00")
        self.assertEqual(resposta.data["periodo"]["inicio"], "2026-12-01")
        self.assertEqual(resposta.data["periodo"]["fim"], "2026-12-31")
