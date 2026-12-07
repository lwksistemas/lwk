"""Leitura do painel de relatórios. Não grava venda, comissão nem nota."""
from __future__ import annotations

from datetime import date

from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import Atividade, Lead, Oportunidade, Vendedor
from .models_relatorio_comissao import RelatorioComissao
from .periodo import calcular_intervalo_datas, filtro_fechamento_no_periodo
from .relatorios_painel_calc import (
    crescimento_percentual,
    indicador,
    indisponivel,
    media_mensal,
    meses_considerados,
    periodo_anterior,
    periodo_incompleto,
    taxa_percentual,
    ticket_medio,
)
from .services_dashboard import _buckets_serie, _calcular_serie_mes, _chave_periodo, _dia_fechamento_ganho
from .utils import get_current_vendedor_id, usuario_administra_crm, vendedor_tem_controle_qualidade

ABAS = (
    "visao_geral",
    "graficos",
    "vendas",
    "comissoes",
    "vendedores",
    "prestadoras",
    "notas_fiscais",
    "qualidade",
)
ABAS_SO_ADMIN = frozenset({"notas_fiscais"})
STATUS_RECEBIDA = ("pago", "nfse_emitida", "concluido")
STATUS_APROVADA = ("aprovado", "aguardando_pagamento")
STATUS_PENDENTE_RECEBIMENTO = ("aguardando_pagamento",)
ETAPAS_ABERTAS = ("prospecting", "qualification", "proposal", "negotiation")
ETAPA_ROTULO = {
    "prospecting": "Prospecção",
    "qualification": "Qualificação",
    "proposal": "Proposta enviada",
    "negotiation": "Em negociação",
    "closed_won": "Contratado",
    "closed_lost": "Perdida",
}
PAGINA_TAMANHO = 15
EXCEL_LIMITE = 5000


class PainelRelatorioErro(Exception):
    def __init__(self, mensagem: str, status: int = 400):
        super().__init__(mensagem)
        self.status = status


def resolver_acesso(request, aba: str, vendedor_pedido):
    """Admin vê a loja. Controle de qualidade vê a loja, menos a nota fiscal.
    Vendedor fica no próprio id.
    """
    if aba not in ABAS:
        raise PainelRelatorioErro("Aba inválida.")
    administra = usuario_administra_crm(request)
    qualidade = vendedor_tem_controle_qualidade(request)
    login_id = get_current_vendedor_id(request)
    if aba in ABAS_SO_ADMIN and not administra:
        raise PainelRelatorioErro("Só o administrador da loja vê as notas fiscais.", 403)
    if administra:
        return _id_ou_none(vendedor_pedido), True
    if qualidade:
        pedido = _id_ou_none(vendedor_pedido)
        ve_a_propria = login_id is not None and pedido == login_id
        return pedido, ve_a_propria
    if login_id is None:
        raise PainelRelatorioErro("Sem vínculo de vendedor.", 403)
    return login_id, True


def _id_ou_none(valor):
    if valor in (None, "", "todos"):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise PainelRelatorioErro("Vendedor inválido.")


def _id_filtro(valor, nome: str):
    if valor in (None, "", "todos", "todas"):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise PainelRelatorioErro(f"{nome} inválido.")


def montar_painel(request, params: dict, *, para_excel: bool = False) -> dict:
    aba = (params.get("aba") or "visao_geral").strip()
    periodo = (params.get("periodo") or "mes_atual").strip()
    inicio_txt = params.get("data_inicio") or ""
    fim_txt = params.get("data_fim") or ""
    if periodo == "personalizado" and (not inicio_txt or not fim_txt):
        raise PainelRelatorioErro("Informe o início e o fim do período.")
    inicio, fim = calcular_intervalo_datas(periodo, inicio_txt, fim_txt)
    if fim < inicio:
        raise PainelRelatorioErro("A data final é anterior à inicial.")

    vendedor_id, ve_comissao = resolver_acesso(request, aba, params.get("vendedor_id"))
    prestadora_id = _id_filtro(params.get("empresa_prestadora_id"), "Prestadora")
    produto_id = _id_filtro(params.get("produto_id"), "Produto")
    situacao = (params.get("situacao") or "").strip()
    pagina = _pagina(params.get("pagina"))
    tamanho = EXCEL_LIMITE if para_excel else PAGINA_TAMANHO

    oportunidades = _oportunidades(vendedor_id, prestadora_id, produto_id)
    ganhos = oportunidades.filter(etapa="closed_won").filter(filtro_fechamento_no_periodo(inicio, fim))
    anterior_inicio, anterior_fim = periodo_anterior(inicio, fim)
    ganhos_anteriores = oportunidades.filter(etapa="closed_won").filter(
        filtro_fechamento_no_periodo(anterior_inicio, anterior_fim),
    )
    leads = _leads(vendedor_id, inicio, fim)
    meses = meses_considerados(inicio, fim)
    atual = _totais(ganhos)
    anterior = _totais(ganhos_anteriores)
    comissao_visivel = ve_comissao

    contexto = {
        "aba": aba,
        "periodo": {
            "chave": periodo,
            "inicio": inicio.isoformat(),
            "fim": fim.isoformat(),
            "meses": meses,
            "incompleto": periodo_incompleto(inicio, fim),
        },
        "filtros": {
            "vendedor_id": vendedor_id,
            "empresa_prestadora_id": prestadora_id,
            "produto_id": produto_id,
            "situacao": situacao,
        },
        "ve_comissao": comissao_visivel,
    }
    serie = _serie(oportunidades, leads, inicio, fim, periodo)
    if aba == "visao_geral":
        contexto.update(_visao(
            atual, anterior, leads, serie, meses, comissao_visivel, vendedor_id, ganhos, inicio, fim,
        ))
    elif aba == "graficos":
        contexto.update(_graficos(oportunidades, ganhos, ganhos_anteriores, serie, inicio, fim, comissao_visivel))
    elif aba == "vendas":
        contexto.update(_vendas(atual, anterior, serie, ganhos, meses, pagina, tamanho, situacao, oportunidades, inicio, fim))
    elif aba == "comissoes":
        contexto.update(_comissoes(atual, ganhos, inicio, fim, vendedor_id, prestadora_id, meses, comissao_visivel, pagina, tamanho))
    elif aba == "vendedores":
        contexto.update(_vendedores(ganhos, leads, inicio, fim, vendedor_id, comissao_visivel, pagina, tamanho, meses))
    elif aba == "prestadoras":
        contexto.update(_prestadoras(ganhos, inicio, fim, prestadora_id, comissao_visivel, pagina, tamanho))
    elif aba == "notas_fiscais":
        contexto.update(_notas(inicio, fim, prestadora_id, pagina, tamanho))
    elif aba == "qualidade":
        contexto.update(_qualidade(
            oportunidades, inicio, fim, vendedor_id, pagina, tamanho, serie, (params.get("recorte") or "").strip(),
        ))
    return contexto


