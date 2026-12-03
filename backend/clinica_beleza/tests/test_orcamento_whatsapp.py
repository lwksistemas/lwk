"""Mensagem de orçamento no WhatsApp: resumo comercial, sem dump de cadastro."""
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from clinica_beleza.orcamento.envio import (
    _formatar_percentual_desconto,
    _nome_exibicao_clinica,
    _enviar_whatsapp,
)
from clinica_beleza.orcamento_service import (
    _format_brl,
    montar_mensagem_whatsapp_orcamento,
    observacoes_para_exibicao,
)
from whatsapp.message_templates import msg_orcamento

TZ = ZoneInfo("America/Sao_Paulo")


def _item(nome, qtd, original, customizado=None):
    return SimpleNamespace(
        nome_procedimento=nome,
        quantidade=qtd,
        valor_original=Decimal(str(original)),
        valor_customizado=Decimal(str(customizado if customizado is not None else original)),
        subtotal=Decimal(str(original)) * qtd,
    )


class FormatBrlOrcamentoTest(SimpleTestCase):
    def test_milhar_e_centavos(self):
        self.assertEqual(_format_brl(Decimal("3580")), "R$ 3.580,00")
        self.assertEqual(_format_brl(Decimal("800.50")), "R$ 800,50")


class ObservacoesExibicaoTest(SimpleTestCase):
    def test_quebra_bloco_colado(self):
        bruto = (
            "Dados do Cliente: SECRETARIA MUNICIPAL Empresa: MUNICIPIO "
            "CPF/CNPJ: 24212862000146 E-mail: foo@bar.com Telefone: (38) 99999-0000 Endereço: Rua A"
        )
        out = observacoes_para_exibicao(bruto)
        self.assertIn("\nEmpresa:", out)
        self.assertIn("\nCPF/CNPJ:", out)
        self.assertIn("\nE-mail:", out)
        self.assertIn("\nTelefone:", out)
        self.assertIn("\nEndereço:", out)

    def test_preserva_quebras_existentes(self):
        t = "Linha 1\nLinha 2"
        self.assertEqual(observacoes_para_exibicao(t), t)


class PercentualDescontoTest(SimpleTestCase):
    def test_inteiro(self):
        self.assertEqual(
            _formatar_percentual_desconto(Decimal("1470"), Decimal("294")),
            "20%",
        )

    def test_sem_desconto(self):
        self.assertEqual(
            _formatar_percentual_desconto(Decimal("100"), Decimal("0")),
            "",
        )


class NomeExibicaoClinicaTest(SimpleTestCase):
    @patch("clinica_beleza.orcamento.envio.Loja")
    @patch("clinica_beleza.models.AgendamentoOnlineConfig")
    def test_prefere_nome_publico(self, mock_cfg_cls, mock_loja_cls):
        mock_cfg_cls.objects.filter.return_value.first.return_value = SimpleNamespace(
            nome_publico="Clínica Harmonis",
        )
        mock_loja_cls.objects.using.return_value.filter.return_value.first.return_value = (
            SimpleNamespace(nome="HARMONIS ESTETICA LTDA")
        )
        self.assertEqual(_nome_exibicao_clinica(1), "Clínica Harmonis")

    @patch("clinica_beleza.orcamento.envio.Loja")
    @patch("clinica_beleza.models.AgendamentoOnlineConfig")
    def test_fallback_razao(self, mock_cfg_cls, mock_loja_cls):
        mock_cfg_cls.objects.filter.return_value.first.return_value = SimpleNamespace(
            nome_publico="",
        )
        mock_loja_cls.objects.using.return_value.filter.return_value.first.return_value = (
            SimpleNamespace(nome="HARMONIS ESTETICA LTDA")
        )
        self.assertEqual(_nome_exibicao_clinica(1, fallback="X"), "HARMONIS ESTETICA LTDA")


