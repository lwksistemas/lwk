"""Quantidade de aplicações, grade por sessão e rateio POR_CONSULTA por composição."""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

from django.test import SimpleTestCase

from clinica_beleza.agenda_service import AgendaValidationError
from clinica_beleza.protocolo_personalizado import (
    _normalizar_distribuicao,
    brutos_por_sessao_das_linhas,
    ratear_liquido_por_sessoes,
)


class RateioComposicaoTest(SimpleTestCase):
    def test_exemplo_prp_botox_3440(self):
        partes = ratear_liquido_por_sessoes(
            Decimal("3440.00"),
            [Decimal("2200.00"), Decimal("700.00"), Decimal("700.00"), Decimal("700.00")],
        )
        self.assertEqual(
            partes,
            [Decimal("1760.00"), Decimal("560.00"), Decimal("560.00"), Decimal("560.00")],
        )
        self.assertEqual(sum(partes, Decimal("0.00")), Decimal("3440.00"))

    def test_brutos_por_sessao(self):
        linhas = [
            {
                "preco_unitario": Decimal("700.00"),
                "distribuicao": [
                    {"sessao": 1, "quantidade": 1},
                    {"sessao": 2, "quantidade": 1},
                    {"sessao": 3, "quantidade": 1},
                    {"sessao": 4, "quantidade": 1},
                ],
            },
            {
                "preco_unitario": Decimal("1500.00"),
                "distribuicao": [{"sessao": 1, "quantidade": 1}],
            },
        ]
        self.assertEqual(
            brutos_por_sessao_das_linhas(linhas, 4),
            [Decimal("2200.00"), Decimal("700.00"), Decimal("700.00"), Decimal("700.00")],
        )


class DistribuicaoValidacaoTest(SimpleTestCase):
    def test_atalho_todas_sessoes(self):
        item = {
            "quantidade": 4,
            "distribuir_todas_sessoes": True,
            "procedure": SimpleNamespace(nome="PRP"),
        }
        self.assertEqual(
            _normalizar_distribuicao(item, 4),
            [{"sessao": n, "quantidade": 1} for n in range(1, 5)],
        )

    def test_soma_diferente_da_quantidade(self):
        item = {
            "quantidade": 4,
            "distribuicao": [{"sessao": 1, "quantidade": 1}, {"sessao": 2, "quantidade": 1}],
            "procedure": SimpleNamespace(nome="PRP"),
        }
        with self.assertRaises(AgendaValidationError):
            _normalizar_distribuicao(item, 4)

    def test_multiplas_aplicacoes_mesma_sessao(self):
        item = {
            "quantidade": 3,
            "distribuicao": [{"sessao": 1, "quantidade": 2}, {"sessao": 2, "quantidade": 1}],
            "procedure": SimpleNamespace(nome="PRP"),
        }
        self.assertEqual(
            _normalizar_distribuicao(item, 4),
            [{"sessao": 1, "quantidade": 2}, {"sessao": 2, "quantidade": 1}],
        )


class ContaPacoteComQuantidadeTest(SimpleTestCase):
    def test_conta_usa_unitario_vezes_quantidade(self):
        from clinica_beleza.protocolo_personalizado import _conta_do_pacote

        proc_a = SimpleNamespace(id=1, nome="PRP")
        proc_b = SimpleNamespace(id=2, nome="Botox")
        linhas = [
            {
                "procedure": proc_a,
                "preco_unitario": Decimal("700.00"),
                "preco": Decimal("2800.00"),
                "quantidade": 4,
                "distribuicao": [],
                "desconto_tipo": "",
                "desconto_valor": 0,
            },
            {
                "procedure": proc_b,
                "preco_unitario": Decimal("1500.00"),
                "preco": Decimal("1500.00"),
                "quantidade": 1,
                "distribuicao": [],
                "desconto_tipo": "",
                "desconto_valor": 0,
            },
        ]
        conta, modo = _conta_do_pacote(linhas, "total", "percentual", 20)
        self.assertEqual(modo, "total")
        self.assertEqual(conta["bruto"], Decimal("4300.00"))
        self.assertEqual(conta["desconto"], Decimal("860.00"))
        self.assertEqual(conta["liquido"], Decimal("3440.00"))
