"""Séries de recorrência e parcelamento. Cada data é um lançamento, sem pai somado de novo."""

import calendar
import logging
from datetime import date, timedelta
from decimal import Decimal, ROUND_DOWN

from django.db import IntegrityError

from financeiro.lancamento_service import (
    LancamentoInvalido,
    LancamentoProtegido,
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
from financeiro.models import AuditoriaSerie, Lancamento, Serie

logger = logging.getLogger(__name__)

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
        "responsavel_usuario_id": dados.get("_responsavel_usuario_id"),
        "compartilhado": bool(dados.get("_compartilhado")),
    }


def previa(dados, hoje: date) -> dict:
    """Calcula as datas. Não grava lançamento e não movimenta conta."""
    limpo = _serie_de(dados, hoje)
    serie = Serie(**limpo)
    ate = serie.data_fim or _ate(hoje)
    if serie.modalidade == Serie.PARCELADO:
        ate = date(2099, 12, 31)
    linhas = ocorrencias(serie, ate, 36 if serie.termino == Serie.SEM_FIM else 120)
    soma = sum((Decimal(linha["valor"]) for linha in linhas), Decimal("0"))
    sem_fim = serie.termino == Serie.SEM_FIM
    return {
        "descricao": serie.descricao,
        "tipo": serie.tipo,
        "frequencia": serie.frequencia,
        "intervalo": serie.intervalo,
        "unidade": serie.unidade,
        "ocorrencias": linhas,
        "quantidade_previa": len(linhas),
        "quantidade": serie.quantidade or (None if sem_fim else len(linhas)),
        "valor_total": f"{soma:f}" if not sem_fim else "",
        "continua": sem_fim,
        "mensagem": (
            "Esta série não tem término. A geração continua automaticamente, na janela móvel de 18 meses. "
            "A prévia não grava lançamentos nem movimenta contas."
            if sem_fim else
            "A prévia não grava lançamentos nem movimenta contas."
        ),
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
        "responsavel_usuario_id": serie.responsavel_usuario_id,
        "compartilhado": serie.compartilhado,
    }, date.fromisoformat(linha["vencimento"]), usuario_id)
    return item


def _assinatura(limpo: dict) -> dict:
    conta = limpo["conta"]
    categoria = limpo["categoria"]
    sub = limpo["subcategoria"]
    return {
        "modalidade": limpo["modalidade"],
        "tipo": limpo["tipo"],
        "descricao": limpo["descricao"],
        "valor": f"{dinheiro(limpo['valor']):f}",
        "valor_modo": limpo["valor_modo"],
        "frequencia": limpo["frequencia"],
        "intervalo": limpo["intervalo"],
        "unidade": limpo["unidade"],
        "competencia_inicial": limpo["competencia_inicial"].isoformat(),
        "primeiro_vencimento": limpo["primeiro_vencimento"].isoformat(),
        "dia_vencimento": limpo["dia_vencimento"],
        "ultimo_dia_mes": bool(limpo["ultimo_dia_mes"]),
        "termino": limpo["termino"],
        "quantidade": limpo["quantidade"],
        "data_fim": limpo["data_fim"].isoformat() if limpo["data_fim"] else "",
        "conta_id": conta.id,
        "categoria_id": categoria.id if categoria is not None else None,
        "subcategoria_id": sub.id if sub is not None else None,
        "forma": limpo["forma"],
    }


def _assinatura_salva(serie: Serie) -> dict:
    return _assinatura({
        "modalidade": serie.modalidade,
        "tipo": serie.tipo,
        "descricao": serie.descricao,
        "valor": serie.valor,
        "valor_modo": serie.valor_modo,
        "frequencia": serie.frequencia,
        "intervalo": serie.intervalo,
        "unidade": serie.unidade,
        "competencia_inicial": serie.competencia_inicial,
        "primeiro_vencimento": serie.primeiro_vencimento,
        "dia_vencimento": serie.dia_vencimento,
        "ultimo_dia_mes": serie.ultimo_dia_mes,
        "termino": serie.termino,
        "quantidade": serie.quantidade,
        "data_fim": serie.data_fim,
        "conta": serie.conta,
        "categoria": serie.categoria,
        "subcategoria": serie.subcategoria,
        "forma": serie.forma,
    })


