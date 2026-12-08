"""Cálculo da locação. Os valores vêm do contrato gravado, nunca de constante de equipamento."""

from decimal import Decimal, ROUND_HALF_UP

CENTAVO = Decimal("0.01")
MODALIDADES = (
    "valor_fixo",
    "por_disparo",
    "disparo_isencao",
    "fixo_disparo",
    "por_hora",
    "por_utilizacao",
)
PERIODOS = (
    "diario",
    "semanal",
    "quinzenal",
    "mensal",
    "por_hora",
    "por_utilizacao",
    "personalizado",
)
MODALIDADES_ANTIGAS = {
    "mensal": ("valor_fixo", "mensal"),
    "periodo": ("valor_fixo", "personalizado"),
    "por_uso": ("por_utilizacao", "por_utilizacao"),
}
ROTULO_PERIODO = {
    "diario": "diária",
    "semanal": "semana",
    "quinzenal": "quinzena",
    "mensal": "mês",
    "por_hora": "hora",
    "por_utilizacao": "utilização",
    "personalizado": "período",
}


def dinheiro(valor) -> Decimal:
    return Decimal(str(valor or "0")).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def inteiro_nao_negativo(valor, nome: str) -> int:
    if valor is None or valor == "":
        raise ValueError(f"Informe {nome}.")
    try:
        numero = int(valor)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{nome} precisa ser um número inteiro.") from exc
    if numero < 0:
        raise ValueError(f"{nome} não pode ser negativo.")
    return numero


def calcular_periodo_isencao(disparos: int, valor_fixo, minimo: int, valor_abaixo, valor_acima) -> dict:
    """Abaixo do mínimo cobra o período e o disparo mais alto. A partir do mínimo, isenta o período."""
    disparos = inteiro_nao_negativo(disparos, "a quantidade de disparos")
    fixo = dinheiro(valor_fixo)
    abaixo = dinheiro(valor_abaixo)
    acima = dinheiro(valor_acima)
    minimo = int(minimo or 0)
    if disparos >= minimo and minimo > 0:
        custo = dinheiro(acima * disparos)
        return {
            "disparos": disparos,
            "isenta": True,
            "valor_periodo": dinheiro(0),
            "valor_unitario": acima,
            "custo_disparos": custo,
            "total": custo,
        }
    custo = dinheiro(abaixo * disparos)
    return {
        "disparos": disparos,
        "isenta": False,
        "valor_periodo": fixo,
        "valor_unitario": abaixo,
        "custo_disparos": custo,
        "total": dinheiro(fixo + custo),
    }


def _somar(partes: list[dict]) -> dict:
    return {
        "disparos": sum(item["disparos"] for item in partes),
        "isenta": all(item["isenta"] for item in partes) and bool(partes),
        "valor_periodo": dinheiro(sum(item["valor_periodo"] for item in partes)),
        "valor_unitario": partes[-1]["valor_unitario"] if partes else dinheiro(0),
        "custo_disparos": dinheiro(sum(item["custo_disparos"] for item in partes)),
        "total": dinheiro(sum(item["total"] for item in partes)),
        "periodos": partes,
    }


