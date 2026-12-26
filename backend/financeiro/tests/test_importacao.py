from datetime import date
from decimal import Decimal
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from unittest.mock import patch

from financeiro.cartao_service import criar as criar_cartao
from financeiro.cartao_service import listar as listar_cartoes
from financeiro.categoria_service import criar as criar_categoria
from financeiro.compra_service import criar as criar_compra
from financeiro.conta_service import criar as criar_conta
from financeiro.conta_service import listar as listar_contas
from financeiro.fatura_service import detalhar, fechar, faturas_fluxo
from financeiro.fatura_service import listar as listar_faturas
from financeiro.importacao_parser import ler_arquivo
from financeiro.importacao_service import ImportacaoInvalida, ImportacaoProtegida, confirmar, desfazer, listar as listar_importacoes, previa
from financeiro.lancamento_service import criar as criar_lancamento
from financeiro.lancamento_service import detalhar as detalhar_lancamento
from financeiro.lancamento_service import listar as listar_lancamentos
from financeiro.models import CompraCartao, Comprovante, FaturaCartao, ImportacaoFatura, Lancamento, MapeamentoFaturaCsv, ParcelaCompra, PermissaoUsuario, UsoIaFinanceiro
from financeiro.painel_service import montar_painel
from financeiro.views import _lancamentos_painel
from financeiro.permissao import marcas_do_perfil
from financeiro.sessao_service import criar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.views import FaturaImportarPreviaView
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 22)

CSV = (
    "data;descricao;valor;parcela;id\n"
    "22/12/2026;Mercado Central;150,00;1/1;FIT-150\n"
    "22/12/2026;Farmacia 02/06;80,00;02/06;FIT-80\n"
).encode("utf-8")

OFX = b"""OFXHEADER:100
<OFX>
<CREDITCARDMSGSRSV1>
<CCSTMTRS>
<CCACCTFROM>
<ACCTID>12344582
</CCACCTFROM>
<BANKTRANLIST>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>20261222
<TRNAMT>-90.00
<FITID>OFX-90
<MEMO>Posto Shell
</STMTTRN>
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>20261222
<TRNAMT>10.00
<FITID>OFX-10
<MEMO>Estorno posto
</STMTTRN>
</BANKTRANLIST>
<LEDGERBAL>
<BALAMT>-80.00
</LEDGERBAL>
</CCSTMTRS>
</CREDITCARDMSGSRSV1>
</OFX>
"""


def setUpModule():
    garantir_schema_financeiro()


