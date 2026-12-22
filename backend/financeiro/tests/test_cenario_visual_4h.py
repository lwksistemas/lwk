"""Cenário fictício único da 4H. Os números saem do painel real, não de valores montados à mão."""
import json
from datetime import date
from pathlib import Path

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.conta_service import criar as criar_conta
from financeiro.lancamento_service import criar as criar_lancamento
from financeiro.models import PermissaoUsuario
from financeiro.permissao import marcas_do_perfil
from financeiro.sessao_service import criar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.views import EuView, PainelView
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 22)
PASTA = Path("/tmp/lwk-4h-cenario")


def setUpModule():
    garantir_schema_financeiro()


class CenarioVisual4HTests(TestCase):
    def setUp(self):
        self.felix = User.objects.create_user("felix-visual-4h", email="felix-visual-4h@example.com", password="senha-inicial", first_name="Felix")
        self.marina = User.objects.create_user("marina-visual-4h", email="marina-visual-4h@example.com", password="senha-inicial", first_name="Marina")
        tipo = TipoLoja.objects.create(nome="Financeiro visual 4h", slug="financeiro-visual-4h", codigo="FINV4H")
        plano = PlanoAssinatura.objects.create(nome="Plano visual 4h", slug="plano-visual-4h", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Casa visual 4H", slug="fin-visual-4h", atalho="finv4h", database_name="loja_teste_visual_4h",
            tipo_loja=tipo, plano=plano, owner=self.felix, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        ProfissionalUsuario.objects.create(user=self.marina, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("gestor")
        PermissaoUsuario.objects.create(user_id=self.marina.id, perfil="gestor", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        self.conta_felix = criar_conta(self._conta("Itaú Pessoal", "4220,00"), HOJE, self.felix.id)
        self.conta_marina = criar_conta({**self._conta("Caixa Econômica", "2260,00"), "instituicao_codigo": "caixa", "responsavel_usuario_id": self.marina.id}, HOJE, self.felix.id)
        self.conta_casa = criar_conta({**self._conta("Casa compartilhada", "200,00"), "instituicao_codigo": "caixa", "compartilhada": True}, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "receita", "descricao": "Salário Felix", "valor": "4200,00", "situacao": "recebido",
            "data_competencia": "2026-12-05", "data_vencimento": "2026-12-05", "data_pagamento": "2026-12-05",
            "conta_id": self.conta_felix.id, "forma": "pix",
        }, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "receita", "descricao": "Salário Marina", "valor": "2100,00", "situacao": "recebido",
            "data_competencia": "2026-12-06", "data_vencimento": "2026-12-06", "data_pagamento": "2026-12-06",
            "conta_id": self.conta_marina.id, "forma": "pix", "responsavel_usuario_id": self.marina.id,
        }, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "receita", "descricao": "Receita da casa", "valor": "2100,00", "situacao": "recebido",
            "data_competencia": "2026-12-07", "data_vencimento": "2026-12-07", "data_pagamento": "2026-12-07",
            "conta_id": self.conta_casa.id, "forma": "pix", "compartilhado": True,
        }, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "despesa", "descricao": "Luz da casa", "valor": "2100,00", "situacao": "pago",
            "data_competencia": "2026-12-08", "data_vencimento": "2026-12-08", "data_pagamento": "2026-12-08",
            "conta_id": self.conta_casa.id, "forma": "pix", "compartilhado": True,
        }, HOJE, self.felix.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def _conta(self, nome, saldo):
        return {
            "nome": nome, "tipo": "corrente", "instituicao_codigo": "itau", "saldo_inicial": saldo,
            "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco", "considerar_disponivel": True,
        }

    def _pedido(self, user, caminho):
        sessao = criar_sessao(user.id, f"token-visual-{user.id}-{caminho}", self.loja.id)
        pedido = APIRequestFactory().get(caminho, HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=user)
        return pedido

    def _painel(self, user, visao, responsavel_id=None):
        caminho = f"/api/financeiro/painel/?periodo=mes_atual&hoje=2026-12-22&visao={visao}"
        if responsavel_id:
            caminho += f"&responsavel_id={responsavel_id}"
        resposta = PainelView.as_view()(self._pedido(user, caminho))
        self.assertEqual(resposta.status_code, 200)
        return resposta.data

    def test_cenario_unico_fecha_receitas_e_saldos_em_todas_as_visoes(self):
        felix = self._painel(self.felix, "minha")
        marina = self._painel(self.marina, "minha")
        compartilhada = self._painel(self.felix, "compartilhada")
        global_ = self._painel(self.felix, "global")
        self.assertEqual(felix["receitas"], "4200.00")
        self.assertEqual(felix["saldo"], "8420.00")
        self.assertEqual(felix["contas"], 1)
        self.assertEqual(marina["receitas"], "2100.00")
        self.assertEqual(marina["saldo"], "4360.00")
        self.assertEqual(marina["contas"], 1)
        self.assertEqual(compartilhada["receitas"], "2100.00")
        self.assertEqual(compartilhada["despesas"], "2100.00")
        self.assertEqual(compartilhada["saldo"], "200.00")
        self.assertEqual(compartilhada["contas"], 1)
        self.assertEqual(global_["receitas"], "8400.00")
        self.assertEqual(global_["saldo"], "12980.00")
        self.assertEqual(global_["contas"], 3)
        saldos = {item["nome"]: item["saldo"] for item in global_["saldos"]}
        self.assertEqual(saldos, {
            "Itaú Pessoal": "8420.00",
            "Caixa Econômica": "4360.00",
            "Casa compartilhada": "200.00",
        })
        responsaveis = {item["nome"]: item["responsavel"] for item in global_["saldos"]}
        self.assertEqual(responsaveis, {
            "Itaú Pessoal": "Felix",
            "Caixa Econômica": "Marina",
            "Casa compartilhada": "Família",
        })
        dezembro = next(ponto for ponto in global_["evolucao"] if ponto["mes"] == "2026-12")
        self.assertEqual(dezembro["receitas"], global_["receitas"])
        self.assertEqual(dezembro["despesas"], global_["despesas"])
        self.assertEqual(dezembro["resultado"], global_["resultado"])
        self.assertEqual(global_["fluxo"]["pontos"][0]["data"], "2026-12-22")
        self.assertEqual(global_["fluxo"]["pontos"][-1]["data"], "2027-01-21")
        self.assertTrue(all(ponto["saldo"] == "12980.00" for ponto in global_["fluxo"]["pontos"]))
        for visao, painel in (("felix", felix), ("marina", marina), ("compartilhada", compartilhada)):
            mes = next(ponto for ponto in painel["evolucao"] if ponto["mes"] == "2026-12")
            self.assertEqual(mes["receitas"], painel["receitas"], visao)
            self.assertEqual(mes["despesas"], painel["despesas"], visao)
            self.assertEqual(mes["resultado"], painel["resultado"], visao)
        PASTA.mkdir(parents=True, exist_ok=True)
        eu_felix = EuView.as_view()(self._pedido(self.felix, "/api/financeiro/eu/"))
        eu_marina = EuView.as_view()(self._pedido(self.marina, "/api/financeiro/eu/"))
        self.assertEqual(eu_felix.status_code, 200)
        self.assertEqual(eu_marina.status_code, 200)
        arquivos = {
            "eu-felix.json": eu_felix.data,
            "eu-marina.json": eu_marina.data,
            "painel-felix-minha.json": felix,
            "painel-marina-minha.json": marina,
            "painel-felix-outro.json": self._painel(self.felix, "outro", self.marina.id),
            "painel-felix-compartilhada.json": compartilhada,
            "painel-felix-global.json": global_,
        }
        for nome, corpo in arquivos.items():
            (PASTA / nome).write_text(json.dumps(corpo, ensure_ascii=False, default=str), encoding="utf-8")
