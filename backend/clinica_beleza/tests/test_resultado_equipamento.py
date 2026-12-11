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
            "Cliente teste",
            "Atendimentos",
        ):
            self.assertIn(trecho, texto)
        self.assertNotIn("Harmonis", texto)
        self.assertNotIn("Harmonís", texto)
        planilha = planilha_resultado(resultado)
        self.assertTrue(planilha.startswith(b"PK"))
        xml = _planilha_xml(planilha)
        for trecho in ("24800.00", "9000.00", "15800.00", "63.71", "64.29", "62.96", "ULTRAFORMER", "ETERIA", "Cliente teste"):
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
        incluido = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        self.assertEqual(incluido["pendencias"]["quantidade"], 0)
        self.assertEqual(Decimal(incluido["indicadores"]["faturamento"]), Decimal("25050.00"))
        self.assertEqual(Decimal(incluido["indicadores"]["custo"]), Decimal("9000.00"))
        por_nome = {grupo["nome"]: Decimal(grupo["faturamento"]) for grupo in incluido["grupos"]}
        self.assertEqual(por_nome["Ultraformer"], Decimal("14250.00"))
        self.assertEqual(por_nome["Eteria"], Decimal("10800.00"))
        por_id = {locacao["id"]: locacao for grupo in incluido["grupos"] for locacao in grupo["locacoes"]}
        self.assertNotIn(posterior.id, por_id)
        planilha = _planilha_xml(planilha_resultado(incluido))
        self.assertNotIn("Estes valores não fazem parte do resultado calculado.", planilha)
        self.assertIn("25050.00", planilha)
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

    def test_atendimento_finalizado_liga_a_unica_maquina_e_fecha_o_resultado(self):
        from datetime import date

        from clinica_beleza.estoque_equipamento_service import devolver_equipamento, lancar_despesa_locacao
        from clinica_beleza.locacao_calculo import calcular_periodo_isencao
        from clinica_beleza.locacao_equipamento_service import (
            finalizar_locacao,
            marcar_em_uso_no_inicio,
            registrar_equipamento_do_atendimento,
        )
        from clinica_beleza.models import CategoriaProcedimento, EquipamentoCategoria
        from clinica_beleza.relatorio_tabela_pdf import gerar_pdf_resultado_equipamentos

        self.assertEqual(calcular_periodo_isencao(499, "1700", 500, "2", "1.50")["total"], Decimal("2698.00"))
        self.assertEqual(calcular_periodo_isencao(500, "1700", 500, "2", "1.50")["total"], Decimal("750.00"))
        self.assertEqual(calcular_periodo_isencao(501, "1700", 500, "2", "1.50")["total"], Decimal("751.50"))
        self.assertEqual(calcular_periodo_isencao(3000, "1700", 500, "2", "1.50")["total"], Decimal("4500.00"))

        dia = date(2026, 12, 8)
        ultra = self._maquina("Ultraformer", "LPT")
        cat_ultra = CategoriaProcedimento.objects.create(loja_id=self.loja.id, nome="Ultraformer", slug="ultraformer-teste")
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=ultra, categoria=cat_ultra)
        loc_ultra = self._locacao(ultra, dia, dia, Decimal("0"), situacao="em_andamento", disparos=1)
        loc_ultra.valor_fixo = Decimal("1700")
        loc_ultra.minimo_disparos = 500
        loc_ultra.valor_disparo = Decimal("1.50")
        loc_ultra.valor_disparo_abaixo = Decimal("2")
        loc_ultra.quantidade = 1
        loc_ultra.save()
        consultas = []
        for nome, valor in (("Terço médio", "1800"), ("Full face", "2500"), ("Bichectomia", "950"), ("Terço médio e papada", "2500")):
            procedimento = self._procedimento(nome, Decimal(valor))
            procedimento.categoria = "Ultraformer"
            procedimento.save(update_fields=["categoria"])
            consultas.append(self._uso(ultra, None, procedimento, Decimal(valor), dia, na_linha=False))
        self._uso(ultra, None, consultas[0].procedure, Decimal("999"), dia, na_linha=False, status="SCHEDULED", agenda="SCHEDULED")
        for consulta in consultas:
            marcar_em_uso_no_inicio(consulta)
        ultra.refresh_from_db()
        self.assertEqual(ultra.situacao, "em_uso")
        for consulta in consultas:
            registrar_equipamento_do_atendimento(consulta)
        aberto = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31), equipamento_id=ultra.id)
        linha = aberto["grupos"][0]["locacoes"][0]
        self.assertEqual(Decimal(linha["faturamento"]), Decimal("7750.00"))
        self.assertEqual(linha["custo_rotulo"], "Aguardando finalização da locação")
        self.assertIsNone(linha["resultado"])
        self.assertEqual(Decimal(aberto["indicadores"]["faturamento"]), Decimal("0.00"))
        fechamento = finalizar_locacao(loc_ultra.id, {"total_disparos": 3000}, responsavel_nome="Teste")
        self.assertEqual(fechamento.valor_total, Decimal("4500.00"))
        ultra.refresh_from_db()
        self.assertEqual(ultra.situacao, "a_devolver")
        devolver_equipamento(ultra.id, representante="Locadora teste", condicao="boas")
        ultra.refresh_from_db()
        self.assertEqual(ultra.situacao, "devolvido")
        primeiro = lancar_despesa_locacao(ultra.id, competencia="2026-12", vencimento="2026-12-20")
        repetido = lancar_despesa_locacao(ultra.id, competencia="2026-12", vencimento="2026-12-20")
        self.assertTrue(primeiro["lancado"])
        self.assertTrue(repetido["ja_existia"])
        self.assertEqual(Despesa.objects.filter(chave_nfe__startswith="LOCF").count(), 1)

        eteria = self._maquina("Eteria", "ET")
        eteria.valor = Decimal("800")
        eteria.modalidade_locacao = "periodo"
        eteria.save(update_fields=["valor", "modalidade_locacao"])
        cat_eteria = CategoriaProcedimento.objects.create(loja_id=self.loja.id, nome="Depilação a laser", slug="depilacao-laser-teste")
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=eteria, categoria=cat_eteria)
        loc_eteria = self._locacao(eteria, dia, dia, Decimal("0"), situacao="em_andamento")
        loc_eteria.valor_fixo = Decimal("800")
        loc_eteria.quantidade = 1
        loc_eteria.save(update_fields=["valor_fixo", "quantidade"])
        for nome, valor in (("Axilas", "250"), ("Pernas", "600"), ("Virilha", "350"), ("Corpo", "800")):
            procedimento = self._procedimento(nome, Decimal(valor))
            procedimento.categoria = "Depilação a laser"
            procedimento.save(update_fields=["categoria"])
            consulta = self._uso(eteria, None, procedimento, Decimal(valor), dia, na_linha=False)
            registrar_equipamento_do_atendimento(consulta)
        previsto = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31), equipamento_id=eteria.id)
        linha_eteria = previsto["grupos"][0]["locacoes"][0]
        self.assertEqual(Decimal(linha_eteria["faturamento"]), Decimal("2000.00"))
        self.assertEqual(linha_eteria["custo_rotulo"], "Previsto")
        self.assertEqual(Decimal(linha_eteria["custo"]), Decimal("800.00"))
        self.assertEqual(Decimal(linha_eteria["resultado"]), Decimal("1200.00"))
        finalizar_locacao(loc_eteria.id, {}, responsavel_nome="Teste")
        eteria.refresh_from_db()
        self.assertEqual(eteria.situacao, "a_devolver")

        resultado = calcular_resultado_equipamentos(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31))
        indicadores = resultado["indicadores"]
        self.assertEqual(Decimal(indicadores["faturamento"]), Decimal("9750.00"))
        self.assertEqual(Decimal(indicadores["custo"]), Decimal("5300.00"))
        self.assertEqual(Decimal(indicadores["resultado"]), Decimal("4450.00"))
        self.assertEqual(Decimal(indicadores["margem"]), Decimal("45.64"))
        por_nome = {grupo["nome"]: grupo for grupo in resultado["grupos"]}
        self.assertEqual(Decimal(por_nome["Ultraformer"]["faturamento"]), Decimal("7750.00"))
        self.assertEqual(Decimal(por_nome["Ultraformer"]["resultado"]), Decimal("3250.00"))
        self.assertEqual(Decimal(por_nome["Ultraformer"]["margem"]), Decimal("41.94"))
        self.assertEqual(Decimal(por_nome["Eteria"]["faturamento"]), Decimal("2000.00"))
        self.assertEqual(Decimal(por_nome["Eteria"]["custo"]), Decimal("800.00"))
        self.assertEqual(Decimal(por_nome["Eteria"]["margem"]), Decimal("60.00"))
        texto = _texto_pdf(gerar_pdf_resultado_equipamentos(
            resultado=resultado,
            loja=self.loja,
            data_inicio=date(2026, 12, 1),
            data_fim=date(2026, 12, 31),
        ).getvalue())
        self.assertIn("9.750,00", texto)
        self.assertIn("5.300,00", texto)
        self.assertIn("4.450,00", texto)
        self.assertIn("45,64%", texto)

    def test_grupo_da_maquina_atualiza_o_relatorio_sem_uso_gravado(self):
        from datetime import date

        from clinica_beleza.models import CategoriaProcedimento, EquipamentoCategoria

        dia = date(2026, 12, 11)
        etherea = self._maquina("Etherea", "ET")
        ultra = self._maquina("Ultraformer", "MPT")
        cat_laser = CategoriaProcedimento.objects.create(
            loja_id=self.loja.id, nome="Laser Etherea", slug="laser-etherea",
        )
        cat_ultra = CategoriaProcedimento.objects.create(
            loja_id=self.loja.id, nome="ultraformer", slug="ultrassom-microfocado-ultraformer",
        )
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=etherea, categoria=cat_laser)
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=ultra, categoria=cat_ultra)
        self._locacao(etherea, dia, dia, Decimal("1100"), situacao="em_andamento")
        self._locacao(ultra, dia, dia, Decimal("0"), situacao="em_andamento", disparos=1)
        laser = self._procedimento("LASER ETHEREA", Decimal("400"))
        laser.categoria = "laser-etherea"
        laser.save(update_fields=["categoria"])
        papada = self._procedimento("ULTRAFORMER PAPADA", Decimal("900"))
        papada.categoria = "ultrassom-microfocado-ultraformer"
        papada.save(update_fields=["categoria"])
        facial = self._procedimento("ANÁLISE FACIAL", Decimal("100"))
        facial.categoria = "facial"
        facial.save(update_fields=["categoria"])
        self._uso(etherea, None, laser, Decimal("400"), dia, na_linha=False, desconto=150, recebido=Decimal("250"))
        self._uso(ultra, None, papada, Decimal("900"), dia, na_linha=False)
        self._uso(etherea, None, facial, Decimal("100"), dia, na_linha=False)
        resultado = calcular_resultado_equipamentos(data_inicio=dia, data_fim=dia)
        self.assertEqual(resultado["pendencias"]["quantidade"], 0)
        por_nome = {grupo["nome"]: grupo["locacoes"][0] for grupo in resultado["grupos"]}
        self.assertEqual(Decimal(por_nome["Etherea"]["faturamento"]), Decimal("250.00"))
        self.assertEqual(por_nome["Etherea"]["atendimentos"][0]["procedimento"], "LASER ETHEREA")
        self.assertEqual(Decimal(por_nome["Ultraformer"]["faturamento"]), Decimal("900.00"))
        self.assertEqual(por_nome["Ultraformer"]["atendimentos"][0]["procedimento"], "ULTRAFORMER PAPADA")
        self.assertEqual(Decimal(resultado["indicadores"]["faturamento"]), Decimal("0.00"))
        por_grafico = {item["nome"]: item for item in resultado["grafico"]}
        self.assertEqual(por_grafico["Etherea"]["faturamento"], 250.0)
        self.assertIsNotNone(por_grafico["Etherea"]["resultado"])
        self.assertEqual(por_grafico["Ultraformer"]["faturamento"], 900.0)
        self.assertIsNone(por_grafico["Ultraformer"]["resultado"])
        self.assertEqual(resultado["composicao"]["modo"], "absoluto")
        self.assertEqual(resultado["composicao"]["faturamento"], 1150.0)

    def test_nao_liga_maquina_ambigua_futura_cancelada_nem_em_manutencao(self):
        from datetime import date, timedelta

        from clinica_beleza.locacao_equipamento_service import (
            marcar_em_uso_no_inicio,
            registrar_equipamento_do_atendimento,
        )
        from clinica_beleza.models import CategoriaProcedimento, EquipamentoCategoria

        dia = date(2026, 12, 8)
        categoria = CategoriaProcedimento.objects.create(loja_id=self.loja.id, nome="Laser teste", slug="laser-teste")
        primeira = self._maquina("Primeira laser", "A")
        segunda = self._maquina("Segunda laser", "B")
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=primeira, categoria=categoria)
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=segunda, categoria=categoria)
        self._locacao(primeira, dia, dia, Decimal("100"), situacao="em_andamento")
        self._locacao(segunda, dia, dia, Decimal("100"), situacao="em_andamento")
        procedimento = self._procedimento("Procedimento ambíguo", Decimal("400"))
        procedimento.categoria = "Laser teste"
        procedimento.save(update_fields=["categoria"])
        consulta = self._uso(primeira, None, procedimento, Decimal("400"), dia, na_linha=False)
        registrar_equipamento_do_atendimento(consulta)
        linha = AppointmentProcedure.objects.get(appointment=consulta.appointment)
        self.assertIsNone(linha.equipamento_id)
        resultado = calcular_resultado_equipamentos(data_inicio=dia, data_fim=dia)
        self.assertEqual(resultado["pendencias"]["quantidade"], 1)

        futura = self._maquina("Futura", "C")
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=futura, categoria=categoria)
        amanha = dia + timedelta(days=1)
        self._locacao(futura, amanha, amanha, Decimal("100"), situacao="em_andamento", numero=1)
        procedimento_futuro = self._procedimento("Procedimento futuro", Decimal("300"))
        procedimento_futuro.categoria = "Laser teste"
        procedimento_futuro.save(update_fields=["categoria"])
        # A categoria também está nas duas máquinas de hoje, então continua ambígua.
        # A locação futura, sozinha, não recebe o atendimento de hoje.
        so_futura = self._maquina("Somente futura", "D")
        cat_futura = CategoriaProcedimento.objects.create(loja_id=self.loja.id, nome="Futuro isolado", slug="futuro-isolado")
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=so_futura, categoria=cat_futura)
        self._locacao(so_futura, amanha, amanha, Decimal("100"), situacao="em_andamento")
        proc_futuro = self._procedimento("Só no futuro", Decimal("150"))
        proc_futuro.categoria = "Futuro isolado"
        proc_futuro.save(update_fields=["categoria"])
        consulta_futura = self._uso(so_futura, None, proc_futuro, Decimal("150"), dia, na_linha=False)
        marcar_em_uso_no_inicio(consulta_futura)
        registrar_equipamento_do_atendimento(consulta_futura)
        so_futura.refresh_from_db()
        self.assertEqual(so_futura.situacao, "disponivel")
        self.assertIsNone(AppointmentProcedure.objects.get(appointment=consulta_futura.appointment).equipamento_id)

        cancelada = self._uso(primeira, None, procedimento, Decimal("50"), dia, na_linha=False, status="CANCELLED", agenda="CANCELLED")
        registrar_equipamento_do_atendimento(cancelada)
        self.assertIsNone(AppointmentProcedure.objects.get(appointment=cancelada.appointment).equipamento_id)

        propria = self._maquina("Própria", "P")
        propria.propriedade = "proprio"
        propria.situacao = "disponivel"
        propria.save(update_fields=["propriedade", "situacao"])
        cat_propria = CategoriaProcedimento.objects.create(loja_id=self.loja.id, nome="Propria teste", slug="propria-teste")
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=propria, categoria=cat_propria)
        proc_proprio = self._procedimento("Uso próprio", Decimal("100"))
        proc_proprio.categoria = "Propria teste"
        proc_proprio.save(update_fields=["categoria"])
        consulta_propria = self._uso(propria, None, proc_proprio, Decimal("100"), dia, na_linha=False)
        marcar_em_uso_no_inicio(consulta_propria)
        propria.refresh_from_db()
        self.assertEqual(propria.situacao, "em_uso")
        registrar_equipamento_do_atendimento(consulta_propria)
        propria.refresh_from_db()
        self.assertEqual(propria.situacao, "disponivel")

        bloqueada = self._maquina("Em manutenção", "M")
        bloqueada.situacao = "manutencao"
        bloqueada.save(update_fields=["situacao"])
        cat_bloqueada = CategoriaProcedimento.objects.create(loja_id=self.loja.id, nome="Bloqueada teste", slug="bloqueada-teste")
        EquipamentoCategoria.objects.create(loja_id=self.loja.id, equipamento=bloqueada, categoria=cat_bloqueada)
        proc_bloqueado = self._procedimento("Uso bloqueado", Decimal("80"))
        proc_bloqueado.categoria = "Bloqueada teste"
        proc_bloqueado.save(update_fields=["categoria"])
        consulta_bloqueada = self._uso(bloqueada, None, proc_bloqueado, Decimal("80"), dia, na_linha=False)
        marcar_em_uso_no_inicio(consulta_bloqueada)
        registrar_equipamento_do_atendimento(consulta_bloqueada)
        bloqueada.refresh_from_db()
        self.assertEqual(bloqueada.situacao, "manutencao")
        self.assertIsNone(AppointmentProcedure.objects.get(appointment=consulta_bloqueada.appointment).equipamento_id)
