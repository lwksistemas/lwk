"""Homologação das etapas 3 e 3C. Duas lojas fictícias, sem a CONTROLE LN."""
from datetime import date
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.conta_service import criar as criar_conta, extrato
from financeiro.lancamento_service import confirmar, criar
from financeiro.models import AuditoriaAcesso, AuditoriaLancamento, Comprovante, PermissaoUsuario, Serie
from financeiro.permissao import marcas_do_perfil, pode, sincronizar_antigas
from financeiro.serie_service import criar_serie
from financeiro.sessao_service import criar_sessao, validar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.usuario_service import UsuarioProtegido, atualizar, criar as criar_usuario, situacao
from financeiro.views import (
    ComprovanteView,
    ContaExtratoView,
    LancamentoCancelarView,
    LancamentoConfirmarView,
    LancamentoEstornarView,
    LancamentosView,
    PainelView,
    SerieView,
    UsuarioView,
    UsuariosView,
)
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 21)
PDF = {"nome": "recibo.pdf", "tipo": "application/pdf", "conteudo": "YQ=="}


def setUpModule():
    garantir_schema_financeiro()


class HomologacaoEtapa3CTests(TestCase):
    def setUp(self):
        self.dono = User.objects.create_user("homologa-3c-a", password="senha-inicial")
        self.outro = User.objects.create_user("homologa-3c-b", password="senha-inicial")
        tipo = TipoLoja.objects.create(nome="Financeiro 3c", slug="financeiro-3c", codigo="FIN3C")
        plano = PlanoAssinatura.objects.create(nome="Plano 3c", slug="plano-3c", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Loja A", slug="fin-3c-a", atalho="fin3ca", database_name="loja_teste_3ca",
            tipo_loja=tipo, plano=plano, owner=self.dono, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        self.vizinha = Loja.objects.create(
            nome="Loja B", slug="fin-3c-b", atalho="fin3cb", database_name="loja_teste_3cb",
            tipo_loja=tipo, plano=plano, owner=self.outro, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        self.conta = criar_conta({
            "nome": "Corrente", "tipo": "corrente", "instituicao_codigo": "bb", "saldo_inicial": "500,00",
            "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco", "considerar_disponivel": True,
        }, HOJE, self.dono.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def _membro(self, username, perfil, loja=None, **extras):
        loja = loja or self.loja
        user = User.objects.create_user(username, password="senha-inicial")
        ProfissionalUsuario.objects.create(user=user, loja=loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = sincronizar_antigas(marcas_do_perfil(perfil))
        marcas.update(extras)
        PermissaoUsuario.objects.create(user_id=user.id, perfil=perfil, ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        return user

    def _pedido(self, user, loja, metodo, caminho, dados=None):
        sessao = criar_sessao(user.id, f"token-{user.id}-{caminho}", loja.id)
        fabrica = APIRequestFactory()
        montar = getattr(fabrica, metodo)
        pedido = montar(caminho, dados or {}, format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=user)
        return pedido

    def test_permissoes_individuais_valem_na_api(self):
        operador = self._membro("op-3c", "operador")
        consulta = self._membro("consulta-3c", "consulta")
        so_lista = self._membro(
            "lista-3c", "personalizado",
            ver_lancamentos=True, ver_dashboard=False, ver_saldos=False, ver_comprovantes=False,
            anexar_comprovantes=False, transferir=False, cancelar=False, estornar=False,
            baixas_parciais=False, confirmar_pagamentos=False, gerenciar_series=False,
            gerenciar_usuarios=False, acessar_configuracoes=False,
        )
        self.assertTrue(pode(operador, self.loja, "confirmar_pagamentos"))
        self.assertFalse(pode(operador, self.loja, "transferir"))
        self.assertFalse(pode(operador, self.loja, "cancelar"))
        self.assertFalse(pode(operador, self.loja, "estornar"))
        self.assertFalse(pode(consulta, self.loja, "cadastrar_despesas"))
        item, _ = criar({
            "tipo": "despesa", "descricao": "Luz", "valor": "80,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta.id,
        }, HOJE, self.dono.id)
        self.assertEqual(LancamentosView.as_view()(self._pedido(so_lista, self.loja, "get", "/api/financeiro/lancamentos/")).status_code, 200)
        self.assertEqual(PainelView.as_view()(self._pedido(so_lista, self.loja, "get", "/api/financeiro/painel/")).status_code, 403)
        self.assertEqual(ContaExtratoView.as_view()(self._pedido(so_lista, self.loja, "get", f"/api/financeiro/contas/{self.conta.id}/extrato/"), pk=self.conta.id).status_code, 403)
        self.assertEqual(LancamentoConfirmarView.as_view()(self._pedido(operador, self.loja, "post", f"/api/financeiro/lancamentos/{item.id}/confirmar/", {"valor_efetivo": "40,00"}), pk=item.id).status_code, 200)
        self.assertEqual(LancamentoCancelarView.as_view()(self._pedido(operador, self.loja, "post", f"/api/financeiro/lancamentos/{item.id}/cancelar/", {"motivo": "não"}), pk=item.id).status_code, 403)
        self.assertEqual(LancamentosView.as_view()(self._pedido(operador, self.loja, "post", "/api/financeiro/lancamentos/", {
            "tipo": "transferencia", "descricao": "Reserva", "valor": "10,00", "situacao": "programada",
            "data": "2026-12-22", "conta_id": self.conta.id, "conta_destino_id": self.conta.id,
        })).status_code, 403)
        confirmar(item, {"data_efetiva": "2026-12-21", "valor_efetivo": "40,00"}, HOJE, self.dono.id)
        item.refresh_from_db()
        self.assertEqual(LancamentoEstornarView.as_view()(self._pedido(operador, self.loja, "post", f"/api/financeiro/lancamentos/{item.id}/estornar/", {"motivo": "não"}), pk=item.id).status_code, 403)
        anexo_pedido = self._pedido(operador, self.loja, "post", "/api/financeiro/lancamentos/", {
            "tipo": "despesa", "descricao": "Com anexo", "valor": "10,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta.id, "comprovantes": [PDF],
        })
        self.assertEqual(LancamentosView.as_view()(anexo_pedido).status_code, 201)
        sem_anexo = self._membro("sem-anexo-3c", "personalizado", cadastrar_despesas=True, anexar_comprovantes=False, ver_lancamentos=True)
        self.assertEqual(LancamentosView.as_view()(self._pedido(sem_anexo, self.loja, "post", "/api/financeiro/lancamentos/", {
            "tipo": "despesa", "descricao": "Sem permissão de anexo", "valor": "10,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta.id, "comprovantes": [PDF],
        })).status_code, 403)
        self.assertEqual(UsuariosView.as_view()(self._pedido(consulta, self.loja, "get", "/api/financeiro/usuarios/")).status_code, 403)

    def test_ninguem_concede_permissao_que_nao_tem(self):
        gestor = self._membro("gestor-3c", "gestor")
        with patch("financeiro.usuario_service._enviar"):
            with self.assertRaises(UsuarioProtegido):
                criar_usuario(self.loja, {
                    "nome": "Admin indevido", "email": "admin-indevido-3c@example.com", "perfil": "administrador",
                }, gestor, gestor.id)
            criado = criar_usuario(self.loja, {
                "nome": "Operador", "email": "operador-3c@example.com", "perfil": "operador",
            }, gestor, gestor.id)
        self.assertEqual(criado["perfil"], "operador")
        self.assertTrue(AuditoriaAcesso.objects.filter(usuario_alvo_id=criado["id"], acao="criado", usuario_id=gestor.id).exists())

    def test_loja_vizinha_nao_ve_usuarios_extrato_auditoria_parcela_nem_sessao(self):
        with patch("financeiro.usuario_service._enviar"):
            criado = criar_usuario(self.loja, {
                "nome": "Ana", "email": "ana-3c@example.com", "perfil": "consulta",
            }, self.dono, self.dono.id)
        ana = User.objects.get(pk=criado["id"])
        sessao_ana = criar_sessao(ana.id, "token-ana", self.loja.id)
        item, _ = criar({
            "tipo": "despesa", "descricao": "Internet", "valor": "90,00", "situacao": "previsto",
            "data_vencimento": "2026-12-22", "conta_id": self.conta.id, "comprovantes": [PDF],
        }, HOJE, self.dono.id)
        confirmar(item, {"data_efetiva": "2026-12-21", "valor_efetivo": "90,00", "comprovantes": [PDF]}, HOJE, self.dono.id)
        anexo = Comprovante.objects.filter(lancamento=item).first()
        parcela = criar_serie({
            "previa_confirmada": True, "modalidade": "parcelado", "tipo": "despesa", "descricao": "Equipamento",
            "valor_total": "300,00", "quantidade": 3, "frequencia": "mensal",
            "competencia_inicial": "2026-12-01", "primeiro_vencimento": "2026-12-10",
            "conta_id": self.conta.id, "chave_idempotencia": "parcela-3c",
        }, HOJE, self.dono.id)
        self.assertTrue(AuditoriaLancamento.objects.filter(lancamento=item, usuario_id=self.dono.id).exists())
        self.assertEqual(extrato(self.conta)["itens"][-1]["numero"], item.id)
        set_current_loja_id(self.vizinha.id)
        self.assertFalse(PermissaoUsuario.objects.filter(user_id=ana.id).exists())
        self.assertFalse(Serie.objects.filter(pk=parcela["id"]).exists())
        self.assertFalse(AuditoriaAcesso.objects.filter(usuario_alvo_id=ana.id).exists())
        self.assertFalse(AuditoriaLancamento.objects.filter(lancamento_id=item.id).exists())
        self.assertEqual(UsuariosView.as_view()(self._pedido(self.outro, self.vizinha, "get", "/api/financeiro/usuarios/")).status_code, 200)
        self.assertNotIn(ana.id, [linha["id"] for linha in UsuariosView.as_view()(self._pedido(self.outro, self.vizinha, "get", "/api/financeiro/usuarios/")).data["usuarios"]])
        self.assertEqual(UsuarioView.as_view()(self._pedido(self.outro, self.vizinha, "patch", f"/api/financeiro/usuarios/{ana.id}/", {"perfil": "operador", "nome": "Ana"}), pk=ana.id).status_code, 404)
        self.assertEqual(ContaExtratoView.as_view()(self._pedido(self.outro, self.vizinha, "get", f"/api/financeiro/contas/{self.conta.id}/extrato/"), pk=self.conta.id).status_code, 404)
        self.assertEqual(ComprovanteView.as_view()(self._pedido(self.outro, self.vizinha, "get", f"/api/financeiro/comprovantes/{anexo.id}/"), pk=anexo.id).status_code, 404)
        self.assertEqual(SerieView.as_view()(self._pedido(self.outro, self.vizinha, "get", f"/api/financeiro/series/{parcela['id']}/"), pk=parcela["id"]).status_code, 404)
        set_current_loja_id(self.loja.id)
        situacao(self.loja, ana.id, False, self.dono.id)
        self.assertFalse(validar_sessao(ana.id, sessao_ana, self.loja.id)["valid"])
        atualizar(self.loja, criado["id"], {"perfil": "consulta", "nome": "Ana", "ativo": False}, self.dono, self.dono.id)
        self.assertTrue(AuditoriaAcesso.objects.filter(usuario_alvo_id=ana.id, acao="inativado").exists())
