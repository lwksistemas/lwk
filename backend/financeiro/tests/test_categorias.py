from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from financeiro.categoria_service import (
    CategoriaInvalida,
    CategoriaProtegida,
    atualizar,
    criar,
    excluir,
    importar,
    listar,
    preparar_classificacao,
    situacao,
)
from financeiro.models import AuditoriaCategoria, Categoria, Lancamento
from financeiro.sugestoes import itens_catalogo
from financeiro.tests.schema_teste import garantir_schema_financeiro
from superadmin.models import Loja, PlanoAssinatura, TipoLoja
from tenants.middleware import set_current_loja_id, set_current_tenant_db


def setUpModule():
    garantir_schema_financeiro()


def loja_de(usuario, sufixo, perfil):
    tipo = TipoLoja.objects.create(nome=f"Financeiro {sufixo}", slug=f"financeiro-{sufixo}", codigo=f"FIN{sufixo.upper()}")
    plano = PlanoAssinatura.objects.create(nome=f"Plano {sufixo}", slug=f"plano-{sufixo}", descricao="Teste", preco_mensal="0")
    return Loja.objects.create(
        nome=f"Conta {sufixo}",
        slug=f"fin-{sufixo}",
        atalho=f"fin{sufixo}",
        database_name=f"loja_teste_{sufixo}",
        tipo_loja=tipo,
        plano=plano,
        owner=usuario,
        is_active=True,
        is_blocked=False,
        senha_foi_alterada=True,
        perfil_financeiro=perfil,
    )


class CatalogoSugestoesTests(TestCase):
    def test_familiar_tem_as_categorias_pedidas_e_nao_classifica_transferencia(self):
        itens = itens_catalogo("familiar")
        nomes = [item["nome"] for item in itens]
        self.assertEqual(nomes[:4], ["Salários", "Rendimentos", "Rendas extras", "Outras receitas"])
        self.assertEqual(nomes[4:], [
            "Moradia", "Alimentação", "Transporte", "Saúde", "Educação", "Contas da casa",
            "Filhos", "Despesas pessoais", "Lazer e viagens", "Assinaturas",
            "Animais de estimação", "Despesas financeiras", "Presentes e doações", "Outras despesas",
        ])
        texto = " ".join(nome for item in itens for nome in [item["nome"], *[sub["nome"] for sub in item["subcategorias"]]]).casefold()
        self.assertNotIn("transferência", texto)
        self.assertNotIn("resgate", texto)
        for item in itens:
            self.assertGreaterEqual(len(item["subcategorias"]), 1)
        pessoal = [item["nome"] for item in itens_catalogo("pessoal")]
        self.assertNotIn("Filhos", pessoal)
        self.assertIn("Salário", pessoal)


class CategoriaRegrasTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("categorias-financeiras", password="senha-inicial")
        self.loja = loja_de(self.user, "cata", "familiar")
        self.outra = loja_de(self.user, "catb", "pessoal")
        set_current_tenant_db("default")
        set_current_loja_id(self.loja.id)

    def tearDown(self):
        set_current_loja_id(None)
        set_current_tenant_db("default")

    def test_dois_niveis_herdam_tipo_e_cor_e_barram_o_terceiro(self):
        moradia = criar({"nome": " Moradia ", "tipo": "despesa", "cor": "#7C3AED", "icone": "casa"}, self.user.id)
        aluguel = criar({"nome": "Aluguel", "pai_id": moradia.id, "icone": "doc", "tipo": "receita", "cor": "#16A34A"}, self.user.id)
        self.assertEqual(aluguel.tipo, "despesa")
        self.assertEqual(aluguel.cor, "#7C3AED")
        with self.assertRaises(CategoriaInvalida):
            criar({"nome": "Quarto", "pai_id": aluguel.id, "icone": "doc"}, self.user.id)
        with self.assertRaises(CategoriaInvalida):
            criar({"nome": "moradia", "tipo": "despesa", "cor": "#7C3AED", "icone": "casa"}, self.user.id)
        with self.assertRaises(CategoriaInvalida):
            criar({"nome": "  ALUGUEL ", "pai_id": moradia.id, "icone": "doc"}, self.user.id)

    def test_tipo_sem_movimento_atualiza_subcategorias_e_com_movimento_fica_bloqueado(self):
        moradia = criar({"nome": "Moradia", "tipo": "despesa", "cor": "#7C3AED", "icone": "casa"}, self.user.id)
        aluguel = criar({"nome": "Aluguel", "pai_id": moradia.id, "icone": "doc"}, self.user.id)
        atualizar(moradia, {"nome": "Moradia", "tipo": "receita", "cor": "#0B1F3A", "icone": "casa"}, self.user.id)
        aluguel.refresh_from_db()
        self.assertEqual(aluguel.tipo, "receita")
        self.assertEqual(aluguel.cor, "#0B1F3A")
        Lancamento.objects.create(
            tipo="receita", status="cancelado", descricao="Antigo", valor=Decimal("8.00"),
            data_competencia="2026-12-01", data_vencimento="2026-12-01",
            categoria=moradia, subcategoria=aluguel, categoria_nome="Moradia",
        )
        with self.assertRaises(CategoriaProtegida):
            atualizar(moradia, {"nome": "Moradia", "tipo": "despesa", "cor": "#0B1F3A", "icone": "casa"}, self.user.id)
        self.assertEqual(Lancamento.objects.get().categoria_nome, "Moradia")

    def test_inativar_preserva_subcategoria_e_bloqueia_lancamento_novo(self):
        moradia = criar({"nome": "Moradia", "tipo": "despesa", "cor": "#7C3AED", "icone": "casa"}, self.user.id)
        aluguel = criar({"nome": "Aluguel", "pai_id": moradia.id, "icone": "doc"}, self.user.id)
        iptu = criar({"nome": "IPTU", "pai_id": moradia.id, "icone": "doc", "ativa": False}, self.user.id)
        situacao(moradia, False, self.user.id)
        aluguel.refresh_from_db()
        self.assertTrue(aluguel.ativa)
        self.assertFalse(iptu.ativa)
        with self.assertRaises(CategoriaInvalida):
            preparar_classificacao(moradia.id, aluguel.id)
        situacao(moradia, True, self.user.id)
        escolha = preparar_classificacao(moradia.id, aluguel.id)
        self.assertEqual(escolha["subcategoria_id"], aluguel.id)
        with self.assertRaises(CategoriaInvalida):
            preparar_classificacao(moradia.id, iptu.id)
        self.assertTrue(AuditoriaCategoria.objects.filter(acao="inativada", categoria_nome="Moradia").exists())
        self.assertTrue(AuditoriaCategoria.objects.filter(acao="reativada", categoria_nome="Moradia").exists())

    def test_exclusao_respeita_subcategoria_e_lancamento(self):
        moradia = criar({"nome": "Moradia", "tipo": "despesa", "cor": "#7C3AED", "icone": "casa"}, self.user.id)
        aluguel = criar({"nome": "Aluguel", "pai_id": moradia.id, "icone": "doc"}, self.user.id)
        with self.assertRaises(CategoriaProtegida):
            excluir(moradia, self.user.id)
        excluir(aluguel, self.user.id)
        self.assertFalse(Categoria.objects.filter(nome="Aluguel").exists())
        self.assertTrue(AuditoriaCategoria.objects.filter(acao="excluida", categoria_nome="Aluguel").exists())
        excluir(moradia, self.user.id)

    def test_importacao_nao_duplica_nem_altera_personalizacao(self):
        moradia = criar(
            {"nome": "Moradia", "tipo": "despesa", "cor": "#16A34A", "icone": "compras", "descricao": "Minha casa"},
            self.user.id,
        )
        criar({"nome": "Aluguel", "pai_id": moradia.id, "icone": "casa"}, self.user.id)
        selecao = [{"chave": "moradia", "subcategorias": ["aluguel", "iptu"]}, {"chave": "alimentacao", "subcategorias": ["supermercado"]}]
        previa = importar("familiar", selecao, self.user.id, False)
        self.assertEqual(Categoria.objects.filter(pai__isnull=True).count(), 1)
        self.assertIn("IPTU", [item["nome"] for item in previa["subcategorias_novas"]])
        self.assertIn("Alimentação", previa["categorias_novas"])
        importar("familiar", selecao, self.user.id, True)
        moradia.refresh_from_db()
        self.assertEqual(moradia.cor, "#16A34A")
        self.assertEqual(moradia.icone, "compras")
        self.assertEqual(moradia.descricao, "Minha casa")
        self.assertTrue(Categoria.objects.filter(pai=moradia, nome="IPTU").exists())
        self.assertEqual(Categoria.objects.filter(pai=moradia, nome="Aluguel").count(), 1)
        self.assertTrue(AuditoriaCategoria.objects.filter(acao="importada").exists())
        resumo = listar()
        self.assertEqual(resumo["total"], 2)
        self.assertEqual(resumo["despesas"], 2)
        self.assertEqual(resumo["receitas"], 0)
        from financeiro.categoria_service import sugestoes

        grupos = {item["nome"]: item for item in sugestoes("familiar")["categorias"]}
        self.assertTrue(grupos["Moradia"]["existente"])
        aluguel = next(sub for sub in grupos["Moradia"]["subcategorias"] if sub["nome"] == "Aluguel")
        iptu = next(sub for sub in grupos["Moradia"]["subcategorias"] if sub["nome"] == "IPTU")
        self.assertTrue(aluguel["existente"])
        self.assertTrue(iptu["existente"])
        self.assertTrue(grupos["Alimentação"]["existente"])
        supermercado = next(sub for sub in grupos["Alimentação"]["subcategorias"] if sub["nome"] == "Supermercado")
        self.assertTrue(supermercado["existente"])

    def test_cadastro_de_outra_conta_nao_aparece(self):
        salarios = criar({"nome": "Salários", "tipo": "receita", "cor": "#0B1F3A", "icone": "trabalho"}, self.user.id)
        set_current_loja_id(self.outra.id)
        self.assertEqual(listar()["total"], 0)
        with self.assertRaises(CategoriaInvalida):
            criar({"nome": "13º", "pai_id": salarios.id, "icone": "doc"}, self.user.id)
