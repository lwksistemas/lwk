"""Contas do painel de relatórios. Não lê o banco e não grava."""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import Decimal


def meses_considerados(inicio: date, fim: date) -> int:
    """Meses civis do intervalo, inclusive os que não tiveram movimento."""
    if fim < inicio:
        return 0
    return (fim.year - inicio.year) * 12 + (fim.month - inicio.month) + 1


def periodo_incompleto(inicio: date, fim: date) -> bool:
    ultimo = calendar.monthrange(fim.year, fim.month)[1]
    return inicio.day != 1 or fim.day != ultimo


def periodo_anterior(inicio: date, fim: date) -> tuple[date, date]:
    dias = (fim - inicio).days + 1
    anterior_fim = inicio - timedelta(days=1)
    return anterior_fim - timedelta(days=dias - 1), anterior_fim


def _num(valor) -> Decimal:
    if valor is None:
        return Decimal("0")
    return Decimal(str(valor))


def media_mensal(total, meses: int):
    if meses <= 0:
        return None
    return round(float(_num(total) / Decimal(meses)), 2)


def ticket_medio(total, quantidade: int):
    if quantidade <= 0:
        return None
    return round(float(_num(total) / Decimal(quantidade)), 2)


def crescimento_percentual(atual, anterior):
    """None quando o período anterior é zero: não há base para o percentual."""
    base = _num(anterior)
    if base == 0:
        return None
    atual_n = _num(atual)
    return round(float((atual_n - base) / base * Decimal("100")), 1)


def taxa_percentual(parte: int, todo: int):
    if todo <= 0:
        return None
    return round(parte / todo * 100, 1)


def indicador(valor, *, tipo: str, disponivel: bool = True, rotulo: str | None = None) -> dict:
    if not disponivel:
        return {"valor": None, "tipo": tipo, "disponivel": False, "rotulo": rotulo or "Não disponível"}
    if valor is None:
        return {"valor": None, "tipo": tipo, "disponivel": False, "rotulo": rotulo or "Sem dados"}
    if tipo == "dinheiro":
        numero = round(float(_num(valor)), 2)
    elif tipo == "percentual":
        numero = round(float(valor), 1)
    elif tipo == "numero":
        numero = round(float(_num(valor)), 1)
    elif tipo == "quantidade":
        numero = int(valor)
    else:
        numero = valor
    return {"valor": numero, "tipo": tipo, "disponivel": True, "rotulo": rotulo}


def indisponivel(tipo: str, rotulo: str = "Não disponível") -> dict:
    return indicador(None, tipo=tipo, disponivel=False, rotulo=rotulo)