def _pagina(valor) -> int:
    try:
        numero = int(valor or 1)
    except (TypeError, ValueError):
        return 1
    return numero if numero > 0 else 1


def _oportunidades(vendedor_id, prestadora_id, produto_id):
    qs = Oportunidade.objects.all()
    if vendedor_id:
        qs = qs.filter(vendedor_id=vendedor_id)
    if prestadora_id:
        qs = qs.filter(empresa_prestadora_id=prestadora_id)
    if produto_id:
        qs = qs.filter(itens__produto_servico_id=produto_id).distinct()
    return qs


def _leads(vendedor_id, inicio: date, fim: date):
    qs = Lead.objects.filter(created_at__date__gte=inicio, created_at__date__lte=fim)
    if vendedor_id:
        qs = qs.filter(vendedor_id=vendedor_id)
    return qs


def _totais(qs) -> dict:
    agg = qs.aggregate(valor=Sum("valor"), qtd=Count("id"), comissao=Sum("valor_comissao"))
    return {
        "valor": agg["valor"] or 0,
        "qtd": int(agg["qtd"] or 0),
        "comissao": agg["comissao"] or 0,
    }


def _serie(oportunidades, leads, inicio, fim, periodo):
    agrupamento = "mes" if (fim - inicio).days > 31 else "dia"
    if periodo in ("ano_atual", "ano_anterior", "ultimos_12_meses", "semestre_atual"):
        agrupamento = "mes"
    pontos = _calcular_serie_mes(
        leads,
        oportunidades,
        inicio,
        fim,
        filtro_fechamento_no_periodo(inicio, fim),
        agrupamento=agrupamento,
    )
    convertidos = _convertidos_por_chave(leads, agrupamento)
    for ponto in pontos:
        ponto["conversao"] = taxa_percentual(
            convertidos.get(ponto["data"], 0),
            int(ponto.get("leads") or 0),
        )
    return pontos


def _convertidos_por_chave(leads, agrupamento: str) -> dict:
    """Leads criados no intervalo que têm venda ganha, por dia ou mês."""
    from django.db.models.functions import TruncDate

    por: dict[str, int] = {}
    consulta = (
        leads.filter(oportunidades__etapa="closed_won")
        .annotate(dia=TruncDate("created_at"))
        .values("dia")
        .annotate(qtd=Count("id", distinct=True))
    )
    for row in consulta:
        dia = row.get("dia")
        if not dia:
            continue
        dia_s = dia.isoformat() if hasattr(dia, "isoformat") else str(dia)[:10]
        chave, _rotulo = _chave_periodo(dia_s, agrupamento)
        por[chave] = por.get(chave, 0) + int(row["qtd"] or 0)
    return por


