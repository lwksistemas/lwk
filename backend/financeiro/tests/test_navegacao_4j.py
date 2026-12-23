"""Etapa 4J: transferências, visão e responsáveis, só com dados fictícios."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.conta_service import criar as criar_conta, extrato
from financeiro.eu_service import montar_eu
from financeiro.lancamento_service import cancelar, confirmar, criar, duplicar, estornar, indicadores, listar
from financeiro.models import Lancamento, PermissaoUsuario
from financeiro.painel_service import montar_painel
from financeiro.permissao import marcas_do_perfil
from financeiro.sessao_service import criar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.views import LancamentosView
from financeiro.visao_service import opcoes_visao, resolver
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 22)


def setUpModule():
    garantir_schema_financeiro()


class NavegacaoFinanceira4JTests(TestCase):
    def setUp(self):
        self.felix = User.objects.create_user("felix-4j", email="felix-4j@example.com", password="senha-inicial", first_name="Felix")
        self.marina = User.objects.create_user("marina-4j", email="marina-4j@example.com", password="senha-inicial", first_name="Marina")
        tipo = TipoLoja.objects.create(nome="Financeiro 4j", slug="financeiro-4j", codigo="FIN4J")
        plano = PlanoAssinatura.objects.create(nome="Plano 4j", slug="plano-4j", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Casa 4J", slug="fin-4j", atalho="fin4j", database_name="loja_teste_4j",
            tipo_loja=tipo, plano=plano, owner=self.felix, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        self.vizinha = Loja.objects.create(
            nome="Outra 4J", slug="fin-4j-b", atalho="fin4jb", database_name="loja_teste_4jb",
            tipo_loja=tipo, plano=plano, owner=User.objects.create_user("outro-4j", password="senha-inicial"),
            is_active=True, is_blocked=False, senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        ProfissionalUsuario.objects.create(user=self.marina, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("gestor")
        PermissaoUsuario.objects.create(user_id=self.marina.id, perfil="gestor", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        self.conta_felix = criar_conta(self._conta("Itaú Pessoal", "1000,00", self.felix.id), HOJE, self.felix.id)
        self.conta_marina = criar_conta(self._conta("Caixa Econômica", "400,00", self.marina.id), HOJE, self.felix.id)
        self.conta_casa = criar_conta({**self._conta("Casa compartilhada", "200,00", None), "compartilhada": True}, HOJE, self.felix.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def _conta(self, nome, saldo, responsavel_id):
        dados = {
            "nome": nome, "tipo": "corrente", "instituicao_codigo": "itau", "saldo_inicial": saldo,
            "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco", "considerar_disponivel": True,
        }
        if responsavel_id:
            dados["responsavel_usuario_id"] = responsavel_id
        return dados

    def _pedido(self, user, metodo, caminho, dados=None):
        sessao = criar_sessao(user.id, f"token-{user.id}-{caminho}-{metodo}", self.loja.id)
        montar = getattr(APIRequestFactory(), metodo)
        pedido = montar(caminho, dados or {}, format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=user)
        return pedido

    def test_eu_traz_o_identificador_do_usuario_conectado(self):
        eu = montar_eu(self.felix, self.loja)
        self.assertEqual(eu["id"], self.felix.id)
        self.assertEqual(opcoes_visao(self.felix, self.loja)["usuario_id"], self.felix.id)
        nomes = [item["nome"] for item in eu["visao"]["responsaveis"]]
        self.assertEqual(nomes.count("Felix"), 1)

    def test_indicadores_de_transferencia_respeitam_visao_e_nao_alteram_resultado(self):
        programada, _ = criar({
            "tipo": "transferencia", "descricao": "Reserva", "valor": "80,00", "situacao": "programada",
            "data": "2026-12-20", "conta_id": self.conta_felix.id, "conta_destino_id": self.conta_casa.id,
        }, HOJE, self.felix.id)
        feita, _ = criar({
            "tipo": "transferencia", "descricao": "Apoio", "valor": "100,00", "situacao": "realizada",
            "data": "2026-12-21", "conta_id": self.conta_felix.id, "conta_destino_id": self.conta_marina.id,
        }, HOJE, self.felix.id)
        cancelada, _ = criar({
            "tipo": "transferencia", "descricao": "Cancelar", "valor": "30,00", "situacao": "programada",
            "data": "2026-12-19", "conta_id": self.conta_felix.id, "conta_destino_id": self.conta_casa.id,
        }, HOJE, self.felix.id)
        cancelar(cancelada, {"motivo": "Não será feita"}, self.felix.id)

        visao_felix = resolver(self.felix, self.loja, {"visao": "minha"})
        visao_marina = resolver(self.marina, self.loja, {"visao": "minha"})
        visao_global = resolver(self.felix, self.loja, {"visao": "global"})
        felix = indicadores(HOJE, "mes_atual", None, None, visao=visao_felix)
        marina = indicadores(HOJE, "mes_atual", None, None, visao=visao_marina)
        global_ = indicadores(HOJE, "mes_atual", None, None, visao=visao_global)

        self.assertEqual(felix["transferencias_realizadas"]["valor"], "100.00")
        self.assertEqual(marina["transferencias_realizadas"]["valor"], "100.00")
        self.assertEqual(global_["transferencias_realizadas"]["quantidade"], 1)
        self.assertEqual(felix["transferencias_programadas"]["valor"], "80.00")
        self.assertEqual(felix["transferencias_canceladas"]["valor"], "30.00")
        self.assertIn("Data prevista", felix["transferencias_canceladas"]["base"])
        self.assertEqual(global_["resultado"]["valor"], "0.00")
        self.assertEqual(global_["receitas_realizadas"]["valor"], "0.00")
        self.assertEqual(global_["despesas_realizadas"]["valor"], "0.00")

        lista_global = listar(HOJE, {"periodo": "mes_atual", "tipo": "transferencia"}, visao_global)
        ids = [item["id"] for item in lista_global["lancamentos"]]
        self.assertEqual(ids.count(feita.id), 1)
        linha = next(item for item in lista_global["lancamentos"] if item["id"] == feita.id)
        self.assertEqual(linha["responsavel_origem"], "Felix")
        self.assertEqual(linha["responsavel_destino"], "Marina")

        lista_felix = listar(HOJE, {"periodo": "mes_atual", "tipo": "transferencia", "conta_origem_id": str(self.conta_felix.id)}, visao_felix)
        self.assertTrue(all(item["conta_id"] == self.conta_felix.id for item in lista_felix["lancamentos"]))
        ocultas = listar(HOJE, {"periodo": "mes_atual", "tipo": "transferencia"}, visao_felix)
        self.assertNotIn(cancelada.id, [item["id"] for item in ocultas["lancamentos"]])
        visiveis = listar(HOJE, {"periodo": "mes_atual", "tipo": "transferencia", "exibir_cancelados": "1", "situacao": "cancelado"}, visao_felix)
        self.assertIn(cancelada.id, [item["id"] for item in visiveis["lancamentos"]])
        self.assertEqual(programada.status, Lancamento.PREVISTO)

    def test_transferencia_realizada_move_saldos_e_estorno_reabre(self):
        feita, _ = criar({
            "tipo": "transferencia", "descricao": "Apoio", "valor": "100,00", "situacao": "realizada",
            "data": "2026-12-21", "conta_id": self.conta_felix.id, "conta_destino_id": self.conta_marina.id,
        }, HOJE, self.felix.id)
        origem = extrato(self.conta_felix, HOJE)
        destino = extrato(self.conta_marina, HOJE)
        self.assertEqual(Decimal(origem["saldo_atual"]), Decimal("900.00"))
        self.assertEqual(Decimal(destino["saldo_atual"]), Decimal("500.00"))
        contas = [
            {"id": self.conta_felix.id, "nome": "Felix", "tipo": "corrente", "saldo_inicial": Decimal("1000"), "data_saldo": date(2026, 12, 1), "ativa": True, "considerar_disponivel": True},
            {"id": self.conta_marina.id, "nome": "Marina", "tipo": "corrente", "saldo_inicial": Decimal("400"), "data_saldo": date(2026, 12, 1), "ativa": True, "considerar_disponivel": True},
        ]
        painel = montar_painel(HOJE, "mes_atual", [{
            "id": feita.id, "tipo": "transferencia", "status": "realizado", "valor": Decimal("100"), "valor_pago": Decimal("100"),
            "pagamento": date(2026, 12, 21), "vencimento": date(2026, 12, 21), "conta_id": self.conta_felix.id,
            "conta_destino_id": self.conta_marina.id, "forma": "", "baixas": [],
        }], contas)
        self.assertEqual(painel["saldo"], "1400.00")
        self.assertEqual(painel["resultado"], "0.00")
        estornar(feita, {"motivo": "Desfazer", "data_efetiva": "2026-12-22"}, HOJE, self.felix.id)
        feita.refresh_from_db()
        self.assertEqual(feita.status, Lancamento.PREVISTO)
        self.assertEqual(Decimal(extrato(self.conta_felix, HOJE)["saldo_atual"]), Decimal("1000.00"))
        self.assertEqual(Decimal(extrato(self.conta_marina, HOJE)["saldo_atual"]), Decimal("400.00"))

    def test_duplicar_transferencia_nasce_programada(self):
        feita, _ = criar({
            "tipo": "transferencia", "descricao": "Apoio", "valor": "50,00", "situacao": "realizada",
            "data": "2026-12-21", "conta_id": self.conta_felix.id, "conta_destino_id": self.conta_casa.id,
        }, HOJE, self.felix.id)
        copia = duplicar(feita, HOJE, self.felix.id)
        self.assertEqual(copia.status, Lancamento.PREVISTO)
        self.assertEqual(copia.conta_id, self.conta_felix.id)
        self.assertEqual(copia.conta_destino_id, self.conta_casa.id)

    def test_api_recusa_responsavel_de_outra_loja_e_nao_aceita_global(self):
        pedido = LancamentosView.as_view()(self._pedido(self.felix, "post", "/api/financeiro/lancamentos/", {
            "tipo": "despesa", "descricao": "Indevida", "valor": "10,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_felix.id,
            "responsavel_usuario_id": self.vizinha.owner_id,
        }))
        self.assertEqual(pedido.status_code, 400)
        global_ = LancamentosView.as_view()(self._pedido(self.felix, "post", "/api/financeiro/lancamentos/", {
            "tipo": "despesa", "descricao": "Global", "valor": "10,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_felix.id,
            "responsavel": "global",
        }))
        self.assertIn(global_.status_code, {400, 403})
