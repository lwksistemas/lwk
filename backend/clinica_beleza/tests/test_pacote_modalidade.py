from decimal import Decimal

from django.test import SimpleTestCase

from types import SimpleNamespace

from clinica_beleza.pacote_quantidades import (
    disponivel_por_procedimento,
    limitar_cobranca_ao_saldo,
    validar_reserva,
    valor_da_visita,
)
from clinica_beleza.protocolo_acompanhamento import contrato_tem_agendamento_vivo
from clinica_beleza.protocolo_comercial import linhas_produto_da_sessao, preco_da_promocao
from clinica_beleza.protocolo_personalizado import motivo_impede_exclusao, procedimentos_da_sessao


class PacoteModalidadeTest(SimpleTestCase):
    def test_tres_procedimentos_desconto_fecha_400(self):
        conta = preco_da_promocao(
            [{"preco": "100.00"}, {"preco": "300.00"}, {"preco": "100.00"}],
            "total",
            "fixo",
            "100",
        )
        self.assertEqual(conta["bruto"], Decimal("500.00"))
        self.assertEqual(conta["desconto"], Decimal("100.00"))
        self.assertEqual(conta["liquido"], Decimal("400.00"))
        self.assertEqual(
            sum(linha["liquido"] for linha in conta["linhas"]),
            Decimal("400.00"),
        )
        self.assertEqual(
            [linha["liquido"] for linha in conta["linhas"]],
            [Decimal("80.00"), Decimal("240.00"), Decimal("80.00")],
        )

    def test_centavos_da_ultima_parte_fecham_o_liquido(self):
        self.assertEqual(valor_da_visita("100.00", 3, 0, 1), Decimal("33.33"))
        self.assertEqual(valor_da_visita("100.00", 3, 1, 1), Decimal("33.33"))
        self.assertEqual(valor_da_visita("100.00", 3, 2, 1), Decimal("33.34"))

    def test_cancelado_nao_consome_e_nao_passa_do_contratado(self):
        contratado = {1: 2, 2: 1}
        reservado = {1: 1}
        self.assertEqual(disponivel_por_procedimento(contratado, reservado), {1: 1, 2: 1})
        validar_reserva(contratado, reservado, {1: 1})
        with self.assertRaises(ValueError):
            validar_reserva(contratado, reservado, {1: 2})

    def test_visitas_somam_o_liquido_da_linha(self):
        partes = [
            valor_da_visita("80.00", 3, 0, 1),
            valor_da_visita("80.00", 3, 1, 1),
            valor_da_visita("80.00", 3, 2, 1),
        ]
        self.assertEqual(sum(partes, Decimal("0.00")), Decimal("80.00"))

    def test_cancelamento_preserva_historico_e_pagamento(self):
        self.assertIn(
            "presente",
            motivo_impede_exclusao(["COMPLETED"], False).lower(),
        )
        self.assertIn(
            "pagamento",
            motivo_impede_exclusao(["CANCELLED"], True).lower(),
        )
        self.assertEqual(motivo_impede_exclusao(["CANCELLED", "NO_SHOW"], False), "")

    def test_pagamento_parcial_nao_cobra_alem_do_saldo(self):
        self.assertEqual(
            limitar_cobranca_ao_saldo(["80.00", "80.00"], "50.00"),
            [Decimal("50.00"), Decimal("0.00")],
        )
        self.assertEqual(limitar_cobranca_ao_saldo(["80.00"], "0"), [Decimal("0.00")])

    def test_sessao_recebe_so_a_propria_composicao(self):
        linhas = [
            {"procedure": "drenagem", "distribuicao": [{"sessao": 1, "quantidade": 1}, {"sessao": 2, "quantidade": 1}]},
            {"procedure": "botox", "distribuicao": [{"sessao": 1, "quantidade": 1}]},
        ]
        self.assertEqual([item[0]["procedure"] for item in procedimentos_da_sessao(linhas, 1)], ["drenagem", "botox"])
        self.assertEqual([item[0]["procedure"] for item in procedimentos_da_sessao(linhas, 2)], ["drenagem"])

    def test_produto_e_equipamento_seguem_a_sessao(self):
        grade = [
            SimpleNamespace(sessao_numero=1, nome="insumo"),
            SimpleNamespace(sessao_numero=1, nome="equipamento"),
            SimpleNamespace(sessao_numero=3, nome="outro"),
        ]
        self.assertEqual(
            [item.nome for item in linhas_produto_da_sessao(grade, 1, [])],
            ["insumo", "equipamento"],
        )
        self.assertEqual(linhas_produto_da_sessao(grade, 2, []), [])
        legado = [SimpleNamespace(nome="todas")]
        self.assertEqual(linhas_produto_da_sessao([], 2, legado), legado)

    def test_protocolo_com_sessao_viva_nao_duplica_agenda(self):
        contrato = SimpleNamespace(agendamentos=SimpleNamespace(all=lambda: [SimpleNamespace(status="SCHEDULED")]))
        self.assertTrue(contrato_tem_agendamento_vivo(contrato))
        cancelado = SimpleNamespace(agendamentos=SimpleNamespace(all=lambda: [SimpleNamespace(status="CANCELLED")]))
        self.assertFalse(contrato_tem_agendamento_vivo(cancelado))