def _visao(atual, anterior, leads, serie, meses, ve_comissao, vendedor_id, ganhos, inicio, fim):
    leads_qtd = leads.count()
    convertidos = leads.filter(oportunidades__etapa="closed_won").distinct().count()
    ativos = Vendedor.objects.filter(is_active=True)
    if vendedor_id:
        ativos = ativos.filter(pk=vendedor_id)
    comissao = indicador(atual["comissao"], tipo="dinheiro") if ve_comissao else indisponivel("dinheiro")
    return {
        "indicadores": {
            "total_vendas": indicador(atual["valor"], tipo="dinheiro"),
            "quantidade_vendas": indicador(atual["qtd"], tipo="quantidade"),
            "total_comissoes": comissao,
            "media_mensal_vendas": indicador(media_mensal(atual["valor"], meses), tipo="dinheiro"),
            "media_mensal_quantidade": indicador(media_mensal(atual["qtd"], meses), tipo="numero"),
            "media_mensal_comissoes": indicador(media_mensal(atual["comissao"], meses), tipo="dinheiro") if ve_comissao else indisponivel("dinheiro"),
            "ticket_medio": indicador(ticket_medio(atual["valor"], atual["qtd"]), tipo="dinheiro"),
            "leads": indicador(leads_qtd, tipo="quantidade"),
            "vendedores_ativos": indicador(ativos.count(), tipo="quantidade"),
            "taxa_conversao": indicador(taxa_percentual(convertidos, leads_qtd), tipo="percentual"),
            "crescimento_vendas": indicador(crescimento_percentual(atual["valor"], anterior["valor"]), tipo="percentual"),
        },
        "serie": _serie_com_ticket(serie),
        "serie_comissao": _serie_comissao(ganhos, inicio, fim) if ve_comissao else [],
        "por_prestadora": _ranking(ganhos, "empresa_prestadora_id", "empresa_prestadora__nome", "Sem prestadora")[:8],
        "grafico": "vendas_leads",
    }


def _serie_com_ticket(serie):
    saida = []
    for ponto in serie:
        qtd = int(ponto.get("qtd_vendas") or 0)
        vendas = ponto.get("vendas") or 0
        saida.append({
            **ponto,
            "ticket": ticket_medio(vendas, qtd),
        })
    return saida


def _graficos(oportunidades, ganhos, ganhos_anteriores, serie, inicio, fim, ve_comissao):
    por_vendedor = _ranking(ganhos, "vendedor_id", "vendedor__nome", "Sem vendedor")
    por_prestadora = _ranking(ganhos, "empresa_prestadora_id", "empresa_prestadora__nome", "Sem prestadora")
    funil = _funil(oportunidades, inicio, fim)
    comissao_serie = _serie_comissao(ganhos, inicio, fim) if ve_comissao else []
    tickets = [
        {"rotulo": ponto["rotulo"], "ticket": ponto["ticket"]}
        for ponto in _serie_com_ticket(serie)
    ]
    return {
        "indicadores": {},
        "serie": _serie_com_ticket(serie),
        "serie_comissao": comissao_serie,
        "por_vendedor": por_vendedor[:8],
        "por_prestadora": por_prestadora[:8],
        "funil": funil,
        "tickets": tickets,
        "serie_conversao": [
            {"rotulo": ponto["rotulo"], "conversao": ponto.get("conversao")}
            for ponto in serie
        ],
        "comparacao": {
            "vendas_atual": float(_totais(ganhos)["valor"] or 0),
            "vendas_anterior": float(_totais(ganhos_anteriores)["valor"] or 0),
            "comissao_atual": float(_totais(ganhos)["comissao"] or 0) if ve_comissao else None,
            "comissao_anterior": float(_totais(ganhos_anteriores)["comissao"] or 0) if ve_comissao else None,
        },
        "grafico": "painel",
    }


def _vendas(atual, anterior, serie, ganhos, meses, pagina, tamanho, situacao, oportunidades, inicio, fim):
    melhor = _melhor_mes(serie, "vendas")
    lista = _lista_situacao(oportunidades, ganhos, situacao, inicio, fim)
    return {
        "indicadores": {
            "total_vendido": indicador(atual["valor"], tipo="dinheiro"),
            "quantidade_vendas": indicador(atual["qtd"], tipo="quantidade"),
            "media_mensal_vendas": indicador(media_mensal(atual["valor"], meses), tipo="dinheiro"),
            "ticket_medio": indicador(ticket_medio(atual["valor"], atual["qtd"]), tipo="dinheiro"),
            "melhor_mes": indicador(melhor["valor"] if melhor else None, tipo="dinheiro", rotulo=melhor["rotulo"] if melhor else None),
            "crescimento": indicador(crescimento_percentual(atual["valor"], anterior["valor"]), tipo="percentual"),
        },
        "serie": _serie_com_ticket(serie),
        "por_prestadora": _ranking(ganhos, "empresa_prestadora_id", "empresa_prestadora__nome", "Sem prestadora")[:8],
        "tabela": _paginar_vendas(lista, pagina, tamanho),
    }


def _lista_situacao(oportunidades, ganhos, situacao, inicio, fim):
    if situacao in ("", "ganhas"):
        return ganhos
    if situacao == "perdidas":
        return oportunidades.filter(
            etapa="closed_lost",
            data_fechamento_perdido__gte=inicio,
            data_fechamento_perdido__lte=fim,
        )
    if situacao == "proposta":
        return oportunidades.filter(etapa="proposal", created_at__date__gte=inicio, created_at__date__lte=fim)
    if situacao == "negociacao":
        return oportunidades.filter(etapa="negotiation", created_at__date__gte=inicio, created_at__date__lte=fim)
    if situacao == "abertas":
        return oportunidades.filter(etapa__in=ETAPAS_ABERTAS, created_at__date__gte=inicio, created_at__date__lte=fim)
    return ganhos


