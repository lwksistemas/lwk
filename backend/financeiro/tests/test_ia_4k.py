from datetime import date
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from financeiro.categoria_service import criar as criar_categoria
from financeiro.conta_service import criar as criar_conta
from financeiro.duplicidade_service import procurar
from financeiro.ia_service import IaFinanceiraIndisponivel, hash_arquivo, ler_comprovante, montar_sugestao
from financeiro.lancamento_service import criar
from financeiro.models import Comprovante, MemoriaClassificacao, UsoIaFinanceiro
from financeiro.tests.schema_teste import garantir_schema_financeiro
from superadmin.models import Loja, PlanoAssinatura, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 21)
PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def setUpModule():
    garantir_schema_financeiro()


class IaFinanceiroTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ia-fin", password="senha-inicial")
        tipo = TipoLoja.objects.create(nome="Financeiro ia", slug="financeiro-ia", codigo="FINIA")
        plano = PlanoAssinatura.objects.create(nome="Plano ia", slug="plano-ia", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Conta ia", slug="fin-ia", atalho="finia", database_name="loja_teste_ia",
            tipo_loja=tipo, plano=plano, owner=self.user, is_active=True, is_blocked=False, senha_foi_alterada=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        self.conta = criar_conta({
            "nome": "Sicoob", "tipo": "corrente", "instituicao_codigo": "sicoob",
            "saldo_inicial": "1000,00", "data_saldo": "2026-12-01", "cor": "#0B1F3A",
            "icone": "banco", "considerar_disponivel": True,
        }, HOJE, None)
        self.categoria = criar_categoria({
            "nome": "Transporte", "tipo": "despesa", "cor": "#0E7490", "icone": "carro",
        }, self.user.id)
        criar_categoria({
            "nome": "Combustível", "tipo": "despesa", "pai_id": self.categoria.id, "icone": "carro",
        }, self.user.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def test_pedido_json_cabe_comprovante_em_base64(self):
        self.assertGreaterEqual(int(settings.DATA_UPLOAD_MAX_MEMORY_SIZE or 0), 21 * 1024 * 1024)

    def test_boleto_nao_nasce_pago(self):
        sugestao = montar_sugestao({
            "descricao": "Boleto de internet",
            "valor": "150,00",
            "forma": "boleto",
            "data_vencimento": "2027-01-15",
            "categoria": "Transporte",
            "pago_com_seguranca": True,
        }, "despesa", self.user.id)
        self.assertEqual(sugestao["situacao"], "previsto")
        self.assertFalse(sugestao["pago_com_seguranca"])
        self.assertEqual(sugestao["valor"], "150.00")

    def test_cartao_vai_para_o_fluxo_do_cartao(self):
        sugestao = montar_sugestao({
            "descricao": "Televisão",
            "valor": "3000,00",
            "forma": "cartão de crédito",
            "parcelas": 10,
            "pago_com_seguranca": True,
        }, "despesa", self.user.id)
        self.assertEqual(sugestao["destino"], "cartao")
        self.assertEqual(sugestao["situacao"], "previsto")
        self.assertEqual(sugestao["parcelas"], 10)

    def test_nao_inventa_valor_ausente(self):
        sugestao = montar_sugestao({"descricao": "Cupom ilegível"}, "despesa", self.user.id)
        self.assertEqual(sugestao["valor"], "")
        self.assertTrue(any(item["campo"] == "valor" for item in sugestao["perguntas"]))

    def test_usa_categoria_da_loja_e_memoria(self):
        primeira = montar_sugestao({
            "descricao": "Abastecimento",
            "estabelecimento": "Posto Centro",
            "valor": "150,00",
            "categoria": "Transporte",
            "subcategoria": "Combustível",
        }, "despesa", self.user.id)
        self.assertEqual(primeira["categoria_id"], self.categoria.id)
        criar({
            "tipo": "despesa", "descricao": "Abastecimento", "valor": "150,00", "situacao": "previsto",
            "data_competencia": "2026-12-01", "data_vencimento": "2026-12-21",
            "categoria_id": primeira["categoria_id"], "subcategoria_id": primeira["subcategoria_id"],
            "memoria_chave": primeira["memoria_chave"], "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        self.assertTrue(MemoriaClassificacao.objects.filter(chave=primeira["memoria_chave"]).exists())
        segunda = montar_sugestao({
            "descricao": "Outro texto",
            "estabelecimento": "Posto Centro",
            "valor": "80,00",
            "categoria": "Categoria inventada",
        }, "despesa", self.user.id)
        self.assertEqual(segunda["categoria_id"], self.categoria.id)
        self.assertTrue(segunda["classificacao_da_memoria"])

    @override_settings(LWK_FINANCEIRO_IA_API_KEY="", LWK_TEXTO_IA_API_KEY="")
    def test_sem_chave_pede_preenchimento_manual(self):
        with self.assertRaises(IaFinanceiraIndisponivel):
            ler_comprovante({"tipo": "image/png", "conteudo": PNG}, "despesa", self.user.id)

    @override_settings(LWK_FINANCEIRO_IA_API_KEY="sk-teste")
    def test_leitura_grava_uso_sem_conteudo(self):
        bruto = {
            "descricao": "Supermercado",
            "valor": "87,40",
            "forma": "pix",
            "data_pagamento": "2026-12-21",
            "pago_com_seguranca": True,
            "instituicao": "Sicoob",
            "estabelecimento": "Mercado Fictício",
        }
        with patch("financeiro.ia_service._chamar_visao", return_value=(bruto, "gpt-6-luna", 10, 20)):
            sugestao = ler_comprovante({"tipo": "image/png", "conteudo": PNG, "nome": "cupom.png"}, "despesa", self.user.id)
        self.assertEqual(sugestao["valor"], "87.40")
        self.assertEqual(sugestao["forma"], "pix")
        self.assertEqual(sugestao["conta_id"], self.conta.id)
        uso = UsoIaFinanceiro.objects.get()
        self.assertTrue(uso.sucesso)
        self.assertEqual(uso.falha, "")
        self.assertFalse(hasattr(uso, "conteudo"))

    @override_settings(LWK_FINANCEIRO_IA_API_KEY="sk-teste", LWK_FINANCEIRO_IA_LIMITE_COMPROVANTE=1)
    def test_limite_de_comprovante_reserva_antes_da_leitura(self):
        from financeiro.ia_service import IaFinanceiraLimite

        bruto = {
            "descricao": "Supermercado",
            "valor": "87,40",
            "forma": "pix",
            "data_pagamento": "2026-12-21",
            "pago_com_seguranca": True,
            "instituicao": "Sicoob",
            "estabelecimento": "Mercado Fictício",
        }
        with patch("financeiro.ia_service._chamar_visao", return_value=(bruto, "gpt-6-luna", 10, 20)):
            ler_comprovante({"tipo": "image/png", "conteudo": PNG, "nome": "cupom.png"}, "despesa", self.user.id)
        self.assertEqual(UsoIaFinanceiro.objects.filter(tipo=UsoIaFinanceiro.COMPROVANTE).count(), 1)
        with patch("financeiro.ia_service._chamar_visao", return_value=(bruto, "gpt-6-luna", 10, 20)) as chamada:
            with self.assertRaises(IaFinanceiraLimite):
                ler_comprovante({"tipo": "image/png", "conteudo": PNG, "nome": "cupom.png"}, "despesa", self.user.id)
        chamada.assert_not_called()
        self.assertEqual(UsoIaFinanceiro.objects.filter(tipo=UsoIaFinanceiro.COMPROVANTE).count(), 1)

    def test_duplicidade_por_hash_e_valor(self):
        item, _ = criar({
            "tipo": "despesa", "descricao": "Mercado Fictício", "valor": "87,40", "situacao": "previsto",
            "data_competencia": "2026-12-01", "data_vencimento": "2026-12-21", "conta_id": self.conta.id,
            "comprovantes": [{"nome": "cupom.png", "tipo": "image/png", "conteudo": PNG}],
            "identificador_transacao": "PIXTESTE123",
        }, HOJE, self.user.id)
        anexo = Comprovante.objects.get(lancamento=item)
        self.assertEqual(anexo.hash_arquivo, hash_arquivo(__import__("base64").b64decode(PNG)))
        por_hash = procurar({"comprovantes": [{"tipo": "image/png", "conteudo": PNG}]})
        self.assertEqual(por_hash[0]["id"], item.id)
        por_id = procurar({"identificador_transacao": "PIXTESTE123"})
        self.assertEqual(por_id[0]["id"], item.id)
        por_valor = procurar({
            "valor": "87,40", "data_vencimento": "2026-12-21", "descricao": "Mercado Fictício", "conta_id": self.conta.id,
        })
        self.assertEqual(por_valor[0]["id"], item.id)