def calcular_locacao(locacao, *, quantidade: int, disparos=None, dias=None) -> dict:
    """Calcula um fechamento. Vários períodos diários não juntam os disparos numa isenção só."""
    quantidade = inteiro_nao_negativo(quantidade, "a quantidade")
    if quantidade <= 0:
        raise ValueError("Informe a quantidade de períodos da locação.")
    modalidade = locacao.modalidade or "valor_fixo"
    if modalidade not in MODALIDADES:
        raise ValueError("Modalidade de locação não reconhecida.")

    if modalidade == "valor_fixo":
        unitario = dinheiro(locacao.valor_fixo)
        total = dinheiro(unitario * quantidade)
        return _resultado(quantidade, total, valor_periodo=total, disparos=None)

    if modalidade == "por_hora":
        unitario = dinheiro(locacao.valor_hora or locacao.valor_fixo)
        total = dinheiro(unitario * quantidade)
        return _resultado(quantidade, total, valor_periodo=total, disparos=None)

    if modalidade == "por_utilizacao":
        unitario = dinheiro(locacao.valor_utilizacao or locacao.valor_fixo)
        total = dinheiro(unitario * quantidade)
        return _resultado(quantidade, total, valor_periodo=total, disparos=None)

    if modalidade == "por_disparo":
        total_disparos = inteiro_nao_negativo(disparos, "o total de disparos")
        unitario = dinheiro(locacao.valor_disparo)
        custo = dinheiro(unitario * total_disparos)
        return _resultado(quantidade, custo, valor_disparos=custo, disparos=total_disparos, valor_unitario=unitario)

    if modalidade == "fixo_disparo":
        total_disparos = inteiro_nao_negativo(disparos, "o total de disparos")
        periodo = dinheiro(dinheiro(locacao.valor_fixo) * quantidade)
        unitario = dinheiro(locacao.valor_disparo)
        custo = dinheiro(unitario * total_disparos)
        return _resultado(
            quantidade,
            dinheiro(periodo + custo),
            valor_periodo=periodo,
            valor_disparos=custo,
            disparos=total_disparos,
            valor_unitario=unitario,
        )

    partes = _partes_isencao(locacao, quantidade, disparos, dias)
    soma = _somar(partes)
    return _resultado(
        quantidade,
        soma["total"],
        valor_periodo=soma["valor_periodo"],
        valor_disparos=soma["custo_disparos"],
        disparos=soma["disparos"],
        valor_unitario=soma["valor_unitario"],
        isenta=soma["isenta"] and soma["valor_periodo"] == 0,
        periodos=partes,
    )


def _partes_isencao(locacao, quantidade: int, disparos, dias) -> list[dict]:
    if locacao.isencao_por_periodo and quantidade > 1:
        lista = list(dias or [])
        if len(lista) != quantidade:
            raise ValueError("Informe os disparos de cada período. Eles não entram numa isenção única.")
        return [
            calcular_periodo_isencao(
                item.get("disparos") if isinstance(item, dict) else item,
                locacao.valor_fixo,
                locacao.minimo_disparos,
                locacao.valor_disparo_abaixo,
                locacao.valor_disparo,
            )
            for item in lista
        ]
    total = inteiro_nao_negativo(disparos, "o total de disparos")
    return [
        calcular_periodo_isencao(
            total,
            locacao.valor_fixo,
            locacao.minimo_disparos,
            locacao.valor_disparo_abaixo,
            locacao.valor_disparo,
        )
    ]


def _resultado(quantidade, total, *, valor_periodo=None, valor_disparos=None, disparos=None, valor_unitario=None, isenta=False, periodos=None) -> dict:
    return {
        "quantidade": quantidade,
        "disparos": disparos,
        "isenta": bool(isenta),
        "valor_periodo": dinheiro(valor_periodo or 0),
        "valor_disparos": dinheiro(valor_disparos or 0),
        "valor_unitario": dinheiro(valor_unitario or 0),
        "valor_total": dinheiro(total),
        "periodos": periodos or [],
    }


def texto_como_funciona(valor_fixo, minimo: int, valor_abaixo, valor_acima, periodo: str = "diario") -> list[str]:
    unidade = ROTULO_PERIODO.get(periodo or "diario", "período")
    limite = max(int(minimo or 0) - 1, 0)
    return [
        f"Até {limite} disparos: cobra a {unidade} ({_moeda(valor_fixo)}) mais {_moeda(valor_abaixo)} por disparo.",
        f"A partir de {int(minimo or 0)} disparos: isenta a {unidade} e cobra apenas {_moeda(valor_acima)} por disparo.",
    ]


def _moeda(valor) -> str:
    numero = dinheiro(valor)
    texto = f"{numero:,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")
