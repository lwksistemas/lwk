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


def _desloca_meses(dia: date, meses: int) -> date:
    mes = dia.month - meses
    ano = dia.year
    while mes <= 0:
        mes += 12
        ano -= 1
    ultimo = calendar.monthrange(ano, mes)[1]
    return date(ano, mes, min(dia.day, ultimo))


def periodo_equivalente(inicio: date, fim: date) -> tuple[date, date, str]:
    """Intervalo usado no crescimento.

    Período incompleto que começa no dia 1 recua o mesmo número de meses,
    preservando o dia. Nos demais casos, o anterior tem a mesma duração
    e termina na véspera.
    """
    if periodo_incompleto(inicio, fim) and inicio.day == 1:
        meses = meses_considerados(inicio, fim)
        return _desloca_meses(inicio, meses), _desloca_meses(fim, meses), "calendario"
    anterior = periodo_anterior(inicio, fim)
    return anterior[0], anterior[1], "duracao"


def texto_intervalos(inicio: date, fim: date, anterior_inicio: date, anterior_fim: date, modo: str) -> str:
    atual = f"{inicio.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}"
    anterior = f"{anterior_inicio.strftime('%d/%m/%Y')} a {anterior_fim.strftime('%d/%m/%Y')}"
    if periodo_incompleto(inicio, fim) and modo == "calendario":
        return f"{atual} contra {anterior}. O período atual está incompleto; o anterior é o mesmo trecho do intervalo comparado."
    if periodo_incompleto(inicio, fim):
        return f"{atual} contra {anterior}. O período atual está incompleto; o anterior tem a mesma quantidade de dias e termina na véspera."
    return f"{atual} contra {anterior}."


def agrupamento_da_serie(inicio: date, fim: date, periodo: str) -> str:
    if periodo in ("ano_atual", "ano_anterior", "ultimos_12_meses", "semestre_atual"):
        return "mes"
    return "mes" if (fim - inicio).days > 31 else "dia"


def rotulo_do_ponto(chave: str, agrupamento: str) -> str:
    if agrupamento == "dia" and len(chave) >= 10:
        ano, mes, dia = chave[:10].split("-")
        return f"{dia}/{mes}/{ano}"
    if agrupamento == "mes" and len(chave) >= 7:
        ano, mes = chave[:7].split("-")
        return f"{mes}/{ano}"
    return chave


def texto_conversao(convertidos: int, leads: int) -> str | None:
    """Leads do período que já têm venda ganha, sobre os leads criados no período."""
    if leads <= 0:
        return None
    taxa = taxa_percentual(convertidos, leads)
    numero = f"{taxa:.1f}".replace(".", ",")
    return f"{numero}% ({convertidos} de {leads})"


def classificar_retorno(
    aberta: bool,
    tem_atividade_futura: bool,
    dias_desde_ultimo: int | None,
    dias_desde_criacao: int | None = None,
) -> str:
    """Sem retorno a partir do 31º dia sem contato e sem atividade futura.

    Sem contato cadastrado, a contagem usa a data de criação da oportunidade.
    """
    if not aberta or tem_atividade_futura:
        return ""
    dias = dias_desde_ultimo if dias_desde_ultimo is not None else dias_desde_criacao
    if dias is None or dias > 30:
        return "sem_retorno"
    return ""


def formatar_telefone(valor: str) -> str:
    digitos = "".join(caractere for caractere in (valor or "") if caractere.isdigit())
    if len(digitos) == 11:
        return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
    if len(digitos) == 10:
        return f"({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}"
    return valor or ""


def etapa_comissao(status: str, pago: bool) -> str | None:
    if status in ("pago", "concluido") or (status == "nfse_emitida" and pago):
        return "recebida"
    if status in ("aguardando_pagamento", "aprovado") or (status == "nfse_emitida" and not pago):
        return "pagamento"
    if status == "pendente_aprovacao":
        return "aprovacao"
    return None


def repartir_comissoes(por_id: dict, relatorios: list) -> dict:
    """Reparte a comissão calculada sem somar a mesma venda em duas etapas.

    Reprovado e cancelado não cobrem a venda: ela continua aguardando relatório.
    """
    prioridade = {"recebida": 3, "pagamento": 2, "aprovacao": 1}
    cobertura: dict = {}
    for relatorio in relatorios:
        etapa = etapa_comissao(relatorio.get("status") or "", bool(relatorio.get("pago")))
        if etapa is None:
            continue
        for oportunidade_id in relatorio.get("ids") or []:
            if oportunidade_id not in por_id:
                continue
            atual = cobertura.get(oportunidade_id)
            if atual is None or prioridade[etapa] > prioridade[atual]:
                cobertura[oportunidade_id] = etapa
    somas = {"geracao": 0.0, "aprovacao": 0.0, "pagamento": 0.0, "recebida": 0.0}
    for oportunidade_id, valor in por_id.items():
        somas[cobertura.get(oportunidade_id, "geracao")] += float(valor or 0)
    return {chave: round(valor, 2) for chave, valor in somas.items()}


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


def separar_adesao_mensal(linhas) -> dict:
    """Adesão é da empresa. Mensal, trimestral, semestral e anual são da prestadora."""
    por: dict = {}
    vazio = {"adesao": 0.0, "mensal": 0.0, "trimestral": 0.0, "semestral": 0.0, "anual": 0.0}
    for prestadora_id, recorrencia, total in linhas:
        bolsa = por.setdefault(prestadora_id, dict(vazio))
        valor = float(_num(total))
        tipo = recorrencia or "unico"
        if tipo == "mensal":
            bolsa["mensal"] += valor
        elif tipo == "trimestral":
            bolsa["trimestral"] += valor
        elif tipo == "semestral":
            bolsa["semestral"] += valor
        elif tipo == "anual":
            bolsa["anual"] += valor
        elif tipo == "unico":
            bolsa["adesao"] += valor
    for bolsa in por.values():
        for chave in vazio:
            bolsa[chave] = round(bolsa[chave], 2)
    return por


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