def _comissoes(atual, ganhos, inicio, fim, vendedor_id, prestadora_id, meses, ve_comissao, pagina, tamanho):
    if not ve_comissao:
        return {
            "indicadores": {chave: indisponivel("dinheiro") for chave in (
                "total", "media_mensal", "previstas", "aprovadas", "recebidas", "pendentes", "percentual", "melhor_mes",
            )},
            "serie_comissao": [],
            "tabela": _tabela_vazia(),
        }
    relatorios = _relatorios(inicio, fim, vendedor_id, prestadora_id)
    recebidas = _soma_relatorio(relatorios, STATUS_RECEBIDA)
    aprovadas = _soma_relatorio(relatorios, STATUS_APROVADA)
    pendentes = _soma_relatorio(relatorios, STATUS_PENDENTE_RECEBIMENTO)
    serie = _serie_comissao(ganhos, inicio, fim)
    melhor = _melhor_ponto(serie, "comissao")
    return {
        "indicadores": {
            "total": indicador(atual["comissao"], tipo="dinheiro", rotulo="Das vendas ganhas"),
            "media_mensal": indicador(media_mensal(atual["comissao"], meses), tipo="dinheiro"),
            "previstas": indicador(atual["comissao"], tipo="dinheiro", rotulo="Calculadas nas vendas ganhas"),
            "aprovadas": indicador(aprovadas, tipo="dinheiro", rotulo="Relatórios aprovados, ainda sem recebimento"),
            "recebidas": indicador(recebidas, tipo="dinheiro", rotulo="Pagas. A NFS-e emitida só entra se o pagamento já foi registrado"),
            "pendentes": indicador(pendentes, tipo="dinheiro", rotulo="Aguardando pagamento"),
            "percentual": indicador(taxa_percentual_decimal(atual["comissao"], atual["valor"]), tipo="percentual"),
            "melhor_mes": indicador(melhor["comissao"] if melhor else None, tipo="dinheiro", rotulo=melhor["rotulo"] if melhor else None),
        },
        "serie_comissao": serie,
        "por_vendedor": _por_comissao(_ranking_comissao(ganhos, "vendedor_id", "vendedor__nome", "Sem vendedor")),
        "por_prestadora": _por_comissao(_ranking_comissao(ganhos, "empresa_prestadora_id", "empresa_prestadora__nome", "Sem prestadora")),
        "distribuicao": [
            {"nome": "Previstas", "valor": round(float(atual["comissao"] or 0), 2)},
            {"nome": "Aprovadas", "valor": round(float(aprovadas or 0), 2)},
            {"nome": "Pendentes", "valor": round(float(pendentes or 0), 2)},
            {"nome": "Recebidas", "valor": round(float(recebidas or 0), 2)},
        ],
        "tabela": _paginar_relatorios(relatorios, pagina, tamanho),
    }


def _vendedores(ganhos, leads, inicio, fim, vendedor_id, ve_comissao, pagina, tamanho, meses):
    ranking = _ranking(ganhos, "vendedor_id", "vendedor__nome", "Sem vendedor")
    leads_por = {
        row["vendedor_id"]: row["qtd"]
        for row in leads.values("vendedor_id").annotate(qtd=Count("id"))
    }
    convertidos_por = {
        row["vendedor_id"]: row["qtd"]
        for row in (
            leads.filter(oportunidades__etapa="closed_won")
            .values("vendedor_id")
            .annotate(qtd=Count("id", distinct=True))
        )
    }
    linhas = []
    for item in ranking:
        qtd_leads = int(leads_por.get(item["id"], 0))
        linhas.append({
            "vendedor": item["nome"],
            "vendas": item["quantidade"],
            "valor": item["valor"],
            "comissoes": item["comissao"] if ve_comissao else None,
            "ticket": item["ticket"],
            "media_vendas": media_mensal(item["valor"], meses),
            "media_comissoes": media_mensal(item["comissao"], meses) if ve_comissao else None,
            "leads": qtd_leads,
            "conversao": taxa_percentual(int(convertidos_por.get(item["id"], 0)), qtd_leads),
            "meta": None,
            "atingimento": None,
        })
    ativos = Vendedor.objects.filter(is_active=True)
    if vendedor_id:
        ativos = ativos.filter(pk=vendedor_id)
    total_valor = sum(item["valor"] for item in ranking)
    total_qtd = sum(item["quantidade"] for item in ranking)
    return {
        "indicadores": {
            "vendedores_ativos": indicador(ativos.count(), tipo="quantidade"),
            "total_vendido": indicador(total_valor, tipo="dinheiro"),
            "quantidade_vendas": indicador(total_qtd, tipo="quantidade"),
            "meta": indisponivel("dinheiro"),
        },
        "ranking": [{**item, "comissao": item["comissao"] if ve_comissao else None} for item in ranking[:8]],
        "tabela": _paginar_linhas(
            linhas,
            pagina,
            tamanho,
            [
                ("vendedor", "Vendedor"),
                ("vendas", "Vendas"),
                ("valor", "Valor (R$)"),
                ("comissoes", "Comissões (R$)"),
                ("ticket", "Ticket médio (R$)"),
                ("media_vendas", "Média mensal de vendas (R$)"),
                ("media_comissoes", "Média mensal de comissões (R$)"),
                ("leads", "Leads"),
                ("conversao", "Conversão (%)"),
                ("meta", "Meta"),
            ],
        ),
        "periodo_rank": {"inicio": inicio.isoformat(), "fim": fim.isoformat()},
    }