class ImportacaoFaturaTests(TestCase):
    def setUp(self):
        self.dono = User.objects.create_user("dono-imp", email="dono-imp@example.com", password="senha-inicial")
        self.tipo = TipoLoja.objects.create(nome="Financeiro importacao", slug="financeiro-imp", codigo="FINIMP")
        plano = PlanoAssinatura.objects.create(nome="Plano importacao", slug="plano-importacao", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Familia importacao", slug="fin-imp", atalho="finimp", database_name="loja_teste_imp",
            tipo_loja=self.tipo, plano=plano, owner=self.dono, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        self.vizinha = Loja.objects.create(
            nome="Outra importacao", slug="fin-imp-b", atalho="finimpb", database_name="loja_teste_impb",
            tipo_loja=self.tipo, plano=plano, owner=User.objects.create_user("outro-imp", password="senha-inicial"),
            is_active=True, is_blocked=False, senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        self.conta = criar_conta({
            "nome": "Conta corrente", "tipo": "corrente", "instituicao_codigo": "itau",
            "saldo_inicial": "1000,00", "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco",
            "considerar_disponivel": True,
        }, HOJE, self.dono.id)
        self.cartao = criar_cartao({
            "nome": "Itaú titular", "instituicao_codigo": "itau", "bandeira": "mastercard",
            "titular": "Felix", "final": "4582", "tipo": "principal", "limite_modo": "individual",
            "limite": "10000,00", "dia_fechamento": 25, "dia_vencimento": 5, "cor": "#EC7000",
            "conta_pagamento_id": self.conta.id, "ativo": True,
        }, HOJE, self.dono.id)
        self.categoria = criar_categoria({"nome": "Mercado", "tipo": "despesa", "cor": "#0B1F3A", "icone": "doc"}, self.dono.id)
        self.ia = patch("financeiro.ia_service.ia_disponivel", return_value=False)
        self.ia.start()
        self.addCleanup(self.ia.stop)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def arquivo(self, nome="fatura.csv", conteudo=CSV):
        return SimpleUploadedFile(nome, conteudo)

    def test_csv_e_ofx_leem_compras_parcelas_e_creditos(self):
        csv = ler_arquivo("fatura.csv", CSV)
        self.assertEqual(len(csv["itens"]), 2)
        self.assertEqual(csv["itens"][1]["parcela_numero"], 2)
        self.assertEqual(csv["itens"][1]["parcela_total"], 6)
        ofx = ler_arquivo("fatura.ofx", OFX)
        self.assertEqual(ofx["itens"][0]["natureza"], "compra")
        self.assertEqual(ofx["itens"][0]["valor"], Decimal("90.00"))
        self.assertEqual(ofx["itens"][1]["natureza"], "credito")
        self.assertEqual(ofx["cartao_final"], "4582")

    def test_excel_fica_para_a_proxima_subetapa_e_pdf_exige_ia(self):
        with self.assertRaises(ImportacaoInvalida) as erro:
            previa(self.arquivo("fatura.xlsx", b"PK"), {"cartao_id": self.cartao.id}, HOJE, self.dono.id)
        self.assertIn("próxima subetapa", erro.exception.erros["arquivo"])
        with self.assertRaises(ImportacaoInvalida) as pdf:
            previa(self.arquivo("fatura.pdf", b"%PDF-1.4"), {"cartao_id": self.cartao.id}, HOJE, self.dono.id)
        self.assertIn("IA", pdf.exception.erros["arquivo"])

    def test_previa_nao_grava_compra_nem_mexe_no_saldo(self):
        antes = listar_contas()
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["situacao"], "previa")
        self.assertEqual(len(resultado["itens"]), 2)
        self.assertEqual(CompraCartao.objects.count(), 0)
        self.assertEqual(Lancamento.objects.count(), 0)
        self.assertEqual(antes["contas"][0]["saldo_atual"], listar_contas()["contas"][0]["saldo_atual"])
        self.assertTrue(ImportacaoFatura.objects.get().conteudo)

    def test_confirmacao_cria_compras_na_fatura_escolhida_sem_duplicar_obrigacao(self):
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        confirmada = confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        self.assertEqual(confirmada["situacao"], "confirmada")
        self.assertEqual(CompraCartao.objects.count(), 2)
        self.assertEqual(CompraCartao.objects.filter(origem=CompraCartao.IMPORTACAO).count(), 2)
        fatura = FaturaCartao.objects.get(competencia=date(2027, 1, 1))
        self.assertEqual(detalhar(fatura, HOJE)["valor_total"], "230.00")
        self.assertEqual(ParcelaCompra.objects.filter(fatura=fatura).count(), 2)
        self.assertEqual(Lancamento.objects.filter(status=Lancamento.PREVISTO).count(), 2)
        self.assertEqual(listar_contas()["contas"][0]["saldo_atual"], "1000.00")
        with self.assertRaises(ImportacaoProtegida):
            previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)

    def test_compra_existente_e_conciliada_sem_duplicar(self):
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Mercado Central", "valor_total": "150,00",
            "data_compra": "2026-12-22", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "categoria_id": self.categoria.id, "chave_idempotencia": "ja-existe",
        }, HOJE, self.dono.id)
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        mercado = next(item for item in resultado["itens"] if item["descricao"] == "Mercado Central")
        self.assertEqual(mercado["situacao"], "existente")
        self.assertEqual(mercado["acao"], "conciliar")
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(descricao="Mercado Central").count(), 1)
        self.assertEqual(CompraCartao.objects.get(descricao="Mercado Central").identificacao_externa, "FIT-150")

    def test_possivel_duplicata_exige_conferencia(self):
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Outro mercado", "valor_total": "150,00",
            "data_compra": "2026-12-22", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "mesmo-valor",
        }, HOJE, self.dono.id)
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        mercado = next(item for item in resultado["itens"] if item["valor"] == "150.00")
        self.assertEqual(mercado["situacao"], "revisao_necessaria")
        self.assertEqual(mercado["acao"], "revisar")
        with self.assertRaises(ImportacaoProtegida):
            confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {
            "confirmar_divergencia": True,
            "itens": [
                {"id": mercado["id"], "acao": "criar", "revisao_feita": True},
            ],
        }, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(valor_total=Decimal("150.00")).count(), 2)

    def test_fatura_fechada_recebe_importacao_somente_com_confirmacao(self):
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Base", "valor_total": "10,00",
            "data_compra": "2026-12-10", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "base",
        }, HOJE, self.dono.id)
        fatura = FaturaCartao.objects.get(competencia=date(2027, 1, 1))
        fechar(fatura, HOJE, self.dono.id, confirmar=True, confirmar_antecipado=True)
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "fatura_id": fatura.id}, HOJE, self.dono.id)
        self.assertTrue(resultado["exige_fatura_fechada"])
        with self.assertRaises(ImportacaoProtegida):
            confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {"confirmar_fatura_fechada": True, "confirmar_divergencia": True}, HOJE, self.dono.id)
        fatura.refresh_from_db()
        self.assertEqual(fatura.situacao, FaturaCartao.FECHADA)
        self.assertEqual(detalhar(fatura, HOJE)["valor_total"], "240.00")
        self.assertFalse(FaturaCartao.objects.filter(competencia=date(2027, 2, 1), parcelas__compra__origem=CompraCartao.IMPORTACAO).exists())

    def test_parcela_importada_nao_gera_as_demais_sem_confirmacao(self):
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        compra = CompraCartao.objects.get(descricao="Farmacia 02/06")
        self.assertEqual(compra.parcelas_qtd, 1)
        self.assertEqual(compra.valor_total, Decimal("80.00"))
        self.assertEqual(ParcelaCompra.objects.filter(compra=compra).count(), 1)

    def test_credito_ofx_exige_conferencia_e_nao_vira_despesa(self):
        resultado = previa(self.arquivo("fatura.ofx", OFX), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        credito = next(item for item in resultado["itens"] if item["natureza"] == "credito")
        self.assertEqual(credito["acao"], "ignorar")
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.count(), 1)
        self.assertEqual(CompraCartao.objects.get().descricao, "Posto Shell")

    def test_desfazer_remove_somente_compras_criadas_pela_importacao(self):
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Mercado Central", "valor_total": "150,00",
            "data_compra": "2026-12-22", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "manual",
        }, HOJE, self.dono.id)
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        desfazer(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(descricao="Mercado Central").count(), 1)
        self.assertFalse(CompraCartao.objects.filter(descricao="Farmacia 02/06").exists())
        self.assertEqual(ImportacaoFatura.objects.get().situacao, ImportacaoFatura.DESFEITA)

    def test_isolamento_e_consulta_nao_importa(self):
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        consulta = User.objects.create_user("consulta-imp", password="senha-inicial")
        ProfissionalUsuario.objects.create(user=consulta, loja=self.loja, professional_id=1, perfil="caixa", precisa_trocar_senha=False)
        marcas = marcas_do_perfil("consulta")
        PermissaoUsuario.objects.create(user_id=consulta.id, perfil="consulta", ativo=True, **{
            campo: marcas[campo] for campo in marcas if hasattr(PermissaoUsuario, campo)
        })
        sessao = criar_sessao(consulta.id, "token-consulta-imp", self.loja.id)
        pedido = APIRequestFactory().post(
            "/api/financeiro/faturas/importar/previa/",
            {"cartao_id": self.cartao.id, "arquivo": self.arquivo()},
            format="multipart",
            HTTP_X_SESSION_ID=sessao,
        )
        force_authenticate(pedido, user=consulta)
        self.assertEqual(FaturaImportarPreviaView.as_view()(pedido).status_code, 403)
        set_current_loja_id(self.vizinha.id)
        self.assertEqual(ImportacaoFatura.objects.count(), 0)
        self.assertEqual(CompraCartao.objects.count(), 0)
        set_current_loja_id(self.loja.id)
        self.assertEqual(ImportacaoFatura.objects.get().id, resultado["id"])

    def test_csv_aceita_separadores_cabecalhos_datas_e_decimais(self):
        amostras = [
            b"Data;Descricao;Valor\n22/12/2026;Padaria;10,50\n",
            b"date,description,amount\n2026-12-22,Padaria,10.50\n",
            b"dtposted\tmemo\ttrnamt\n22-12-2026\tPadaria\t1.234,56\n",
            b"Data compra,Historico,Valor\n2026/12/22,Padaria,\"1,234.56\"\n",
        ]
        for conteudo in amostras:
            lido = ler_arquivo("fatura.csv", conteudo)
            self.assertEqual(len(lido["itens"]), 1)
            self.assertEqual(lido["itens"][0]["data_compra"].isoformat(), "2026-12-22")
            self.assertEqual(lido["itens"][0]["descricao"], "Padaria")
        self.assertEqual(ler_arquivo("fatura.csv", amostras[0])["itens"][0]["valor"], Decimal("10.50"))
        self.assertEqual(ler_arquivo("fatura.csv", amostras[2])["itens"][0]["valor"], Decimal("1234.56"))
        self.assertEqual(ler_arquivo("fatura.csv", amostras[3])["itens"][0]["valor"], Decimal("1234.56"))

    def test_mapeamento_csv_pode_ser_salvo_por_instituicao(self):
        conteudo = b"Quando;Onde;Quanto\n22/12/2026;Livraria;45,00\n"
        primeira = previa(self.arquivo("fatura.csv", conteudo), {"cartao_id": self.cartao.id}, HOJE, self.dono.id)
        self.assertTrue(primeira["precisa_mapeamento"])
        resultado = previa(
            self.arquivo("fatura.csv", conteudo),
            {
                "cartao_id": self.cartao.id,
                "competencia": "01/2027",
                "mapeamento": {"data": "Quando", "descricao": "Onde", "valor": "Quanto"},
                "salvar_mapeamento": True,
            },
            HOJE,
            self.dono.id,
        )
        self.assertEqual(resultado["itens"][0]["descricao"], "Livraria")
        self.assertEqual(MapeamentoFaturaCsv.objects.get().instituicao_codigo, "itau")
        repetida = previa(self.arquivo("outra.csv", conteudo + b" "), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(repetida["itens"][0]["descricao"], "Livraria")

    def test_ofx_usa_fitid_e_csv_nao_duplica_compra_ja_conciliada(self):
        ofx = previa(self.arquivo("fatura.ofx", OFX), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(ofx["itens"][0]["identificacao_externa"], "OFX-90")
        confirmar(ImportacaoFatura.objects.get(pk=ofx["id"]), {"confirmar_creditos": True}, HOJE, self.dono.id)
        csv = (
            "data;descricao;valor\n"
            "22/12/2026;Posto Shell;90,00\n"
        ).encode("utf-8")
        segunda = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(segunda["itens"][0]["situacao"], "existente")
        confirmar(ImportacaoFatura.objects.get(pk=segunda["id"]), {"confirmar_divergencia": True}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(descricao="Posto Shell").count(), 1)
        self.assertEqual(CompraCartao.objects.get(descricao="Posto Shell").identificacao_externa, "OFX-90")

    def test_fatura_paga_fica_bloqueada_ate_a_etapa_de_pagamento(self):
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        fatura = FaturaCartao.objects.get(pk=resultado["fatura_id"])
        fatura.valor_pago = Decimal("10.00")
        fatura.situacao = FaturaCartao.PARCIAL
        fatura.save(update_fields=["valor_pago", "situacao"])
        with self.assertRaises(ImportacaoProtegida) as erro:
            previa(self.arquivo("outra.csv", CSV + b" "), {"cartao_id": self.cartao.id, "fatura_id": fatura.id}, HOJE, self.dono.id)
        self.assertTrue(erro.exception.detalhe["bloqueio_pagamento"])
        with self.assertRaises(ImportacaoProtegida):
            confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        fatura.valor_pago = Decimal("0.00")
        fatura.situacao = FaturaCartao.ABERTA
        fatura.save(update_fields=["valor_pago", "situacao"])
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        fatura.valor_pago = Decimal("10.00")
        fatura.situacao = FaturaCartao.PARCIAL
        fatura.save(update_fields=["valor_pago", "situacao"])
        with self.assertRaises(ImportacaoProtegida):
            desfazer(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, self.dono.id)

    def test_historico_registra_arquivo_usuario_e_contagens(self):
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        historico = listar_importacoes()["importacoes"][0]
        self.assertEqual(historico["nome_arquivo"], "fatura.csv")
        self.assertEqual(historico["formato"], "csv")
        self.assertEqual(historico["cartao"], "Itaú titular")
        self.assertEqual(historico["competencia"], "01/2027")
        self.assertEqual(historico["usuario"], "dono-imp")
        self.assertEqual(historico["contagens"]["criadas"], 2)
        self.assertTrue(historico["criado_em"])

    def test_conferencia_financeira_antes_e_depois_da_importacao(self):
        virtual = criar_cartao({
            "nome": "Itaú virtual", "instituicao_codigo": "itau", "bandeira": "mastercard",
            "titular": "Felix", "final": "0123", "tipo": "virtual", "principal_id": self.cartao.id,
            "limite_modo": "compartilhado", "limite": "10000,00", "dia_fechamento": 25, "dia_vencimento": 5,
            "cor": "#EC7000", "conta_pagamento_id": self.conta.id, "ativo": True,
        }, HOJE, self.dono.id)
        criar_compra({
            "cartao_id": self.cartao.id, "descricao": "Manual", "valor_total": "100,00",
            "data_compra": "2026-12-22", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "chave_idempotencia": "manual-100",
        }, HOJE, self.dono.id)
        criar_lancamento({
            "tipo": "despesa", "descricao": "Aluguel", "valor": "200,00", "data_competencia": "2026-12-22",
            "data_vencimento": "2026-12-28", "categoria_id": self.categoria.id, "forma": "pix", "situacao": "previsto",
            "conta_id": self.conta.id,
        }, HOJE, self.dono.id)

        def foto():
            cartoes = listar_cartoes(HOJE, self.loja, True)
            principal = next(item for item in cartoes["cartoes"] if item["id"] == self.cartao.id)
            vinculado = next(item for item in cartoes["cartoes"] if item["id"] == virtual.id)
            faturas = listar_faturas(HOJE, {})
            painel = montar_painel(HOJE, "mes_atual", _lancamentos_painel(), [{
                "id": self.conta.id, "nome": "Conta corrente", "tipo": "corrente",
                "saldo_inicial": "1000.00", "data_saldo": HOJE, "ativa": True, "considerar_disponivel": True,
            }], faturas=faturas_fluxo(HOJE))
            pagar = listar_lancamentos(HOJE, {"tipo": "despesa", "sem_cartao": "1"})
            return {
                "limite_total": cartoes["indicadores"]["limite_total"],
                "limite_utilizado": cartoes["indicadores"]["limite_utilizado"],
                "limite_disponivel": cartoes["indicadores"]["limite_disponivel"],
                "principal_utilizado": principal["limite_utilizado"],
                "vinculado_utilizado": vinculado["limite_utilizado"],
                "vinculado_disponivel": vinculado["limite_disponivel"],
                "faturas": sorted((item["competencia"], item["valor_total"]) for item in faturas["faturas"]),
                "pagar": pagar["indicadores"],
                "fluxo": painel["fluxo"],
                "saldo": painel["saldo"],
                "compras": CompraCartao.objects.count(),
                "lancamentos": Lancamento.objects.count(),
            }

        antes = foto()
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {"confirmar_divergencia": True}, HOJE, self.dono.id)
        depois = foto()
        self.assertEqual(antes["saldo"], "1000.00")
        self.assertEqual(depois["saldo"], "1000.00")
        self.assertEqual(antes["limite_total"], depois["limite_total"])
        self.assertEqual(antes["limite_utilizado"], "100.00")
        self.assertEqual(depois["limite_utilizado"], "330.00")
        self.assertEqual(depois["principal_utilizado"], "330.00")
        self.assertEqual(depois["vinculado_utilizado"], "0.00")
        self.assertEqual(antes["compras"], 1)
        self.assertEqual(depois["compras"], 3)
        self.assertEqual(depois["lancamentos"], antes["lancamentos"] + 2)
        self.assertEqual(listar_contas()["contas"][0]["saldo_atual"], "1000.00")
        self.assertEqual(antes["pagar"]["despesas_previstas"]["valor"], "200.00")
        self.assertEqual(depois["pagar"]["despesas_previstas"]["valor"], "200.00")
        janeiro = next(item for item in listar_faturas(HOJE, {})["faturas"] if item["competencia"] == "01/2027")
        self.assertEqual(janeiro["valor_total"], "330.00")
        self.test_conferencia_antes = antes
        self.test_conferencia_depois = depois

    def test_comprovante_pdf_vai_para_o_servidor_de_midia(self):
        lancamento, _ = criar_lancamento({
            "tipo": "despesa", "descricao": "Material", "valor": "30,00", "data_competencia": "2026-12-22",
            "data_vencimento": "2026-12-28", "categoria_id": self.categoria.id, "forma": "pix", "situacao": "previsto",
            "conta_id": self.conta.id,
            "comprovantes": [{"nome": "nota.pdf", "tipo": "application/pdf", "conteudo": "YQ=="}],
        }, HOJE, self.dono.id)
        with patch("financeiro.arquivo_service.media_upload", return_value="https://media.lwksistemas.com.br/files/x/pdf/nota.pdf"):
            from financeiro.lancamento_service import _anexar
            _anexar(lancamento, [{"nome": "extra.pdf", "tipo": "application/pdf", "conteudo": "YQ=="}], self.dono.id)
        anexo = Comprovante.objects.get(nome="extra.pdf")
        self.assertEqual(anexo.arquivo_url, "https://media.lwksistemas.com.br/files/x/pdf/nota.pdf")
        self.assertEqual(bytes(anexo.conteudo), b"")
        self.assertEqual(detalhar_lancamento(lancamento)["comprovantes"][-1]["nome"], "extra.pdf")

    def compra(self, descricao, valor, **extra):
        dados = {
            "cartao_id": extra.pop("cartao_id", self.cartao.id),
            "descricao": descricao,
            "valor_total": valor,
            "data_compra": extra.pop("data_compra", "2026-12-10"),
            "competencia": "12/2026",
            "primeira_fatura": extra.pop("primeira_fatura", "01/2027"),
            "chave_idempotencia": extra.pop("chave", descricao),
            **extra,
        }
        compra, _ = criar_compra(dados, HOJE, self.dono.id)
        return compra

    def csv_fatura(self, linhas):
        return ("data;descricao;valor;parcela;id\n" + "\n".join(linhas) + "\n").encode("utf-8")

    def revisar(self, resultado, mapa):
        itens = []
        for item in resultado["itens"]:
            extra = mapa.get(item["descricao"]) or mapa.get(item["id"]) or {}
            if extra or item["situacao"] in {"revisao_necessaria", "possivel_duplicata"} or item.get("despesas_parecidas"):
                itens.append({"id": item["id"], "revisao_feita": True, **extra})
        return itens

    def test_cenario_1200_descricoes_diferentes(self):
        from financeiro.compra_service import detalhar as detalhar_compra
        from financeiro.fatura_service import detalhar as detalhar_fatura

        combustivel = self.compra(
            "Posto Shell Centro", "200,00", estabelecimento="Posto Shell", categoria_id=self.categoria.id,
            chave="d1", comprovantes=[{"nome": "cupom.png", "tipo": "image/png", "conteudo": "Yw=="}],
            observacoes="cupom do posto",
        )
        mercado = self.compra("Compra mercado", "350,00", estabelecimento="Supermercado Extra", chave="d2")
        farmacia = self.compra("Remedio", "100,00", estabelecimento="Drogaria", chave="d3")
        csv = self.csv_fatura([
            "10/12/2026;SHELL 1234;200,00;1/1;FIT-200",
            "10/12/2026;EXTRA HIPER;350,00;1/1;FIT-350",
            "10/12/2026;DROGASIL;100,00;1/1;FIT-100",
            "12/12/2026;Restaurante;150,00;1/1;FIT-150",
            "13/12/2026;Loja de roupas;400,00;1/1;FIT-400",
        ])
        saldo_antes = listar_contas()["contas"][0]["saldo_atual"]
        resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["totais"]["compras_existentes"], "650.00")
        self.assertEqual(resultado["totais"]["compras_novas"], "550.00")
        mapa = {}
        for item in resultado["itens"]:
            if item["situacao"] in {"revisao_necessaria", "possivel_duplicata"}:
                candidata = (item.get("candidatas") or [None])[0]
                self.assertIsNotNone(candidata)
                mapa[item["descricao"]] = {"acao": "conciliar", "compra_id": candidata["id"]}
        confirmar(
            ImportacaoFatura.objects.get(pk=resultado["id"]),
            {"itens": self.revisar(resultado, mapa), "confirmar_divergencia": True},
            HOJE,
            self.dono.id,
        )
        fatura = FaturaCartao.objects.get(competencia=date(2027, 1, 1), cartao=self.cartao)
        combustivel.refresh_from_db()
        mercado.refresh_from_db()
        farmacia.refresh_from_db()
        self.assertEqual(CompraCartao.objects.filter(cartao=self.cartao).count(), 5)
        self.assertEqual(detalhar_fatura(fatura, HOJE)["valor_total"], "1200.00")
        self.assertEqual(listar_contas()["contas"][0]["saldo_atual"], saldo_antes)
        self.assertEqual(combustivel.categoria_id, self.categoria.id)
        self.assertEqual(combustivel.observacoes, "cupom do posto")
        self.assertEqual(combustivel.descricao, "Posto Shell Centro")
        self.assertEqual(len(detalhar_compra(combustivel).get("comprovantes") or []), 1)
        self.assertEqual(CompraCartao.objects.filter(descricao="SHELL 1234").count(), 0)

    def test_diferenca_de_datas_concilia_na_janela(self):
        self.compra("Mercado Central", "150,00", data_compra="2026-12-21", chave="janela")
        csv = self.csv_fatura(["22/12/2026;Mercado Central;150,00;1/1;FIT-150"])
        resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["itens"][0]["situacao"], "existente")
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(descricao="Mercado Central").count(), 1)

    def test_compras_legitimas_com_valores_iguais_nao_conciliam_so_pelo_valor(self):
        self.compra("Padaria Sao Jose", "45,00", chave="p1")
        csv = self.csv_fatura(["10/12/2026;Livraria Cultura;45,00;1/1;FIT-45"])
        resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["itens"][0]["situacao"], "revisao_necessaria")
        self.assertEqual(resultado["itens"][0]["acao"], "revisar")
        with self.assertRaises(ImportacaoProtegida):
            confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {
            "itens": [{"id": resultado["itens"][0]["id"], "acao": "criar", "revisao_feita": True}],
        }, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(valor_total=Decimal("45.00")).count(), 2)

    def test_cartoes_diferentes_nao_conciliam(self):
        outro = criar_cartao({
            "nome": "Outro cartao", "instituicao_codigo": "nubank", "bandeira": "mastercard",
            "titular": "Felix", "final": "9999", "tipo": "principal", "limite_modo": "individual",
            "limite": "5000,00", "dia_fechamento": 25, "dia_vencimento": 5, "cor": "#820AD1",
            "conta_pagamento_id": self.conta.id, "ativo": True,
        }, HOJE, self.dono.id)
        self.compra("Mercado Central", "150,00", cartao_id=outro.id, chave="outro-cartao")
        csv = self.csv_fatura(["10/12/2026;Mercado Central;150,00;1/1;FIT-150"])
        resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["itens"][0]["situacao"], "nova")
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(descricao="Mercado Central").count(), 2)

    def test_cartao_virtual_do_mesmo_grupo_concilia(self):
        virtual = criar_cartao({
            "nome": "Itaú virtual", "instituicao_codigo": "itau", "bandeira": "mastercard",
            "titular": "Felix", "final": "0123", "tipo": "virtual", "principal_id": self.cartao.id,
            "limite_modo": "compartilhado", "limite": "10000,00", "dia_fechamento": 25, "dia_vencimento": 5,
            "cor": "#EC7000", "conta_pagamento_id": self.conta.id, "ativo": True,
        }, HOJE, self.dono.id)
        self.compra("Mercado Central", "150,00", cartao_id=virtual.id, chave="virtual")
        csv = self.csv_fatura(["10/12/2026;Mercado Central;150,00;1/1;FIT-150"])
        resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["itens"][0]["situacao"], "existente")
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(descricao="Mercado Central").count(), 1)

    def test_parcela_compara_valor_da_parcela(self):
        compra = self.compra("Notebook", "600,00", tipo_compra="parcelada", parcelas=3, chave="parc")
        csv = self.csv_fatura(["10/12/2026;Notebook 02/03;200,00;02/03;FIT-200"])
        resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "02/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["itens"][0]["situacao"], "existente")
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(descricao="Notebook").count(), 1)
        self.assertEqual(compra.parcelas.count(), 3)

    def test_pix_parecido_exige_revisao_sem_alterar_despesa(self):
        criar_lancamento({
            "tipo": "despesa", "descricao": "Posto Shell", "valor": "90,00", "data_competencia": "2026-12-22",
            "data_vencimento": "2026-12-22", "data_pagamento": "2026-12-22", "categoria_id": self.categoria.id, "forma": "pix", "situacao": "pago",
            "conta_id": self.conta.id,
        }, HOJE, self.dono.id)
        csv = self.csv_fatura(["22/12/2026;Posto Shell;90,00;1/1;FIT-90"])
        resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertTrue(resultado["itens"][0]["despesas_parecidas"])
        with self.assertRaises(ImportacaoProtegida):
            confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {
            "confirmar_divergencia": True,
            "itens": [{"id": resultado["itens"][0]["id"], "acao": "criar", "revisao_feita": True}],
        }, HOJE, self.dono.id)
        pix = Lancamento.objects.get(descricao="Posto Shell", forma="pix")
        self.assertEqual(pix.status, Lancamento.REALIZADO)
        self.assertEqual(CompraCartao.objects.filter(descricao="Posto Shell").count(), 1)

    def test_pdf_mockado_usa_o_mesmo_motor(self):
        lido = {
            "formato": "pdf",
            "itens": [{
                "linha": 1, "data_compra": date(2026, 12, 22), "descricao": "Padaria", "estabelecimento": "Padaria",
                "valor": Decimal("10.50"), "natureza": "compra", "parcela_numero": 1, "parcela_total": 1,
                "cartao_final": "4582", "identificacao_externa": "",
            }],
            "valor_informado": Decimal("10.50"),
            "cartao_final": "4582",
            "instituicao": "Itau",
            "competencia": "2027-01-01",
            "fechamento": "2026-12-25",
            "vencimento": "2027-01-05",
            "paginas": 3,
            "custo_ia": "0.006000",
        }
        with patch("financeiro.ia_service.ler_fatura_pdf", return_value=lido):
            resultado = previa(self.arquivo("fatura.pdf", b"%PDF-1.4 mock"), {"cartao_id": self.cartao.id}, HOJE, self.dono.id)
        self.assertEqual(resultado["formato"], "pdf")
        self.assertEqual(resultado["paginas"], 3)
        self.assertEqual(resultado["custo_ia"], "0.006000")
        self.assertIn("serviço externo", resultado["aviso_ia"])
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.get().descricao, "Padaria")

    def test_pdf_digitalizado_le_todas_as_paginas(self):
        from financeiro.ia_service import _paginas_pdf
        try:
            import pypdfium2 as pdfium
        except ImportError:
            self.skipTest("pypdfium2 indisponível")
        documento = pdfium.PdfDocument.new()
        documento.new_page(200, 200)
        documento.new_page(200, 200)
        saida = __import__("io").BytesIO()
        documento.save(saida)
        imagens, textos = _paginas_pdf(saida.getvalue())
        self.assertEqual(len(imagens), 2)
        self.assertEqual(len(textos), 2)

    def test_tarifas_e_creditos_entram_nos_totais(self):
        csv = (
            "data;descricao;valor\n"
            "22/12/2026;Anuidade;30,00\n"
            "22/12/2026;Estorno posto;-10,00\n"
            "22/12/2026;Padaria;20,00\n"
        ).encode("utf-8")
        resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["totais"]["tarifas"], "30.00")
        self.assertEqual(resultado["totais"]["creditos"], "10.00")
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {"confirmar_divergencia": True}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.filter(descricao="Padaria").count(), 1)
        self.assertEqual(CompraCartao.objects.filter(descricao="Anuidade").count(), 1)
        self.assertFalse(CompraCartao.objects.filter(descricao="Estorno posto").exists())

    def test_classificacao_usa_categoria_da_loja_e_permite_troca(self):
        csv = self.csv_fatura(["22/12/2026;Mercado Central;150,00;1/1;FIT-150"])
        with patch("financeiro.ia_service.classificar_compras", side_effect=lambda itens, usuario_id: [
            {**item, "categoria_id": self.categoria.id, "categoria_sugerida": "Mercado"} for item in itens
        ]):
            resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["itens"][0]["categoria_id"], self.categoria.id)
        outra = criar_categoria({"nome": "Padaria", "tipo": "despesa", "cor": "#0B1F3A", "icone": "doc"}, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {
            "itens": [{"id": resultado["itens"][0]["id"], "categoria_id": outra.id}],
        }, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.get().categoria_id, outra.id)

    def test_falha_da_ia_na_classificacao_nao_impede_a_previa(self):
        csv = self.csv_fatura(["22/12/2026;Padaria;10,00;1/1;FIT-10"])
        with patch("financeiro.ia_service.ia_disponivel", return_value=True), patch(
            "financeiro.ia_service._chamar_classificacao", side_effect=RuntimeError("ia fora"),
        ):
            resultado = previa(self.arquivo("fatura.csv", csv), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(resultado["situacao"], "previa")
        self.assertEqual(len(resultado["itens"]), 1)

    def test_ignorar_duplicidade_exige_justificativa(self):
        self.compra("Outro mercado", "150,00", data_compra="2026-12-22", chave="ign")
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        mercado = next(item for item in resultado["itens"] if item["valor"] == "150.00")
        with self.assertRaises(ImportacaoProtegida):
            confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {
                "itens": [{"id": mercado["id"], "acao": "ignorar", "revisao_feita": True}],
            }, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {
            "confirmar_divergencia": True,
            "itens": [{"id": mercado["id"], "acao": "ignorar", "revisao_feita": True, "justificativa": "Linha repetida no arquivo"}],
        }, HOJE, self.dono.id)
        self.assertFalse(CompraCartao.objects.filter(descricao="Mercado Central").exists())

    def test_cadastro_de_compra_alerta_duplicidade_na_api(self):
        from financeiro.views import ComprasCartaoView

        self.compra("Padaria", "15,00", data_compra="2026-12-22", chave="api-dup")
        sessao = criar_sessao(self.dono.id, "token-dono-imp", self.loja.id)
        pedido = APIRequestFactory().post("/api/financeiro/compras-cartao/", {
            "cartao_id": self.cartao.id, "descricao": "Padaria", "valor_total": "15,00",
            "data_compra": "2026-12-22", "competencia": "12/2026", "primeira_fatura": "01/2027",
        }, format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=self.dono)
        resposta = ComprasCartaoView.as_view()(pedido)
        self.assertEqual(resposta.status_code, 409)
        self.assertTrue(resposta.data["possiveis"])
        confirmar_pedido = APIRequestFactory().post("/api/financeiro/compras-cartao/", {
            "cartao_id": self.cartao.id, "descricao": "Padaria", "valor_total": "15,00",
            "data_compra": "2026-12-22", "competencia": "12/2026", "primeira_fatura": "01/2027",
            "confirmar_duplicidade": True, "chave_idempotencia": "segunda-padaria",
        }, format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(confirmar_pedido, user=self.dono)
        self.assertEqual(ComprasCartaoView.as_view()(confirmar_pedido).status_code, 201)
        self.assertEqual(CompraCartao.objects.filter(descricao="Padaria").count(), 2)

    def test_previa_desatualizada_e_pdf_protegido_sao_bloqueados(self):
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        with self.assertRaises(ImportacaoProtegida) as stale:
            confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {"hash_arquivo": "outro"}, HOJE, self.dono.id)
        self.assertIn("desatualizada", stale.exception.detalhe["detail"])
        with self.assertRaises(ImportacaoInvalida) as senha:
            previa(self.arquivo("fatura.pdf", b"%PDF-1.4 /Encrypt"), {"cartao_id": self.cartao.id}, HOJE, self.dono.id)
        self.assertIn("senha", senha.exception.erros["arquivo"])

    def test_classificacao_indisponivel_avisa_e_permite_manual(self):
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertIn("classificação automática não foi realizada", resultado["aviso_classificacao"])
        self.assertEqual(resultado["itens"][0]["categoria_id"], None)

    def test_reimportar_arquivo_confirmado_nao_cria_compra(self):
        resultado = previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        confirmar(ImportacaoFatura.objects.get(pk=resultado["id"]), {"hash_arquivo": resultado["hash_arquivo"]}, HOJE, self.dono.id)
        quantidade = CompraCartao.objects.count()
        with self.assertRaises(ImportacaoProtegida):
            previa(self.arquivo(), {"cartao_id": self.cartao.id, "competencia": "01/2027"}, HOJE, self.dono.id)
        self.assertEqual(CompraCartao.objects.count(), quantidade)

    def test_limite_diario_de_pdf_recusa_com_429_e_nao_ultrapassa(self):
        from django.test import override_settings
        from financeiro.ia_service import IaFinanceiraLimite, _reservar_uso

        for _ in range(20):
            UsoIaFinanceiro.objects.create(tipo=UsoIaFinanceiro.FATURA, modelo="gpt-6-luna", sucesso=True)
        sessao = criar_sessao(self.dono.id, "token-dono-limite", self.loja.id)
        pedido = APIRequestFactory().post(
            "/api/financeiro/faturas/importar/previa/",
            {"cartao_id": self.cartao.id, "competencia": "01/2027", "arquivo": self.arquivo("fatura.pdf", b"%PDF-1.4 limite")},
            format="multipart",
            HTTP_X_SESSION_ID=sessao,
        )
        force_authenticate(pedido, user=self.dono)
        with override_settings(LWK_FINANCEIRO_IA_API_KEY="sk-teste"), patch("financeiro.ia_service.ia_disponivel", return_value=True):
            resposta = FaturaImportarPreviaView.as_view()(pedido)
        self.assertEqual(resposta.status_code, 429)
        self.assertIn("limite", resposta.data["detail"].lower())
        self.assertEqual(UsoIaFinanceiro.objects.filter(tipo=UsoIaFinanceiro.FATURA).count(), 20)
        with self.assertRaises(IaFinanceiraLimite):
            _reservar_uso(UsoIaFinanceiro.FATURA, "gpt-6-luna", self.dono.id)
        self.assertEqual(UsoIaFinanceiro.objects.filter(tipo=UsoIaFinanceiro.FATURA).count(), 20)