def _por_chave(chave: str) -> Serie | None:
    if not chave:
        return None
    achada = Serie.objects.filter(chave_idempotencia=chave).first()
    if achada is not None:
        return achada
    antiga = Serie.objects.filter(chave_idempotencia="", observacoes__startswith=f"chave:{chave}|").first()
    if antiga is None:
        return None
    antiga.chave_idempotencia = chave
    antiga.save(update_fields=["chave_idempotencia", "atualizado_em"])
    return antiga


def _repetida(serie: Serie, limpo: dict, hoje: date) -> dict:
    if _assinatura_salva(serie) != _assinatura(limpo):
        raise LancamentoProtegido({
            "detail": "Esta solicitação já criou uma série com dados diferentes.",
            "conflito": True,
        })
    return apresentar(serie, hoje)


def criar_serie(dados, hoje: date, usuario_id: int | None) -> dict:
    if not dados.get("previa_confirmada"):
        raise LancamentoInvalido({"detail": "Confira a prévia antes de gravar a série."})
    chave = str(dados.get("chave_idempotencia") or "").strip()[:64]
    from financeiro.visao_service import ler_responsavel

    dados = dict(dados or {})
    dados["_responsavel_usuario_id"], dados["_compartilhado"] = ler_responsavel(dados, usuario_id)
    limpo = _serie_de(dados, hoje)
    if chave:
        existente = _por_chave(chave)
        if existente is not None:
            return _repetida(existente, limpo, hoje)
    try:
        with _atomico():
            serie = Serie.objects.create(**limpo, situacao=Serie.ATIVA, usuario_id=usuario_id, chave_idempotencia=chave)
            ate = date(2099, 12, 31) if serie.modalidade == Serie.PARCELADO or serie.termino == Serie.QUANTIDADE else _ate(hoje)
            for linha in ocorrencias(serie, ate, 560):
                _gravar_ocorrencia(serie, linha, usuario_id)
            _auditar_serie(
                serie, "criada", "serie", {}, _foto_serie(serie),
                list(serie.ocorrencias.values_list("id", flat=True)), [], usuario_id,
            )
    except IntegrityError:
        existente = _por_chave(chave)
        if existente is None:
            raise
        return _repetida(existente, limpo, hoje)
    return apresentar(serie, hoje)


def garantir(hoje: date, fim: date | None = None, *, propagar: bool = False) -> int | None:
    """Completa só o que falta nas séries recorrentes ativas, até 18 meses.

    Devolve None quando outra execução desta loja já está no meio do trabalho.
    Pausa, encerramento e término definido ficam de fora. Ocorrência já gravada
    — editada, cancelada, paga, recebida ou parcial — não é reescrita.
    """
    from django.core.cache import cache
    from tenants.middleware import get_current_loja_id

    loja_id = get_current_loja_id() or 0
    trava = f"financeiro:recorrencias:{loja_id}"
    if not cache.add(trava, "1", timeout=600):
        return None
    criadas = 0
    falhou = False
    try:
        ate = _ate(hoje, fim)
        for serie in Serie.objects.filter(situacao=Serie.ATIVA, modalidade=Serie.RECORRENTE):
            existentes = set(serie.ocorrencias.values_list("ocorrencia", flat=True))
            for linha in ocorrencias(serie, ate, 560):
                if linha["indice"] in existentes:
                    continue
                try:
                    _gravar_ocorrencia(serie, linha, serie.usuario_id)
                    existentes.add(linha["indice"])
                    criadas += 1
                except Exception:
                    falhou = True
                    logger.exception("Falha ao completar ocorrência da série %s", serie.id)
        if falhou and propagar:
            raise RecorrenciaIncompleta("A geração ficou incompleta.")
        return criadas
    finally:
        cache.delete(trava)


