"""Sincronização dos limites cardíacos: versão estável e diagnóstico sem confirmação falsa."""
from datetime import timedelta
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.dispositivo_service import limites_da_pessoa
from lwk_saude.frequencia_service import _sincronizacao_limites, registrar_diagnostico_fc
from lwk_saude.throttles import DispositivoThrottle, EventoThrottle, PrioridadeThrottle


def _pessoa(**kwargs):
    base = dict(id=1, fc_minima=40, fc_maxima=125, spo2_minima=92, bateria_niveis=None, atualizado_em=timezone.now())
    base.update(kwargs)
    return SimpleNamespace(**base)


class LimitesSincronizacaoTests(SimpleTestCase):
    def test_versao_muda_quando_o_limite_muda(self):
        a = limites_da_pessoa(_pessoa())
        b = limites_da_pessoa(_pessoa(fc_maxima=120))
        self.assertNotEqual(a["versao"], b["versao"])
        self.assertEqual(a["fc_minima"], 40)
        self.assertEqual(a["pessoa_id"], 1)

    def test_versao_igual_para_os_mesmos_limites(self):
        agora = timezone.now()
        a = limites_da_pessoa(_pessoa(atualizado_em=agora))
        b = limites_da_pessoa(_pessoa(atualizado_em=agora + timedelta(minutes=5)))
        self.assertEqual(a["versao"], b["versao"])

    def test_sem_confirmacao_nao_marca_sincronizado(self):
        pessoa = _pessoa()
        relogio = SimpleNamespace(ultimo_contato_em=timezone.now())
        info = _sincronizacao_limites(pessoa, relogio, {})
        self.assertNotEqual(info["situacao"], "sincronizado")
        self.assertEqual(info["situacao"], "limites_desconhecidos")

    def test_confirmacao_da_versao_atual_marca_sincronizado(self):
        pessoa = _pessoa()
        versao = limites_da_pessoa(pessoa)["versao"]
        relogio = SimpleNamespace(ultimo_contato_em=timezone.now())
        info = _sincronizacao_limites(pessoa, relogio, {
            "limites_conhecidos": True,
            "confirmacao_limites": {"versao": versao, "aplicado_em": timezone.now().isoformat(), "fc_minima": 40, "fc_maxima": 125},
        })
        self.assertEqual(info["situacao"], "sincronizado")

    def test_queda_tem_limite_independente_das_medicoes(self):
        self.assertEqual(DispositivoThrottle.rate, "120/hour")
        self.assertEqual(EventoThrottle.rate, "600/hour")
        self.assertNotEqual(DispositivoThrottle.scope, EventoThrottle.scope)

    def test_prioridade_tem_limite_proprio(self):
        self.assertEqual(PrioridadeThrottle.rate, "120/hour")
        self.assertNotEqual(PrioridadeThrottle.scope, DispositivoThrottle.scope)
        self.assertNotEqual(PrioridadeThrottle.scope, EventoThrottle.scope)

    def test_encaminhamento_sem_diagnostico_nao_apaga_o_registro(self):
        gravado = {"ultima_fc_bpm": 86, "hr_recebidos": 11392, "qualidade_oficial": "ACCURACY_HIGH"}
        relogio = SimpleNamespace(tipo="relogio", diagnostico_fc=dict(gravado), save=lambda **kwargs: None)
        registrar_diagnostico_fc(relogio, {})
        registrar_diagnostico_fc(relogio, None)
        self.assertEqual(relogio.diagnostico_fc, gravado)
        registrar_diagnostico_fc(relogio, {"ultima_fc_bpm": 87, "hr_recebidos": 11400, "qualidade_oficial": "ACCURACY_HIGH"})
        self.assertEqual(relogio.diagnostico_fc["ultima_fc_bpm"], 87)

    def test_diagnostico_antigo_continua_sem_os_campos_novos(self):
        relogio = SimpleNamespace(tipo="relogio", diagnostico_fc={}, save=lambda **kwargs: None)
        registrar_diagnostico_fc(relogio, {"ultima_fc_bpm": 80, "fila_pendente": 1, "version_code": 31})
        self.assertEqual(relogio.diagnostico_fc["ultima_fc_bpm"], 80)
        self.assertIsNone(relogio.diagnostico_fc.get("agendamento"))

    def test_agendamento_hibrido_e_migracao_original_ficam_no_diagnostico(self):
        relogio = SimpleNamespace(tipo="relogio", diagnostico_fc={}, save=lambda **kwargs: None)
        registrar_diagnostico_fc(relogio, {
            "ultima_fc_bpm": 78,
            "fila_pendente": 2,
            "version_code": 32,
            "diagnostico_antes_confirmacao": True,
            "migracao_original_perdida": True,
            "fila_migracao_original": '{"resultado":"original_indisponivel"}',
            "fila_migracao_verificacao": '{"resultado":"repetida"}',
            "agendamento": {
                "motivo": "callback_fc_normal:agrupamento",
                "rota_callback": "wifi",
                "rota_inicio": "wifi",
                "previsto_execucao_em": "2026-12-28T10:40:00+00:00",
            },
        })
        self.assertTrue(relogio.diagnostico_fc["diagnostico_antes_confirmacao"])
        self.assertTrue(relogio.diagnostico_fc["migracao_original_perdida"])
        self.assertEqual(relogio.diagnostico_fc["agendamento"]["rota_callback"], "wifi")
        self.assertIn("original_indisponivel", relogio.diagnostico_fc["fila_migracao_original"])
