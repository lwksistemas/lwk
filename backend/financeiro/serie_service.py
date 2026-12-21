"""Séries de recorrência e parcelamento. Cada data é um lançamento, sem pai somado de novo."""

import calendar
from datetime import date, timedelta
from decimal import Decimal, ROUND_DOWN

from financeiro.lancamento_service import (
    LancamentoInvalido,
    _atomico,
    _classificacao,
    _conta_elegivel,
    _data,
    _valor,
    atualizar,
    cancelar,
    criar,
    dinheiro,
)
from financeiro.models import Lancamento, Serie

HORIZONTE_MESES = 18
PREVIA_SEM_FIM = 12


def _ultimo_dia(ano: int, mes: int) -> int:
    return calendar.monthrange(ano, mes)[1]


def _somar_meses(origem: date, meses: int, dia: int, ultimo: bool = False) -> date:
    base = origem.month - 1 + meses
    ano = origem.year + base // 12
    mes = base % 12 + 1
    if ultimo:
        return date(ano, mes, _ultimo_dia(ano, mes))
    return date(ano, mes, min(dia, _ultimo_dia(ano, mes)))


def _meses(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def vencimento_da(serie: Serie, indice: int) -> date:
    primeiro = serie.primeiro_vencimento
    dia = serie.dia_vencimento or primeiro.day
    if serie.frequencia == "diaria":
        return primeiro + timedelta(days=indice)
    if serie.frequencia == "semanal":
        return primeiro + timedelta(weeks=indice)
    if serie.frequencia == "quinzenal":
        return primeiro + timedelta(days=14 * indice)
    if serie.frequencia == "mensal":
        return _somar_meses(primeiro, indice, dia, serie.ultimo_dia_mes)
    if serie.frequencia == "anual":
        return _somar_meses(primeiro, 12 * indice, dia, serie.ultimo_dia_mes)
    passo = max(int(serie.intervalo or 1), 1) * indice
    if serie.unidade == "semanas":
        return primeiro + timedelta(weeks=passo)
    if serie.unidade == "meses":
        return _somar_meses(primeiro, passo, dia, serie.ultimo_dia_mes)
    if serie.unidade == "anos":
        return _somar_meses(primeiro, 12 * passo, dia, serie.ultimo_dia_mes)
    return primeiro + timedelta(days=passo)


def competencia_da(serie: Serie, vencimento: date) -> date:
    deslocamento = _meses(serie.primeiro_vencimento, serie.competencia_inicial)
    return _somar_meses(date(vencimento.year, vencimento.month, 1), deslocamento, 1)


def _limite(serie: Serie, ate: date | None) -> int | None:
    if serie.modalidade == Serie.PARCELADO:
        return int(serie.quantidade or 0)
    if serie.termino == Serie.QUANTIDADE:
        return int(serie.quantidade or 0)
    return None


def _continua(serie: Serie, indice: int, vencimento: date, ate: date) -> bool:
    limite = _limite(serie, ate)
    if limite is not None and indice >= limite:
        return False
    if serie.termino == Serie.ATE_DATA and serie.data_fim and vencimento > serie.data_fim:
        return False
    if vencimento > ate:
        return False
    return True


def ocorrencias(serie: Serie, ate: date, teto: int = 36) -> list[dict]:
    total = dinheiro(serie.valor)
    quantidade = _limite(serie, ate)
    parcelas = []
    indice = 0
    while indice < teto:
        vencimento = vencimento_da(serie, indice)
        if not _continua(serie, indice, vencimento, ate):
            break
        if serie.modalidade == Serie.PARCELADO and quantidade:
            unitario = (total / Decimal(quantidade)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
            valor = total - unitario * (quantidade - 1) if indice == quantidade - 1 else unitario
        else:
            valor = total
        parcelas.append({
            "indice": indice + 1,
            "competencia": competencia_da(serie, vencimento).isoformat(),
            "vencimento": vencimento.isoformat(),
            "valor": f"{valor:f}",
            "situacao": "Previsto",
        })
        indice += 1
    return parcelas


def _ate(hoje: date, fim: date | None = None) -> date:
    horizonte = _somar_meses(hoje, HORIZONTE_MESES, 1)
    if fim and fim > horizonte:
        return horizonte
    return fim or horizonte


def _serie_de(dados, hoje: date) -> dict:
    modalidade = str(dados.get("modalidade") or "")
    if modalidade not in {Serie.RECORRENTE, Serie.PARCELADO}:
        raise LancamentoInvalido({"modalidade": "Escolha recorrente ou parcelado."})
    tipo = str(dados.get("tipo") or "")
    if tipo not in {Lancamento.RECEITA, Lancamento.DESPESA}:
        raise LancamentoInvalido({"tipo": "A série é de receita ou despesa."})
    descricao = " ".join(str(dados.get("descricao") or "").split())
    if not descricao:
        raise LancamentoInvalido({"descricao": "Informe a descrição."})
    valor = _valor(dados.get("valor_total") if modalidade == Serie.PARCELADO else dados.get("valor"))
    frequencia = str(dados.get("frequencia") or "mensal")
    if frequencia not in {"diaria", "semanal", "quinzenal", "mensal", "anual", "personalizada"}:
        raise LancamentoInvalido({"frequencia": "Escolha a frequência da repetição."})
    unidade = str(dados.get("unidade") or "meses")
    if frequencia == "personalizada" and unidade not in {"dias", "semanas", "meses", "anos"}:
        raise LancamentoInvalido({"unidade": "A frequência personalizada usa dias, semanas, meses ou anos."})
    intervalo = int(dados.get("intervalo") or 1)
    if intervalo < 1:
        raise LancamentoInvalido({"intervalo": "O intervalo precisa ser ao menos 1."})
    primeiro = _data(dados.get("primeiro_vencimento") or dados.get("data_vencimento"), "primeiro_vencimento")
    competencia = _data(dados.get("competencia_inicial") or dados.get("data_competencia") or primeiro.isoformat(), "competencia_inicial")
    competencia = competencia.replace(day=1)
    termino = str(dados.get("termino") or (Serie.QUANTIDADE if modalidade == Serie.PARCELADO else Serie.SEM_FIM))
    quantidade = None
    data_fim = None
    if modalidade == Serie.PARCELADO or termino == Serie.QUANTIDADE:
        quantidade = int(dados.get("quantidade") or dados.get("parcelas") or 0)
        if quantidade < 2:
            raise LancamentoInvalido({"quantidade": "Informe ao menos 2 ocorrências."})
        termino = Serie.QUANTIDADE
    elif termino == Serie.ATE_DATA:
        data_fim = _data(dados.get("data_fim"), "data_fim")
    elif termino != Serie.SEM_FIM:
        raise LancamentoInvalido({"termino": "O término é sem data, por quantidade ou numa data."})
    conta = _conta_elegivel(dados.get("conta_id"), "conta_id")
    categoria, sub, _nome = _classificacao(tipo, dados.get("categoria_id"), dados.get("subcategoria_id"))
    return {
        "modalidade": modalidade,
        "tipo": tipo,
        "descricao": descricao[:200],
        "valor": valor,
        "valor_modo": Serie.VARIAVEL if dados.get("valor_modo") == Serie.VARIAVEL else Serie.FIXO,
        "frequencia": frequencia,
        "intervalo": intervalo,
        "unidade": unidade if frequencia == "personalizada" else "",
        "competencia_inicial": competencia,
        "primeiro_vencimento": primeiro,
        "dia_vencimento": int(dados.get("dia_vencimento") or primeiro.day),
        "ultimo_dia_mes": bool(dados.get("ultimo_dia_mes")),
        "termino": termino,
        "quantidade": quantidade,
        "data_fim": data_fim,
        "conta": conta,
        "categoria": categoria,
        "subcategoria": sub,
        "forma": str(dados.get("forma") or "")[:20],
        "observacoes": str(dados.get("observacoes") or "")[:2000],
    }


def previa(dados, hoje: date) -> dict:
    limpo = _serie_de(dados, hoje)
    serie = Serie(**limpo)
    ate = serie.data_fim or _ate(hoje)
    if serie.modalidade == Serie.PARCELADO:
        ate = date(2099, 12, 31)
    linhas = ocorrencias(serie, ate, 36 if serie.termino == Serie.SEM_FIM else 120)
    soma = sum((Decimal(linha["valor"]) for linha in linhas), Decimal("0"))
    return {
        "ocorrencias": linhas,
        "quantidade_previa": len(linhas),
        "valor_total": f"{soma:f}" if serie.termino != Serie.SEM_FIM else "",
        "continua": serie.termino == Serie.SEM_FIM,
        "mensagem": "A série continua ativa. A prévia mostra os próximos vencimentos." if serie.termino == Serie.SEM_FIM else "",
    }


def _gravar_ocorrencia(serie: Serie, linha: dict, usuario_id: int | None):
    chave = f"serie-{serie.id}-{linha['indice']}"
    item, _repetido = criar({
        "tipo": serie.tipo,
        "descricao": serie.descricao,
        "valor": linha["valor"],
        "situacao": "previsto",
        "data_competencia": linha["competencia"],
        "data_vencimento": linha["vencimento"],
        "conta_id": serie.conta_id,
        "categoria_id": serie.categoria_id,
        "subcategoria_id": serie.subcategoria_id,
        "forma": serie.forma,
        "observacoes": serie.observacoes.split("|", 1)[1] if serie.observacoes.startswith("chave:") else serie.observacoes,
        "chave_idempotencia": chave,
        "serie_id": serie.id,
        "ocorrencia": linha["indice"],
        "parcelas": serie.quantidade if serie.modalidade == Serie.PARCELADO else None,
    }, date.fromisoformat(linha["vencimento"]), usuario_id)
    return item


def criar_serie(dados, hoje: date, usuario_id: int | None) -> dict:
    chave = str(dados.get("chave_idempotencia") or "").strip()[:64]
    if chave:
        existente = Serie.objects.filter(observacoes__startswith=f"chave:{chave}|").first()
        if existente is not None:
            return apresentar(existente, hoje)
    limpo = _serie_de(dados, hoje)
    with _atomico():
        serie = Serie.objects.create(**limpo, situacao=Serie.ATIVA, usuario_id=usuario_id)
        if chave:
            serie.observacoes = f"chave:{chave}|{serie.observacoes}"[:2000]
            serie.save(update_fields=["observacoes"])
        ate = date(2099, 12, 31) if serie.modalidade == Serie.PARCELADO or serie.termino == Serie.QUANTIDADE else _ate(hoje)
        for linha in ocorrencias(serie, ate, 560):
            _gravar_ocorrencia(serie, linha, usuario_id)
    return apresentar(serie, hoje)


def garantir(hoje: date, fim: date | None = None):
    ate = _ate(hoje, fim)
    for serie in Serie.objects.filter(situacao=Serie.ATIVA, modalidade=Serie.RECORRENTE):
        existentes = set(serie.ocorrencias.values_list("ocorrencia", flat=True))
        for linha in ocorrencias(serie, ate, 560):
            if linha["indice"] not in existentes:
                _gravar_ocorrencia(serie, linha, serie.usuario_id)


def _elegivel(item: Lancamento) -> bool:
    return item.status == Lancamento.PREVISTO and dinheiro(item.valor_pago) == 0 and not item.suspensa


def _futuras_abertas(serie: Serie, hoje: date):
    return [
        item for item in serie.ocorrencias.all()
        if _elegivel(item) and item.data_vencimento >= hoje
    ]


def apresentar(serie: Serie, hoje: date) -> dict:
    proxima = serie.ocorrencias.filter(status=Lancamento.PREVISTO, suspensa=False, data_vencimento__gte=hoje).order_by("data_vencimento").first()
    return {
        "id": serie.id,
        "modalidade": serie.modalidade,
        "tipo": serie.tipo,
        "descricao": serie.descricao,
        "valor": f"{dinheiro(serie.valor):f}",
        "valor_modo": serie.valor_modo,
        "frequencia": serie.frequencia,
        "intervalo": serie.intervalo,
        "unidade": serie.unidade,
        "competencia_inicial": serie.competencia_inicial.isoformat(),
        "primeiro_vencimento": serie.primeiro_vencimento.isoformat(),
        "ultimo_dia_mes": serie.ultimo_dia_mes,
        "termino": serie.termino,
        "quantidade": serie.quantidade,
        "data_fim": serie.data_fim.isoformat() if serie.data_fim else "",
        "situacao": serie.situacao,
        "conta": serie.conta.nome,
        "instituicao": serie.conta.instituicao,
        "instituicao_codigo": serie.conta.instituicao_codigo,
        "categoria": serie.categoria.nome if serie.categoria_id else "",
        "subcategoria": serie.subcategoria.nome if serie.subcategoria_id else "",
        "proximo_vencimento": proxima.data_vencimento.isoformat() if proxima else "",
        "ocorrencias": serie.ocorrencias.count(),
    }


def listar_series(hoje: date) -> dict:
    garantir(hoje)
    series = [apresentar(serie, hoje) for serie in Serie.objects.select_related("conta", "categoria", "subcategoria")]
    ativas = [serie for serie in series if serie["situacao"] == Serie.ATIVA and serie["modalidade"] == Serie.RECORRENTE]
    return {
        "ativas": sum(1 for serie in series if serie["situacao"] == Serie.ATIVA),
        "pausadas": sum(1 for serie in series if serie["situacao"] == Serie.PAUSADA),
        "encerradas": sum(1 for serie in series if serie["situacao"] == Serie.ENCERRADA),
        "receitas_mensais": f"{_mensal(ativas, 'receita'):f}",
        "despesas_mensais": f"{_mensal(ativas, 'despesa'):f}",
        "series": series,
    }


def _mensal(series: list[dict], tipo: str) -> Decimal:
    total = Decimal("0")
    for serie in series:
        if serie["tipo"] != tipo:
            continue
        valor = Decimal(serie["valor"])
        frequencia = serie["frequencia"]
        if frequencia == "diaria":
            total += valor * Decimal("30")
        elif frequencia == "semanal":
            total += valor * Decimal("52") / Decimal("12")
        elif frequencia == "quinzenal":
            total += valor * 2
        elif frequencia == "anual":
            total += valor / Decimal("12")
        elif frequencia == "personalizada" and serie["unidade"] == "meses" and serie["intervalo"]:
            total += valor / Decimal(serie["intervalo"])
        else:
            total += valor
    return dinheiro(total)


def prever_situacao(serie: Serie, hoje: date) -> list[dict]:
    return [
        {"id": item.id, "numero": item.id, "descricao": item.descricao, "vencimento": item.data_vencimento.isoformat(), "valor": f"{dinheiro(item.valor):f}"}
        for item in _futuras_abertas(serie, hoje)
    ]


def pausar(serie: Serie, hoje: date, usuario_id: int | None) -> Serie:
    with _atomico():
        for item in _futuras_abertas(serie, hoje):
            item.suspensa = True
            item.save(update_fields=["suspensa", "atualizado_em"])
        serie.situacao = Serie.PAUSADA
        serie.save(update_fields=["situacao", "atualizado_em"])
    return serie


def reativar(serie: Serie, dados, hoje: date, usuario_id: int | None) -> Serie:
    retomada = _data(dados.get("data_retomada") or hoje.isoformat(), "data_retomada")
    with _atomico():
        serie.situacao = Serie.ATIVA
        serie.save(update_fields=["situacao", "atualizado_em"])
        for item in serie.ocorrencias.filter(suspensa=True, data_vencimento__gte=retomada):
            item.suspensa = False
            item.save(update_fields=["suspensa", "atualizado_em"])
    garantir(hoje, _ate(retomada))
    return serie


def encerrar(serie: Serie, hoje: date, usuario_id: int | None) -> Serie:
    with _atomico():
        for item in _futuras_abertas(serie, hoje):
            cancelar(item, {"motivo": "Série encerrada"}, usuario_id)
        serie.situacao = Serie.ENCERRADA
        serie.save(update_fields=["situacao", "atualizado_em"])
    return serie


def editar(item: Lancamento, dados, hoje: date, usuario_id: int | None) -> Lancamento:
    alcance = str(dados.get("alcance") or "somente")
    if item.serie_id is None or alcance == "somente":
        return atualizar(item, dados, hoje, usuario_id)
    serie = item.serie
    consulta = serie.ocorrencias.all()
    if alcance == "proximas":
        consulta = consulta.filter(data_vencimento__gte=item.data_vencimento)
    elif alcance != "serie":
        raise LancamentoInvalido({"alcance": "Escolha somente esta, esta e as próximas ou toda a série."})
    with _atomico():
        for ocorrencia in consulta:
            if _elegivel(ocorrencia):
                atualizar(ocorrencia, {**dados, "alcance": "somente"}, hoje, usuario_id)
        if "descricao" in dados:
            serie.descricao = " ".join(str(dados.get("descricao") or serie.descricao).split())[:200]
        if dados.get("valor") not in (None, "") and serie.valor_modo == Serie.FIXO:
            serie.valor = dinheiro(dados.get("valor"))
        serie.save()
    return item