class RecorrenciaIncompleta(Exception):
    """A janela não foi completada. A próxima execução tenta de novo."""


def _elegivel(item: Lancamento) -> bool:
    return item.status == Lancamento.PREVISTO and dinheiro(item.valor_pago) == 0 and not item.suspensa


def _futuras_abertas(serie: Serie, hoje: date):
    return [
        item for item in serie.ocorrencias.all()
        if _elegivel(item) and item.data_vencimento >= hoje
    ]


def historico_serie(serie: Serie) -> list[dict]:
    from django.contrib.auth.models import User

    registros = list(serie.auditorias.all())
    ids = {registro.usuario_id for registro in registros if registro.usuario_id}
    nomes = {
        usuario.id: (usuario.get_full_name() or usuario.username)
        for usuario in User.objects.filter(id__in=ids)
    } if ids else {}
    operacoes = {"criada": "Criação", "alterada": "Alteração", "pausada": "Pausa", "reativada": "Reativação", "encerrada": "Encerramento"}
    alcances = {"somente": "Somente esta ocorrência", "proximas": "Esta e as próximas", "serie": "Toda a série"}
    linhas = []
    for registro in registros:
        antes = registro.antes or {}
        depois = registro.depois or {}
        mudancas = [
            {"campo": campo, "antes": antes.get(campo), "depois": depois.get(campo)}
            for campo in dict.fromkeys([*antes.keys(), *depois.keys()])
            if antes.get(campo) != depois.get(campo)
        ]
        linhas.append({
            "id": registro.id,
            "quando": registro.criado_em.isoformat() if registro.criado_em else "",
            "usuario": "Sistema" if not registro.usuario_id else nomes.get(registro.usuario_id, ""),
            "operacao": operacoes.get(registro.acao, registro.acao),
            "acao": registro.acao,
            "alcance": alcances.get(registro.alcance, "A série"),
            "antes": antes,
            "depois": depois,
            "mudancas": mudancas,
            "alteradas": registro.afetadas or [],
            "preservadas": registro.preservadas or [],
        })
    return linhas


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
        "responsavel_usuario_id": serie.responsavel_usuario_id,
        "compartilhado": serie.compartilhado,
        "responsavel": __import__("financeiro.visao_service", fromlist=["rotulo_responsavel"]).rotulo_responsavel(
            serie.responsavel_usuario_id, serie.compartilhado,
        ),
    }


def listar_series(hoje: date, visao=None) -> dict:
    from financeiro.visao_service import combina

    garantir(hoje)
    series = [
        apresentar(serie, hoje)
        for serie in Serie.objects.select_related("conta", "categoria", "subcategoria")
        if combina(visao, serie.responsavel_usuario_id, serie.compartilhado)
    ]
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


def _foto_serie(serie: Serie) -> dict:
    return {
        "descricao": serie.descricao,
        "valor": f"{dinheiro(serie.valor):f}",
        "valor_modo": serie.valor_modo,
        "frequencia": serie.frequencia,
        "intervalo": serie.intervalo,
        "unidade": serie.unidade,
        "termino": serie.termino,
        "quantidade": serie.quantidade,
        "data_fim": serie.data_fim.isoformat() if serie.data_fim else "",
        "situacao": serie.situacao,
    }


def _motivo_preservado(item: Lancamento) -> str:
    if item.status == Lancamento.CANCELADO:
        return "cancelado"
    if item.status == Lancamento.REALIZADO:
        return "recebido" if item.tipo == Lancamento.RECEITA else "pago"
    if dinheiro(item.valor_pago) > 0:
        return "parcial"
    if item.suspensa:
        return "suspensa"
    return "preservado"


def _auditar_serie(serie: Serie, acao: str, alcance: str, antes: dict, depois: dict, afetadas: list, preservadas: list, usuario_id: int | None):
    AuditoriaSerie.objects.create(
        serie=serie,
        serie_numero=serie.id,
        acao=acao,
        alcance=alcance,
        antes=antes,
        depois=depois,
        afetadas=afetadas,
        preservadas=preservadas,
        usuario_id=usuario_id,
    )


