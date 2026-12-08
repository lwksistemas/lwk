"""Resultado após a locação. Os valores do exemplo são fictícios e não são da Harmonis."""

from datetime import datetime
from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas as pdf_canvas

from config.db_router import MultiTenantRouter
from clinica_beleza.models import (
    Appointment,
    AppointmentProcedure,
    Consulta,
    Despesa,
    EquipamentoClinica,
    EquipamentoProcedimento,
    FechamentoLocacao,
    LocacaoEquipamento,
    MemedTimbrado,
    Patient,
    Payment,
    Procedure,
    Professional,
    UsoEquipamento,
)
from clinica_beleza.relatorio_tabela_pdf import gerar_pdf_resultado_equipamentos
from clinica_beleza.resultado_equipamento_service import (
    calcular_resultado_equipamentos,
    planilha_resultado,
    vincular_atendimento_locacao,
)
from superadmin.models import Loja, PlanoAssinatura, TipoLoja
from tenants.middleware import set_current_loja_id


def _texto_pdf(conteudo: bytes) -> str:
    leitor = PdfReader(BytesIO(conteudo))
    return " ".join(" ".join((pagina.extract_text() or "").split()) for pagina in leitor.pages)


def _planilha_xml(conteudo: bytes) -> str:
    return ZipFile(BytesIO(conteudo)).read("xl/worksheets/sheet1.xml").decode()


