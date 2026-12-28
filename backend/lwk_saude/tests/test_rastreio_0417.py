"""Rastreio de horários e rotas. Sem produção e sem alerta."""
from datetime import datetime, timezone
from types import SimpleNamespace

from django.test import SimpleTestCase

from lwk_saude.dispositivo_service import (
    _com_rota,
    _medicao_valida,
    _mesclar_fc_minuto,
    _observacao_mais_completa,
    _preservar_primeiros,
    _rastreio_do_item,
)
from lwk_saude.frequencia_service import _atrasos_validos, _callback_conhecido, _intervalo_s


def _dt(texto):
    return datetime.fromisoformat(texto).replace(tzinfo=timezone.utc)


class RastreioRotaTests(SimpleTestCase):
    def test_observacao_mais_completa_nao_apaga_rota_original(self):
        atual = {"observacao": "inicio_min=a; rota_envio=wifi", "rota_primeira": "wifi"}
        nova = {"observacao": "inicio_min=a; inicio_max=b; qualidade_min=ACCURACY_HIGH; amostras_validas=10"}
        obs = _observacao_mais_completa(atual, nova)
        self.assertIn("rota_envio=wifi", obs)
        self.assertIn("amostras_validas=10", obs)

    def test_primeira_rota_permanece_imutavel(self):
        campos = {"observacao": "amostras_validas=3"}
        _com_rota(campos, {"rota_envio": "wifi"}, "wifi")
        self.assertEqual(campos["rota_primeira"], "wifi")
        _com_rota(campos, {"rota_envio": "bluetooth"}, "bluetooth")
        self.assertEqual(campos["rota_primeira"], "wifi")
        self.assertEqual(campos["rota_ultima"], "bluetooth")
        self.assertIn("bluetooth", campos["rotas_alternativas"])
        self.assertIn("rota_envio=wifi", campos["observacao"])

    def test_revisao_posterior_nao_troca_primeiro_callback(self):
        pessoa = SimpleNamespace(fc_minima=40, fc_maxima=125)
        atual = {
            "tipo": "frequencia_cardiaca",
            "chave": "relogio-fc-m-1",
            "inicio": _dt("2026-12-28T12:18:01"),
            "fim": _dt("2026-12-28T12:18:01"),
            "valor": 86.0,
            "valor_min": 80.0,
            "valor_max": 86.0,
            "detalhe": "ACCURACY_HIGH",
            "observacao": "rota_envio=wifi",
            "origem": "LWK",
            "aparelho": "watch",
            "lido_em": _dt("2026-12-28T12:18:10"),
            "primeiro_callback_em": _dt("2026-12-28T12:18:10"),
            "primeiro_lido_em": _dt("2026-12-28T12:18:10"),
            "captura_representativa_em": _dt("2026-12-28T12:18:01"),
            "rota_primeira": "wifi",
        }
        nova = dict(atual)
        nova.update({
            "inicio": _dt("2026-12-28T12:18:40"),
            "fim": _dt("2026-12-28T12:18:40"),
            "valor": 88.0,
            "lido_em": _dt("2026-12-28T12:19:50"),
            "primeiro_callback_em": _dt("2026-12-28T12:19:50"),
            "captura_representativa_em": _dt("2026-12-28T12:18:40"),
            "rota_envio": "bluetooth",
            "rota_ultima": "bluetooth",
        })
        mesclado = _mesclar_fc_minuto(atual, nova, pessoa)
        self.assertEqual(mesclado["primeiro_callback_em"], _dt("2026-12-28T12:18:10"))
        self.assertEqual(mesclado["rota_primeira"], "wifi")
        self.assertEqual(mesclado["captura_representativa_em"], _dt("2026-12-28T12:18:40"))

    def test_historico_sem_primeiro_callback_permanece_desconhecido(self):
        atual = SimpleNamespace(
            primeiro_lido_em=None,
            primeira_captura_em=None,
            primeiro_callback_em=None,
            primeira_entrada_fila_em=None,
            primeira_tentativa_em=None,
            primeira_aceitacao_em=_dt("2026-12-28T12:18:03"),
            rota_primeira="",
            observacao="rota_envio=wifi",
        )
        campos = {"lido_em": _dt("2026-12-28T12:40:00"), "observacao": "amostras_validas=8"}
        preservado = _preservar_primeiros(atual, campos)
        self.assertIsNone(preservado["primeiro_callback_em"])
        self.assertIsNone(preservado["rota_primeira"])
        self.assertEqual(preservado["primeira_aceitacao_em"], _dt("2026-12-28T12:18:03"))

    def test_payload_0416_nao_inventa_primeiro_callback(self):
        agora = _dt("2026-12-28T12:18:20")
        rastreio = _rastreio_do_item({"lido_em": "2026-12-28T12:18:10+00:00"}, agora, agora)
        self.assertIsNone(rastreio["primeiro_callback_em"])
        self.assertEqual(rastreio["ultimo_callback_em"], _dt("2026-12-28T12:18:10"))

    def test_payload_0417_preserva_primeiro_callback(self):
        agora = _dt("2026-12-28T12:20:00")
        rastreio = _rastreio_do_item(
            {
                "primeiro_callback_em": "2026-12-28T12:18:10+00:00",
                "ultimo_callback_em": "2026-12-28T12:19:50+00:00",
                "lido_em": "2026-12-28T12:19:50+00:00",
                "primeira_captura_em": "2026-12-28T12:18:01+00:00",
                "captura_representativa_em": "2026-12-28T12:18:40+00:00",
            },
            agora,
            _dt("2026-12-28T12:19:50"),
        )
        self.assertEqual(rastreio["primeiro_callback_em"], _dt("2026-12-28T12:18:10"))
        self.assertEqual(rastreio["captura_representativa_em"], _dt("2026-12-28T12:18:40"))

    def test_intervalo_negativo_fica_fora_da_estatistica(self):
        self.assertIsNone(_intervalo_s(_dt("2026-12-28T12:19:00"), _dt("2026-12-28T12:18:00")))
        self.assertEqual(_intervalo_s(_dt("2026-12-28T12:18:00"), _dt("2026-12-28T12:18:40")), 40.0)
        self.assertEqual(_atrasos_validos([-1.2, 0.4, None, 2.0]), [0.4, 2.0])

    def test_captura_representativa_posterior_nao_substitui_callback(self):
        medicao = SimpleNamespace(
            primeiro_callback_em=_dt("2026-12-28T12:18:10"),
            primeiro_lido_em=_dt("2026-12-28T12:18:10"),
            captura_representativa_em=_dt("2026-12-28T12:18:40"),
            lido_em=_dt("2026-12-28T12:19:50"),
            recebido_em=_dt("2026-12-28T12:18:20"),
        )
        self.assertEqual(_callback_conhecido(medicao), _dt("2026-12-28T12:18:10"))
        self.assertEqual(_intervalo_s(_callback_conhecido(medicao), medicao.recebido_em), 10.0)

    def test_medicao_valida_0416_continua_aceita(self):
        agora = _dt("2026-12-28T12:18:20")
        campos = _medicao_valida(
            {
                "tipo": "frequencia_cardiaca",
                "chave": "relogio-fc-m-1",
                "inicio": "2026-12-28T12:18:01+00:00",
                "fim": "2026-12-28T12:18:01+00:00",
                "valor": 86,
                "lido_em": "2026-12-28T12:18:10+00:00",
            },
            agora,
        )
        self.assertEqual(campos["valor"], 86.0)
        self.assertIsNone(campos["primeiro_callback_em"])