def pausar(serie: Serie, hoje: date, usuario_id: int | None) -> Serie:
    with _atomico():
        antes = _foto_serie(serie)
        afetadas = []
        for item in _futuras_abertas(serie, hoje):
            item.suspensa = True
            item.save(update_fields=["suspensa", "atualizado_em"])
            afetadas.append(item.id)
        serie.situacao = Serie.PAUSADA
        serie.save(update_fields=["situacao", "atualizado_em"])
        _auditar_serie(serie, "pausada", "", antes, _foto_serie(serie), afetadas, [], usuario_id)
    return serie


def reativar(serie: Serie, dados, hoje: date, usuario_id: int | None) -> Serie:
    retomada = _data(dados.get("data_retomada") or hoje.isoformat(), "data_retomada")
    with _atomico():
        antes = _foto_serie(serie)
        afetadas = []
        serie.situacao = Serie.ATIVA
        serie.save(update_fields=["situacao", "atualizado_em"])
        for item in serie.ocorrencias.filter(suspensa=True, data_vencimento__gte=retomada):
            item.suspensa = False
            item.save(update_fields=["suspensa", "atualizado_em"])
            afetadas.append(item.id)
        _auditar_serie(
            serie, "reativada", "", antes, {**_foto_serie(serie), "data_retomada": retomada.isoformat()},
            afetadas, [], usuario_id,
        )
    garantir(hoje, _ate(retomada))
    return serie


def encerrar(serie: Serie, hoje: date, usuario_id: int | None) -> Serie:
    with _atomico():
        antes = _foto_serie(serie)
        afetadas = []
        for item in _futuras_abertas(serie, hoje):
            cancelar(item, {"motivo": "Série encerrada"}, usuario_id)
            afetadas.append(item.id)
        serie.situacao = Serie.ENCERRADA
        serie.save(update_fields=["situacao", "atualizado_em"])
        _auditar_serie(serie, "encerrada", "", antes, _foto_serie(serie), afetadas, [], usuario_id)
    return serie


def editar(item: Lancamento, dados, hoje: date, usuario_id: int | None) -> Lancamento:
    alcance = str(dados.get("alcance") or "somente")
    if alcance not in {"somente", "proximas", "serie"}:
        raise LancamentoInvalido({"alcance": "Escolha somente esta, esta e as próximas ou toda a série."})
    if item.serie_id is None or alcance == "somente":
        atualizado = atualizar(item, dados, hoje, usuario_id)
        if item.serie_id is not None:
            serie = item.serie
            _auditar_serie(
                serie, "alterada", "somente", _foto_serie(serie), {**_foto_serie(serie), "valor": str(dados.get("valor") or ""), "descricao": dados.get("descricao") or serie.descricao},
                [item.id], [], usuario_id,
            )
        return atualizado
    serie = item.serie
    consulta = serie.ocorrencias.all()
    if alcance == "proximas":
        consulta = consulta.filter(data_vencimento__gte=item.data_vencimento)
    with _atomico():
        antes = _foto_serie(serie)
        afetadas = []
        preservadas = []
        for ocorrencia in consulta:
            if _elegivel(ocorrencia):
                atualizar(ocorrencia, {**dados, "alcance": "somente"}, hoje, usuario_id)
                afetadas.append(ocorrencia.id)
            else:
                preservadas.append({"id": ocorrencia.id, "motivo": _motivo_preservado(ocorrencia)})
        if "descricao" in dados:
            serie.descricao = " ".join(str(dados.get("descricao") or serie.descricao).split())[:200]
        if dados.get("valor") not in (None, "") and serie.valor_modo == Serie.FIXO:
            serie.valor = _valor(dados.get("valor"))
        serie.save()
        _auditar_serie(serie, "alterada", alcance, antes, _foto_serie(serie), afetadas, preservadas, usuario_id)
    return item
