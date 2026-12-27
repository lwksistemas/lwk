"""Histórico técnico: só transições, retenção e leitura da sincronização já gravada."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from lwk_saude.dispositivo_service import limites_da_pessoa
from lwk_saude.frequencia_service import _sincronizacao_limites, registrar_diagnostico_fc
from lwk_saude.historico_tecnico_service import _chave, _periodo, listar, observar_pessoa

CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "hist-tecnico"}}


def _pessoa():
    return SimpleNamespace(id=7, loja_id=19, fc_minima=40, fc_maxima=125, spo2_minima=92, bateria_niveis=None, atualizado_em=timezone.now())


def _snap(**kwargs):
    agora = timezone.now()
    base = {
        "estado": "carregando",
        "carregando": True,
        "carga_desde": agora,
        "bateria": 71,
        "bateria_em": agora,
        "faixa_bateria": 14,
        "pulso": False,
        "pulso_em": agora,
        "pulso_desde": agora,
        "comunicando": True,
        "contato": agora,
        "fc_recente": False,
        "ultima_fc": agora - timedelta(hours=2),
        "sync": "sincronizado",
        "sync_em": agora,
        "versao_limites": "26a0cc48215e3a01",
        "http429": False,
        "ultimo_429": "",
        "fila": 0,
    }
    base.update(kwargs)
    return base


class SincronizacaoDiagnosticoTests(SimpleTestCase):
    def test_confirmacao_gravada_aparece_como_sincronizada(self):
        pessoa = _pessoa()
        versao = limites_da_pessoa(pessoa)["versao"]
        relogio = SimpleNamespace(ultimo_contato_em=timezone.now())
        info = _sincronizacao_limites(pessoa, relogio, {
            "limites_conhecidos": True,
            "limites_min": 40,
            "limites_max": 125,
            "limites_versao": versao,
            "confirmacao_limites": {
                "versao": versao, "fc_minima": 40, "fc_maxima": 125,
                "aplicado_em": "2026-12-27T21:55:29.383118Z",
            },
        })
        self.assertEqual(info["situacao"], "sincronizado")
        self.assertEqual(info["limites_relogio"]["fc_minima"], 40)
        self.assertEqual(info["limites_relogio"]["fc_maxima"], 125)
        self.assertEqual(info["limites_relogio"]["versao"], versao)
        self.assertEqual(info["ultima_sincronizacao"], "2026-12-27T21:55:29.383118Z")

    def test_sem_confirmacao_nao_inventa_sincronizacao(self):
        pessoa = _pessoa()
        relogio = SimpleNamespace(ultimo_contato_em=timezone.now())
        info = _sincronizacao_limites(pessoa, relogio, {"limites_conhecidos": True, "limites_min": 40, "limites_max": 125})
        self.assertNotEqual(info["situacao"], "sincronizado")
        self.assertIsNone(info["ultima_sincronizacao"])

    def test_versao_diferente_fica_desatualizada(self):
        pessoa = _pessoa()
        relogio = SimpleNamespace(ultimo_contato_em=timezone.now())
        info = _sincronizacao_limites(pessoa, relogio, {
            "limites_conhecidos": True,
            "confirmacao_limites": {"versao": "outra", "fc_minima": 40, "fc_maxima": 125, "aplicado_em": timezone.now().isoformat()},
        })
        self.assertEqual(info["situacao"], "configuracao_desatualizada")

    def test_lote_parcial_nao_apaga_confirmacao(self):
        gravado = {
            "limites_conhecidos": True,
            "limites_versao": "abc",
            "limites_min": 40,
            "limites_max": 125,
            "confirmacao_limites": {"versao": "abc", "fc_minima": 40, "fc_maxima": 125, "aplicado_em": "2026-12-27T21:55:29Z"},
            "version_code": 29,
        }
        relogio = SimpleNamespace(tipo="relogio", diagnostico_fc=dict(gravado), save=lambda **kwargs: None, pessoa=None)
        registrar_diagnostico_fc(relogio, {"version_code": 29, "fila_pendente": 0})
        self.assertEqual(relogio.diagnostico_fc["confirmacao_limites"]["versao"], "abc")
        self.assertEqual(relogio.diagnostico_fc["limites_min"], 40)


@override_settings(CACHES=CACHE)
class HistoricoTecnicoTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.pessoa = _pessoa()
        self.relogio = SimpleNamespace(id=2)
        self.gravados = []

    def _observar(self, atual):
        def gravar(pessoa, relogio, grupo, tipo, titulo, efetivo, identificado, origem):
            self.gravados.append({"tipo": tipo, "efetivo": efetivo, "grupo": grupo, "titulo": titulo})
            return True

        with patch("lwk_saude.historico_tecnico_service._relogio", return_value=self.relogio), \
             patch("lwk_saude.historico_tecnico_service._snapshot", return_value=atual), \
             patch("lwk_saude.historico_tecnico_service._gravar", side_effect=gravar), \
             patch("lwk_saude.historico_tecnico_service.limpar_vencidas", return_value=0), \
             patch("lwk_saude.historico_tecnico_service._loja_id", return_value=19):
            return observar_pessoa(self.pessoa)

    def test_primeira_leitura_nao_inventa_historico(self):
        self.assertEqual(self._observar(_snap()), 0)
        self.assertEqual(self.gravados, [])

    def test_comunicacao_normal_nao_gera_registro(self):
        self._observar(_snap())
        self.assertEqual(self._observar(_snap(contato=timezone.now())), 0)
        self.assertEqual(self.gravados, [])

    def test_relogio_carregando_fora_do_pulso_e_retorno(self):
        self._observar(_snap(carregando=True, estado="carregando", pulso=False))
        self._observar(_snap(carregando=False, estado="fora_do_pulso", pulso=False))
        self._observar(_snap(carregando=False, estado="ativo", pulso=True, fc_recente=True))
        tipos = [g["tipo"] for g in self.gravados]
        self.assertIn("fim_carregamento", tipos)
        self.assertIn("retorno_pulso", tipos)
        self.assertIn("fc_valida_recuperada", tipos)

    def test_saida_do_pulso(self):
        self._observar(_snap(carregando=False, pulso=True, estado="ativo"))
        self._observar(_snap(carregando=False, pulso=False, estado="fora_do_pulso"))
        self.assertEqual(self.gravados[0]["tipo"], "saida_pulso")

    def test_estado_desconhecido(self):
        self._observar(_snap(estado="carregando"))
        self._observar(_snap(estado="desconhecido", carregando=False, pulso=None))
        self.assertIn("estado_desconhecido", [g["tipo"] for g in self.gravados])

    def test_comunicacao_recente_interrompida_e_recuperada(self):
        self._observar(_snap(comunicando=True))
        self._observar(_snap(comunicando=False, estado="sem_comunicacao"))
        self._observar(_snap(comunicando=True, estado="carregando"))
        tipos = [g["tipo"] for g in self.gravados]
        self.assertEqual(tipos, ["comunicacao_interrompida", "comunicacao_recuperada"])

    def test_fc_desatualizada_e_recuperacao_preserva_horario(self):
        antiga = timezone.now() - timedelta(minutes=70)
        nova = timezone.now()
        self._observar(_snap(fc_recente=True, ultima_fc=timezone.now() - timedelta(minutes=10), estado="ativo", carregando=False))
        self._observar(_snap(fc_recente=False, ultima_fc=antiga, estado="sem_medicoes", carregando=False))
        self._observar(_snap(fc_recente=True, ultima_fc=nova, estado="ativo", carregando=False))
        tipos = [g["tipo"] for g in self.gravados]
        self.assertEqual(tipos, ["fc_desatualizada", "fc_valida_recuperada"])
        self.assertEqual(self.gravados[1]["efetivo"], nova)

    def test_http_429_ativo_e_recuperacao(self):
        agora = timezone.now().isoformat()
        self._observar(_snap(http429=False, ultimo_429=""))
        self._observar(_snap(http429=True, ultimo_429=agora))
        self._observar(_snap(http429=False, ultimo_429=agora))
        tipos = [g["tipo"] for g in self.gravados]
        self.assertEqual(tipos, ["http_429", "http_429_recuperado"])

    def test_limites_sincronizados_desatualizados_e_nao_confirmados(self):
        self._observar(_snap(sync="aguardando_sincronizacao"))
        self._observar(_snap(sync="sincronizado"))
        self._observar(_snap(sync="configuracao_desatualizada"))
        titulos = [g["titulo"] for g in self.gravados]
        self.assertTrue(any("sincronizado" in t for t in titulos))
        self.assertTrue(any("configuracao_desatualizada" in t for t in titulos))

    def test_evento_atrasado_usa_horario_original_do_pulso(self):
        original = timezone.now() - timedelta(minutes=12)
        self._observar(_snap(pulso=True, pulso_desde=timezone.now(), carregando=False))
        self._observar(_snap(pulso=False, pulso_desde=original, pulso_em=original, carregando=False, estado="fora_do_pulso"))
        self.assertEqual(self.gravados[0]["efetivo"], original)

    def test_chave_deduplica_mesmo_evento(self):
        agora = timezone.now()
        a = _chave(7, "fim_carregamento", agora, agora)
        b = _chave(7, "fim_carregamento", agora, agora + timedelta(seconds=5))
        self.assertEqual(a, b)
        self.assertEqual(len(a), 64)

    def test_periodo_personalizado(self):
        desde, ate = _periodo({"periodo_tecnico": "personalizado", "desde_tecnico": "2026-12-26", "ate_tecnico": "2026-12-26"})
        self.assertEqual(timezone.localtime(desde).date().isoformat(), "2026-12-26")
        self.assertEqual(timezone.localtime(ate).date().isoformat(), "2026-12-26")

    def test_lista_vazia_paginacao_e_filtros(self):
        qs = MagicMock()
        qs.filter.return_value = qs
        qs.count.return_value = 0
        qs.__getitem__.return_value = []
        with patch("lwk_saude.historico_tecnico_service.observar_pessoa", return_value=0), \
             patch("lwk_saude.historico_tecnico_service.TransicaoTecnica") as modelo:
            modelo.objects.filter.return_value = qs
            vazia = listar(self.pessoa, {"periodo_tecnico": "hoje", "pagina_tecnica": 1})
            self.assertEqual(vazia["itens"], [])
            self.assertEqual(vazia["total_paginas"], 1)
            qs.count.return_value = 11
            itens = [SimpleNamespace(id=i, grupo="carga", titulo=f"E{i}", efetivo_em=None, identificado_em=timezone.now(), recebido_em=timezone.now(), origem="x") for i in range(10)]
            qs.__getitem__.return_value = itens
            pagina1 = listar(self.pessoa, {"periodo_tecnico": "hoje", "grupo_tecnico": "carga", "pagina_tecnica": 1})
            self.assertEqual(pagina1["total_paginas"], 2)
            self.assertEqual(len(pagina1["itens"]), 10)
            qs.filter.assert_called()

    def test_consulta_nao_apaga_e_filtra_retencao(self):
        qs = MagicMock()
        qs.filter.return_value = qs
        qs.count.return_value = 0
        qs.__getitem__.return_value = []
        with patch("lwk_saude.historico_tecnico_service.observar_pessoa", return_value=0) as observar, \
             patch("lwk_saude.historico_tecnico_service.limpar_vencidas") as limpar, \
             patch("lwk_saude.historico_tecnico_service.TransicaoTecnica") as modelo:
            modelo.objects.filter.return_value = qs
            listar(self.pessoa, {"periodo_tecnico": "90"})
            observar.assert_called_once()
            limpar.assert_not_called()
            kwargs = modelo.objects.filter.call_args.kwargs
            self.assertIn("recebido_em__gte", kwargs)

    def test_observar_nao_apaga_na_atualizacao(self):
        with patch("lwk_saude.historico_tecnico_service._relogio", return_value=self.relogio), \
             patch("lwk_saude.historico_tecnico_service._snapshot", return_value=_snap()), \
             patch("lwk_saude.historico_tecnico_service.limpar_vencidas") as limpar, \
             patch("lwk_saude.historico_tecnico_service._loja_id", return_value=19):
            observar_pessoa(self.pessoa)
            limpar.assert_not_called()

    def test_retencao_apaga_somente_transicao_vencida_em_lote(self):
        qs = MagicMock()
        qs.filter.return_value = qs
        qs.order_by.return_value = qs
        qs.values_list.return_value = qs
        qs.__getitem__.side_effect = [[11, 12], []]
        with patch("lwk_saude.historico_tecnico_service.TransicaoTecnica") as modelo:
            modelo.objects.filter.return_value = qs
            modelo.objects.filter.return_value.delete.return_value = (2, {"lwk_saude.TransicaoTecnica": 2})
            from lwk_saude.historico_tecnico_service import limpar_vencidas

            self.assertEqual(limpar_vencidas(self.pessoa, lote=2), 2)
            kwargs = modelo.objects.filter.call_args_list[0].kwargs
            self.assertIn("recebido_em__lt", kwargs)
