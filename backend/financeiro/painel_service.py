"""Painel do LWK Financeiro. Saldo é o dinheiro nas contas. Resultado é receita menos despesa no período."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from financeiro.visao_service import rotulo_responsavel

PERIODOS = (
    "mes_atual",
    "mes_anterior",
    "trimestre",
    "semestre",
    "ano_atual",
    "ano_anterior",
    "personalizado",
)


def dinheiro(valor) -> Decimal:
    return Decimal(str(valor or "0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _inicio_mes(dia: date) -> date:
    return dia.replace(day=1)


def _fim_mes(dia: date) -> date:
    if dia.month == 12:
        return date(dia.year, 12, 31)
    return date(dia.year, dia.month + 1, 1) - timedelta(days=1)


def _mes_anterior(dia: date) -> date:
    return _inicio_mes(dia) - timedelta(days=1)


def intervalo_periodo(hoje: date, codigo: str, inicio: date | None = None, fim: date | None = None) -> tuple[date, date]:
    if codigo == "mes_anterior":
        fim_p = _mes_anterior(hoje)
        return _inicio_mes(fim_p), fim_p
    if codigo == "trimestre":
        mes_ini = ((hoje.month - 1) // 3) * 3 + 1
        return date(hoje.year, mes_ini, 1), hoje
    if codigo == "semestre":
        mes_ini = 1 if hoje.month <= 6 else 7
        return date(hoje.year, mes_ini, 1), hoje
    if codigo == "ano_atual":
        return date(hoje.year, 1, 1), hoje
    if codigo == "ano_anterior":
        return date(hoje.year - 1, 1, 1), date(hoje.year - 1, 12, 31)
    if codigo == "personalizado" and inicio and fim and inicio <= fim:
        return inicio, fim
    return _inicio_mes(hoje), hoje


def periodo_anterior(codigo: str, inicio: date, fim: date) -> tuple[date, date]:
    if codigo in {"mes_atual", "mes_anterior"}:
        fim_ant = _mes_anterior(inicio)
        return _inicio_mes(fim_ant), fim_ant
    if codigo == "trimestre":
        fim_ant = inicio - timedelta(days=1)
        mes_ini = ((fim_ant.month - 1) // 3) * 3 + 1
        return date(fim_ant.year, mes_ini, 1), fim_ant
    if codigo == "semestre":
        fim_ant = inicio - timedelta(days=1)
        mes_ini = 1 if fim_ant.month <= 6 else 7
        return date(fim_ant.year, mes_ini, 1), fim_ant
    if codigo in {"ano_atual", "ano_anterior"}:
        return date(inicio.year - 1, 1, 1), date(inicio.year - 1, 12, 31)
    dias = (fim - inicio).days
    fim_ant = inicio - timedelta(days=1)
    return fim_ant - timedelta(days=dias), fim_ant


def variacao(atual: Decimal, anterior: Decimal) -> Decimal | None:
    if anterior == 0:
        return None
    return ((atual - anterior) / abs(anterior) * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _no_intervalo(dia: date | None, inicio: date, fim: date) -> bool:
    return bool(dia and inicio <= dia <= fim)


def _realizado(item: dict) -> bool:
    return item.get("status") == "realizado" and item.get("pagamento") is not None


def _liquidacoes(item: dict) -> list[tuple[Decimal, date | None]]:
    baixas = [baixa for baixa in (item.get("baixas") or []) if not baixa.get("estornada")]
    if baixas:
        return [(dinheiro(baixa.get("valor")), baixa.get("pagamento")) for baixa in baixas]
    if _realizado(item):
        return [(dinheiro(item.get("valor_pago") or item.get("valor")), item.get("pagamento"))]
    return []


def _soma(itens, tipo: str, inicio: date, fim: date) -> Decimal:
    total = Decimal("0")
    for item in itens:
        if item.get("tipo") != tipo or item.get("status") == "cancelado" or item.get("tipo") == "transferencia":
            continue
        for valor, pagamento in _liquidacoes(item):
            if _no_intervalo(pagamento, inicio, fim):
                total += valor
    return total


def _afeta_saldo(pagamento: date | None, referencia: date | None) -> bool:
    """O saldo inicial é a abertura da data de referência. O mesmo dia entra; o dia anterior não."""
    if pagamento is None:
        return False
    if referencia is None:
        return True
    return pagamento >= referencia


def _referencias(contas: list[dict]) -> dict[int, date | None]:
    return {conta["id"]: conta.get("data_saldo") for conta in contas}


def _partes(lancamentos: list[dict], referencias: dict[int, date | None] | None = None) -> tuple[dict[int, Decimal], dict[int, Decimal]]:
    referencias = referencias or {}
    saidas: dict[int, Decimal] = {}
    entradas: dict[int, Decimal] = {}
    for item in lancamentos:
        baixas = [baixa for baixa in (item.get("baixas") or []) if not baixa.get("estornada")]
        if baixas and item.get("tipo") != "transferencia":
            for baixa in baixas:
                valor = dinheiro(baixa.get("valor"))
                origem = baixa.get("conta_id") or item.get("conta_id")
                pagamento = baixa.get("pagamento")
                if not origem or not _afeta_saldo(pagamento, referencias.get(origem)):
                    continue
                if item.get("tipo") == "receita":
                    entradas[origem] = entradas.get(origem, Decimal("0")) + valor
                elif item.get("tipo") == "despesa":
                    saidas[origem] = saidas.get(origem, Decimal("0")) + valor
            continue
        if not _realizado(item):
            continue
        valor = dinheiro(item.get("valor_pago") or item.get("valor"))
        origem = item.get("conta_id")
        destino = item.get("conta_destino_id")
        pagamento = item.get("pagamento")
        if item.get("tipo") == "transferencia":
            if origem and _afeta_saldo(pagamento, referencias.get(origem)):
                saidas[origem] = saidas.get(origem, Decimal("0")) + valor
            if destino and _afeta_saldo(pagamento, referencias.get(destino)):
                entradas[destino] = entradas.get(destino, Decimal("0")) + valor
            continue
        if not origem or not _afeta_saldo(pagamento, referencias.get(origem)):
            continue
        if item.get("tipo") == "receita":
            entradas[origem] = entradas.get(origem, Decimal("0")) + valor
        elif item.get("tipo") == "despesa":
            saidas[origem] = saidas.get(origem, Decimal("0")) + valor
    return entradas, saidas


def saldo_calculado(conta: dict, entradas: dict[int, Decimal], saidas: dict[int, Decimal]) -> Decimal:
    """Saldo atual = saldo inicial + movimentações realizadas. O inicial não é receita."""
    return dinheiro(conta.get("saldo_inicial")) + entradas.get(conta["id"], Decimal("0")) - saidas.get(conta["id"], Decimal("0"))


def entra_no_disponivel(conta: dict) -> bool:
    tipo = conta.get("tipo") or "banco"
    if tipo in {"cartao", "investimento"}:
        return False
    if not conta.get("ativa", True):
        return False
    return conta.get("considerar_disponivel", True) is not False


def saldo_contas(contas: list[dict], lancamentos: list[dict]) -> list[dict]:
    entradas, saidas = _partes(lancamentos, _referencias(contas))
    linhas = []
    for conta in contas:
        if not entra_no_disponivel(conta):
            continue
        compartilhada = bool(conta.get("compartilhada"))
        linhas.append({
            "id": conta["id"],
            "nome": conta.get("nome") or "",
            "instituicao": conta.get("instituicao") or "",
            "instituicao_codigo": conta.get("instituicao_codigo") or "",
            "tipo": conta.get("tipo") or "banco",
            "saldo": saldo_calculado(conta, entradas, saidas),
            "responsavel_usuario_id": conta.get("responsavel_usuario_id"),
            "compartilhada": compartilhada,
            "responsavel": "Família" if compartilhada else rotulo_responsavel(conta.get("responsavel_usuario_id"), False),
        })
    return linhas


def totais_contas(contas: list[dict], lancamentos: list[dict]) -> dict[str, Decimal | int]:
    """Disponível e investimentos não se somam duas vezes. Inativa com saldo continua no patrimônio."""
    entradas, saidas = _partes(lancamentos, _referencias(contas))
    disponivel = Decimal("0")
    investimentos = Decimal("0")
    patrimonio = Decimal("0")
    ativas = 0
    for conta in contas:
        tipo = conta.get("tipo") or "banco"
        if tipo == "cartao":
            continue
        saldo = saldo_calculado(conta, entradas, saidas)
        patrimonio += saldo
        if tipo == "investimento":
            investimentos += saldo
        elif entra_no_disponivel(conta):
            disponivel += saldo
        if conta.get("ativa", True):
            ativas += 1
    return {
        "disponivel": disponivel,
        "investimentos": investimentos,
        "patrimonio": patrimonio,
        "ativas": ativas,
    }


def _restante(item: dict) -> Decimal:
    return max(dinheiro(item.get("valor")) - dinheiro(item.get("valor_pago")), Decimal("0"))


def _divida_cartao(item: dict, contas_tipo: dict) -> bool:
    """Compra no cartão é dívida da fatura. Não entra em contas a pagar nem no fluxo bancário."""
    if item.get("forma") == "cartao_credito":
        return True
    return contas_tipo.get(item.get("conta_id")) == "cartao"


FLUXO_DIAS = {7, 15, 30, 60, 90, 180}


def horizonte_fluxo(
    hoje: date,
    fluxo_dias=None,
    fluxo_inicio: date | None = None,
    fluxo_fim: date | None = None,
) -> tuple[date, date, int, str]:
    """Projeção a partir de hoje. O padrão continua sendo os próximos 30 dias."""
    if fluxo_inicio and fluxo_fim and fluxo_inicio <= fluxo_fim:
        inicio = max(fluxo_inicio, hoje)
        fim = fluxo_fim
        if fim < inicio:
            fim = inicio
        if (fim - inicio).days > 366:
            fim = inicio + timedelta(days=366)
        return inicio, fim, (fim - inicio).days, "personalizado"
    try:
        dias = int(fluxo_dias or 30)
    except (TypeError, ValueError):
        dias = 30
    if dias not in FLUXO_DIAS:
        dias = 30
    return hoje, hoje + timedelta(days=dias), dias, str(dias)


def _dias_vencimento(hoje: date, vencimento: date) -> int:
    return (vencimento - hoje).days


def montar_painel(
    hoje: date,
    codigo: str,
    lancamentos: list[dict],
    contas: list[dict],
    inicio: date | None = None,
    fim: date | None = None,
    faturas: list[dict] | None = None,
    fluxo_dias=None,
    fluxo_inicio: date | None = None,
    fluxo_fim: date | None = None,
    lancamentos_saldo: list[dict] | None = None,
    lancamentos_fluxo: list[dict] | None = None,
) -> dict:
    if codigo not in PERIODOS:
        codigo = "mes_atual"
    ini, fim_p = intervalo_periodo(hoje, codigo, inicio, fim)
    ant_ini, ant_fim = periodo_anterior(codigo, ini, fim_p)
    receitas = _soma(lancamentos, "receita", ini, fim_p)
    despesas = _soma(lancamentos, "despesa", ini, fim_p)
    receitas_ant = _soma(lancamentos, "receita", ant_ini, ant_fim)
    despesas_ant = _soma(lancamentos, "despesa", ant_ini, ant_fim)
    resultado = receitas - despesas
    margem = None if receitas == 0 else (resultado / receitas * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    movimentos = lancamentos if lancamentos_saldo is None else lancamentos_saldo
    projetaveis = lancamentos if lancamentos_fluxo is None else lancamentos_fluxo
    saldos = saldo_contas(contas, movimentos)
    totais = totais_contas(contas, movimentos)
    saldo = totais["disponivel"]

    pagar = Decimal("0")
    receber = Decimal("0")
    cartao = Decimal("0")
    vencido = Decimal("0")
    contas_tipo = {conta["id"]: conta.get("tipo") for conta in contas}
    abertos = []
    for item in lancamentos:
        if item.get("suspensa") or item.get("status") != "previsto" or item.get("tipo") == "transferencia":
            continue
        falta = _restante(item)
        if falta <= 0:
            continue
        vencimento = item.get("vencimento")
        atrasado = bool(vencimento and vencimento < hoje)
        if item.get("tipo") == "despesa":
            if _divida_cartao(item, contas_tipo):
                cartao += falta
            else:
                pagar += falta
        elif item.get("tipo") == "receita":
            receber += falta
        if atrasado and not (item.get("tipo") == "despesa" and _divida_cartao(item, contas_tipo)):
            vencido += falta
        horizonte_vencimentos = hoje + timedelta(days=30)
        if vencimento and not (item.get("tipo") == "despesa" and _divida_cartao(item, contas_tipo)):
            if vencimento <= horizonte_vencimentos:
                pago = dinheiro(item.get("valor_pago"))
                abertos.append({
                    "id": item.get("id"),
                    "descricao": item.get("descricao") or "",
                    "categoria": item.get("categoria") or "",
                    "categoria_id": item.get("categoria_id"),
                    "subcategoria": item.get("subcategoria") or "",
                    "subcategoria_id": item.get("subcategoria_id"),
                    "vencimento": vencimento,
                    "valor": falta,
                    "tipo": item.get("tipo"),
                    "vencido": atrasado,
                    "dias": _dias_vencimento(hoje, vencimento),
                    "situacao": "Parcial" if pago > 0 else ("Vencido" if atrasado else "Previsto"),
                })
    if faturas is not None:
        cartao = Decimal("0")
        for fatura in faturas:
            saldo_fatura = dinheiro(fatura.get("saldo"))
            vencimento_fatura = fatura.get("vencimento")
            if saldo_fatura <= 0 or vencimento_fatura is None:
                continue
            cartao += saldo_fatura
            if vencimento_fatura > hoje + timedelta(days=30):
                continue
            atrasado = vencimento_fatura < hoje
            instituicao = fatura.get("instituicao") or ""
            nome_cartao = fatura.get("cartao") or "Cartão"
            tipo_cartao = "Principal" if fatura.get("principal", True) else (fatura.get("tipo_rotulo") or "Independente")
            competencia = fatura.get("competencia") or ""
            abertos.append({
                "id": None,
                "fatura_id": fatura.get("id"),
                "descricao": f"{instituicao} · {nome_cartao}".strip(" ·"),
                "categoria": f"{tipo_cartao} · competência {competencia}".strip(" ·"),
                "subcategoria": "",
                "vencimento": vencimento_fatura,
                "valor": saldo_fatura,
                "tipo": "fatura",
                "vencido": atrasado,
                "dias": _dias_vencimento(hoje, vencimento_fatura),
                "situacao": fatura.get("situacao_rotulo") or ("Vencida" if atrasado else "Aberta"),
                "instituicao": instituicao,
                "cartao": nome_cartao,
                "competencia": competencia,
            })
    abertos.sort(key=lambda linha: (not linha["vencido"], linha["vencimento"]))

    evolucao = []
    cursor = _inicio_mes(fim_p)
    for _ in range(6):
        mes_ini = _inicio_mes(cursor)
        mes_fim = _fim_mes(cursor)
        rec = _soma(lancamentos, "receita", mes_ini, mes_fim)
        desp = _soma(lancamentos, "despesa", mes_ini, mes_fim)
        evolucao.append({
            "mes": mes_ini.strftime("%Y-%m"),
            "receitas": rec,
            "despesas": desp,
            "resultado": rec - desp,
        })
        cursor = mes_ini - timedelta(days=1)
    evolucao.reverse()

    grupos: dict[str, dict] = {}
    for item in lancamentos:
        if item.get("tipo") != "despesa":
            continue
        nome = item.get("categoria") or "Outros"
        chave = f"{item.get('categoria_id') or ''}::{nome}"
        for valor, pagamento in _liquidacoes(item):
            if _no_intervalo(pagamento, ini, fim_p):
                atual = grupos.setdefault(chave, {
                    "categoria": nome,
                    "categoria_id": item.get("categoria_id"),
                    "valor": Decimal("0"),
                })
                atual["valor"] += valor
    composicao = []
    for linha in sorted(grupos.values(), key=lambda item: -item["valor"]):
        percentual = Decimal("0") if despesas == 0 else (linha["valor"] / despesas * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        composicao.append({**linha, "percentual": percentual})

    fluxo = []
    projetado = saldo
    recebimentos = Decimal("0")
    pagamentos = Decimal("0")
    faturas_vencidas = Decimal("0")
    fluxo_ini, fluxo_fim_p, fluxo_dias_n, fluxo_codigo = horizonte_fluxo(hoje, fluxo_dias, fluxo_inicio, fluxo_fim)
    menor_saldo = None
    menor_saldo_data = None
    for fatura in faturas or []:
        vencimento = fatura.get("vencimento")
        saldo_fatura = dinheiro(fatura.get("saldo"))
        if saldo_fatura <= 0 or vencimento is None:
            continue
        if vencimento < hoje:
            faturas_vencidas += saldo_fatura
    dia = fluxo_ini
    while dia <= fluxo_fim_p:
        entra = Decimal("0")
        sai = Decimal("0")
        itens_dia = []
        for item in projetaveis:
            if item.get("suspensa") or item.get("status") != "previsto" or item.get("vencimento") != dia:
                continue
            falta = _restante(item)
            if falta <= 0:
                continue
            if item.get("tipo") == "receita":
                entra += falta
                itens_dia.append({
                    "id": item.get("id"),
                    "tipo": "receita",
                    "descricao": item.get("descricao") or "",
                    "valor": falta,
                })
            elif item.get("tipo") == "despesa" and not _divida_cartao(item, contas_tipo):
                sai += falta
                itens_dia.append({
                    "id": item.get("id"),
                    "tipo": "despesa",
                    "descricao": item.get("descricao") or "",
                    "valor": falta,
                })
        for fatura in faturas or []:
            if fatura.get("vencimento") == dia:
                saldo_fatura = dinheiro(fatura.get("saldo"))
                if saldo_fatura <= 0:
                    continue
                sai += saldo_fatura
                itens_dia.append({
                    "id": None,
                    "fatura_id": fatura.get("id"),
                    "tipo": "fatura",
                    "descricao": f"{fatura.get('instituicao') or ''} · {fatura.get('cartao') or 'Cartão'}".strip(" ·"),
                    "valor": saldo_fatura,
                })
        recebimentos += entra
        pagamentos += sai
        projetado = projetado + entra - sai
        if menor_saldo is None or projetado < menor_saldo:
            menor_saldo = projetado
            menor_saldo_data = dia
        fluxo.append({"data": dia, "saldo": projetado, "itens": itens_dia})
        dia += timedelta(days=1)
    if menor_saldo is None:
        menor_saldo = saldo
        menor_saldo_data = hoje

    def num(valor: Decimal) -> str:
        return f"{dinheiro(valor):f}"

    return {
        "periodo": codigo,
        "inicio": ini.isoformat(),
        "fim": fim_p.isoformat(),
        "referencia": hoje.isoformat(),
        "demonstracao": False,
        "receitas": num(receitas),
        "receitas_variacao": None if variacao(receitas, receitas_ant) is None else f"{variacao(receitas, receitas_ant):f}",
        "despesas": num(despesas),
        "despesas_variacao": None if variacao(despesas, despesas_ant) is None else f"{variacao(despesas, despesas_ant):f}",
        "saldo": num(saldo),
        "saldo_investimentos": num(totais["investimentos"]),
        "patrimonio": num(totais["patrimonio"]),
        "contas": len(saldos),
        "contas_ativas": totais["ativas"],
        "resultado": num(resultado),
        "margem": None if margem is None else f"{margem:f}",
        "saldos": [{**linha, "saldo": num(linha["saldo"])} for linha in saldos],
        "evolucao": [
            {**linha, "receitas": num(linha["receitas"]), "despesas": num(linha["despesas"]), "resultado": num(linha["resultado"])}
            for linha in evolucao
        ],
        "composicao": [
            {
                "categoria": linha["categoria"],
                "categoria_id": linha.get("categoria_id"),
                "valor": num(linha["valor"]),
                "percentual": f"{linha['percentual']:f}",
            }
            for linha in composicao
        ],
        "aberto": {
            "pagar": num(pagar),
            "receber": num(receber),
            "cartao": num(cartao),
            "vencido": num(vencido),
            "faturas_vencidas": num(faturas_vencidas),
            "base": "Todas as obrigações em aberto, sem o recorte do período.",
        },
        "vencimentos": [
            {**linha, "valor": num(linha["valor"]), "vencimento": linha["vencimento"].isoformat()}
            for linha in abertos[:12]
        ],
        "vencimentos_horizonte": "Próximos 30 dias e vencidos em aberto, a partir da data de referência. Faturas do cartão entram pelo saldo em aberto, sem repetir as compras.",
        "fluxo": {
            "periodo": fluxo_codigo,
            "dias": fluxo_dias_n,
            "inicio": fluxo_ini.isoformat(),
            "fim": fluxo_fim_p.isoformat(),
            "saldo_atual": num(saldo),
            "recebimentos": num(recebimentos),
            "pagamentos": num(pagamentos),
            "faturas_vencidas": num(faturas_vencidas),
            "saldo_projetado": num(projetado),
            "menor_saldo": num(menor_saldo),
            "menor_saldo_data": menor_saldo_data.isoformat(),
            "pontos": [
                {
                    "data": ponto["data"].isoformat(),
                    "saldo": num(ponto["saldo"]),
                    "itens": [{**item, "valor": num(item["valor"])} for item in ponto["itens"]],
                }
                for ponto in fluxo
            ],
        },
    }