def _prestadoras(ganhos, inicio, fim, prestadora_id, ve_comissao, pagina, tamanho):
    ranking = _ranking(ganhos, "empresa_prestadora_id", "empresa_prestadora__nome", "Sem prestadora")
    if prestadora_id:
        ranking = [item for item in ranking if item["id"] == prestadora_id]
    total = sum(item["valor"] for item in ranking) or 0
    relatorios = _relatorios(inicio, fim, None, prestadora_id)
    recebidas = {
        row["empresa_prestadora_id"]: row["valor"] or 0
        for row in _consulta_recebida(relatorios).values("empresa_prestadora_id").annotate(valor=Sum("valor_total_comissao"))
    }
    pendentes = {
        row["empresa_prestadora_id"]: row["valor"] or 0
        for row in relatorios.filter(status__in=STATUS_PENDENTE_RECEBIMENTO).values("empresa_prestadora_id").annotate(valor=Sum("valor_total_comissao"))
    }
    linhas = []
    for item in ranking:
        linhas.append({
            "prestadora": item["nome"],
            "vendas": item["valor"],
            "quantidade": item["quantidade"],
            "comissoes": item["comissao"] if ve_comissao else None,
            "participacao": taxa_percentual_decimal(item["valor"], total),
            "recebidas": float(recebidas.get(item["id"], 0)) if ve_comissao else None,
            "pendentes": float(pendentes.get(item["id"], 0)) if ve_comissao else None,
        })
    return {
        "indicadores": {
            "total_vendas": indicador(total, tipo="dinheiro"),
            "quantidade": indicador(sum(item["quantidade"] for item in ranking), tipo="quantidade"),
            "prestadoras": indicador(len(ranking), tipo="quantidade"),
            "total_comissoes": indicador(sum(item["comissao"] for item in ranking), tipo="dinheiro") if ve_comissao else indisponivel("dinheiro"),
            "recebidas": indicador(sum(recebidas.values()), tipo="dinheiro") if ve_comissao else indisponivel("dinheiro"),
            "pendentes": indicador(sum(pendentes.values()), tipo="dinheiro") if ve_comissao else indisponivel("dinheiro"),
        },
        "por_prestadora": [{**item, "comissao": item["comissao"] if ve_comissao else None} for item in ranking[:8]],
        "tabela": _paginar_linhas(
            linhas,
            pagina,
            tamanho,
            [
                ("prestadora", "Prestadora"),
                ("vendas", "Vendas (R$)"),
                ("quantidade", "Quantidade"),
                ("comissoes", "Comissões (R$)"),
                ("participacao", "Participação (%)"),
                ("recebidas", "Recebidas (R$)"),
                ("pendentes", "Pendentes (R$)"),
            ],
        ),
    }


def _notas(inicio, fim, prestadora_id, pagina, tamanho):
    base = RelatorioComissao.objects.filter(nfse_emitida_em__date__gte=inicio, nfse_emitida_em__date__lte=fim).exclude(nfse_numero="")
    if prestadora_id:
        base = base.filter(empresa_prestadora_id=prestadora_id)
    agg = base.aggregate(valor=Sum("valor_total_comissao"), qtd=Count("id"))
    meses = meses_considerados(inicio, fim)
    canceladas = RelatorioComissao.objects.filter(
        status="cancelado",
        updated_at__date__gte=inicio,
        updated_at__date__lte=fim,
    ).exclude(nfse_numero="")
    if prestadora_id:
        canceladas = canceladas.filter(empresa_prestadora_id=prestadora_id)
    pendentes = RelatorioComissao.objects.filter(
        status="pago",
        nfse_numero="",
        pago_em__date__gte=inicio,
        pago_em__date__lte=fim,
    )
    if prestadora_id:
        pendentes = pendentes.filter(empresa_prestadora_id=prestadora_id)
    por = [
        {
            "nome": row["empresa_prestadora__nome"] or "Sem prestadora",
            "quantidade": row["qtd"],
            "valor": float(row["valor"] or 0),
        }
        for row in base.values("empresa_prestadora__nome").annotate(qtd=Count("id"), valor=Sum("valor_total_comissao")).order_by("-valor")
    ]
    linhas = []
    consulta = base.select_related("empresa_prestadora", "vendedor").order_by("-nfse_emitida_em")
    for nota in consulta:
        linhas.append({
            "numero": nota.nfse_numero,
            "emissao": nota.nfse_emitida_em.date().isoformat() if nota.nfse_emitida_em else "",
            "prestadora": getattr(nota.empresa_prestadora, "nome", "") or "",
            "vendedor": getattr(nota.vendedor, "nome", "") or "",
            "valor": float(nota.valor_total_comissao or 0),
            "situacao": nota.get_status_display(),
        })
    return {
        "indicadores": {
            "quantidade": indicador(agg["qtd"] or 0, tipo="quantidade"),
            "valor_total": indicador(agg["valor"] or 0, tipo="dinheiro"),
            "media_mensal": indicador(media_mensal(agg["valor"] or 0, meses), tipo="dinheiro"),
            "canceladas": indicador(canceladas.count(), tipo="quantidade"),
            "pendencias": indicador(pendentes.count(), tipo="quantidade", rotulo="Pagas sem número de NFS-e"),
        },
        "por_prestadora": por[:8],
        "serie": _serie_notas(base, inicio, fim),
        "tabela": _paginar_linhas(
            linhas,
            pagina,
            tamanho,
            [
                ("numero", "Nº da NFS-e"),
                ("emissao", "Emissão"),
                ("prestadora", "Prestadora"),
                ("vendedor", "Vendedor"),
                ("valor", "Valor (R$)"),
                ("situacao", "Situação"),
            ],
        ),
    }