class ResultadoEquipamentoTests(TestCase):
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
        tipo = TipoLoja.objects.create(nome="Clinica teste", slug="clinica-teste-resultado", codigo="RES")
        plano = PlanoAssinatura.objects.create(nome="Plano teste", slug="plano-teste-resultado", preco_mensal=1)
        owner = User.objects.create_user("resultado-teste", "resultado@example.com", "senha-teste")
        loja = Loja.objects.create(
            nome="Loja teste resultado",
            slug="loja-teste-resultado",
            cpf_cnpj="00000000000191",
            tipo_loja=tipo,
            plano=plano,
            owner=owner,
        )
        self.loja = loja
        set_current_loja_id(loja.id)
        self.paciente = Patient.objects.create(nome="Cliente teste", telefone="11999999999", loja_id=loja.id)
        self.profissional = Professional.objects.create(nome="Profissional teste", loja_id=loja.id)

    def tearDown(self):
        set_current_loja_id(None)

    def _maquina(self, nome, modelo):
        return EquipamentoClinica.objects.create(
            loja_id=self.loja.id,
            nome=nome,
            modelo=modelo,
            propriedade="alugado",
            valor=Decimal("99999"),
            proprietario_nome="Locadora teste",
        )

    def _procedimento(self, nome, preco):
        return Procedure.objects.create(
            nome=nome,
            preco=preco,
            duracao_minutos=30,
            categoria="estetica",
            loja_id=self.loja.id,
        )

    def _locacao(self, equipamento, inicio, fim, valor, *, numero=1, situacao="finalizada", disparos=None):
        locacao = LocacaoEquipamento.objects.create(
            loja_id=self.loja.id,
            equipamento=equipamento,
            numero=numero,
            data_inicio=inicio,
            data_fim=fim,
            situacao=situacao,
            modalidade="disparo_isencao" if disparos else "valor_fixo",
            valor_fixo=Decimal("1"),
            proprietario_nome="Locadora teste",
            quantidade=(fim - inicio).days + 1,
        )
        if situacao == "finalizada":
            FechamentoLocacao.objects.create(
                loja_id=self.loja.id,
                locacao=locacao,
                valor_total=valor,
                total_disparos=disparos,
                quantidade=locacao.quantidade,
            )
        return locacao

    def _uso(self, equipamento, locacao, procedimento, valor, dia, *, status="COMPLETED", agenda="COMPLETED", na_linha=True, desconto=0, pago="PAID", recebido=None):
        quando = timezone.make_aware(datetime(dia.year, dia.month, dia.day, 10, 0))
        appointment = Appointment.objects.create(
            date=quando,
            status=agenda,
            patient=self.paciente,
            professional=self.profissional,
            procedure=procedimento,
            loja_id=self.loja.id,
        )
        AppointmentProcedure.objects.create(
            loja_id=self.loja.id,
            appointment=appointment,
            procedure=procedimento,
            valor=valor,
            equipamento=equipamento if na_linha else None,
        )
        consulta = Consulta.objects.create(
            loja_id=self.loja.id,
            appointment=appointment,
            patient=self.paciente,
            professional=self.profissional,
            procedure=procedimento,
            status=status,
        )
        if locacao is not None:
            UsoEquipamento.objects.create(
                loja_id=self.loja.id,
                equipamento=equipamento,
                consulta=consulta,
                locacao=locacao,
                profissional=self.profissional,
            )
        Payment.objects.create(
            loja_id=self.loja.id,
            appointment=appointment,
            amount=recebido if recebido is not None else valor,
            payment_method="PIX",
            status=pago,
            desconto=desconto,
        )
        return consulta

    def test_exemplo_de_duas_maquinas_no_mesmo_periodo(self):
        from datetime import date

        ultra = self._maquina("ULTRAFORMER", "LPT292")
        eteria = self._maquina("ETERIA", "ETERIA")
        proc_u = self._procedimento("Procedimento ultra", Decimal("14000"))
        proc_e = self._procedimento("Procedimento eteria", Decimal("10800"))
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=ultra, procedure=proc_u)
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=eteria, procedure=proc_e)
        loc_u = self._locacao(ultra, date(2026, 12, 1), date(2026, 12, 15), Decimal("5000"), disparos=3000)
        loc_e = self._locacao(eteria, date(2026, 12, 1), date(2026, 12, 12), Decimal("4000"), disparos=2000)
        self._uso(ultra, loc_u, proc_u, Decimal("14000"), date(2026, 12, 8))
        self._uso(eteria, loc_e, proc_e, Decimal("10800"), date(2026, 12, 9))
        Despesa.objects.create(
            loja_id=self.loja.id,
            descricao="Conta da locação",
            valor=Decimal("5000"),
            status="PENDING",
            data_vencimento=date(2026, 12, 20),
            chave_nfe=f"LOCF{loc_u.fechamento.id:010d}",
        )

        resultado = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        indicadores = resultado["indicadores"]
        self.assertEqual(Decimal(indicadores["faturamento"]), Decimal("24800.00"))
        self.assertEqual(Decimal(indicadores["custo"]), Decimal("9000.00"))
        self.assertEqual(Decimal(indicadores["resultado"]), Decimal("15800.00"))
        self.assertEqual(Decimal(indicadores["margem"]), Decimal("63.71"))
        por_nome = {grupo["nome"]: grupo for grupo in resultado["grupos"]}
        self.assertEqual(Decimal(por_nome["ULTRAFORMER"]["resultado"]), Decimal("9000.00"))
        self.assertEqual(Decimal(por_nome["ULTRAFORMER"]["margem"]), Decimal("64.29"))
        self.assertEqual(por_nome["ULTRAFORMER"]["diarias"], 15)
        self.assertEqual(por_nome["ULTRAFORMER"]["locacoes"][0]["disparos"], 3000)
        self.assertEqual(Decimal(por_nome["ETERIA"]["resultado"]), Decimal("6800.00"))
        self.assertEqual(Decimal(por_nome["ETERIA"]["margem"]), Decimal("62.96"))
        self.assertEqual(por_nome["ETERIA"]["diarias"], 12)
        self.assertEqual(por_nome["ULTRAFORMER"]["locacoes"][0]["lancamentos"][0]["status"], "PENDING")
        pdf = gerar_pdf_resultado_equipamentos(
            resultado=resultado,
            loja=self.loja,
            data_inicio=date(2026, 12, 1),
            data_fim=date(2026, 12, 31),
        )
        self.assertTrue(pdf.getvalue().startswith(b"%PDF"))
        texto = _texto_pdf(pdf.getvalue())
        for trecho in (
            "24.800,00",
            "9.000,00",
            "15.800,00",
            "63,71%",
            "64,29%",
            "62,96%",
            "ULTRAFORMER",
            "ETERIA",
            "01/12/2026 a 15/12/2026",
            "01/12/2026 a 12/12/2026",
            "Documento de uso interno",
            "Página 1",
            "Emitido em",
        ):
            self.assertIn(trecho, texto)
        self.assertNotIn("Harmonis", texto)
        self.assertNotIn("Harmonís", texto)
        planilha = planilha_resultado(resultado)
        self.assertTrue(planilha.startswith(b"PK"))
        xml = _planilha_xml(planilha)
        for trecho in ("24800.00", "9000.00", "15800.00", "63.71", "64.29", "62.96", "ULTRAFORMER", "ETERIA"):
            self.assertIn(trecho, xml)
        folha = BytesIO()
        timbre = pdf_canvas.Canvas(folha, pagesize=A4)
        timbre.drawString(72, 800, "TIMBRADO-TESTE")
        timbre.save()
        MemedTimbrado.objects.create(loja_id=self.loja.id, pdf=folha.getvalue(), pdf_nome="timbrado-teste.pdf")
        com_timbre = gerar_pdf_resultado_equipamentos(
            resultado=resultado,
            loja=self.loja,
            data_inicio=date(2026, 12, 1),
            data_fim=date(2026, 12, 31),
        )
        texto_timbre = _texto_pdf(com_timbre.getvalue())
        self.assertIn("TIMBRADO-TESTE", texto_timbre)
        self.assertIn("24.800,00", texto_timbre)
        self.assertIn("ULTRAFORMER", texto_timbre)
        self.assertIn("Documento de uso interno", texto_timbre)
        caixa = PdfReader(BytesIO(com_timbre.getvalue())).pages[0].mediabox
        self.assertGreater(float(caixa.height), float(caixa.width))

    def test_segunda_locacao_nao_altera_a_primeira_e_o_custo_e_o_fechamento(self):
        from datetime import date

        maquina = self._maquina("Laser", "X")
        procedimento = self._procedimento("Sessão", Decimal("1000"))
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=maquina, procedure=procedimento)
        primeira = self._locacao(maquina, date(2026, 12, 1), date(2026, 12, 10), Decimal("800"), numero=1)
        segunda = self._locacao(maquina, date(2027, 1, 1), date(2027, 1, 5), Decimal("300"), numero=2)
        self._uso(maquina, primeira, procedimento, Decimal("1000"), date(2026, 12, 3))
        self._uso(maquina, segunda, procedimento, Decimal("400"), date(2027, 1, 2))
        dezembro = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        self.assertEqual(len(dezembro["grupos"][0]["locacoes"]), 1)
        self.assertEqual(Decimal(dezembro["indicadores"]["custo"]), Decimal("800.00"))
        self.assertEqual(Decimal(dezembro["indicadores"]["faturamento"]), Decimal("1000.00"))
        janeiro = calcular_resultado_equipamentos(data_inicio=date(2027, 1, 1), data_fim=date(2027, 1, 31))
        self.assertEqual(Decimal(janeiro["indicadores"]["custo"]), Decimal("300.00"))
        self.assertEqual(Decimal(janeiro["indicadores"]["faturamento"]), Decimal("400.00"))

    def test_sem_faturamento_margem_nao_se_aplica_e_prejuizo_fica_negativo(self):
        from datetime import date

        sem_uso = self._maquina("Sem uso", "A")
        self._locacao(sem_uso, date(2026, 12, 1), date(2026, 12, 2), Decimal("500"))
        negativo = self._maquina("Negativo", "B")
        procedimento = self._procedimento("Baixo", Decimal("100"))
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=negativo, procedure=procedimento)
        locacao = self._locacao(negativo, date(2026, 12, 1), date(2026, 12, 2), Decimal("500"), numero=1)
        self._uso(negativo, locacao, procedimento, Decimal("100"), date(2026, 12, 2))
        so_custo = calcular_resultado_equipamentos(
            data_inicio=date(2026, 12, 1),
            data_fim=date(2026, 12, 31),
            equipamento_id=sem_uso.id,
        )
        self.assertEqual(Decimal(so_custo["indicadores"]["faturamento"]), Decimal("0.00"))
        self.assertIsNone(so_custo["indicadores"]["margem"])
        self.assertEqual(so_custo["composicao"]["modo"], "absoluto")
        prejuizo = calcular_resultado_equipamentos(
            data_inicio=date(2026, 12, 1),
            data_fim=date(2026, 12, 31),
            equipamento_id=negativo.id,
        )
        self.assertEqual(Decimal(prejuizo["indicadores"]["resultado"]), Decimal("-400.00"))
        self.assertEqual(prejuizo["composicao"]["modo"], "absoluto")
        texto = _texto_pdf(gerar_pdf_resultado_equipamentos(
            resultado=prejuizo,
            loja=self.loja,
            data_inicio=date(2026, 12, 1),
            data_fim=date(2026, 12, 31),
        ).getvalue())
        self.assertIn("-R$ 400,00", texto)
        self.assertNotIn("R$ -", texto)

    def test_locacao_aberta_nao_entra_no_resultado_e_uso_sem_locacao_fica_de_fora(self):
        from datetime import date

        maquina = self._maquina("Aberta", "A")
        procedimento = self._procedimento("Uso", Decimal("700"))
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=maquina, procedure=procedimento)
        aberta = self._locacao(maquina, date(2026, 12, 1), date(2026, 12, 20), Decimal("0"), situacao="em_andamento")
        self._uso(maquina, aberta, procedimento, Decimal("700"), date(2026, 12, 4))
        self._uso(maquina, None, procedimento, Decimal("300"), date(2026, 12, 5))
        resultado = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        self.assertEqual(Decimal(resultado["indicadores"]["faturamento"]), Decimal("0.00"))
        self.assertTrue(resultado["grupos"][0]["provisoria"])
        self.assertEqual(len(resultado["inconsistencias"]), 1)
        self.assertIn("Sem locação", resultado["inconsistencias"][0]["motivo"])

    def test_duas_maquinas_no_mesmo_procedimento_usam_a_registrada(self):
        from datetime import date

        primeira = self._maquina("Primeira", "A")
        segunda = self._maquina("Segunda", "B")
        procedimento = self._procedimento("Compartilhado", Decimal("900"))
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=primeira, procedure=procedimento)
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=segunda, procedure=procedimento)
        loc_a = self._locacao(primeira, date(2026, 12, 1), date(2026, 12, 3), Decimal("100"))
        self._locacao(segunda, date(2026, 12, 1), date(2026, 12, 3), Decimal("100"))
        self._uso(primeira, loc_a, procedimento, Decimal("900"), date(2026, 12, 2))
        resultado = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        por_nome = {grupo["nome"]: Decimal(grupo["faturamento"]) for grupo in resultado["grupos"]}
        self.assertEqual(por_nome["Primeira"], Decimal("900.00"))
        self.assertEqual(por_nome["Segunda"], Decimal("0.00"))

    def test_desconto_e_cancelado_e_rateio_do_periodo(self):
        from datetime import date

        maquina = self._maquina("Rateio", "A")
        procedimento = self._procedimento("Com desconto", Decimal("1000"))
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=maquina, procedure=procedimento)
        locacao = self._locacao(maquina, date(2026, 11, 16), date(2026, 12, 15), Decimal("3000"))
        self._uso(maquina, locacao, procedimento, Decimal("1000"), date(2026, 12, 2), desconto=Decimal("100"), recebido=Decimal("900"))
        self._uso(maquina, locacao, procedimento, Decimal("500"), date(2026, 12, 3), status="CANCELLED", agenda="CANCELLED")
        dezembro = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        self.assertEqual(Decimal(dezembro["indicadores"]["faturamento"]), Decimal("900.00"))
        self.assertEqual(Decimal(dezembro["indicadores"]["custo"]), Decimal("1500.00"))
        atendimento = dezembro["grupos"][0]["locacoes"][0]["atendimentos"][0]
        self.assertEqual(Decimal(atendimento["desconto"]), Decimal("100.00"))
        self.assertEqual(Decimal(atendimento["recebido"]), Decimal("900.00"))

    def test_disparo_e_valor_fixo_nao_duplicam_e_vinculo_respeita_a_data(self):
        from datetime import date

        ultra = self._maquina("Ultraformer", "LPT")
        eteria = self._maquina("Eteria", "ET")
        proc_ultra = self._procedimento("Protocolo Ultra", Decimal("14000"))
        proc_eteria = self._procedimento("Protocolo Eteria", Decimal("10800"))
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=ultra, procedure=proc_ultra)
        EquipamentoProcedimento.objects.create(loja_id=self.loja.id, equipamento=eteria, procedure=proc_eteria)
        loc_ultra = self._locacao(ultra, date(2026, 12, 1), date(2026, 12, 15), Decimal("5000"), disparos=3000)
        loc_eteria = self._locacao(eteria, date(2026, 12, 1), date(2026, 12, 12), Decimal("4000"))
        self.assertEqual(loc_ultra.modalidade, "disparo_isencao")
        self.assertEqual(loc_eteria.modalidade, "valor_fixo")
        self._uso(ultra, loc_ultra, proc_ultra, Decimal("14000"), date(2026, 12, 8))
        self._uso(eteria, loc_eteria, proc_eteria, Decimal("10800"), date(2026, 12, 9))
        Despesa.objects.create(
            loja_id=self.loja.id,
            descricao="Locação já lançada",
            valor=Decimal("5000.00"),
            data_vencimento=date(2026, 12, 20),
            status="PENDING",
            chave_nfe=f"LOCF-{loc_ultra.id}",
        )
        despesas_antes = Despesa.objects.count()
        fechamento_antes = loc_ultra.fechamento.valor_total
        resultado = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        self.assertEqual(Decimal(resultado["indicadores"]["faturamento"]), Decimal("24800.00"))
        self.assertEqual(Decimal(resultado["indicadores"]["custo"]), Decimal("9000.00"))
        self.assertEqual(Decimal(resultado["indicadores"]["resultado"]), Decimal("15800.00"))
        self.assertEqual(Despesa.objects.count(), despesas_antes)
        self.assertEqual(loc_ultra.fechamento.valor_total, fechamento_antes)
        por_nome = {grupo["nome"]: Decimal(grupo["faturamento"]) for grupo in resultado["grupos"]}
        self.assertEqual(por_nome["Ultraformer"], Decimal("14000.00"))
        self.assertEqual(por_nome["Eteria"], Decimal("10800.00"))

        posterior = self._locacao(ultra, date(2027, 1, 1), date(2027, 1, 10), Decimal("100"), numero=2)
        self._uso(ultra, None, proc_ultra, Decimal("250"), date(2026, 12, 9), na_linha=False)
        pendente = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        self.assertEqual(Decimal(pendente["indicadores"]["faturamento"]), Decimal("24800.00"))
        self.assertEqual(pendente["pendencias"]["quantidade"], 1)
        self.assertEqual(Decimal(pendente["pendencias"]["faturamento"]), Decimal("250.00"))
        item = pendente["inconsistencias"][0]
        opcoes = [locacao["id"] for grupo in item["opcoes"] for locacao in grupo["locacoes"]]
        self.assertIn(loc_ultra.id, opcoes)
        self.assertNotIn(posterior.id, opcoes)
        planilha = _planilha_xml(planilha_resultado(pendente))
        self.assertIn("Estes valores não fazem parte do resultado calculado.", planilha)
        self.assertIn("24800.00", planilha)
        linha = AppointmentProcedure.objects.get(valor=Decimal("250.00"))
        with self.assertRaises(ValueError):
            vincular_atendimento_locacao(
                procedimento_id=linha.id,
                equipamento_id=ultra.id,
                locacao_id=posterior.id,
            )
        self.assertEqual(Despesa.objects.count(), despesas_antes)
        vinculo = vincular_atendimento_locacao(
            procedimento_id=linha.id,
            equipamento_id=ultra.id,
            locacao_id=loc_ultra.id,
        )
        self.assertEqual(vinculo["locacao_id"], loc_ultra.id)
        self.assertEqual(vinculo["data_atendimento"], "2026-12-09")
        uso = UsoEquipamento.objects.get(equipamento=ultra, consulta_id=vinculo["consulta_id"])
        self.assertEqual(uso.locacao_id, loc_ultra.id)
        linha.refresh_from_db()
        self.assertEqual(linha.equipamento_id, ultra.id)
        self.assertEqual(Despesa.objects.count(), despesas_antes)
        loc_ultra.fechamento.refresh_from_db()
        self.assertEqual(loc_ultra.fechamento.valor_total, fechamento_antes)
        regularizado = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        self.assertEqual(regularizado["pendencias"]["quantidade"], 0)
        self.assertEqual(Decimal(regularizado["indicadores"]["faturamento"]), Decimal("25050.00"))
        self.assertEqual(Decimal(regularizado["indicadores"]["custo"]), Decimal("9000.00"))
        por_nome = {grupo["nome"]: Decimal(grupo["faturamento"]) for grupo in regularizado["grupos"]}
        self.assertEqual(por_nome["Ultraformer"], Decimal("14250.00"))
        self.assertEqual(por_nome["Eteria"], Decimal("10800.00"))
