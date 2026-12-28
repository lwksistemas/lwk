"""Validade dos indicadores técnicos. Prazos de alerta de 1 h permanecem."""
from datetime import timedelta

from django.core.cache import cache
from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.estado_relogio import (
    COMUNICACAO_ATUAL,
    MEDICAO_RECENTE,
    RELATO_VALIDO,
    SEM_SINAL,
    invalidar_pulso_atual,
    registrar_no_pulso,
    _no_pulso,
)


class ValidadeIndicadoresTests(SimpleTestCase):
    def test_prazos_aprovados_e_alerta_de_uma_hora_inalterado(self):
        self.assertEqual(RELATO_VALIDO, timedelta(minutes=20))
        self.assertEqual(COMUNICACAO_ATUAL, timedelta(minutes=20))
        self.assertEqual(MEDICAO_RECENTE, timedelta(minutes=15))
        self.assertEqual(SEM_SINAL, timedelta(hours=1))

    def test_pulso_guarda_horario_efetivo_e_recebimento(self):
        agora = timezone.now()
        efetivo = agora - timedelta(minutes=3)
        registrar_no_pulso(91, True, agora, efetivo=efetivo, identificado=agora - timedelta(minutes=2))
        pulso = _no_pulso(91)
        self.assertTrue(pulso["valor"])
        self.assertEqual(pulso["efetivo_em"], efetivo)
        self.assertEqual(pulso["recebido_em"], agora)
        self.assertTrue(pulso["atual"])

    def test_mudanca_de_carga_invalida_estado_atual_e_preserva_ultimo(self):
        agora = timezone.now()
        registrar_no_pulso(92, True, agora, efetivo=agora, identificado=agora)
        invalidar_pulso_atual(92)
        pulso = _no_pulso(92)
        self.assertTrue(pulso["valor"])
        self.assertFalse(pulso["atual"])
        self.assertEqual(pulso["em"], agora)

    def tearDown(self):
        cache.delete("lwk_saude:no_pulso:91")
        cache.delete("lwk_saude:no_pulso:92")