def _qualidade(oportunidades, inicio, fim, vendedor_id, pagina, tamanho, serie, recorte):
    criadas = oportunidades.filter(created_at__date__gte=inicio, created_at__date__lte=fim)
    abertas = criadas.filter(etapa__in=ETAPAS_ABERTAS)
    ganhas = oportunidades.filter(etapa="closed_won").filter(filtro_fechamento_no_periodo(inicio, fim))
    agora = timezone.now()
    com_proxima = ganhas.filter(atividades__concluido=False, atividades__data__gte=agora).distinct().count()
    sem_retorno = _contar_sem_retorno(abertas, agora)
    atividades = Atividade.objects.filter(data__date__gte=inicio, data__date__lte=fim)
    if vendedor_id:
        atividades = atividades.filter(
            Q(oportunidade__vendedor_id=vendedor_id) | Q(lead__vendedor_id=vendedor_id) | Q(criado_por_vendedor_id=vendedor_id)
        )
    total_acoes = atividades.count()
    feitas = atividades.filter(concluido=True).count()
    funil = _funil(oportunidades, inicio, fim)
    negociacoes = _filtrar_recorte(_negociacoes(criadas | ganhas, agora), recorte)
    return {
        "indicadores": {
            "carteira": indicador(criadas.values("lead_id").distinct().count(), tipo="quantidade"),
            "negociacao": indicador(criadas.filter(etapa="negotiation").count(), tipo="quantidade"),
            "propostas": indicador(criadas.filter(etapa="proposal").count(), tipo="quantidade"),
            "contratados": indicador(ganhas.count(), tipo="quantidade"),
            "acompanhamento": indicador(com_proxima, tipo="quantidade"),
            "sem_retorno": indicador(sem_retorno, tipo="quantidade", rotulo="Abertas sem atividade há mais de 30 dias"),
            "satisfacao": indisponivel("percentual"),
            "tempo_resposta": indisponivel("texto"),
            "cumprimento_acoes": indicador(taxa_percentual(feitas, total_acoes), tipo="percentual"),
        },
        "funil": funil,
        "serie_conversao": [
            {"rotulo": ponto["rotulo"], "conversao": ponto.get("conversao")}
            for ponto in serie
        ],
        "tabela": _paginar_linhas(
            negociacoes,
            pagina,
            tamanho,
            [
                ("cliente", "Cliente"),
                ("vendedor", "Vendedor"),
                ("etapa", "Etapa"),
                ("ultimo_contato", "Último contato"),
                ("proxima_acao", "Próxima ação"),
                ("telefone", "Telefone"),
            ],
        ),
    }


def _funil(oportunidades, inicio, fim):
    criadas = oportunidades.filter(created_at__date__gte=inicio, created_at__date__lte=fim)
    ganhas = oportunidades.filter(etapa="closed_won").filter(filtro_fechamento_no_periodo(inicio, fim)).count()
    blocos = [
        ("Leads com oportunidade no período", criadas.values("lead_id").distinct().count()),
        ("Em negociação", criadas.filter(etapa="negotiation").count()),
        ("Proposta enviada", criadas.filter(etapa="proposal").count()),
        ("Contratado", ganhas),
    ]
    topo = blocos[0][1]
    return [
        {"nome": nome, "quantidade": qtd, "percentual": taxa_percentual(qtd, topo)}
        for nome, qtd in blocos
    ]


def _contar_sem_retorno(abertas, agora) -> int:
    from django.db.models import Max

    ids = list(abertas.values_list("id", flat=True))
    if not ids:
        return 0
    ultimas = {
        row["oportunidade_id"]: row["ultima"]
        for row in (
            Atividade.objects.filter(oportunidade_id__in=ids, data__lte=agora)
            .values("oportunidade_id")
            .annotate(ultima=Max("data"))
        )
    }
    futuras = set(
        Atividade.objects.filter(oportunidade_id__in=ids, concluido=False, data__gte=agora)
        .values_list("oportunidade_id", flat=True)
    )
    sem = 0
    for opp_id in ids:
        if opp_id in futuras:
            continue
        ultima = ultimas.get(opp_id)
        if ultima is None or (agora - ultima).days > 30:
            sem += 1
    return sem


