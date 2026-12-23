"""Etapa 4H: dois responsáveis e registros compartilhados, só com dados fictícios."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.adequacao_service import aplicar, listar as listar_adequacao
from financeiro.aviso_service import listar_avisos, salvar_preferencia
from financeiro.cartao_service import criar as criar_cartao, listar as listar_cartoes
from financeiro.compra_service import criar as criar_compra
from financeiro.conta_service import criar as criar_conta, listar as listar_contas
from financeiro.lancamento_service import confirmar, criar as criar_lancamento, listar as listar_lancamentos
from financeiro.models import AuditoriaAcesso, Conta, Lancamento, PermissaoUsuario
from financeiro.painel_service import montar_painel
from financeiro.permissao import marcas_do_perfil, pode
from financeiro.sessao_service import criar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.views import AdequacaoHistoricoView, AdequacaoView, CartoesView, ContasView, LancamentoView, LancamentosView, PainelView
from financeiro.visao_service import opcoes_visao, resolver
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 22)


def setUpModule():
    garantir_schema_financeiro()


class VisaoFinanceira4HTests(TestCase):
    def setUp(self):
        self.felix = User.objects.create_user("felix-4h", email="felix-4h@example.com", password="senha-inicial", first_name="Felix")
        self.marina = User.objects.create_user("marina-4h", email="marina-4h@example.com", password="senha-inicial", first_name="Marina")
        tipo = TipoLoja.objects.create(nome="Financeiro 4h", slug="financeiro-4h", codigo="FIN4H")
        plano = PlanoAssinatura.objects.create(nome="Plano 4h", slug="plano-4h", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Casa 4H", slug="fin-4h", atalho="fin4h", database_name="loja_teste_4h",
            tipo_loja=tipo, plano=plano, owner=self.felix, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        self.vizinha = Loja.objects.create(
            nome="Outra 4H", slug="fin-4h-b", atalho="fin4hb", database_name="loja_teste_4hb",
            tipo_loja=tipo, plano=plano, owner=User.objects.create_user("outro-4h", password="senha-inicial"),
            is_active=True, is_blocked=False, senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        ProfissionalUsuario.objects.create(user=self.marina, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("gestor")
        PermissaoUsuario.objects.create(user_id=self.marina.id, perfil="gestor", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        self.conta_felix = criar_conta(self._conta("Felix corrente", "1000,00"), HOJE, self.felix.id)
        self.conta_marina = criar_conta({**self._conta("Marina corrente", "400,00"), "responsavel_usuario_id": self.marina.id}, HOJE, self.felix.id)
        self.conta_casa = criar_conta({**self._conta("Casa compartilhada", "200,00"), "compartilhada": True}, HOJE, self.felix.id)
        self.cartao_felix = criar_cartao(self._cartao("Felix titular", "1111"), HOJE, self.felix.id)
        self.cartao_adicional = criar_cartao(self._cartao(
            "Marina adicional", "2222", tipo="adicional", principal_id=self.cartao_felix.id,
            limite_modo="compartilhado", sublimite="1500,00", responsavel_usuario_id=self.marina.id,
        ), HOJE, self.felix.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def _conta(self, nome, saldo):
        return {
            "nome": nome, "tipo": "corrente", "instituicao_codigo": "itau", "saldo_inicial": saldo,
            "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco", "considerar_disponivel": True,
        }

    def _cartao(self, nome, final, **extra):
        dados = {
            "nome": nome, "instituicao_codigo": "itau", "bandeira": "mastercard", "titular": nome,
            "final": final, "tipo": "principal", "limite_modo": "individual", "limite": "8000,00",
            "dia_fechamento": 25, "dia_vencimento": 5, "cor": "#EC7000", "ativo": True,
            "conta_pagamento_id": self.conta_felix.id,
        }
        dados.update(extra)
        return dados

    def _pedido(self, user, metodo, caminho, dados=None):
        sessao = criar_sessao(user.id, f"token-{user.id}-{caminho}-{metodo}", self.loja.id)
        montar = getattr(APIRequestFactory(), metodo)
        pedido = montar(caminho, dados or {}, format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=user)
        return pedido

    def test_mesma_loja_acessos_individuais_e_padrao_minha_visao(self):
        self.assertTrue(pode(self.felix, self.loja, "ver_global"))
        self.assertTrue(pode(self.marina, self.loja, "ver_global"))
        visao = resolver(self.marina, self.loja, {})
        self.assertEqual(visao["modo"], "minha")
        self.assertEqual(visao["usuario_id"], self.marina.id)

    def test_seletor_omite_compartilhada_e_usa_primeiro_nome(self):
        felix = opcoes_visao(self.felix, self.loja)
        marina = opcoes_visao(self.marina, self.loja)
        self.assertEqual([item["rotulo"] for item in felix["opcoes"]], ["Minha visão — Felix", "Marina", "Global — Todos"])
        self.assertEqual([item["rotulo"] for item in marina["opcoes"]], ["Minha visão — Marina", "Felix", "Global — Todos"])
        self.assertNotIn("compartilhada", [item["id"] for item in felix["opcoes"]])
        self.assertEqual(felix["responsaveis"][0]["nome"], "Felix")

    def test_primeiro_nome_igual_recebe_complemento_sem_alterar_cadastro(self):
        self.felix.first_name = "Luiz"
        self.felix.last_name = "Silva"
        self.felix.save(update_fields=["first_name", "last_name"])
        self.marina.first_name = "Luiz"
        self.marina.last_name = "Souza"
        self.marina.save(update_fields=["first_name", "last_name"])
        opcoes = opcoes_visao(self.felix, self.loja)
        self.assertEqual([item["rotulo"] for item in opcoes["opcoes"]], ["Minha visão — Luiz Silva", "Luiz Souza", "Global — Todos"])
        self.felix.refresh_from_db()
        self.assertEqual(self.felix.get_full_name(), "Luiz Silva")
        self.assertEqual(opcoes["responsaveis"][0]["nome"], "Luiz Silva")

    def test_global_continua_somando_compartilhado_depois_de_ocultar_o_seletor(self):
        criar_lancamento({
            "tipo": "receita", "descricao": "Receita Felix", "valor": "100,00", "situacao": "realizado",
            "data_vencimento": "2026-12-10", "data_pagamento": "2026-12-10", "conta_id": self.conta_felix.id,
        }, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "receita", "descricao": "Receita casa", "valor": "40,00", "situacao": "realizado",
            "data_vencimento": "2026-12-11", "data_pagamento": "2026-12-11", "conta_id": self.conta_casa.id, "compartilhado": True,
        }, HOJE, self.felix.id)
        global_ = PainelView.as_view()(self._pedido(self.felix, "get", "/api/financeiro/painel/?visao=global&hoje=2026-12-22"))
        minha = PainelView.as_view()(self._pedido(self.felix, "get", "/api/financeiro/painel/?visao=minha&hoje=2026-12-22"))
        self.assertEqual(global_.status_code, 200)
        self.assertEqual(minha.data["receitas"], "100.00")
        self.assertEqual(global_.data["receitas"], "140.00")
        nomes = {item["nome"] for item in global_.data["saldos"]}
        self.assertIn("Casa compartilhada", nomes)

    def test_minha_visao_nao_mostra_registro_do_outro_nem_compartilhado(self):
        criar_lancamento({
            "tipo": "despesa", "descricao": "Mercado Felix", "valor": "50,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_felix.id,
        }, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "despesa", "descricao": "Mercado Marina", "valor": "30,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_marina.id, "responsavel_usuario_id": self.marina.id,
        }, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "despesa", "descricao": "Luz da casa", "valor": "80,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_casa.id, "compartilhado": True,
        }, HOJE, self.felix.id)
        minha = listar_lancamentos(HOJE, {}, resolver(self.felix, self.loja, {"visao": "minha"}))
        nomes = {item["descricao"] for item in minha["lancamentos"]}
        self.assertEqual(nomes, {"Mercado Felix"})
        compartilhada = listar_lancamentos(HOJE, {}, resolver(self.felix, self.loja, {"visao": "compartilhada"}))
        self.assertEqual({item["descricao"] for item in compartilhada["lancamentos"]}, {"Luz da casa"})
        global_ = listar_lancamentos(HOJE, {}, resolver(self.felix, self.loja, {"visao": "global"}))
        self.assertEqual({item["descricao"] for item in global_["lancamentos"]}, {"Mercado Felix", "Mercado Marina", "Luz da casa"})

    def test_consulta_nao_abre_visao_alheia_nem_url_adulterada(self):
        consulta = User.objects.create_user("consulta-4h", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=consulta, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("consulta")
        PermissaoUsuario.objects.create(user_id=consulta.id, perfil="consulta", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        pedido = self._pedido(consulta, "get", "/api/financeiro/contas/?visao=global")
        self.assertEqual(ContasView.as_view()(pedido).status_code, 403)
        pedido_outro = self._pedido(consulta, "get", f"/api/financeiro/lancamentos/?visao=outro&responsavel_id={self.felix.id}")
        self.assertEqual(LancamentosView.as_view()(pedido_outro).status_code, 403)

    def test_detalhe_de_outro_responsavel_nao_vaza(self):
        item, _ = criar_lancamento({
            "tipo": "despesa", "descricao": "Só Felix", "valor": "10,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_felix.id,
        }, HOJE, self.felix.id)
        consulta = User.objects.create_user("consulta-detalhe-4h", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=consulta, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("consulta")
        PermissaoUsuario.objects.create(user_id=consulta.id, perfil="consulta", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        pedido = self._pedido(consulta, "get", f"/api/financeiro/lancamentos/{item.id}/")
        self.assertEqual(LancamentoView.as_view()(pedido, pk=item.id).status_code, 404)

    def test_cartao_adicional_nao_duplica_limite_e_compra_fica_com_quem_usou(self):
        compra, _ = criar_compra({
            "cartao_id": self.cartao_adicional.id, "descricao": "Farmácia Marina", "valor_total": "40,00",
            "data_compra": "2026-12-20",
        }, HOJE, self.marina.id)
        self.assertEqual(compra.responsavel_usuario_id, self.marina.id)
        self.assertEqual(compra.cartao_id, self.cartao_adicional.id)
        resumo = listar_cartoes(HOJE, self.loja, True)
        self.assertEqual(resumo["indicadores"]["limite_total"], "8000.00")
        visao_marina = listar_cartoes(HOJE, self.loja, True, resolver(self.marina, self.loja, {"visao": "minha"}))
        nomes = {item["nome"] for item in visao_marina["cartoes"]}
        self.assertIn("Marina adicional", nomes)
        self.assertNotIn("Felix titular", nomes)

    def test_transferencia_entre_responsaveis_nao_vira_receita_na_global(self):
        criar_lancamento({
            "tipo": "transferencia", "descricao": "Apoio", "valor": "100,00", "situacao": "realizada",
            "data": "2026-12-21", "conta_id": self.conta_felix.id, "conta_destino_id": self.conta_marina.id,
        }, HOJE, self.felix.id)
        contas = [
            {"id": self.conta_felix.id, "nome": "Felix", "tipo": "corrente", "saldo_inicial": Decimal("1000"), "data_saldo": date(2026, 12, 1), "ativa": True, "considerar_disponivel": True},
            {"id": self.conta_marina.id, "nome": "Marina", "tipo": "corrente", "saldo_inicial": Decimal("400"), "data_saldo": date(2026, 12, 1), "ativa": True, "considerar_disponivel": True},
        ]
        lancamentos = [{
            "id": 1, "tipo": "transferencia", "status": "realizado", "valor": Decimal("100"), "valor_pago": Decimal("100"),
            "pagamento": date(2026, 12, 21), "vencimento": date(2026, 12, 21), "conta_id": self.conta_felix.id,
            "conta_destino_id": self.conta_marina.id, "forma": "", "baixas": [],
        }]
        painel = montar_painel(HOJE, "mes_atual", lancamentos, contas)
        self.assertEqual(painel["receitas"], "0.00")
        self.assertEqual(painel["despesas"], "0.00")
        self.assertEqual(painel["saldo"], "1400.00")

    def test_pagamento_cruzado_mantem_despesa_e_atualiza_conta_de_quem_pagou(self):
        item, _ = criar_lancamento({
            "tipo": "despesa", "descricao": "Conta da Marina", "valor": "70,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_marina.id, "responsavel_usuario_id": self.marina.id,
        }, HOJE, self.felix.id)
        confirmar(item, {"data_efetiva": "2026-12-22", "valor_efetivo": "70,00", "conta_id": self.conta_felix.id}, HOJE, self.felix.id)
        item.refresh_from_db()
        self.assertEqual(item.responsavel_usuario_id, self.marina.id)
        baixa = item.baixas.get()
        self.assertEqual(baixa.conta_id, self.conta_felix.id)
        self.assertEqual(baixa.usuario_id, self.felix.id)
        self.assertFalse(Lancamento.objects.filter(descricao__icontains="empréstimo").exists())

    def test_registros_antigos_ficam_sem_responsavel_ate_adequacao(self):
        antiga = Conta.objects.create(
            nome="Conta antiga", tipo="corrente", instituicao="Itaú", instituicao_codigo="itau",
            saldo_inicial=Decimal("10.00"), data_saldo=date(2026, 12, 1),
        )
        self.assertIsNone(antiga.responsavel_usuario_id)
        minha = listar_contas(resolver(self.felix, self.loja, {"visao": "minha"}))
        self.assertNotIn("Conta antiga", {item["nome"] for item in minha["contas"]})
        global_admin = listar_contas(resolver(self.felix, self.loja, {"visao": "global"}))
        self.assertIn("Conta antiga", {item["nome"] for item in global_admin["contas"]})
        pendentes = listar_adequacao()
        self.assertTrue(any(item["id"] == antiga.id for item in pendentes["contas"]))
        saldo = antiga.saldo_inicial
        aplicar(self.felix, self.loja, {"contas": [antiga.id], "responsavel_usuario_id": self.marina.id, "confirmar": True}, True)
        antiga.refresh_from_db()
        self.assertEqual(antiga.responsavel_usuario_id, self.marina.id)
        self.assertEqual(antiga.saldo_inicial, saldo)

    def test_inativar_usuario_nao_apaga_historico(self):
        item, _ = criar_lancamento({
            "tipo": "despesa", "descricao": "Histórico Marina", "valor": "15,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_marina.id, "responsavel_usuario_id": self.marina.id,
        }, HOJE, self.felix.id)
        marca = PermissaoUsuario.objects.get(user_id=self.marina.id)
        marca.ativo = False
        marca.save(update_fields=["ativo"])
        self.assertTrue(Lancamento.objects.filter(pk=item.id, responsavel_usuario_id=self.marina.id).exists())

    def test_aviso_e_preferencia_ficam_por_usuario(self):
        salvar_preferencia({"ativo": True, "no_dia": True, "um_dia": False, "tres_dias": False}, self.felix.id)
        salvar_preferencia({"ativo": True, "no_dia": True, "um_dia": False, "tres_dias": False}, self.marina.id)
        criar_lancamento({
            "tipo": "despesa", "descricao": "Aviso Felix", "valor": "12,00", "situacao": "previsto",
            "data_vencimento": HOJE.isoformat(), "conta_id": self.conta_felix.id,
        }, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "despesa", "descricao": "Aviso Marina", "valor": "13,00", "situacao": "previsto",
            "data_vencimento": HOJE.isoformat(), "conta_id": self.conta_marina.id, "responsavel_usuario_id": self.marina.id,
        }, HOJE, self.felix.id)
        avisos_felix = {item["descricao"] for item in listar_avisos(HOJE, self.felix, self.loja)["avisos"]}
        avisos_marina = {item["descricao"] for item in listar_avisos(HOJE, self.marina, self.loja)["avisos"]}
        self.assertEqual(avisos_felix, {"Aviso Felix"})
        self.assertEqual(avisos_marina, {"Aviso Marina"})

    def test_isolamento_de_loja_na_visao_global(self):
        pedido = self._pedido(self.felix, "get", "/api/financeiro/painel/?visao=global")
        resposta = PainelView.as_view()(pedido)
        self.assertEqual(resposta.status_code, 200)
        set_current_loja_id(self.vizinha.id)
        self.assertEqual(Conta.objects.count(), 0)

    def test_importacao_nao_atribui_ao_usuario_logado_quando_cartao_nao_tem_responsavel(self):
        cartao = criar_cartao(self._cartao("Sem dono", "3333"), HOJE, self.felix.id)
        cartao.responsavel_usuario_id = None
        cartao.save(update_fields=["responsavel_usuario_id"])
        compra, _ = criar_compra({
            "cartao_id": cartao.id, "descricao": "Importada", "valor_total": "9,00",
            "data_compra": "2026-12-18", "importacao": True,
        }, HOJE, self.felix.id)
        self.assertIsNone(compra.responsavel_usuario_id)

    def test_operador_nao_cadastra_para_outro_responsavel(self):
        operador = User.objects.create_user("operador-4h", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=operador, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("operador")
        PermissaoUsuario.objects.create(user_id=operador.id, perfil="operador", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        pedido = self._pedido(operador, "post", "/api/financeiro/lancamentos/", {
            "tipo": "despesa", "descricao": "Indevida", "valor": "10,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_felix.id, "responsavel_usuario_id": self.felix.id,
        })
        self.assertEqual(LancamentosView.as_view()(pedido).status_code, 403)

    def test_cartoes_da_api_respeitam_minha_visao(self):
        pedido = self._pedido(self.marina, "get", "/api/financeiro/cartoes/")
        resposta = CartoesView.as_view()(pedido)
        self.assertEqual(resposta.status_code, 200)
        nomes = {item["nome"] for item in resposta.data["cartoes"]}
        self.assertIn("Marina adicional", nomes)
        self.assertNotIn("Felix titular", nomes)

    def test_global_soma_individuais_e_compartilhados_e_inclui_conta_da_casa(self):
        criar_lancamento({
            "tipo": "receita", "descricao": "Receita Felix", "valor": "4200,00", "situacao": "recebido",
            "data_competencia": "2026-12-05", "data_vencimento": "2026-12-05", "data_pagamento": "2026-12-05",
            "conta_id": self.conta_felix.id, "forma": "pix",
        }, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "receita", "descricao": "Receita Marina", "valor": "2100,00", "situacao": "recebido",
            "data_competencia": "2026-12-06", "data_vencimento": "2026-12-06", "data_pagamento": "2026-12-06",
            "conta_id": self.conta_marina.id, "forma": "pix", "responsavel_usuario_id": self.marina.id,
        }, HOJE, self.felix.id)
        criar_lancamento({
            "tipo": "receita", "descricao": "Receita da casa", "valor": "2100,00", "situacao": "recebido",
            "data_competencia": "2026-12-07", "data_vencimento": "2026-12-07", "data_pagamento": "2026-12-07",
            "conta_id": self.conta_casa.id, "forma": "pix", "compartilhado": True,
        }, HOJE, self.felix.id)
        minha = PainelView.as_view()(self._pedido(self.felix, "get", "/api/financeiro/painel/?visao=minha&hoje=2026-12-22"))
        compartilhada = PainelView.as_view()(self._pedido(self.felix, "get", "/api/financeiro/painel/?visao=compartilhada&hoje=2026-12-22"))
        global_ = PainelView.as_view()(self._pedido(self.felix, "get", "/api/financeiro/painel/?visao=global&hoje=2026-12-22"))
        self.assertEqual(minha.status_code, 200)
        self.assertEqual(compartilhada.status_code, 200)
        self.assertEqual(global_.status_code, 200)
        self.assertEqual(minha.data["receitas"], "4200.00")
        self.assertEqual(compartilhada.data["receitas"], "2100.00")
        self.assertEqual(global_.data["receitas"], "8400.00")
        self.assertEqual(minha.data["saldo"], "5200.00")
        self.assertEqual(compartilhada.data["saldo"], "2300.00")
        self.assertEqual(global_.data["saldo"], "10000.00")
        nomes = {item["nome"] for item in global_.data["saldos"]}
        self.assertEqual(nomes, {"Felix corrente", "Marina corrente", "Casa compartilhada"})
        casa = next(item for item in global_.data["saldos"] if item["nome"] == "Casa compartilhada")
        self.assertEqual(casa["saldo"], "2300.00")
        self.assertEqual(global_.data["contas"], 3)

    def test_gestor_opera_financas_alheias_e_nao_abre_adequacao(self):
        marcas = marcas_do_perfil("gestor")
        for codigo in (
            "cadastrar_receitas", "cadastrar_despesas", "editar_lancamentos", "editar_outros",
            "confirmar_pagamentos", "confirmar_recebimentos", "gerenciar_contas", "gerenciar_cartoes",
            "transferir", "transferir_responsaveis", "ver_compartilhados", "ver_global",
        ):
            self.assertTrue(marcas[codigo], codigo)
        self.assertFalse(marcas["gerenciar_usuarios"])
        self.assertFalse(marcas["acessar_configuracoes"])
        self.assertFalse(marcas["gerenciar_adequacao"])
        criado = LancamentosView.as_view()(self._pedido(self.marina, "post", "/api/financeiro/lancamentos/", {
            "tipo": "despesa", "descricao": "Conta do Felix", "valor": "25,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta_felix.id, "responsavel_usuario_id": self.felix.id,
        }))
        self.assertEqual(criado.status_code, 201)
        self.assertEqual(criado.data["responsavel_usuario_id"], self.felix.id)
        adequacao = AdequacaoView.as_view()(self._pedido(self.marina, "get", "/api/financeiro/adequacao/"))
        self.assertEqual(adequacao.status_code, 403)

    def _conta_sem_responsavel(self, nome="Conta antiga"):
        return Conta.objects.create(
            nome=nome, tipo="corrente", instituicao="Itaú", instituicao_codigo="itau",
            saldo_inicial=Decimal("10.00"), data_saldo=date(2026, 12, 1),
        )

    def _adequar(self, user, dados):
        return AdequacaoView.as_view()(self._pedido(user, "post", "/api/financeiro/adequacao/", dados))

    def test_proprietario_executa_adequacao_individual_lote_previa_e_historico(self):
        primeira = self._conta_sem_responsavel("Conta antiga A")
        segunda = self._conta_sem_responsavel("Conta antiga B")
        lista = AdequacaoView.as_view()(self._pedido(self.felix, "get", "/api/financeiro/adequacao/"))
        self.assertEqual(lista.status_code, 200)
        self.assertGreaterEqual(lista.data["total"], 2)
        previa = self._adequar(self.felix, {
            "contas": [primeira.id], "responsavel_usuario_id": self.marina.id, "confirmar": False,
        })
        self.assertEqual(previa.status_code, 200)
        self.assertTrue(previa.data["exige_confirmacao"])
        primeira.refresh_from_db()
        self.assertIsNone(primeira.responsavel_usuario_id)
        individual = self._adequar(self.felix, {
            "tipo": "conta", "id": primeira.id, "responsavel_usuario_id": self.marina.id, "confirmar": True,
        })
        self.assertEqual(individual.status_code, 200)
        primeira.refresh_from_db()
        self.assertEqual(primeira.responsavel_usuario_id, self.marina.id)
        lote = self._adequar(self.felix, {
            "contas": [segunda.id], "compartilhado": True, "confirmar": True,
        })
        self.assertEqual(lote.status_code, 200)
        segunda.refresh_from_db()
        self.assertTrue(segunda.compartilhada)
        historico = AdequacaoHistoricoView.as_view()(self._pedido(self.felix, "get", "/api/financeiro/adequacao/historico/"))
        self.assertEqual(historico.status_code, 200)
        self.assertGreaterEqual(historico.data["total"], 2)

    def test_gestor_recebe_403_na_adequacao_direta_pela_api(self):
        antiga = self._conta_sem_responsavel()
        saldo = antiga.saldo_inicial
        for dados in (
            {"contas": [antiga.id], "responsavel_usuario_id": self.marina.id, "confirmar": False},
            {"tipo": "conta", "id": antiga.id, "responsavel_usuario_id": self.marina.id, "confirmar": True},
            {"contas": [antiga.id], "responsavel_usuario_id": self.felix.id, "confirmar": True},
        ):
            resposta = self._adequar(self.marina, dados)
            self.assertEqual(resposta.status_code, 403)
        historico = AdequacaoHistoricoView.as_view()(self._pedido(self.marina, "get", "/api/financeiro/adequacao/historico/"))
        self.assertEqual(historico.status_code, 403)
        antiga.refresh_from_db()
        self.assertIsNone(antiga.responsavel_usuario_id)
        self.assertEqual(antiga.saldo_inicial, saldo)
        self.assertFalse(AuditoriaAcesso.objects.filter(acao="adequacao_responsavel").exists())

    def test_operador_nao_consulta_nem_executa_adequacao(self):
        antiga = self._conta_sem_responsavel()
        operador = User.objects.create_user("operador-adequacao-4h", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=operador, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("operador")
        PermissaoUsuario.objects.create(user_id=operador.id, perfil="operador", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        self.assertEqual(AdequacaoView.as_view()(self._pedido(operador, "get", "/api/financeiro/adequacao/")).status_code, 403)
        self.assertEqual(self._adequar(operador, {
            "contas": [antiga.id], "responsavel_usuario_id": self.felix.id, "confirmar": True,
        }).status_code, 403)
        self.assertEqual(AdequacaoHistoricoView.as_view()(self._pedido(operador, "get", "/api/financeiro/adequacao/historico/")).status_code, 403)
        antiga.refresh_from_db()
        self.assertIsNone(antiga.responsavel_usuario_id)

    def test_url_manual_da_adequacao_nao_libera_gestor(self):
        antiga = self._conta_sem_responsavel()
        pedido = self._pedido(self.marina, "post", "/api/financeiro/adequacao/?confirmar=true", {
            "contas": [antiga.id], "responsavel_usuario_id": self.felix.id, "confirmar": True,
        })
        self.assertEqual(AdequacaoView.as_view()(pedido).status_code, 403)
        antiga.refresh_from_db()
        self.assertIsNone(antiga.responsavel_usuario_id)
        self.assertEqual(antiga.saldo_inicial, Decimal("10.00"))

    def test_adequacao_nao_alcanca_registro_de_outra_loja(self):
        antiga = self._conta_sem_responsavel("Conta da loja atual")
        set_current_loja_id(self.vizinha.id)
        alheia = Conta.objects.create(
            nome="Conta da outra loja", tipo="corrente", instituicao="Itaú", instituicao_codigo="itau",
            saldo_inicial=Decimal("33.00"), data_saldo=date(2026, 12, 1),
        )
        set_current_loja_id(self.loja.id)
        resposta = self._adequar(self.felix, {
            "contas": [alheia.id], "responsavel_usuario_id": self.felix.id, "confirmar": True,
        })
        self.assertEqual(resposta.status_code, 404)
        antiga.refresh_from_db()
        self.assertIsNone(antiga.responsavel_usuario_id)
        set_current_loja_id(self.vizinha.id)
        alheia.refresh_from_db()
        self.assertIsNone(alheia.responsavel_usuario_id)
        self.assertEqual(alheia.saldo_inicial, Decimal("33.00"))
        set_current_loja_id(self.loja.id)

    def test_configuracoes_genericas_nao_liberam_adequacao(self):
        antiga = self._conta_sem_responsavel()
        leitor = User.objects.create_user("config-sem-adequacao-4h", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=leitor, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("personalizado")
        marcas["acessar_configuracoes"] = True
        marcas["gerenciar_usuarios"] = True
        marcas["editar_outros"] = True
        PermissaoUsuario.objects.create(user_id=leitor.id, perfil="personalizado", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        self.assertEqual(AdequacaoView.as_view()(self._pedido(leitor, "get", "/api/financeiro/adequacao/")).status_code, 403)
        self.assertEqual(self._adequar(leitor, {
            "contas": [antiga.id], "responsavel_usuario_id": self.felix.id, "confirmar": True,
        }).status_code, 403)
        antiga.refresh_from_db()
        self.assertIsNone(antiga.responsavel_usuario_id)

    def test_administrador_com_permissao_especifica_executa_adequacao(self):
        antiga = self._conta_sem_responsavel()
        admin = User.objects.create_user("admin-adequacao-4h", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=admin, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("administrador")
        self.assertTrue(marcas["gerenciar_adequacao"])
        PermissaoUsuario.objects.create(user_id=admin.id, perfil="administrador", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        resposta = self._adequar(admin, {
            "contas": [antiga.id], "responsavel_usuario_id": self.felix.id, "confirmar": True,
        })
        self.assertEqual(resposta.status_code, 200)
        antiga.refresh_from_db()
        self.assertEqual(antiga.responsavel_usuario_id, self.felix.id)
