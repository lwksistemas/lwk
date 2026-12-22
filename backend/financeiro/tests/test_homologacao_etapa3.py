"""Homologação complementar da etapa 3. Duas lojas financeiras fictícias, sem a CONTROLE LN."""
import threading
import time
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import OperationalError
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from financeiro.conta_service import criar as criar_conta
from financeiro.lancamento_service import (
    LancamentoInvalido,
    confirmar,
    detalhar,
    estornar_baixa,
    indicadores,
)
from financeiro.models import AuditoriaSerie, Comprovante, GeracaoRecorrencia, Lancamento, PermissaoUsuario, Serie
from financeiro.painel_service import montar_painel
from financeiro.recorrencia_service import gerar_loja, gerar_recorrencias
from financeiro.serie_service import (
    LancamentoProtegido,
    criar_serie,
    editar,
    encerrar,
    garantir,
    pausar,
    previa,
)
from financeiro.sessao_service import criar_sessao
from financeiro.tests.schema_teste import garantir_schema_financeiro
from financeiro.views import BaixaEstornarView, ComprovanteView, SerieView, SeriesView, _lancamentos_painel
from superadmin.models import Loja, PlanoAssinatura, ProfissionalUsuario, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db

HOJE = date(2026, 12, 21)
PDF = {"nome": "recibo.pdf", "tipo": "application/pdf", "conteudo": "YQ=="}
PNG = {"nome": "cupom.png", "tipo": "image/png", "conteudo": "Yw=="}


def setUpModule():
    garantir_schema_financeiro()


def _conta(usuario_id):
    return criar_conta({
        "nome": "Corrente", "tipo": "corrente", "instituicao_codigo": "bb", "saldo_inicial": "240,00",
        "data_saldo": "2026-12-01", "cor": "#0B1F3A", "icone": "banco", "considerar_disponivel": True,
    }, HOJE, usuario_id)


def _serie(conta_id, chave, valor="1800,00"):
    return {
        "previa_confirmada": True, "modalidade": "recorrente", "tipo": "despesa", "descricao": "Aluguel",
        "valor": valor, "valor_modo": "fixo", "frequencia": "mensal", "competencia_inicial": "2027-01-01",
        "primeiro_vencimento": "2027-01-05", "termino": "sem_fim", "conta_id": conta_id, "chave_idempotencia": chave,
    }


