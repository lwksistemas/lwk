"""Operações da ficha em banco de teste. Não grava nada na Harmonis."""

from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase

from config.db_router import MultiTenantRouter

from clinica_beleza.estoque_equipamento_service import (
    devolver_equipamento,
    lancar_despesa_locacao,
    produto_equipamento_disponivel,
    registrar_bens_da_nota,
    registrar_uso_da_consulta,
    salvar_equipamento,
)
from clinica_beleza.models import Despesa, EquipamentoAnexo, EquipamentoClinica, ProdutoEstoque
from superadmin.models import Loja, PlanoAssinatura, TipoLoja
from tenants.middleware import set_current_loja_id


class OperacoesEquipamentoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls._allow_migrate = MultiTenantRouter.allow_migrate

        def allow_migrate(self, db, app_label, model_name=None, **hints):
            if db == "default" and app_label == "clinica_beleza":
                return True
            return cls._allow_migrate(self, db, app_label, model_name, **hints)

        MultiTenantRouter.allow_migrate = allow_migrate
        from django.db import connection
        from django.db.migrations.recorder import MigrationRecorder

        MigrationRecorder(connection).migration_qs.filter(app="clinica_beleza").delete()
        call_command("migrate", "clinica_beleza", database="default", interactive=False, verbosity=0)
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        MultiTenantRouter.allow_migrate = cls._allow_migrate
        super().tearDownClass()

    def setUp(self):
        tipo = TipoLoja.objects.create(nome="Clinica teste", slug="clinica-teste-equip", codigo="EQT")
        plano = PlanoAssinatura.objects.create(nome="Plano teste", slug="plano-teste-equip", preco_mensal=1)
        owner = User.objects.create_user("equip-teste", "equip-teste@example.com", "senha-teste")
        loja = Loja.objects.create(
            nome="Loja teste equipamentos",
            slug="loja-teste-equipamentos",
            cpf_cnpj="00000000000191",
            tipo_loja=tipo,
            plano=plano,
            owner=owner,
        )
        self.loja_id = loja.id
        global LOJA
        LOJA = loja.id
        set_current_loja_id(loja.id)

    def tearDown(self):
        set_current_loja_id(None)

    def test_ficha_sem_produto_fica_disponivel_no_procedimento_sem_repetir_valor(self):
        ficha = salvar_equipamento(
            {"nome": "Laser de teste", "propriedade": "proprio", "valor": "1500.00", "situacao": "disponivel"},
            loja_id=LOJA,
        )
        produto = ficha.produto
        self.assertEqual(produto.tipo_item, "equipamento")
        self.assertTrue(produto.uso_em_procedimentos)
        self.assertEqual(produto.quantidade_atual, 0)
        self.assertEqual(produto.preco_custo, 0)
        self.assertEqual(ficha.valor, Decimal("1500.00"))
        self.assertTrue(produto_equipamento_disponivel(produto.id))

    def test_propriedades_mostram_so_os_campos_da_modalidade(self):
        proprio = salvar_equipamento(
            {
                "nome": "Proprio teste",
                "propriedade": "proprio",
                "valor": "100",
                "previsao_devolucao": "2026-12-31",
                "numero_contrato": "C-1",
                "modalidade_locacao": "mensal",
            },
            loja_id=LOJA,
        )
        self.assertIsNone(proprio.previsao_devolucao)
        self.assertEqual(proprio.numero_contrato, "")
        self.assertEqual(proprio.modalidade_locacao, "")
        self.assertEqual(proprio.valor, Decimal("100"))

        comodato = salvar_equipamento(
            {"nome": "Comodato teste", "propriedade": "comodato", "valor": "999", "previsao_devolucao": "2026-08-01"},
            loja_id=LOJA,
        )
        self.assertEqual(comodato.valor, 0)
        self.assertEqual(str(comodato.previsao_devolucao), "2026-08-01")

        emprestado = salvar_equipamento(
            {"nome": "Emprestado teste", "propriedade": "emprestado", "proprietario_nome": "Terceiro"},
            loja_id=LOJA,
        )
        self.assertEqual(emprestado.proprietario_nome, "Terceiro")
        self.assertEqual(emprestado.valor, 0)
        antes = Despesa.objects.count()
        with self.assertRaisesMessage(ValueError, "Só a locação gera esta despesa."):
            lancar_despesa_locacao(comodato.id, competencia="2026-12", vencimento="2026-12-10")
        with self.assertRaisesMessage(ValueError, "Só a locação gera esta despesa."):
            lancar_despesa_locacao(emprestado.id, competencia="2026-12", vencimento="2026-12-10")
        self.assertEqual(Despesa.objects.count(), antes)

        alugado = salvar_equipamento(
            {
                "nome": "Alugado teste",
                "propriedade": "alugado",
                "valor": "1500",
                "modalidade_locacao": "mensal",
                "proprietario_nome": "Locador",
            },
            loja_id=LOJA,
        )
        self.assertEqual(alugado.modalidade_locacao, "mensal")
        self.assertEqual(alugado.valor, Decimal("1500"))

    def test_vincular_produto_existente_nao_altera_saldo_nem_custo(self):
        produto = ProdutoEstoque.objects.create(
            loja_id=LOJA,
            nome="Bem ja cadastrado",
            tipo_item="equipamento",
            quantidade_atual=1,
            preco_custo=Decimal("2690.00"),
            numero_nota="NF-TESTE",
        )
        ficha = salvar_equipamento(
            {"nome": "Bem ja cadastrado", "propriedade": "proprio", "produto_id": produto.id, "valor": "2690.00"},
            loja_id=LOJA,
        )
        produto.refresh_from_db()
        self.assertEqual(ficha.produto_id, produto.id)
        self.assertEqual(produto.quantidade_atual, 1)
        self.assertEqual(produto.preco_custo, Decimal("2690.00"))
        self.assertEqual(produto.numero_nota, "NF-TESTE")
        self.assertEqual(ProdutoEstoque.objects.filter(nome="Bem ja cadastrado").count(), 1)

    def test_produto_de_consumo_nao_e_reclassificado(self):
        produto = ProdutoEstoque.objects.create(
            loja_id=LOJA, nome="Toxina teste", tipo_item="consumo", quantidade_atual=3, preco_custo=Decimal("80"),
        )
        with self.assertRaisesMessage(ValueError, "Produto de consumo não vira equipamento"):
            salvar_equipamento(
                {"nome": "Toxina teste", "propriedade": "proprio", "produto_id": produto.id},
                loja_id=LOJA,
            )
        produto.refresh_from_db()
        self.assertEqual(produto.tipo_item, "consumo")
        self.assertEqual(produto.quantidade_atual, 3)

    def test_compra_de_equipamento_zera_estoque_e_remessa_nao_gera_despesa(self):
        compra = registrar_bens_da_nota(
            [{"acao": "novo", "nome": "Aparelho compra", "quantidade": "1", "preco_custo": "80000", "numero_nota": "10", "chave": "2" * 44}],
            loja_id=LOJA,
            operacao="equipamento",
            propriedade="proprio",
        )
        self.assertEqual(compra["criados"], 1)
        aparelho = ProdutoEstoque.objects.get(nome="Aparelho compra")
        self.assertEqual(aparelho.quantidade_atual, 0)
        self.assertEqual(aparelho.preco_custo, 0)
        ficha = EquipamentoClinica.objects.get(nome="Aparelho compra")
        self.assertEqual(ficha.valor, Decimal("80000"))

        antes = Despesa.objects.count()
        remessa = registrar_bens_da_nota(
            [{"acao": "novo", "nome": "Laser remessa", "quantidade": "1", "preco_custo": "80000", "numero_nota": "20", "chave": "3" * 44}],
            loja_id=LOJA,
            operacao="remessa",
            propriedade="comodato",
        )
        self.assertEqual(remessa["criados"], 1)
        ficha_remessa = EquipamentoClinica.objects.get(nome="Laser remessa")
        self.assertEqual(ficha_remessa.valor, 0)
        self.assertEqual(ficha_remessa.documento_tipo, "remessa")
        self.assertEqual(ficha_remessa.produto.quantidade_atual, 0)
        self.assertEqual(ficha_remessa.produto.preco_custo, 0)
        self.assertTrue(ficha_remessa.produto.uso_em_procedimentos)
        self.assertEqual(Despesa.objects.count(), antes)

    def test_anexo_de_nota_e_contrato_fica_na_ficha(self):
        ficha = salvar_equipamento({"nome": "Com anexo", "propriedade": "alugado", "valor": "10", "modalidade_locacao": "periodo"}, loja_id=LOJA)
        for tipo, nome in (("fiscal", "nota.pdf"), ("contrato", "contrato.pdf")):
            anexo = EquipamentoAnexo(loja_id=LOJA, equipamento=ficha, nome=nome, tipo=tipo)
            anexo.arquivo.save(nome, ContentFile(b"teste"), save=True)
        self.assertEqual(ficha.anexos.count(), 2)

    def test_locacao_nao_duplica_e_devolucao_so_vale_para_terceiro(self):
        ficha = salvar_equipamento(
            {"nome": "Locacao teste", "propriedade": "alugado", "valor": "1500", "modalidade_locacao": "mensal", "proprietario_nome": "Locador"},
            loja_id=LOJA,
        )
        primeiro = lancar_despesa_locacao(ficha.id, competencia="2026-12", vencimento="2026-12-10")
        segundo = lancar_despesa_locacao(ficha.id, competencia="2026-12", vencimento="2026-12-10")
        self.assertTrue(primeiro["lancado"])
        self.assertTrue(segundo["ja_existia"])
        self.assertEqual(primeiro["despesa_id"], segundo["despesa_id"])
        self.assertEqual(Despesa.objects.filter(chave_nfe__startswith=f"LOC{ficha.id:010d}").count(), 1)
        from clinica_beleza.models import CategoriaDespesa

        conta = Despesa.objects.get(pk=primeiro["despesa_id"])
        self.assertEqual(conta.categoria.nome, "Locação de equipamentos")
        self.assertEqual(conta.status, "PENDING")
        self.assertEqual(CategoriaDespesa.objects.filter(nome__iexact="Locação de equipamentos").count(), 1)

        proprio = salvar_equipamento({"nome": "Nao devolve", "propriedade": "proprio"}, loja_id=LOJA)
        with self.assertRaisesMessage(ValueError, "Só equipamento de terceiro"):
            devolver_equipamento(proprio.id, representante="Ana", condicao="boas")
        locacao = ficha.locacoes.get()
        with self.assertRaisesMessage(ValueError, "Finalize a locação"):
            devolver_equipamento(ficha.id, representante="Ana", condicao="boas")
        locacao.situacao = "finalizada"
        locacao.save(update_fields=["situacao", "updated_at"])
        ficha.situacao = "a_devolver"
        ficha.save(update_fields=["situacao", "updated_at"])
        antes = Despesa.objects.count()
        produto = ficha.produto
        quantidade = produto.quantidade_atual
        custo = produto.preco_custo
        devolver_equipamento(
            ficha.id,
            quando="2026-12-08",
            hora="15:40",
            responsavel="Marina",
            representante="Carlos",
            observacao="Entregue na portaria",
            condicao="boas",
        )
        ficha.refresh_from_db()
        locacao.refresh_from_db()
        self.assertEqual(ficha.situacao, "devolvido")
        self.assertEqual(locacao.situacao, "finalizada")
        self.assertEqual(locacao.situacao_devolucao, "devolvida")
        self.assertEqual(locacao.devolucao_representante, "Carlos")
        self.assertEqual(locacao.devolucao_responsavel, "Marina")
        self.assertEqual(locacao.devolucao_condicao, "boas")
        self.assertEqual(ficha.data_devolucao.isoformat(), "2026-12-08")
        from clinica_beleza.locacao_equipamento_service import serializar_locacao

        devolucao = serializar_locacao(locacao)["devolucao_em"]
        self.assertIn("T15:40:00", devolucao)
        self.assertIn("-03:00", devolucao)
        self.assertEqual(Despesa.objects.count(), antes)
        produto.refresh_from_db()
        self.assertEqual(produto.quantidade_atual, quantidade)
        self.assertEqual(produto.preco_custo, custo)
        repetido = lancar_despesa_locacao(ficha.id, competencia="2026-12", vencimento="2026-12-10")
        self.assertTrue(repetido["ja_existia"])
        self.assertEqual(Despesa.objects.get(pk=repetido["despesa_id"]).status, "PENDING")
        with self.assertRaisesMessage(ValueError, "já teve a devolução"):
            devolver_equipamento(ficha.id, representante="Carlos", condicao="boas")

    def test_nova_locacao_mantem_a_serie_e_o_historico(self):
        from clinica_beleza.locacao_equipamento_service import nova_locacao

        ficha = salvar_equipamento(
            {
                "nome": "Segunda locacao",
                "propriedade": "alugado",
                "numero_serie": "SERIE-1",
                "valor": "1500",
                "modalidade_locacao": "mensal",
                "proprietario_nome": "Locador",
            },
            loja_id=LOJA,
        )
        anterior = ficha.locacoes.get()
        valor_anterior = anterior.valor_fixo
        anterior.situacao = "finalizada"
        anterior.save(update_fields=["situacao", "updated_at"])
        ficha.situacao = "a_devolver"
        ficha.save(update_fields=["situacao", "updated_at"])
        devolver_equipamento(
            ficha.id,
            quando="2026-12-08",
            hora="14:05",
            responsavel="Marina",
            representante="Carlos",
            condicao="boas",
        )
        nova = nova_locacao(
            ficha.id,
            {"modalidade": "valor_fixo", "periodo": "diario", "valor_fixo": "900", "quantidade": 3, "data_inicio": "2026-12-20"},
        )
        anterior.refresh_from_db()
        ficha.refresh_from_db()
        self.assertEqual(ficha.numero_serie, "SERIE-1")
        self.assertEqual(ficha.locacoes.count(), 2)
        self.assertEqual(anterior.situacao, "finalizada")
        self.assertEqual(anterior.situacao_devolucao, "devolvida")
        self.assertEqual(anterior.valor_fixo, valor_anterior)
        self.assertEqual(nova.situacao, "em_andamento")
        self.assertEqual(nova.valor_fixo, Decimal("900"))
        self.assertNotEqual(nova.id, anterior.id)

    def test_salvar_depois_de_finalizar_nao_apaga_periodo_nem_reabre(self):
        from clinica_beleza.locacao_equipamento_service import corrigir_rascunho_de_locacao_finalizada
        from clinica_beleza.models import LocacaoEquipamento

        ficha = salvar_equipamento(
            {
                "nome": "Periodo fechado",
                "propriedade": "alugado",
                "valor": "1700",
                "modalidade": "valor_fixo",
                "periodo": "diario",
                "quantidade": 1,
                "data_entrada": "2026-12-08",
                "proprietario_nome": "Locador",
                "situacao": "em_uso",
            },
            loja_id=LOJA,
        )
        locacao = ficha.locacoes.get()
        locacao.situacao = "finalizada"
        locacao.save(update_fields=["situacao", "updated_at"])
        ficha.situacao = "a_devolver"
        ficha.save(update_fields=["situacao", "updated_at"])
        salva = salvar_equipamento(
            {
                "nome": "Periodo fechado",
                "propriedade": "alugado",
                "situacao": "disponivel",
                "data_entrada": "",
                "previsao_devolucao": "",
                "modalidade": "valor_fixo",
                "periodo": "diario",
                "quantidade": 2,
                "valor_fixo": "900",
            },
            loja_id=LOJA,
            equipamento_id=ficha.id,
        )
        locacao.refresh_from_db()
        salva.refresh_from_db()
        self.assertEqual(salva.situacao, "disponivel")
        self.assertEqual(salva.locacoes.count(), 1)
        self.assertEqual(locacao.situacao, "finalizada")
        self.assertEqual(locacao.data_inicio.isoformat(), "2026-12-08")
        self.assertEqual(locacao.valor_fixo, Decimal("1700"))
        rascunho = LocacaoEquipamento.objects.create(
            loja_id=LOJA,
            equipamento=salva,
            numero=2,
            situacao="em_andamento",
        )
        salva.situacao = "disponivel"
        salva.data_entrada = None
        salva.save(update_fields=["situacao", "data_entrada", "updated_at"])
        tentativa = salvar_equipamento(
            {
                "nome": "Periodo fechado",
                "propriedade": "alugado",
                "situacao": "em_uso",
                "data_entrada": "2026-12-20",
                "modalidade": "valor_fixo",
                "periodo": "diario",
                "quantidade": 4,
                "valor_fixo": "50",
            },
            loja_id=LOJA,
            equipamento_id=ficha.id,
        )
        rascunho.refresh_from_db()
        locacao.refresh_from_db()
        tentativa.refresh_from_db()
        self.assertIsNone(rascunho.data_inicio)
        self.assertEqual(rascunho.valor_fixo, Decimal("0"))
        self.assertEqual(locacao.data_inicio.isoformat(), "2026-12-08")
        self.assertEqual(locacao.valor_fixo, Decimal("1700"))
        self.assertEqual(tentativa.situacao, "em_uso")
        corrigir_rascunho_de_locacao_finalizada(tentativa)
        tentativa.refresh_from_db()
        self.assertEqual(tentativa.situacao, "em_uso")
        self.assertEqual(tentativa.locacoes.filter(situacao="em_andamento").count(), 0)
        self.assertEqual(tentativa.locacoes.get().data_inicio.isoformat(), "2026-12-08")

    def test_rascunho_sem_data_sai_e_devolvido_permanece(self):
        from clinica_beleza.locacao_equipamento_service import corrigir_rascunho_de_locacao_finalizada, nova_locacao
        from clinica_beleza.models import LocacaoEquipamento

        ficha = salvar_equipamento(
            {
                "nome": "Devolvida",
                "propriedade": "alugado",
                "numero_serie": "SERIE-DEV",
                "valor": "100",
                "modalidade": "valor_fixo",
                "periodo": "diario",
                "data_entrada": "2026-12-01",
                "situacao": "em_uso",
            },
            loja_id=LOJA,
        )
        locacao = ficha.locacoes.get()
        locacao.situacao = "finalizada"
        locacao.situacao_devolucao = "devolvida"
        locacao.save(update_fields=["situacao", "situacao_devolucao", "updated_at"])
        LocacaoEquipamento.objects.create(loja_id=LOJA, equipamento=ficha, numero=2, situacao="em_andamento", quantidade=1)
        ficha.situacao = "disponivel"
        ficha.save(update_fields=["situacao", "updated_at"])
        corrigir_rascunho_de_locacao_finalizada(ficha)
        ficha.refresh_from_db()
        self.assertEqual(ficha.situacao, "devolvido")
        self.assertEqual(ficha.locacoes.filter(situacao="em_andamento").count(), 0)
        self.assertEqual(ficha.locacoes.get().numero_serie, "SERIE-DEV")
        produto = ficha.produto
        ficha.situacao = "disponivel"
        ficha.save(update_fields=["situacao", "updated_at"])
        self.assertIsNone(registrar_uso_da_consulta(produto, None))
        with self.assertRaisesMessage(ValueError, "data de início"):
            nova_locacao(ficha.id, {})
        self.assertEqual(ficha.locacoes.count(), 1)
        criada = nova_locacao(ficha.id, {"data_inicio": "2026-12-20", "modalidade": "valor_fixo", "periodo": "diario", "valor_fixo": "80", "quantidade": 2})
        ficha.refresh_from_db()
        locacao.refresh_from_db()
        self.assertEqual(ficha.situacao, "disponivel")
        self.assertEqual(criada.data_inicio.isoformat(), "2026-12-20")
        self.assertEqual(criada.numero_serie, "SERIE-DEV")
        self.assertEqual(locacao.situacao, "finalizada")
        self.assertEqual(locacao.valor_fixo, Decimal("100"))
        self.assertIsNotNone(uso := registrar_uso_da_consulta(produto, None))
        self.assertEqual(uso.locacao_id, criada.id)
        self.assertEqual(locacao.usos.count(), 0)

    def test_uso_nao_baixa_quantidade_e_indisponivel_fica_de_fora(self):
        produto = ProdutoEstoque.objects.create(
            loja_id=LOJA, nome="Usado no atendimento", tipo_item="equipamento", quantidade_atual=1, preco_custo=Decimal("10"),
        )
        EquipamentoClinica.objects.create(
            loja_id=LOJA, produto=produto, nome="Usado no atendimento", propriedade="proprio", situacao="disponivel",
        )
        uso = registrar_uso_da_consulta(produto, None)
        produto.refresh_from_db()
        self.assertIsNotNone(uso)
        self.assertEqual(produto.quantidade_atual, 1)

        bloqueado = ProdutoEstoque.objects.create(
            loja_id=LOJA, nome="Em manutencao", tipo_item="equipamento", quantidade_atual=1,
        )
        EquipamentoClinica.objects.create(
            loja_id=LOJA, produto=bloqueado, nome="Em manutencao", propriedade="proprio", situacao="indisponivel",
        )
        self.assertFalse(produto_equipamento_disponivel(bloqueado.id))
        self.assertIsNone(registrar_uso_da_consulta(bloqueado, None))

    def test_valor_do_estoque_ignora_equipamento(self):
        ProdutoEstoque.objects.create(
            loja_id=LOJA, nome="Insumo", tipo_item="consumo", quantidade_atual=2, preco_custo=Decimal("10"),
        )
        ProdutoEstoque.objects.create(
            loja_id=LOJA, nome="Bem", tipo_item="equipamento", quantidade_atual=1, preco_custo=Decimal("2690"),
        )
        from django.db.models import F, Sum

        total = ProdutoEstoque.objects.exclude(tipo_item="equipamento").aggregate(
            total=Sum(F("quantidade_atual") * F("preco_custo")),
        )["total"]
        self.assertEqual(total, Decimal("20"))

    def test_disparo_so_lanca_o_valor_calculado_e_nao_quita(self):
        from clinica_beleza.models import FechamentoLocacao

        ficha = salvar_equipamento(
            {
                "nome": "Por disparo",
                "propriedade": "alugado",
                "modalidade": "disparo_isencao",
                "periodo": "diario",
                "valor_fixo": "2000",
                "valor": "2000",
                "minimo_disparos": 500,
                "valor_disparo": "1.50",
                "valor_disparo_abaixo": "2",
                "data_entrada": "2026-12-09",
                "quantidade": 1,
                "proprietario_nome": "Locadora",
            },
            loja_id=LOJA,
        )
        with self.assertRaisesMessage(ValueError, "Finalize a locação"):
            lancar_despesa_locacao(ficha.id, competencia="2026-12", vencimento="2026-12-10")
        locacao = ficha.locacoes.get()
        self.assertEqual(locacao.situacao, "em_andamento")
        locacao.situacao = "finalizada"
        locacao.situacao_conferencia = "aguardando"
        locacao.save(update_fields=["situacao", "situacao_conferencia", "updated_at"])
        fechamento = FechamentoLocacao.objects.create(
            loja_id=LOJA,
            locacao=locacao,
            valor_total=Decimal("751.50"),
            total_disparos=501,
            numero_comprovante="CL-1",
        )
        resultado = lancar_despesa_locacao(ficha.id, competencia="2026-12", vencimento="2026-12-10")
        despesa = Despesa.objects.get(pk=resultado["despesa_id"])
        self.assertEqual(despesa.valor, Decimal("751.50"))
        self.assertEqual(despesa.status, "PENDING")
        repetido = lancar_despesa_locacao(ficha.id, competencia="2027-01", vencimento="2027-01-10")
        self.assertTrue(repetido["ja_existia"])
        self.assertEqual(repetido["despesa_id"], despesa.id)
        locacao.refresh_from_db()
        self.assertEqual(locacao.situacao_conferencia, "aguardando")
        self.assertEqual(locacao.situacao_devolucao, "")
        self.assertEqual(fechamento.valor_total, Decimal("751.50"))
        from clinica_beleza.estoque_equipamento_service import validar_alteracao_despesa_locacao

        with self.assertRaisesMessage(ValueError, "correção da locação"):
            validar_alteracao_despesa_locacao(despesa, {"valor": "10"})
        validar_alteracao_despesa_locacao(despesa, {"status": "PAID", "valor": "751.50"})
        despesa.status = "PAID"
        despesa.save(update_fields=["status", "updated_at"])
        from clinica_beleza.locacao_equipamento_service import corrigir_fechamento
        from clinica_beleza.models import FechamentoRevisao

        with self.assertRaisesMessage(ValueError, "já foi paga ou cancelada"):
            corrigir_fechamento(fechamento.id, {"motivo": "Leitura revisada", "quantidade": 1, "total_disparos": 400}, responsavel_nome="Marina")
        fechamento.refresh_from_db()
        locacao.refresh_from_db()
        self.assertEqual(fechamento.valor_total, Decimal("751.50"))
        self.assertEqual(locacao.valor_fixo, Decimal("2000"))
        despesa.status = "PENDING"
        despesa.save(update_fields=["status", "updated_at"])
        corrigir_fechamento(fechamento.id, {"motivo": "Leitura revisada", "quantidade": 1, "total_disparos": 400}, responsavel_nome="Marina")
        revisao = FechamentoRevisao.objects.get(fechamento=fechamento)
        self.assertEqual(revisao.motivo, "Leitura revisada")
        self.assertEqual(revisao.responsavel_nome, "Marina")
        self.assertIsNotNone(revisao.created_at)
        self.assertEqual(revisao.valor_anterior, Decimal("751.50"))
        self.assertEqual(locacao.valor_fixo, Decimal("2000"))

    def test_nao_abre_segunda_locacao_com_a_primeira_em_andamento(self):
        from clinica_beleza.locacao_equipamento_service import nova_locacao

        ficha = salvar_equipamento(
            {
                "nome": "Uma locacao",
                "propriedade": "alugado",
                "modalidade": "valor_fixo",
                "periodo": "diario",
                "valor_fixo": "100",
                "valor": "100",
                "data_entrada": "2026-12-09",
                "proprietario_nome": "Locadora",
            },
            loja_id=LOJA,
        )
        with self.assertRaisesMessage(ValueError, "locação em andamento"):
            nova_locacao(ficha.id, {})

    def test_foto_gravada_no_disco_passa_a_url_da_midia(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from django.test import override_settings

        from clinica_beleza.estoque_equipamento_service import url_foto_equipamento

        ficha = salvar_equipamento({"nome": "Com foto", "propriedade": "proprio"}, loja_id=LOJA)
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp):
                pasta = Path(tmp) / "clinica" / "equipamentos"
                pasta.mkdir(parents=True)
                (pasta / "foto-teste.jpg").write_bytes(b"jpg")
                ficha.foto = "clinica/equipamentos/foto-teste.jpg"
                ficha.save(update_fields=["foto", "updated_at"])
                with patch(
                    "core.media_storage.media_upload",
                    return_value="https://media.lwksistemas.com.br/files/x/equipamentos/foto-teste.jpg",
                ):
                    url = url_foto_equipamento(ficha, Loja.objects.get(pk=self.loja_id))
        self.assertEqual(url, "https://media.lwksistemas.com.br/files/x/equipamentos/foto-teste.jpg")
        ficha.refresh_from_db()
        self.assertEqual(ficha.foto, url)

    def test_locacao_futura_nao_fecha_sem_justificativa_nem_cria_diaria_pela_retirada(self):
        from datetime import timedelta

        from django.utils import timezone

        from clinica_beleza.locacao_equipamento_service import finalizar_locacao, rotulo_situacao_locacao

        inicio = timezone.localdate() + timedelta(days=1)
        ficha = salvar_equipamento(
            {
                "nome": "Locacao futura",
                "propriedade": "alugado",
                "modalidade": "disparo_isencao",
                "periodo": "diario",
                "valor_fixo": "1700",
                "valor": "1700",
                "minimo_disparos": 500,
                "valor_disparo": "1.50",
                "valor_disparo_abaixo": "2",
                "data_entrada": inicio.isoformat(),
                "previsao_devolucao": (inicio + timedelta(days=6)).isoformat(),
                "quantidade": 1,
                "proprietario_nome": "Locadora",
            },
            loja_id=LOJA,
        )
        locacao = ficha.locacoes.get()
        self.assertEqual(locacao.data_fim, inicio)
        self.assertEqual(locacao.quantidade, 1)
        self.assertEqual(rotulo_situacao_locacao(locacao), "Locação futura")
        with self.assertRaisesMessage(ValueError, "ainda não começou"):
            finalizar_locacao(locacao.id, {"total_disparos": 0}, responsavel_nome="Marina")
        antes = Despesa.objects.count()
        fechamento = finalizar_locacao(
            locacao.id,
            {"total_disparos": 0, "motivo_antecipacao": "A clínica não vai utilizar o equipamento."},
            responsavel_nome="Marina",
        )
        self.assertEqual(fechamento.valor_total, Decimal("1700.00"))
        self.assertEqual(fechamento.condicoes["motivo_antecipacao"], "A clínica não vai utilizar o equipamento.")
        self.assertEqual(fechamento.condicoes["antecipada_por"], "Marina")
        locacao.refresh_from_db()
        self.assertEqual(locacao.situacao, "finalizada")
        self.assertEqual(rotulo_situacao_locacao(locacao), "Locação finalizada")
        self.assertEqual(locacao.situacao_devolucao, "")
        self.assertEqual(Despesa.objects.count(), antes)

    def test_excluir_remove_locacao_e_lancamento_pendente_e_recusa_pagamento(self):
        from datetime import date

        from clinica_beleza.estoque_equipamento_service import chave_fechamento_locacao, excluir_equipamento
        from clinica_beleza.models import FechamentoLocacao, LocacaoEquipamento

        ficha = salvar_equipamento(
            {"nome": "Teste locação", "propriedade": "alugado", "proprietario_nome": "Locadora teste", "situacao": "devolvido"},
            loja_id=LOJA,
        )
        outro = salvar_equipamento({"nome": "Máquina que fica", "propriedade": "proprio"}, loja_id=LOJA)
        produto_id = ficha.produto_id
        locacao = ficha.locacoes.get()
        locacao.situacao = "finalizada"
        locacao.data_inicio = date(2026, 12, 8)
        locacao.data_fim = date(2026, 12, 8)
        locacao.save(update_fields=["situacao", "data_inicio", "data_fim", "updated_at"])
        fechamento = FechamentoLocacao.objects.create(loja_id=LOJA, locacao=locacao, valor_total=Decimal("100.00"))
        chave = chave_fechamento_locacao(fechamento.id)
        Despesa.objects.create(
            loja_id=LOJA,
            descricao="Locação de teste",
            valor=Decimal("100.00"),
            data_vencimento=date(2026, 12, 20),
            status="PENDING",
            chave_nfe=chave,
        )
        excluir_equipamento(ficha.id)
        self.assertFalse(EquipamentoClinica.objects.filter(pk=ficha.id).exists())
        self.assertFalse(LocacaoEquipamento.objects.filter(pk=locacao.id).exists())
        self.assertFalse(Despesa.objects.filter(chave_nfe=chave).exists())
        self.assertFalse(ProdutoEstoque.objects.filter(pk=produto_id).exists())
        self.assertTrue(EquipamentoClinica.objects.filter(pk=outro.id).exists())

        pago = salvar_equipamento(
            {"nome": "Teste pago", "propriedade": "alugado", "proprietario_nome": "Locadora teste"},
            loja_id=LOJA,
        )
        locacao_paga = pago.locacoes.get()
        locacao_paga.situacao = "finalizada"
        locacao_paga.data_inicio = date(2026, 12, 8)
        locacao_paga.data_fim = date(2026, 12, 8)
        locacao_paga.save(update_fields=["situacao", "data_inicio", "data_fim", "updated_at"])
        fechamento_pago = FechamentoLocacao.objects.create(loja_id=LOJA, locacao=locacao_paga, valor_total=Decimal("80.00"))
        Despesa.objects.create(
            loja_id=LOJA,
            descricao="Locação paga",
            valor=Decimal("80.00"),
            data_vencimento=date(2026, 12, 20),
            status="PAID",
            chave_nfe=chave_fechamento_locacao(fechamento_pago.id),
        )
        with self.assertRaisesMessage(ValueError, "já tem pagamento"):
            excluir_equipamento(pago.id)
        self.assertTrue(EquipamentoClinica.objects.filter(pk=pago.id).exists())
        self.assertEqual(Despesa.objects.filter(status="PAID").count(), 1)
