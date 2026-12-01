"""Situação e totais derivados do contrato personalizado."""
from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase

from clinica_beleza.protocolo_acompanhamento import (
    derivar_situacao_contrato,
    montar_acompanhamento_contrato,
)


class DerivarSituacaoProtocoloTest(SimpleTestCase):
    def test_sem_agendamentos_aguarda(self):
        self.assertEqual(derivar_situacao_contrato(sessoes=4, status_lista=[]), "aguardando_inicio")

    def test_so_agendados_aguarda(self):
        self.assertEqual(
            derivar_situacao_contrato(sessoes=4, status_lista=["SCHEDULED", "SCHEDULED"]),
            "aguardando_inicio",
        )

    def test_parcial_em_andamento(self):
        self.assertEqual(
            derivar_situacao_contrato(sessoes=4, status_lista=["COMPLETED", "SCHEDULED"]),
            "em_andamento",
        )

    def test_todas_concluidas(self):
        self.assertEqual(
            derivar_situacao_contrato(sessoes=2, status_lista=["COMPLETED", "COMPLETED"]),
            "concluido",
        )

    def test_todas_canceladas(self):
        self.assertEqual(
            derivar_situacao_contrato(sessoes=2, status_lista=["CANCELLED", "NO_SHOW"]),
            "cancelado",
        )


class MontarAcompanhamentoTest(SimpleTestCase):
    def test_saldo_e_valor_total_menos_recebido(self):
        pagamento = SimpleNamespace(valor_pago_parcelas=Decimal("315.00"), amount=Decimal("315.00"))
        contrato = SimpleNamespace(
            sessoes=4,
            valor_total=Decimal("1260.00"),
            forma_cobranca="POR_CONSULTA",
            created_at=None,
            data_inicio=None,
            professional=SimpleNamespace(id=9, nome="Ana"),
            agendamentos=SimpleNamespace(
                all=lambda: [
                    SimpleNamespace(id=1, status="COMPLETED", date=None, sessao_numero=1),
                    SimpleNamespace(id=2, status="SCHEDULED", date=None, sessao_numero=2),
                    SimpleNamespace(id=3, status="CANCELLED", date=None, sessao_numero=3),
                ],
            ),
        )
        acomp = montar_acompanhamento_contrato(contrato, payments=[pagamento])
        self.assertEqual(acomp["situacao"], "em_andamento")
        self.assertEqual(acomp["sessoes_realizadas"], 1)
        self.assertEqual(acomp["sessoes_agendadas"], 1)
        self.assertEqual(acomp["sessoes_restantes"], 3)
        self.assertEqual(acomp["valor_recebido"], "315.00")
        self.assertEqual(acomp["saldo"], "945.00")
        self.assertFalse(acomp["pode_reagendar"])

    def test_pode_reagendar_sem_vivos(self):
        contrato = SimpleNamespace(
            sessoes=2,
            valor_total=Decimal("200.00"),
            forma_cobranca="",
            created_at=None,
            data_inicio=None,
            professional=None,
            agendamentos=SimpleNamespace(
                all=lambda: [
                    SimpleNamespace(id=1, status="CANCELLED", date=None, sessao_numero=1),
                    SimpleNamespace(id=2, status="CANCELLED", date=None, sessao_numero=2),
                ],
            ),
        )
        acomp = montar_acompanhamento_contrato(contrato, payments=[])
        self.assertEqual(acomp["situacao"], "cancelado")
        self.assertTrue(acomp["pode_reagendar"])
        self.assertEqual(acomp["saldo"], "200.00")
