"""Bloqueio de exclusão de consulta com movimentação financeira."""

from types import SimpleNamespace
from unittest import TestCase

from clinica_beleza.consulta_service.messages import (
    MSG_CONSULTA_COM_MOVIMENTACAO_FINANCEIRA,
    MSG_CONSULTA_CONCLUIDA_NAO_EXCLUI,
    consulta_tem_movimentacao_financeira,
    motivo_bloqueio_exclusao_consulta,
)


class MotivoBloqueioExclusaoConsultaTests(TestCase):
    def test_concluida_bloqueia(self):
        consulta = SimpleNamespace(status="COMPLETED", data_fim="2026-01-01", appointment=None)
        self.assertEqual(motivo_bloqueio_exclusao_consulta(consulta), MSG_CONSULTA_CONCLUIDA_NAO_EXCLUI)

    def test_sem_pagamento_permite(self):
        appointment = SimpleNamespace(
            status="SCHEDULED",
            _prefetched_objects_cache={"payment_set": []},
        )
        consulta = SimpleNamespace(status="SCHEDULED", data_fim=None, appointment=appointment)
        self.assertIsNone(motivo_bloqueio_exclusao_consulta(consulta))
        self.assertFalse(consulta_tem_movimentacao_financeira(consulta))

    def test_pago_bloqueia(self):
        payment = SimpleNamespace(
            status="PAID",
            payment_method="PIX",
            valor_pago_parcelas=150,
            amount=150,
            parcelas=SimpleNamespace(filter=lambda **_kwargs: SimpleNamespace(exists=lambda: False)),
        )
        appointment = SimpleNamespace(
            status="CONFIRMED",
            _prefetched_objects_cache={"payment_set": [payment]},
        )
        consulta = SimpleNamespace(status="RECEBER", data_fim=None, appointment=appointment)
        self.assertTrue(consulta_tem_movimentacao_financeira(consulta))
        self.assertEqual(
            motivo_bloqueio_exclusao_consulta(consulta),
            MSG_CONSULTA_COM_MOVIMENTACAO_FINANCEIRA,
        )

    def test_prazo_bloqueia(self):
        payment = SimpleNamespace(
            status="PENDING",
            payment_method="PRAZO",
            valor_pago_parcelas=0,
            amount=200,
            parcelas=SimpleNamespace(filter=lambda **_kwargs: SimpleNamespace(exists=lambda: False)),
        )
        appointment = SimpleNamespace(
            status="CONFIRMED",
            _prefetched_objects_cache={"payment_set": [payment]},
        )
        consulta = SimpleNamespace(status="SCHEDULED", data_fim=None, appointment=appointment)
        self.assertEqual(
            motivo_bloqueio_exclusao_consulta(consulta),
            MSG_CONSULTA_COM_MOVIMENTACAO_FINANCEIRA,
        )