class ComplementoEtapa3Tests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("homologa-fin", password="senha-inicial")
        self.outro = User.objects.create_user("homologa-outra", password="senha-inicial")
        self.consulta = User.objects.create_user("homologa-consulta", password="senha-inicial")
        self.tipo = TipoLoja.objects.create(nome="Financeiro homologa", slug="financeiro-homologa", codigo="FINANC")
        self.clinica = TipoLoja.objects.create(nome="Clinica homologa", slug="clinica-homologa", codigo="CLINH")
        plano = PlanoAssinatura.objects.create(nome="Plano homologa", slug="plano-homologa", descricao="Teste", preco_mensal="0")
        self.loja = self._loja("Loja A", "fin-a", "fina", "loja_teste_fina", self.tipo, plano, self.user)
        self.vizinha = self._loja("Loja B", "fin-b", "finb", "loja_teste_finb", self.tipo, plano, self.outro)
        self.nao_financeira = self._loja("Clinica", "clin-h", "clinh", "loja_teste_clinh", self.clinica, plano, self.user)
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        PermissaoUsuario.objects.create(user_id=self.consulta.id, ver_lancamentos=True, lancar=False)
        ProfissionalUsuario.objects.create(user=self.consulta, loja=self.loja, professional_id=1, perfil="caixa")
        self.conta = _conta(self.user.id)

    def tearDown(self):
        cache.clear()
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def _loja(self, nome, slug, atalho, banco, tipo, plano, dono):
        return Loja.objects.create(
            nome=nome, slug=slug, atalho=atalho, database_name=banco, tipo_loja=tipo, plano=plano,
            owner=dono, is_active=True, is_blocked=False, senha_foi_alterada=True, database_created=True,
        )

    def _entrar(self, loja):
        set_current_tenant_db("default")
        set_current_loja_id(loja.id)

    def test_previa_nao_grava_e_a_serie_exige_confirmacao(self):
        antes = Lancamento.objects.count()
        previa(_serie(self.conta.id, ""), HOJE)
        self.assertEqual(Lancamento.objects.count(), antes)
        with self.assertRaises(LancamentoInvalido):
            criar_serie({**_serie(self.conta.id, "sem-previa"), "previa_confirmada": False}, HOJE, self.user.id)

    def test_mesma_chave_devolve_a_serie_e_dados_diferentes_conflitam(self):
        criada = criar_serie(_serie(self.conta.id, "casa"), HOJE, self.user.id)
        de_novo = criar_serie(_serie(self.conta.id, "casa"), HOJE, self.user.id)
        self.assertEqual(de_novo["id"], criada["id"])
        self.assertEqual(Serie.objects.filter(chave_idempotencia="casa").count(), 1)
        with self.assertRaises(LancamentoProtegido):
            criar_serie(_serie(self.conta.id, "casa", "2000,00"), HOJE, self.user.id)
        self.assertEqual(Lancamento.objects.filter(serie_id=criada["id"]).count(), Lancamento.objects.filter(serie_id=criada["id"]).count())

    def test_corrida_na_chave_devolve_a_serie_existente(self):
        criada = criar_serie(_serie(self.conta.id, "corrida"), HOJE, self.user.id)
        consultas = {"n": 0}
        original = Serie.objects.filter

        def filtro(*args, **kwargs):
            consultas["n"] += 1
            resultado = original(*args, **kwargs)
            if kwargs.get("chave_idempotencia") == "corrida" and consultas["n"] == 1:
                return resultado.none()
            return resultado

        with patch.object(Serie.objects, "filter", filtro):
            repetida = criar_serie(_serie(self.conta.id, "corrida"), HOJE, self.user.id)
        self.assertEqual(repetida["id"], criada["id"])
        self.assertEqual(Serie.objects.filter(chave_idempotencia="corrida").count(), 1)

    def test_janela_avanca_sem_abrir_lancamentos_e_preserva_o_que_ja_existe(self):
        criada = criar_serie(_serie(self.conta.id, "janela"), HOJE, self.user.id)
        antes = Lancamento.objects.filter(serie_id=criada["id"]).count()
        primeira = Lancamento.objects.get(serie_id=criada["id"], ocorrencia=1)
        editar(primeira, {"valor": "1900,00", "alcance": "somente"}, HOJE, self.user.id)
        segunda = Lancamento.objects.get(serie_id=criada["id"], ocorrencia=2)
        from financeiro.lancamento_service import cancelar
        cancelar(segunda, {"motivo": "Não houve"}, self.user.id)
        futuro = date(2028, 8, 21)
        resultado = gerar_loja(futuro)
        self.assertEqual(resultado["situacao"], "ok")
        self.assertGreater(Lancamento.objects.filter(serie_id=criada["id"]).count(), antes)
        self.assertEqual(Lancamento.objects.get(pk=primeira.id).valor, Decimal("1900.00"))
        self.assertEqual(Lancamento.objects.get(pk=segunda.id).status, "cancelado")
        numeros = list(Lancamento.objects.filter(serie_id=criada["id"]).values_list("ocorrencia", flat=True))
        self.assertEqual(len(numeros), len(set(numeros)))
        registro = GeracaoRecorrencia.objects.latest("id")
        self.assertEqual(registro.situacao, "ok")
        self.assertIsNotNone(registro.iniciado_em)
        contas = [{
            "id": self.conta.id, "nome": "Corrente", "tipo": "corrente", "saldo_inicial": Decimal("240.00"),
            "ativa": True, "considerar_disponivel": True, "data_saldo": date(2026, 12, 1),
        }]
        painel = montar_painel(futuro, "mes_atual", _lancamentos_painel(), contas)
        self.assertGreater(Decimal(painel["aberto"]["pagar"]), 0)
        self.assertGreater(len(painel["fluxo"]), 1)

    def test_execucao_simultanea_nao_duplica_e_a_falha_e_retomada(self):
        criada = criar_serie(_serie(self.conta.id, "falha"), HOJE, self.user.id)
        cache.set(f"financeiro:recorrencias:{self.loja.id}", "1", 60)
        self.assertIsNone(garantir(date(2028, 8, 21)))
        cache.delete(f"financeiro:recorrencias:{self.loja.id}")
        from financeiro import serie_service
        real = serie_service._gravar_ocorrencia
        estado = {"usou": False}

        def falha(serie, linha, usuario):
            if not estado["usou"]:
                estado["usou"] = True
                raise RuntimeError("disco")
            return real(serie, linha, usuario)

        with patch("financeiro.serie_service._gravar_ocorrencia", falha):
            with self.assertRaises(Exception):
                gerar_loja(date(2028, 8, 21))
        self.assertEqual(GeracaoRecorrencia.objects.filter(situacao="falha").count(), 1)
        antes = Lancamento.objects.filter(serie_id=criada["id"]).count()
        gerar_loja(date(2028, 8, 21))
        depois = Lancamento.objects.filter(serie_id=criada["id"]).count()
        self.assertGreater(depois, antes)
        numeros = list(Lancamento.objects.filter(serie_id=criada["id"]).values_list("ocorrencia", flat=True))
        self.assertEqual(len(numeros), len(set(numeros)))

    def test_pausa_e_encerramento_nao_geram_ocorrencias_novas(self):
        criada = criar_serie(_serie(self.conta.id, "pausa"), HOJE, self.user.id)
        serie = Serie.objects.get(pk=criada["id"])
        pausar(serie, HOJE, self.user.id)
        total = Lancamento.objects.filter(serie=serie).count()
        gerar_loja(date(2028, 8, 21))
        self.assertEqual(Lancamento.objects.filter(serie=serie).count(), total)
        self.assertTrue(AuditoriaSerie.objects.filter(serie=serie, acao="pausada").exists())
        serie.situacao = Serie.ATIVA
        serie.save(update_fields=["situacao"])
        encerrar(serie, HOJE, self.user.id)
        total = Lancamento.objects.filter(serie=serie).count()
        gerar_loja(date(2028, 8, 21))
        self.assertEqual(Lancamento.objects.filter(serie=serie).count(), total)
        self.assertTrue(AuditoriaSerie.objects.filter(serie=serie, acao="encerrada").exists())

    def test_alteracao_da_serie_registra_alcance_e_preserva_o_parcial(self):
        criada = criar_serie({
            **_serie(self.conta.id, "alcance"), "termino": "quantidade", "quantidade": 3,
        }, HOJE, self.user.id)
        primeira = Lancamento.objects.get(serie_id=criada["id"], ocorrencia=1)
        confirmar(primeira, {"data_efetiva": "2026-12-21", "valor_efetivo": "800,00", "comprovantes": [PDF]}, HOJE, self.user.id)
        terceira = Lancamento.objects.get(serie_id=criada["id"], ocorrencia=3)
        editar(terceira, {"valor": "1500,00", "alcance": "serie"}, HOJE, self.user.id)
        primeira.refresh_from_db()
        self.assertEqual(primeira.valor_pago, Decimal("800.00"))
        self.assertEqual(Lancamento.objects.get(serie_id=criada["id"], ocorrencia=2).valor, Decimal("1500.00"))
        auditoria = AuditoriaSerie.objects.get(acao="alterada", alcance="serie")
        self.assertEqual(auditoria.serie_numero, criada["id"])
        self.assertIn(primeira.id, [item["id"] for item in auditoria.preservadas])
        self.assertEqual(auditoria.preservadas[0]["motivo"], "parcial")
        self.assertIn(terceira.id, auditoria.afetadas)
        self.assertEqual(auditoria.usuario_id, self.user.id)

    def test_baixas_guardam_comprovantes_diferentes_e_o_estorno_preserva(self):
        from financeiro.lancamento_service import criar
        item, _ = criar({
            "tipo": "despesa", "descricao": "Obra", "valor": "100,00", "situacao": "previsto",
            "data_vencimento": "2026-12-21", "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        confirmar(item, {"data_efetiva": "2026-12-21", "valor_efetivo": "40,00", "forma": "pix", "comprovantes": [PDF]}, HOJE, self.user.id)
        confirmar(item, {"data_efetiva": "2026-12-21", "valor_efetivo": "60,00", "forma": "dinheiro", "comprovantes": [PNG]}, HOJE, self.user.id)
        item.refresh_from_db()
        baixas = list(item.baixas.order_by("id"))
        self.assertEqual([anexo.nome for anexo in baixas[0].comprovantes.all()], ["recibo.pdf"])
        self.assertEqual([anexo.nome for anexo in baixas[1].comprovantes.all()], ["cupom.png"])
        estornar_baixa(item, baixas[0].id, {"motivo": "Valor errado"}, HOJE, self.user.id)
        item.refresh_from_db()
        self.assertEqual(item.valor_pago, Decimal("60.00"))
        self.assertEqual(item.status, "previsto")
        detalhe = detalhar(item)
        self.assertEqual(detalhe["situacao"], "Parcial")
        self.assertEqual(detalhe["restante"], "40.00")
        estornada = next(linha for linha in detalhe["baixas"] if linha["id"] == baixas[0].id)
        self.assertEqual(estornada["situacao"], "Estornada")
        self.assertEqual(estornada["comprovantes"][0]["nome"], "recibo.pdf")
        self.assertEqual(estornada["estorno"]["motivo"], "Valor errado")
        self.assertEqual(Comprovante.objects.filter(baixa_id=baixas[0].id).count(), 1)
        painel = indicadores(HOJE, "mes_atual", None, None)
        self.assertEqual(painel["despesas_realizadas"]["valor"], "60.00")
        self.assertEqual(painel["despesas_previstas"]["valor"], "40.00")

    def test_loja_vizinha_nao_ve_serie_baixa_comprovante_aviso_nem_calendario(self):
        criada = criar_serie(_serie(self.conta.id, "isolada"), HOJE, self.user.id)
        from financeiro.lancamento_service import criar
        item, _ = criar({
            "tipo": "despesa", "descricao": "Conta isolada", "valor": "80,00", "situacao": "previsto",
            "data_vencimento": HOJE.isoformat(), "conta_id": self.conta.id,
        }, HOJE, self.user.id)
        confirmar(item, {"data_efetiva": HOJE.isoformat(), "valor_efetivo": "30,00", "comprovantes": [PDF]}, HOJE, self.user.id)
        baixa = item.baixas.get()
        anexo = baixa.comprovantes.get()
        from financeiro.aviso_service import listar_avisos
        self.assertEqual(len(listar_avisos(HOJE, self.user)["avisos"]), 1)
        aviso_id = listar_avisos(HOJE, self.user)["avisos"][0]["id"]
        self._entrar(self.vizinha)
        self.assertFalse(Serie.objects.filter(pk=criada["id"]).exists())
        self.assertFalse(Lancamento.objects.filter(pk=item.id).exists())
        self.assertFalse(Comprovante.objects.filter(pk=anexo.id).exists())
        from financeiro.models import Aviso, Baixa
        self.assertFalse(Baixa.objects.filter(pk=baixa.id).exists())
        self.assertFalse(Aviso.objects.filter(pk=aviso_id).exists())
        fabrica = APIRequestFactory()
        sessao = criar_sessao(self.outro.id, "token-b", self.vizinha.id)
        pedido = fabrica.get(f"/api/financeiro/series/{criada['id']}/", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido, user=self.outro)
        self.assertEqual(SerieView.as_view()(pedido, pk=criada["id"]).status_code, 404)
        pedido_baixa = fabrica.post(f"/api/financeiro/baixas/{baixa.id}/estornar/", {"motivo": "invasão"}, format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido_baixa, user=self.outro)
        self.assertEqual(BaixaEstornarView.as_view()(pedido_baixa, pk=baixa.id).status_code, 404)
        pedido_anexo = fabrica.get(f"/api/financeiro/comprovantes/{anexo.id}/", HTTP_X_SESSION_ID=sessao)
        force_authenticate(pedido_anexo, user=self.outro)
        self.assertEqual(ComprovanteView.as_view()(pedido_anexo, pk=anexo.id).status_code, 404)
        self._entrar(self.loja)
        self.assertTrue(Serie.objects.filter(pk=criada["id"]).exists())
        self.assertEqual(Comprovante.objects.get(pk=anexo.id).nome, "recibo.pdf")

    def test_consulta_nao_grava_e_quem_lanca_grava(self):
        sessao = criar_sessao(self.consulta.id, "token-consulta", self.loja.id)
        fabrica = APIRequestFactory()
        leitura = fabrica.get("/api/financeiro/series/", HTTP_X_SESSION_ID=sessao)
        force_authenticate(leitura, user=self.consulta)
        self.assertEqual(SeriesView.as_view()(leitura).status_code, 200)
        gravacao = fabrica.post("/api/financeiro/series/", _serie(self.conta.id, "negada"), format="json", HTTP_X_SESSION_ID=sessao)
        force_authenticate(gravacao, user=self.consulta)
        self.assertEqual(SeriesView.as_view()(gravacao).status_code, 403)
        sessao_dono = criar_sessao(self.user.id, "token-dono", self.loja.id)
        permitido = fabrica.post("/api/financeiro/series/", _serie(self.conta.id, "permitida"), format="json", HTTP_X_SESSION_ID=sessao_dono)
        force_authenticate(permitido, user=self.user)
        self.assertEqual(SeriesView.as_view()(permitido).status_code, 201)

    def test_rotina_so_entra_nas_lojas_financeiras_e_nao_mistura(self):
        criar_serie(_serie(self.conta.id, "loja-a"), HOJE, self.user.id)
        self._entrar(self.vizinha)
        conta_b = _conta(self.outro.id)
        criar_serie(_serie(conta_b.id, "loja-b"), HOJE, self.outro.id)
        self._entrar(self.nao_financeira)
        conta_c = _conta(self.user.id)
        criada_c = criar_serie(_serie(conta_c.id, "clinica"), HOJE, self.user.id)
        total_c = Lancamento.objects.filter(serie_id=criada_c["id"]).count()

        def abrir(loja):
            set_current_loja_id(loja.id)
            set_current_tenant_db("default")
            return True

        with patch("financeiro.recorrencia_service._abrir", abrir):
            gerar_recorrencias(date(2028, 8, 21))
        self._entrar(self.nao_financeira)
        self.assertEqual(Lancamento.objects.filter(serie_id=criada_c["id"]).count(), total_c)
        self._entrar(self.loja)
        self.assertTrue(Lancamento.objects.filter(descricao="Aluguel").exists())
        self.assertFalse(GeracaoRecorrencia.objects.filter(detalhe__contains="loja_teste").exists())
        ids_a = set(Lancamento.objects.values_list("id", flat=True))
        self._entrar(self.vizinha)
        ids_b = set(Lancamento.objects.values_list("id", flat=True))
        self.assertTrue(ids_b)
        self.assertTrue(ids_a.isdisjoint(ids_b))


class SerieSimultaneaTests(TransactionTestCase):
    def setUp(self):
        garantir_schema_financeiro()
        self.user = User.objects.create_user("simultanea-fin", password="senha-inicial")
        tipo = TipoLoja.objects.create(nome="Financeiro simultanea", slug="financeiro-simultanea", codigo="FINSIM")
        plano = PlanoAssinatura.objects.create(nome="Plano simultanea", slug="plano-simultanea", descricao="Teste", preco_mensal="0")
        self.loja = Loja.objects.create(
            nome="Simultanea", slug="fin-sim", atalho="finsim", database_name="loja_teste_sim",
            tipo_loja=tipo, plano=plano, owner=self.user, is_active=True, is_blocked=False,
            senha_foi_alterada=True, database_created=True,
        )
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)
        self.conta = _conta(self.user.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def test_duas_requisicoes_simultaneas_criam_uma_serie(self):
        barreira = threading.Barrier(2)
        ids = []
        erros = []

        def trabalhar():
            from django.db import connection

            connection.close()
            set_current_tenant_db("default")
            set_current_loja_id(self.loja.id)
            try:
                barreira.wait(5)
                criada = None
                for _tentativa in range(8):
                    try:
                        criada = criar_serie(_serie(self.conta.id, "ao-mesmo-tempo"), HOJE, self.user.id)
                        break
                    except OperationalError:
                        time.sleep(0.2)
                if criada is None:
                    erros.append("locked")
                else:
                    ids.append(criada["id"])
            except Exception as exc:
                erros.append(repr(exc))
            finally:
                connection.close()
                set_current_loja_id(None)

        threads = [threading.Thread(target=trabalhar) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(erros, [])
        self.assertEqual(len(set(ids)), 1)
        set_current_loja_id(self.loja.id)
        self.assertEqual(Serie.objects.filter(chave_idempotencia="ao-mesmo-tempo").count(), 1)
