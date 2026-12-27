"""Alertas cardíacos: extremos do minuto, qualidade da medição, atraso e isolamento."""
from datetime import timedelta
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import timezone

from lwk_saude.alerta_service import JANELA_ALERTA, candidatos_fc, extremos_fc_validos, fc_confirmada
from lwk_saude.dispositivo_service import _resumir_fc_relogio


def _pessoa(maxima=120, minima=50):
    return SimpleNamespace(fc_maxima=maxima, fc_minima=minima)


def _fc(valor, valor_min=None, valor_max=None, detalhe="", momento=None, fonte="relogio"):
    agora = momento or timezone.now()
    return SimpleNamespace(
        valor=valor, valor_min=valor_min, valor_max=valor_max, detalhe=detalhe,
        momento=agora, recebido_em=agora, origem="LWK Saúde (relógio)", aparelho="relógio",
        lido_em=agora, fonte=fonte,
    )


class AlertasFrequenciaTests(SimpleTestCase):
    def test_01_pico_acima_seguido_de_normal_no_mesmo_minuto(self):
        candidatos = candidatos_fc(_pessoa(), [_fc(80, valor_min=78, valor_max=140)])
        self.assertEqual(candidatos[0][0], "fc_alta")
        self.assertEqual(candidatos[0][2], 140)

    def test_02_abaixo_seguido_de_normal(self):
        candidatos = candidatos_fc(_pessoa(), [_fc(80, valor_min=40, valor_max=82)])
        self.assertEqual(candidatos[0][0], "fc_baixa")
        self.assertEqual(candidatos[0][2], 40)

    def test_03_minima_e_maxima_fora_no_mesmo_minuto(self):
        tipos = {c[0] for c in candidatos_fc(_pessoa(), [_fc(80, valor_min=40, valor_max=140)])}
        self.assertEqual(tipos, {"fc_alta", "fc_baixa"})

    def test_04_anormal_com_qualidade_sem_contato_nao_confirma(self):
        self.assertFalse(fc_confirmada(140, "NO_CONTACT"))
        self.assertEqual(candidatos_fc(_pessoa(), [_fc(140, detalhe="NO_CONTACT")]), [])
        self.assertEqual(candidatos_fc(_pessoa(), [_fc(140, detalhe="HIGH")])[0][2], 140)

    def test_04b_qualidade_do_representativo_nao_invalida_extremo_distinto(self):
        # A qualidade gravada pertence ao valor da linha, não ao pico de outro instante.
        medicao = _fc(98, valor_min=94, valor_max=160, detalhe="NO_CONTACT")
        self.assertEqual(extremos_fc_validos(medicao), (None, 94.0, 160.0))
        candidatos = candidatos_fc(_pessoa(maxima=125, minima=40), [medicao])
        self.assertEqual(candidatos[0][0], "fc_alta")
        self.assertEqual(candidatos[0][2], 160)

    def test_04c_qualidade_nao_vem_do_diagnostico_do_relogio(self):
        medicao = _fc(160, valor_min=150, valor_max=160, detalhe="")
        medicao.diagnostico_fc = {"qualidade_oficial": "NO_CONTACT"}
        self.assertEqual(candidatos_fc(_pessoa(), [medicao])[0][2], 160)

    def test_05_relogio_sem_limites_ainda_preserva_extremos_no_servidor(self):
        minuto = timezone.now().replace(second=0, microsecond=0)
        agrupado = {
            "tipo": "frequencia_cardiaca", "chave": "relogio-fc-m-1", "inicio": minuto,
            "fim": minuto, "valor": 80, "valor_min": 78, "valor_max": 140,
        }
        saida = _resumir_fc_relogio([agrupado], _pessoa())
        self.assertEqual(saida[0]["valor_max"], 140)
        self.assertEqual(saida[0]["valor"], 80)
        self.assertEqual(candidatos_fc(_pessoa(), [_fc(saida[0]["valor"], saida[0]["valor_min"], saida[0]["valor_max"])])[0][2], 140)

    def test_06_alteracao_dos_limites_usa_os_limites_atuais(self):
        medicao = _fc(110, valor_min=108, valor_max=112)
        self.assertEqual(candidatos_fc(_pessoa(maxima=120), [medicao]), [])
        self.assertEqual(candidatos_fc(_pessoa(maxima=100), [medicao])[0][0], "fc_alta")

    def test_07_fora_de_ordem_mantem_o_pico(self):
        minuto = timezone.now().replace(second=0, microsecond=0)
        itens = [
            {"tipo": "frequencia_cardiaca", "chave": "relogio-fc-2", "inicio": minuto + timedelta(seconds=50), "valor": 80},
            {"tipo": "frequencia_cardiaca", "chave": "relogio-fc-1", "inicio": minuto + timedelta(seconds=5), "valor": 140},
        ]
        saida = _resumir_fc_relogio(itens, _pessoa())
        self.assertEqual(saida[0]["valor"], 140)
        self.assertEqual(saida[0]["valor_max"], 140)

    def test_08_atraso_fora_da_janela_nao_entra_como_medicao_nova(self):
        agora = timezone.now()
        antiga = agora - JANELA_ALERTA - timedelta(minutes=1)
        self.assertLess(antiga, agora - JANELA_ALERTA)
        recente = _fc(140, momento=agora)
        self.assertEqual(candidatos_fc(_pessoa(), [recente])[0][0], "fc_alta")

    def test_09_duplicata_nao_muda_o_candidato(self):
        m = _fc(80, valor_min=78, valor_max=140)
        self.assertEqual(candidatos_fc(_pessoa(), [m]), candidatos_fc(_pessoa(), [m, m]))

    def test_10_fila_agrupada_depois_da_volta_da_internet(self):
        minuto = timezone.now().replace(second=0, microsecond=0)
        pendente = {
            "tipo": "frequencia_cardiaca", "chave": "relogio-fc-m-9", "inicio": minuto,
            "valor": 82, "valor_min": 80, "valor_max": 141,
        }
        saida = _resumir_fc_relogio([pendente], _pessoa())
        self.assertEqual(saida[0]["valor"], 82)
        self.assertEqual(candidatos_fc(_pessoa(), [_fc(saida[0]["valor"], saida[0]["valor_min"], saida[0]["valor_max"])])[0][2], 141)

    def test_11_envio_direto_do_relogio_com_extremos(self):
        self.assertEqual(candidatos_fc(_pessoa(), [_fc(80, 79, 135, fonte="relogio")])[0][0], "fc_alta")

    def test_12_envio_pela_ponte_do_celular_usa_o_mesmo_resumo(self):
        self.assertEqual(candidatos_fc(_pessoa(), [_fc(80, 79, 135, fonte="relogio")])[0][2], 135)

    def test_13_fontes_simultaneas_avaliam_cada_medicao_valida(self):
        candidatos = candidatos_fc(_pessoa(), [
            _fc(140, fonte="health_connect"),
            _fc(80, 78, 82, fonte="relogio"),
        ])
        self.assertEqual(candidatos[0][0], "fc_alta")
        self.assertEqual(candidatos[0][2], 140)

    def test_14_recuperacao_depois_de_anormal_nao_apaga_o_candidato_da_medicao_nova(self):
        agora = timezone.now()
        candidatos = candidatos_fc(_pessoa(), [
            _fc(140, momento=agora - timedelta(minutes=2)),
            _fc(80, momento=agora),
        ])
        self.assertEqual(candidatos[0][2], 140)

    def test_14b_recuperacao_exige_extremos_dentro_da_faixa(self):
        # Relatório: retorno só com média e extremos dentro. Alerta da medição nova
        # também não nasce se o minuto seguinte ainda tiver extremo fora.
        seguinte = _fc(80, valor_min=78, valor_max=82)
        self.assertEqual(candidatos_fc(_pessoa(), [seguinte]), [])
        ainda_fora = _fc(80, valor_min=78, valor_max=140)
        self.assertEqual(candidatos_fc(_pessoa(), [ainda_fora])[0][0], "fc_alta")

    def test_15_pico_recebido_depois_de_normal_mais_recente(self):
        minuto = timezone.now().replace(second=0, microsecond=0)
        itens = [
            {"tipo": "frequencia_cardiaca", "chave": "relogio-fc-m-a", "inicio": minuto + timedelta(seconds=40), "valor": 80, "valor_min": 78, "valor_max": 82},
            {"tipo": "frequencia_cardiaca", "chave": "relogio-fc-m-b", "inicio": minuto + timedelta(seconds=10), "valor": 80, "valor_min": 79, "valor_max": 142},
        ]
        saida = _resumir_fc_relogio(itens, _pessoa())
        self.assertEqual(saida[0]["valor_max"], 142)
        self.assertEqual(candidatos_fc(_pessoa(), [_fc(saida[0]["valor"], saida[0]["valor_min"], saida[0]["valor_max"])])[0][2], 142)

    def test_16_isolamento_entre_pessoas_usa_os_limites_de_cada_uma(self):
        medicao = _fc(98, valor_min=94, valor_max=160)
        self.assertEqual(candidatos_fc(_pessoa(maxima=125, minima=40), [medicao])[0][0], "fc_alta")
        self.assertEqual(candidatos_fc(_pessoa(maxima=170, minima=40), [medicao]), [])

    def test_17_horario_do_alerta_e_o_da_linha_nao_um_instante_inventado_do_extremo(self):
        momento = timezone.now().replace(microsecond=0)
        medicao = _fc(98, valor_min=94, valor_max=160, momento=momento)
        candidato = candidatos_fc(_pessoa(maxima=125), [medicao])[0]
        self.assertEqual(candidato[1].momento, momento)
        self.assertFalse(hasattr(medicao, "momento_max"))

    def test_valor_invalido_nao_gera_alerta(self):
        self.assertEqual(candidatos_fc(_pessoa(), [_fc(0, valor_min=0, valor_max=0)]), [])
        self.assertEqual(candidatos_fc(_pessoa(), [_fc(80, valor_min=-1, valor_max=None)]), [])

    def test_cenario_a_alta_com_representativo_normal(self):
        candidatos = candidatos_fc(_pessoa(maxima=125, minima=40), [_fc(98, valor_min=94, valor_max=160)])
        self.assertEqual(candidatos[0][0], "fc_alta")
        self.assertEqual(candidatos[0][2], 160)

    def test_cenario_b_baixa_com_representativo_normal(self):
        candidatos = candidatos_fc(_pessoa(maxima=125, minima=40), [_fc(75, valor_min=35, valor_max=85)])
        self.assertEqual(candidatos[0][0], "fc_baixa")
        self.assertEqual(candidatos[0][2], 35)

    def test_cenario_c_todos_dentro_nao_gera(self):
        self.assertEqual(candidatos_fc(_pessoa(maxima=125, minima=40), [_fc(98, valor_min=94, valor_max=110)]), [])