def _negociacoes(qs, agora):
    linhas = []
    consulta = qs.select_related("lead", "vendedor").prefetch_related("atividades").order_by("-updated_at")
    for opp in consulta:
        atividades = list(opp.atividades.all())
        passadas = [item for item in atividades if item.data <= agora]
        pendentes = [item for item in atividades if not item.concluido]
        futuras = [item for item in pendentes if item.data >= agora]
        vencidas = [item for item in pendentes if item.data < agora]
        ultima = max(passadas, key=lambda item: item.data) if passadas else None
        proxima = min(futuras, key=lambda item: item.data) if futuras else None
        if proxima is None and vencidas:
            proxima = min(vencidas, key=lambda item: item.data)
        sem_retorno = (
            opp.etapa in ETAPAS_ABERTAS
            and not futuras
            and (ultima is None or (agora - ultima.data).days > 30)
        )
        alerta = "sem_retorno" if sem_retorno else ("atrasada" if vencidas else "")
        grupo = "acompanhamento" if opp.etapa == "closed_won" and futuras else opp.etapa
        linhas.append({
            "id": opp.id,
            "cliente": getattr(opp.lead, "nome", "") or opp.titulo,
            "vendedor": getattr(opp.vendedor, "nome", "") or "",
            "etapa": ETAPA_ROTULO.get(opp.etapa, opp.etapa),
            "etapa_codigo": opp.etapa,
            "grupo": grupo,
            "alerta": alerta,
            "ultimo_contato": ultima.data.date().isoformat() if ultima else "",
            "proxima_acao": proxima.titulo if proxima else "",
            "telefone": getattr(opp.lead, "telefone", "") or "",
        })
    return linhas


def _filtrar_recorte(linhas, recorte):
    if recorte in ("", "carteira"):
        return linhas
    if recorte == "negociacao":
        return [item for item in linhas if item.get("etapa_codigo") == "negotiation"]
    if recorte == "propostas":
        return [item for item in linhas if item.get("etapa_codigo") == "proposal"]
    if recorte == "contratados":
        return [item for item in linhas if item.get("etapa_codigo") == "closed_won"]
    if recorte == "acompanhamento":
        return [item for item in linhas if item.get("grupo") == "acompanhamento"]
    if recorte == "sem_retorno":
        return [item for item in linhas if item.get("alerta") == "sem_retorno"]
    if recorte == "atrasadas":
        return [item for item in linhas if item.get("alerta") == "atrasada"]
    return linhas


def _ranking(qs, id_campo, nome_campo, vazio):
    linhas = []
    for row in qs.values(id_campo, nome_campo).annotate(valor=Sum("valor"), qtd=Count("id"), comissao=Sum("valor_comissao")).order_by("-valor"):
        valor = float(row["valor"] or 0)
        qtd = int(row["qtd"] or 0)
        linhas.append({
            "id": row[id_campo],
            "nome": row[nome_campo] or vazio,
            "valor": round(valor, 2),
            "quantidade": qtd,
            "comissao": round(float(row["comissao"] or 0), 2),
            "ticket": ticket_medio(valor, qtd),
        })
    return linhas


def _ranking_comissao(qs, id_campo, nome_campo, vazio):
    return _ranking(qs, id_campo, nome_campo, vazio)


def _serie_comissao(ganhos, inicio, fim):
    agrupamento = "mes" if (fim - inicio).days > 31 else "dia"
    por_chave: dict[str, float] = {}
    for row in ganhos.values("valor_comissao", "data_fechamento_ganho", "data_fechamento", "created_at"):
        dia = _dia_fechamento_ganho(row)
        if not dia:
            continue
        chave, _rotulo = _chave_periodo(dia, agrupamento)
        por_chave[chave] = por_chave.get(chave, 0) + float(row.get("valor_comissao") or 0)
    return [
        {"data": chave, "rotulo": rotulo, "comissao": round(por_chave.get(chave, 0), 2)}
        for chave, rotulo in _buckets_serie(inicio, fim, agrupamento)
    ]


def _serie_notas(qs, inicio, fim):
    por_chave: dict[str, dict] = {}
    for row in qs.values("nfse_emitida_em", "valor_total_comissao"):
        quando = row["nfse_emitida_em"]
        if not quando:
            continue
        chave, _rotulo = _chave_periodo(quando.date().isoformat(), "mes")
        bucket = por_chave.setdefault(chave, {"quantidade": 0, "valor": 0.0})
        bucket["quantidade"] += 1
        bucket["valor"] += float(row["valor_total_comissao"] or 0)
    return [
        {
            "data": chave,
            "rotulo": rotulo,
            "quantidade": por_chave.get(chave, {}).get("quantidade", 0),
            "valor": round(por_chave.get(chave, {}).get("valor", 0), 2),
        }
        for chave, rotulo in _buckets_serie(inicio, fim, "mes")
    ]