class MsgOrcamentoWhatsappTest(SimpleTestCase):
    def test_resumo_comercial_com_desconto_e_condicoes(self):
        criado = datetime(2026, 12, 14, 10, 0, tzinfo=TZ)
        item_a = _item("PREENCHIMENTO LABIAL", 1, "800.00", "640.00")
        item_b = _item("BOTOX - TESTA E GLABELA", 1, "670.00", "536.00")
        orc = SimpleNamespace(
            id=50,
            patient=SimpleNamespace(nome="Luiz Henrique Felix", allow_whatsapp=True),
            professional=SimpleNamespace(nome="Dra. Ana"),
            itens=SimpleNamespace(all=lambda: [item_a, item_b]),
            valor_total=Decimal("1176.00"),
            validade_dias=30,
            created_at=criado,
            observacoes="Condições: PIX à vista ou 3x no cartão\n\nDados do Cliente: SECRETARIA CNPJ 123 LGPD texto",
        )
        msg = montar_mensagem_whatsapp_orcamento(orc, "Clínica Harmonis")
        self.assertIn("Orçamento nº 50", msg)
        self.assertIn("Luiz Henrique Felix", msg)
        self.assertIn("Clínica Harmonis", msg)
        self.assertIn("Responsável: *Dra. Ana*", msg)
        self.assertIn("PREENCHIMENTO LABIAL", msg)
        self.assertIn("BOTOX", msg)
        self.assertIn("Subtotal: R$ 1.470,00", msg)
        self.assertIn("Desconto (20%): R$ 294,00", msg)
        self.assertIn("💰 *Total: R$ 1.176,00*", msg)
        self.assertIn("📅 Válido até: 13/01/2027", msg)
        self.assertIn("💳 Condições: PIX à vista ou 3x no cartão", msg)
        self.assertNotIn("SECRETARIA", msg)
        self.assertNotIn("CNPJ", msg)
        self.assertNotIn("LGPD", msg)
        self.assertIn("foto", msg.lower())

    def test_oculta_desconto_quando_zero(self):
        criado = datetime(2026, 12, 2, 10, 0, tzinfo=TZ)
        item = _item("BOTOX - TESTA E GLABELA", 1, "800.00", "800.00")
        orc = SimpleNamespace(
            id=12,
            patient=SimpleNamespace(nome="Maria"),
            professional=None,
            itens=SimpleNamespace(all=lambda: [item]),
            valor_total=Decimal("800.00"),
            validade_dias=15,
            created_at=criado,
            observacoes="",
        )
        msg = montar_mensagem_whatsapp_orcamento(orc, "Minha Clínica")
        self.assertIn("Orçamento nº 12", msg)
        self.assertNotIn("Desconto", msg)
        self.assertNotIn("Responsável:", msg)
        self.assertNotIn("Condições:", msg)
        self.assertIn("Subtotal: R$ 800,00", msg)
        self.assertIn("💰 *Total: R$ 800,00*", msg)
        validade = (criado + timedelta(days=15)).strftime("%d/%m/%Y")
        self.assertIn(f"📅 Válido até: {validade}", msg)

    def test_template_aceita_campos_novos(self):
        msg = msg_orcamento(
            nome="Maria",
            loja_nome="Harmonis",
            linhas_itens=["• Botox (1x) — R$ 800,00"],
            total="R$ 640,00",
            numero=7,
            profissional="Dra. Ana",
            subtotal="R$ 800,00",
            desconto="R$ 160,00",
            desconto_percentual="20%",
            data_validade="17/12/2026",
            condicoes="PIX à vista",
        )
        self.assertIn("Olá *Maria*", msg)
        self.assertIn("Orçamento nº 7", msg)
        self.assertIn("Harmonis", msg)
        self.assertIn("Desconto (20%): R$ 160,00", msg)
        self.assertIn("📅 Válido até: 17/12/2026", msg)
        self.assertIn("💳 Condições: PIX à vista", msg)
        self.assertNotIn("Dados do Cliente", msg)


class EnvioWhatsappAutorizacaoTest(SimpleTestCase):
    def test_bloqueia_quando_paciente_recusa_whatsapp(self):
        orc = SimpleNamespace(
            id=1,
            patient=SimpleNamespace(nome="Maria", telefone="31999999999", allow_whatsapp=False),
            professional=None,
            loja_id=1,
        )
        out = _enviar_whatsapp(orc, b"%PDF")
        self.assertFalse(out["sucesso"])
        self.assertIn("WhatsApp", out["erro"])
