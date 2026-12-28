"""Persistência do diagnóstico do relógio: campos extras, falso/zero e recusa de dado antigo."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.frequencia_service import registrar_diagnostico_fc


class _Relogio(SimpleNamespace):
    def save(self, update_fields=None):
        self.salvo = list(update_fields or [])


class DiagnosticoFcPersistenciaTests(SimpleTestCase):
    def _disp(self, anterior=None):
        return _Relogio(
            id=2,
            tipo="relogio",
            diagnostico_fc=anterior or {},
            pessoa=None,
            salvo=[],
        )

    def test_grava_watchdog_callback_registro_e_queda(self):
        disp = self._disp()
        agora = timezone.now()
        registrar_diagnostico_fc(disp, {
            "fila_pendente": 0,
            "ultima_fc_em": agora.isoformat(),
            "ultimo_callback_em": agora.isoformat(),
            "registro_ok": False,
            "queda_disponivel": True,
            "watchdog": {
                "ultimo_callback_em": agora.isoformat(),
                "registro_ok": False,
                "queda_disponivel": True,
                "tentativas_consecutivas": 0,
                "falha_persistente": False,
                "ultima_tentativa_em": agora.isoformat(),
                "ultima_tentativa_resultado": "ok",
                "no_pulso": True,
                "pulso_efetivo_em": agora.isoformat(),
            },
        })
        self.assertEqual(disp.diagnostico_fc["fila_pendente"], 0)
        self.assertIs(disp.diagnostico_fc["registro_ok"], False)
        self.assertIs(disp.diagnostico_fc["queda_disponivel"], True)
        self.assertEqual(disp.diagnostico_fc["watchdog"]["tentativas_consecutivas"], 0)
        self.assertEqual(disp.diagnostico_fc["watchdog"]["ultima_tentativa_resultado"], "ok")
        self.assertEqual(disp.diagnostico_fc["ultimo_callback_em"], agora.isoformat())

    def test_campo_ausente_nao_apaga_valor_anterior(self):
        anterior = {
            "fila_pendente": 4,
            "ultimo_callback_em": "2026-12-28T03:00:00+00:00",
            "registro_ok": True,
            "queda_disponivel": False,
            "watchdog": {"registro_ok": True},
        }
        disp = self._disp(anterior)
        registrar_diagnostico_fc(disp, {"fila_pendente": 3, "ultima_fc_em": "2026-12-28T03:10:00+00:00"})
        self.assertEqual(disp.diagnostico_fc["fila_pendente"], 3)
        self.assertEqual(disp.diagnostico_fc["ultimo_callback_em"], anterior["ultimo_callback_em"])
        self.assertIs(disp.diagnostico_fc["registro_ok"], True)
        self.assertIs(disp.diagnostico_fc["queda_disponivel"], False)

    def test_diagnostico_antigo_nao_sobrescreve_o_mais_novo(self):
        anterior = {
            "ultima_fc_em": "2026-12-28T03:17:49+00:00",
            "ultimo_callback_em": "2026-12-28T03:17:49+00:00",
            "ultima_fc_bpm": 82,
            "registro_ok": True,
        }
        disp = self._disp(anterior)
        registrar_diagnostico_fc(disp, {
            "ultima_fc_em": "2026-12-28T03:08:19+00:00",
            "ultimo_callback_em": "2026-12-28T03:08:19+00:00",
            "ultima_fc_bpm": 79,
            "registro_ok": False,
            "fila_pendente": 10,
        })
        self.assertEqual(disp.diagnostico_fc["ultima_fc_bpm"], 82)
        self.assertIs(disp.diagnostico_fc["registro_ok"], True)
        self.assertEqual(disp.diagnostico_fc["ultimo_callback_em"], anterior["ultimo_callback_em"])

    def test_lote_sem_diagnostico_do_relogio_nao_grava(self):
        disp = self._disp({"fila_pendente": 4})
        registrar_diagnostico_fc(disp, {"fabricante": "samsung"})
        self.assertEqual(disp.diagnostico_fc["fila_pendente"], 4)
        self.assertEqual(disp.salvo, [])