def _melhor_mes(serie, campo):
    candidatos = [ponto for ponto in serie if (ponto.get(campo) or 0) > 0]
    if not candidatos:
        return None
    melhor = max(candidatos, key=lambda ponto: ponto.get(campo) or 0)
    return {"rotulo": melhor.get("rotulo") or melhor.get("data"), "valor": melhor.get(campo)}


def _melhor_ponto(serie, campo):
    candidatos = [ponto for ponto in serie if (ponto.get(campo) or 0) > 0]
    if not candidatos:
        return None
    melhor = max(candidatos, key=lambda ponto: ponto.get(campo) or 0)
    return {"rotulo": melhor.get("rotulo"), campo: melhor.get(campo)}


def _relatorios(inicio, fim, vendedor_id, prestadora_id):
    qs = RelatorioComissao.objects.filter(periodo_inicio__lte=fim, periodo_fim__gte=inicio)
    if vendedor_id:
        qs = qs.filter(vendedor_id=vendedor_id)
    if prestadora_id:
        qs = qs.filter(empresa_prestadora_id=prestadora_id)
    return qs


def _consulta_recebida(qs):
    return qs.filter(
        Q(status__in=("pago", "concluido")) | Q(status="nfse_emitida", pago_em__isnull=False)
    )


def _soma_relatorio(qs, status):
    consulta = _consulta_recebida(qs) if "nfse_emitida" in status else qs.filter(status__in=status)
    return consulta.aggregate(valor=Sum("valor_total_comissao"))["valor"] or 0


def _por_comissao(linhas):
    return sorted(linhas, key=lambda item: item["comissao"], reverse=True)[:8]


def taxa_percentual_decimal(parte, todo):
    todo_n = float(todo or 0)
    if todo_n <= 0:
        return None
    return round(float(parte or 0) / todo_n * 100, 1)


def _paginar_vendas(qs, pagina, tamanho):
    total = qs.count()
    inicio = (pagina - 1) * tamanho
    fatia = qs.select_related("lead", "vendedor", "empresa_prestadora").prefetch_related("itens__produto_servico").order_by("-data_fechamento_ganho", "-id")[inicio:inicio + tamanho]
    linhas = []
    for opp in fatia:
        nomes = [item.produto_servico.nome for item in opp.itens.all() if item.produto_servico_id]
        quando = opp.data_fechamento_ganho or opp.data_fechamento or (opp.created_at.date() if opp.created_at else None)
        linhas.append({
            "id": opp.id,
            "data": quando.isoformat() if quando else "",
            "cliente": getattr(opp.lead, "nome", "") or opp.titulo,
            "prestadora": getattr(opp.empresa_prestadora, "nome", "") or "",
            "vendedor": getattr(opp.vendedor, "nome", "") or "",
            "produto": ", ".join(nomes),
            "valor": float(opp.valor or 0),
            "situacao": ETAPA_ROTULO.get(opp.etapa, opp.etapa),
        })
    return _envelope(linhas, total, pagina, tamanho, [
        ("data", "Data"),
        ("cliente", "Cliente"),
        ("prestadora", "Prestadora"),
        ("vendedor", "Vendedor"),
        ("produto", "Produto ou serviço"),
        ("valor", "Valor (R$)"),
        ("situacao", "Situação"),
    ])


def _paginar_relatorios(qs, pagina, tamanho):
    total = qs.count()
    inicio = (pagina - 1) * tamanho
    fatia = qs.select_related("empresa_prestadora", "vendedor").order_by("-created_at")[inicio:inicio + tamanho]
    linhas = []
    for rel in fatia:
        linhas.append({
            "id": rel.id,
            "numero": rel.numero,
            "prestadora": getattr(rel.empresa_prestadora, "nome", "") or "",
            "vendedor": getattr(rel.vendedor, "nome", "") or "",
            "periodo": rel.periodo_descricao,
            "vendas": float(rel.valor_total_vendas or 0),
            "comissao": float(rel.valor_total_comissao or 0),
            "situacao": rel.get_status_display(),
        })
    return _envelope(linhas, total, pagina, tamanho, [
        ("numero", "Número"),
        ("prestadora", "Prestadora"),
        ("vendedor", "Vendedor"),
        ("periodo", "Período"),
        ("vendas", "Vendas (R$)"),
        ("comissao", "Comissão (R$)"),
        ("situacao", "Situação"),
    ])


def _paginar_linhas(linhas, pagina, tamanho, colunas):
    total = len(linhas)
    inicio = (pagina - 1) * tamanho
    return _envelope(linhas[inicio:inicio + tamanho], total, pagina, tamanho, colunas)


def _tabela_vazia():
    return _envelope([], 0, 1, PAGINA_TAMANHO, [])


def _envelope(linhas, total, pagina, tamanho, colunas):
    paginas = max(1, (total + tamanho - 1) // tamanho) if tamanho else 1
    return {
        "colunas": [{"chave": chave, "titulo": titulo} for chave, titulo in colunas],
        "linhas": linhas,
        "total": total,
        "pagina": pagina,
        "paginas": paginas,
    }
