"""Leitura do painel de relatórios. Não grava venda, comissão nem nota."""
from __future__ import annotations

from datetime import date

from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import Atividade, Lead, Oportunidade, Vendedor
from .models_relatorio_comissao import RelatorioComissao
from .periodo import calcular_intervalo_datas, filtro_fechamento_no_periodo
from .relatorios_painel_calc import (
    agrupamento_da_serie,
    classificar_retorno,
    crescimento_percentual,
    formatar_telefone,
    indicador,
    indisponivel,
    media_mensal,
    meses_considerados,
    periodo_equivalente,
    periodo_incompleto,
    repartir_comissoes,
    separar_adesao_mensal,
    rotulo_do_ponto,
    taxa_percentual,
    texto_conversao,
    texto_intervalos,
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
    "proposal": "Proposta em aberto",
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
    anterior_inicio, anterior_fim, modo_comparacao = periodo_equivalente(inicio, fim)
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
            "anterior_inicio": anterior_inicio.isoformat(),
            "anterior_fim": anterior_fim.isoformat(),
            "comparacao": texto_intervalos(inicio, fim, anterior_inicio, anterior_fim, modo_comparacao),
        },
        "agrupamento": agrupamento_da_serie(inicio, fim, periodo),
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
            atual, anterior, leads, serie, meses, comissao_visivel, vendedor_id, ganhos, inicio, fim, periodo,
            contexto["periodo"]["comparacao"],
        ))
    elif aba == "graficos":
        contexto.update(_graficos(oportunidades, ganhos, ganhos_anteriores, serie, inicio, fim, comissao_visivel, periodo))
    elif aba == "vendas":
        contexto.update(_vendas(
            atual, anterior, serie, ganhos, meses, pagina, tamanho, situacao, oportunidades, inicio, fim,
            contexto["agrupamento"], contexto["periodo"]["comparacao"],
        ))
    elif aba == "comissoes":
        contexto.update(_comissoes(
            atual, ganhos, inicio, fim, vendedor_id, prestadora_id, meses, comissao_visivel, pagina, tamanho,
            contexto["agrupamento"], periodo,
        ))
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
    agrupamento = agrupamento_da_serie(inicio, fim, periodo)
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


def _visao(atual, anterior, leads, serie, meses, ve_comissao, vendedor_id, ganhos, inicio, fim, periodo, texto_crescimento):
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
            "crescimento_vendas": indicador(
                crescimento_percentual(atual["valor"], anterior["valor"]),
                tipo="percentual",
                rotulo=texto_crescimento,
            ),
        },
        "serie": _serie_com_ticket(serie),
        "serie_comissao": _serie_comissao(ganhos, inicio, fim, periodo) if ve_comissao else [],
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


def _graficos(oportunidades, ganhos, ganhos_anteriores, serie, inicio, fim, ve_comissao, periodo):
    por_vendedor = _ranking(ganhos, "vendedor_id", "vendedor__nome", "Sem vendedor")
    por_prestadora = _ranking(ganhos, "empresa_prestadora_id", "empresa_prestadora__nome", "Sem prestadora")
    funil, movimentacao = _funil(oportunidades, inicio, fim)
    comissao_serie = _serie_comissao(ganhos, inicio, fim, periodo) if ve_comissao else []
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
        "movimentacao": movimentacao,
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


def _vendas(atual, anterior, serie, ganhos, meses, pagina, tamanho, situacao, oportunidades, inicio, fim, agrupamento, texto_crescimento):
    melhor = _melhor_ponto(serie, "vendas", agrupamento)
    lista = _lista_situacao(oportunidades, ganhos, situacao, inicio, fim)
    return {
        "indicadores": {
            "total_vendido": indicador(atual["valor"], tipo="dinheiro"),
            "quantidade_vendas": indicador(atual["qtd"], tipo="quantidade"),
            "media_mensal_vendas": indicador(media_mensal(atual["valor"], meses), tipo="dinheiro"),
            "ticket_medio": indicador(ticket_medio(atual["valor"], atual["qtd"]), tipo="dinheiro"),
            "melhor_mes": indicador(melhor["vendas"] if melhor else None, tipo="dinheiro", rotulo=melhor["rotulo"] if melhor else None),
            "crescimento": indicador(
                crescimento_percentual(atual["valor"], anterior["valor"]),
                tipo="percentual",
                rotulo=texto_crescimento,
            ),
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


def _comissoes(atual, ganhos, inicio, fim, vendedor_id, prestadora_id, meses, ve_comissao, pagina, tamanho, agrupamento, periodo):
    if not ve_comissao:
        return {
            "indicadores": {chave: indisponivel("dinheiro") for chave in (
                "calculadas", "media_mensal", "aguardando_relatorio", "aguardando_aprovacao",
                "aguardando_pagamento", "recebidas", "melhor_mes",
            )},
            "serie_comissao": [],
            "tabela": _tabela_vazia(),
        }
    relatorios = _relatorios(inicio, fim, vendedor_id, prestadora_id)
    serie = _serie_comissao(ganhos, inicio, fim, periodo)
    melhor = _melhor_ponto(serie, "comissao", agrupamento)
    partes = _partes_comissao(ganhos, relatorios)
    return {
        "indicadores": {
            "calculadas": indicador(atual["comissao"], tipo="dinheiro", rotulo="Soma das vendas ganhas no período"),
            "media_mensal": indicador(media_mensal(atual["comissao"], meses), tipo="dinheiro"),
            "aguardando_relatorio": indicador(partes["geracao"], tipo="dinheiro", rotulo="Ainda sem relatório ativo"),
            "aguardando_aprovacao": indicador(partes["aprovacao"], tipo="dinheiro", rotulo="Relatório aguardando a empresa"),
            "aguardando_pagamento": indicador(partes["pagamento"], tipo="dinheiro", rotulo="Aprovado ou com boleto, sem pagamento"),
            "recebidas": indicador(partes["recebida"], tipo="dinheiro", rotulo="Pagamento registrado. NFS-e sem pagamento não entra"),
            "melhor_mes": indicador(melhor["comissao"] if melhor else None, tipo="dinheiro", rotulo=melhor["rotulo"] if melhor else None),
        },
        "serie_comissao": serie,
        "por_vendedor": _por_comissao(_ranking_comissao(ganhos, "vendedor_id", "vendedor__nome", "Sem vendedor")),
        "por_prestadora": _por_comissao(_ranking_comissao(ganhos, "empresa_prestadora_id", "empresa_prestadora__nome", "Sem prestadora")),
        "distribuicao": [
            {"nome": "Aguardando relatório", "valor": partes["geracao"]},
            {"nome": "Aguardando aprovação", "valor": partes["aprovacao"]},
            {"nome": "Aguardando pagamento", "valor": partes["pagamento"]},
            {"nome": "Recebidas", "valor": partes["recebida"]},
        ],
        "tabela": _paginar_relatorios(relatorios, pagina, tamanho),
    }


def _coberturas_comissao(relatorios):
    coberturas = []
    for relatorio in relatorios.exclude(status="cancelado"):
        ids = [
            item.get("id")
            for item in (relatorio.dados_oportunidades or [])
            if isinstance(item, dict) and item.get("id") is not None
        ]
        coberturas.append({
            "status": relatorio.status,
            "pago": relatorio.pago_em is not None,
            "ids": ids,
        })
    return coberturas


def _partes_comissao(ganhos, relatorios):
    por_id = {
        row["id"]: float(row["valor_comissao"] or 0)
        for row in ganhos.values("id", "valor_comissao")
    }
    return repartir_comissoes(por_id, _coberturas_comissao(relatorios))


def _partes_por_prestadora(ganhos, relatorios):
    coberturas = _coberturas_comissao(relatorios)
    grupos: dict = {}
    for row in ganhos.values("id", "valor_comissao", "empresa_prestadora_id"):
        grupos.setdefault(row["empresa_prestadora_id"], {})[row["id"]] = float(row["valor_comissao"] or 0)
    return {chave: repartir_comissoes(por_id, coberturas) for chave, por_id in grupos.items()}


def _linha_vendedor(nome, vendas, valor, comissao, ticket, meses, qtd_leads, convertidos, ve_comissao):
    return {
        "vendedor": nome,
        "vendas": vendas,
        "valor": valor,
        "comissoes": comissao if ve_comissao else None,
        "ticket": ticket,
        "media_vendas": media_mensal(valor, meses),
        "media_comissoes": media_mensal(comissao, meses) if ve_comissao else None,
        "leads": qtd_leads,
        "leads_convertidos": convertidos,
        "conversao": texto_conversao(convertidos, qtd_leads),
        "meta": None,
        "atingimento": None,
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
    ids_com_venda = set()
    for item in ranking:
        ids_com_venda.add(item["id"])
        qtd_leads = int(leads_por.get(item["id"], 0))
        linhas.append(_linha_vendedor(
            item["nome"], item["quantidade"], item["valor"], item["comissao"], item["ticket"],
            meses, qtd_leads, int(convertidos_por.get(item["id"], 0)), ve_comissao,
        ))
    faltantes = [vid for vid in leads_por if vid not in ids_com_venda]
    nomes = {
        vid: nome
        for vid, nome in Vendedor.objects.filter(pk__in=[vid for vid in faltantes if vid]).values_list("id", "nome")
    }
    for vid in faltantes:
        linhas.append(_linha_vendedor(
            nomes.get(vid) or "Sem vendedor", 0, 0, 0, None,
            meses, int(leads_por.get(vid, 0)), int(convertidos_por.get(vid, 0)), ve_comissao,
        ))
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
                ("leads", "Leads criados"),
                ("conversao", "Conversão (leads com venda / leads)"),
                ("meta", "Meta"),
            ],
        ),
        "periodo_rank": {"inicio": inicio.isoformat(), "fim": fim.isoformat()},
    }


def _adesao_e_mensal(ganhos) -> dict:
    from django.db.models import DecimalField, ExpressionWrapper, F

    from .models import OportunidadeItem

    subtotal = ExpressionWrapper(
        F("quantidade") * F("preco_unitario"),
        output_field=DecimalField(max_digits=14, decimal_places=2),
    )
    consulta = (
        OportunidadeItem.objects.filter(oportunidade_id__in=ganhos.values("id"))
        .values("oportunidade__empresa_prestadora_id", "produto_servico__recorrencia")
        .annotate(total=Sum(subtotal))
    )
    return separar_adesao_mensal(
        (row["oportunidade__empresa_prestadora_id"], row["produto_servico__recorrencia"], row["total"])
        for row in consulta
    )


def _prestadoras(ganhos, inicio, fim, prestadora_id, ve_comissao, pagina, tamanho):
    ranking = _ranking(ganhos, "empresa_prestadora_id", "empresa_prestadora__nome", "Sem prestadora")
    if prestadora_id:
        ranking = [item for item in ranking if item["id"] == prestadora_id]
    partes_valor = _adesao_e_mensal(ganhos)
    total = sum(item["valor"] for item in ranking) or 0
    relatorios = _relatorios(inicio, fim, None, prestadora_id)
    partes = _partes_por_prestadora(ganhos, relatorios) if ve_comissao else {}
    vazio = {"geracao": 0.0, "aprovacao": 0.0, "pagamento": 0.0, "recebida": 0.0}
    linhas = []
    for item in ranking:
        etapa = partes.get(item["id"], vazio)
        valores = partes_valor.get(item["id"], {
            "adesao": 0.0, "mensal": 0.0, "trimestral": 0.0, "semestral": 0.0, "anual": 0.0,
        })
        linhas.append({
            "prestadora": item["nome"],
            "vendas": item["valor"],
            "adesao": valores["adesao"],
            "valor_mensal": valores["mensal"],
            "valor_trimestral": valores["trimestral"],
            "valor_semestral": valores["semestral"],
            "valor_anual": valores["anual"],
            "quantidade": item["quantidade"],
            "calculadas": item["comissao"] if ve_comissao else None,
            "aguardando_relatorio": etapa["geracao"] if ve_comissao else None,
            "aguardando_aprovacao": etapa["aprovacao"] if ve_comissao else None,
            "aguardando_pagamento": etapa["pagamento"] if ve_comissao else None,
            "recebidas": etapa["recebida"] if ve_comissao else None,
        })
    def _soma_etapa(chave):
        return round(sum(item.get(chave, 0) for item in partes.values()), 2)

    return {
        "indicadores": {
            "total_vendas": indicador(total, tipo="dinheiro"),
            "adesao": indicador(round(sum(item["adesao"] for item in linhas), 2), tipo="dinheiro"),
            "valor_mensal": indicador(round(sum(item["valor_mensal"] for item in linhas), 2), tipo="dinheiro"),
            "valor_trimestral": indicador(round(sum(item["valor_trimestral"] for item in linhas), 2), tipo="dinheiro"),
            "valor_semestral": indicador(round(sum(item["valor_semestral"] for item in linhas), 2), tipo="dinheiro"),
            "valor_anual": indicador(round(sum(item["valor_anual"] for item in linhas), 2), tipo="dinheiro"),
            "quantidade": indicador(sum(item["quantidade"] for item in ranking), tipo="quantidade"),
            "prestadoras": indicador(len(ranking), tipo="quantidade"),
            "calculadas": indicador(sum(item["comissao"] for item in ranking), tipo="dinheiro") if ve_comissao else indisponivel("dinheiro"),
            "aguardando_relatorio": indicador(_soma_etapa("geracao"), tipo="dinheiro") if ve_comissao else indisponivel("dinheiro"),
            "aguardando_aprovacao": indicador(_soma_etapa("aprovacao"), tipo="dinheiro") if ve_comissao else indisponivel("dinheiro"),
            "aguardando_pagamento": indicador(_soma_etapa("pagamento"), tipo="dinheiro") if ve_comissao else indisponivel("dinheiro"),
            "recebidas": indicador(_soma_etapa("recebida"), tipo="dinheiro") if ve_comissao else indisponivel("dinheiro"),
        },
        "por_prestadora": [{**item, "comissao": item["comissao"] if ve_comissao else None} for item in ranking[:8]],
        "tabela": _paginar_linhas(
            linhas,
            pagina,
            tamanho,
            [
                ("prestadora", "Prestadora"),
                ("vendas", "Vendas (R$)"),
                ("adesao", "Adesão (R$)"),
                ("valor_mensal", "Valor mensal (R$)"),
                ("valor_trimestral", "Valor trimestral (R$)"),
                ("valor_semestral", "Valor semestral (R$)"),
                ("valor_anual", "Valor anual (R$)"),
                ("quantidade", "Quantidade"),
                ("calculadas", "Comissões calculadas (R$)"),
                ("aguardando_relatorio", "Aguardando relatório (R$)"),
                ("aguardando_aprovacao", "Aguardando aprovação (R$)"),
                ("aguardando_pagamento", "Aguardando pagamento (R$)"),
                ("recebidas", "Comissões recebidas (R$)"),
            ],
        ),
    }


def _notas(inicio, fim, prestadora_id, pagina, tamanho):
    """Lê as NFS-e emitidas da loja, o mesmo registro do PDF.

    O número no relatório de comissão fica vazio quando a nota foi emitida
    direto no provedor, então não serve como fonte desta aba.
    """
    from nfse_integration.models import NFSe

    from .models import Conta
    from .relatorios_nfse_pdf import _intervalo, agrupar_notas_por_empresa

    inicio_dt, fim_dt = _intervalo(inicio, fim)
    campos = (
        "id", "numero_nf", "data_emissao", "valor", "status",
        "tomador_nome", "tomador_cpf_cnpj",
    )
    emitidas = list(
        NFSe.objects.filter(status="emitida", data_emissao__gte=inicio_dt, data_emissao__lte=fim_dt)
        .only(*campos)
        .order_by("-data_emissao", "-id")
    )
    canceladas = list(
        NFSe.objects.filter(status="cancelada", data_emissao__gte=inicio_dt, data_emissao__lte=fim_dt)
        .only(*campos)
        .order_by("-data_emissao", "-id")
    )
    contas = list(Conta.objects.filter(tipo__in=["prestadora", "ambos"]))
    grupos = agrupar_notas_por_empresa(emitidas, contas, prestadora_id)
    grupos_canceladas = agrupar_notas_por_empresa(canceladas, contas, prestadora_id)
    selecionadas = [nota for grupo in grupos for nota in grupo["notas"]]
    historico = [nota for grupo in grupos_canceladas for nota in grupo["notas"]]
    qtd_canceladas = len(historico)
    nome_por_id = {
        nota.id: grupo["nome"]
        for grupo in (*grupos, *grupos_canceladas)
        for nota in grupo["notas"]
    }
    valor_total = sum(float(nota.valor or 0) for nota in selecionadas)
    meses = meses_considerados(inicio, fim)
    pendentes = RelatorioComissao.objects.filter(
        status="pago",
        nfse_numero="",
        pago_em__date__gte=inicio,
        pago_em__date__lte=fim,
    )
    if prestadora_id:
        pendentes = pendentes.filter(empresa_prestadora_id=prestadora_id)
    linhas = []
    for nota in sorted([*selecionadas, *historico], key=lambda item: item.data_emissao or inicio_dt, reverse=True):
        quando = timezone.localtime(nota.data_emissao).date() if nota.data_emissao else None
        linhas.append({
            "numero": nota.numero_nf,
            "emissao": quando.isoformat() if quando else "",
            "prestadora": nome_por_id.get(nota.id) or nota.tomador_nome or "",
            "valor": float(nota.valor or 0),
            "situacao": nota.get_status_display(),
        })
    por = sorted(
        (
            {"nome": grupo["nome"], "quantidade": len(grupo["notas"]), "valor": float(grupo["total"] or 0)}
            for grupo in grupos
            if grupo["notas"]
        ),
        key=lambda item: item["valor"],
        reverse=True,
    )
    return {
        "indicadores": {
            "quantidade": indicador(len(selecionadas), tipo="quantidade"),
            "valor_total": indicador(valor_total, tipo="dinheiro"),
            "media_mensal": indicador(media_mensal(valor_total, meses), tipo="dinheiro"),
            "canceladas": indicador(qtd_canceladas, tipo="quantidade"),
            "pendencias": indicador(pendentes.count(), tipo="quantidade", rotulo="Relatórios pagos sem número de NFS-e"),
        },
        "por_prestadora": por[:8],
        "serie": _serie_notas(selecionadas, inicio, fim),
        "tabela": _paginar_linhas(
            linhas,
            pagina,
            tamanho,
            [
                ("numero", "Nº da NFS-e"),
                ("emissao", "Emissão"),
                ("prestadora", "Prestadora"),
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
    funil, movimentacao = _funil(oportunidades, inicio, fim)
    ids_criadas = set(criadas.values_list("id", flat=True))
    ids_ganhas = set(ganhas.values_list("id", flat=True))
    brutas = _negociacoes(criadas | ganhas, agora, ids_criadas, ids_ganhas)
    negociacoes = _filtrar_recorte(brutas, recorte)
    acoes_atrasadas = sum(1 for item in brutas if item.get("atrasada"))
    return {
        "indicadores": {
            "carteira": indicador(
                criadas.values("lead_id").distinct().count(),
                tipo="quantidade",
                rotulo="Clientes distintos",
            ),
            "oportunidades": indicador(criadas.count(), tipo="quantidade", rotulo="Oportunidades criadas no período"),
            "negociacao": indicador(criadas.filter(etapa="negotiation").count(), tipo="quantidade"),
            "propostas": indicador(criadas.filter(etapa="proposal").count(), tipo="quantidade"),
            "contratados": indicador(ganhas.count(), tipo="quantidade", rotulo="Pela data de fechamento"),
            "acompanhamento": indicador(com_proxima, tipo="quantidade"),
            "sem_retorno": indicador(
                sem_retorno,
                tipo="quantidade",
                rotulo="Mais de 30 dias sem contato. Sem atividade, conta da criação",
            ),
            "acoes_atrasadas": indicador(
                acoes_atrasadas,
                tipo="quantidade",
                rotulo="Atividade pendente com prazo vencido",
            ),
            "satisfacao": indisponivel("percentual"),
            "tempo_resposta": indisponivel("texto"),
            "cumprimento_acoes": indicador(taxa_percentual(feitas, total_acoes), tipo="percentual"),
        },
        "funil": funil,
        "movimentacao": movimentacao,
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
    """Conversão usa só as oportunidades criadas no período.
    A movimentação pode usar a data de cada fato e não entra no percentual.
    """
    criadas = oportunidades.filter(created_at__date__gte=inicio, created_at__date__lte=fim)
    base = criadas.count()
    etapas = [
        ("Prospecção", criadas.filter(etapa="prospecting").count()),
        ("Qualificação", criadas.filter(etapa="qualification").count()),
        ("Propostas em aberto", criadas.filter(etapa="proposal").count()),
        ("Negociação", criadas.filter(etapa="negotiation").count()),
        ("Oportunidades ganhas", criadas.filter(etapa="closed_won").count()),
        ("Oportunidades perdidas", criadas.filter(etapa="closed_lost").count()),
    ]
    funil = [{
        "nome": "Oportunidades criadas",
        "quantidade": base,
        "percentual": 100.0 if base else None,
        "criterio": "Mesma coorte: data de criação no período",
    }]
    funil.extend(
        {
            "nome": nome,
            "quantidade": qtd,
            "percentual": taxa_percentual(qtd, base),
            "criterio": "Situação atual dessa coorte. Cada oportunidade entra em uma etapa só.",
        }
        for nome, qtd in etapas
    )
    perdidas = oportunidades.filter(
        etapa="closed_lost",
        data_fechamento_perdido__gte=inicio,
        data_fechamento_perdido__lte=fim,
    ).count()
    ganhas = oportunidades.filter(etapa="closed_won").filter(filtro_fechamento_no_periodo(inicio, fim)).count()
    movimentacao = [
        {"nome": "Criadas no período", "quantidade": base, "criterio": "Data de criação"},
        {"nome": "Propostas em aberto criadas no período", "quantidade": criadas.filter(etapa="proposal").count(), "criterio": "Não há data de envio da proposta"},
        {"nome": "Fechadas ganhas no período", "quantidade": ganhas, "criterio": "Data de fechamento"},
        {"nome": "Fechadas perdidas no período", "quantidade": perdidas, "criterio": "Data de perda"},
    ]
    return funil, movimentacao


def _contar_sem_retorno(abertas, agora) -> int:
    from django.db.models import Max

    linhas = list(abertas.values("id", "created_at"))
    ids = [row["id"] for row in linhas]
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
    for row in linhas:
        if row["id"] in futuras:
            continue
        ultima = ultimas.get(row["id"])
        dias_contato = (agora - ultima).days if ultima else None
        criada = row.get("created_at")
        dias_criacao = (agora - criada).days if criada else None
        if classificar_retorno(True, False, dias_contato, dias_criacao):
            sem += 1
    return sem


def _negociacoes(qs, agora, ids_criadas, ids_ganhas):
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
        dias = (agora - ultima.data).days if ultima else None
        dias_criacao = (agora - opp.created_at).days if opp.created_at else None
        criada = opp.id in ids_criadas
        ganha_periodo = opp.id in ids_ganhas
        sem_retorno = classificar_retorno(criada and opp.etapa in ETAPAS_ABERTAS, bool(futuras), dias, dias_criacao)
        atrasada = bool(vencidas)
        alerta = sem_retorno or ("atrasada" if atrasada else "")
        grupo = "acompanhamento" if ganha_periodo and futuras else opp.etapa
        linhas.append({
            "id": opp.id,
            "cliente": getattr(opp.lead, "nome", "") or opp.titulo,
            "vendedor": getattr(opp.vendedor, "nome", "") or "",
            "etapa": ETAPA_ROTULO.get(opp.etapa, opp.etapa),
            "etapa_codigo": opp.etapa,
            "grupo": grupo,
            "criada": criada,
            "ganha_periodo": ganha_periodo,
            "alerta": alerta,
            "atrasada": atrasada,
            "ultimo_contato": ultima.data.date().isoformat() if ultima else "",
            "proxima_acao": proxima.titulo if proxima else "",
            "telefone": formatar_telefone(getattr(opp.lead, "telefone", "") or ""),
        })
    return linhas


def _filtrar_recorte(linhas, recorte):
    if recorte in ("",):
        return linhas
    if recorte in ("carteira", "oportunidades"):
        return [item for item in linhas if item.get("criada")]
    if recorte == "negociacao":
        return [item for item in linhas if item.get("criada") and item.get("etapa_codigo") == "negotiation"]
    if recorte == "propostas":
        return [item for item in linhas if item.get("criada") and item.get("etapa_codigo") == "proposal"]
    if recorte == "contratados":
        return [item for item in linhas if item.get("ganha_periodo")]
    if recorte == "acompanhamento":
        return [item for item in linhas if item.get("grupo") == "acompanhamento"]
    if recorte == "sem_retorno":
        return [item for item in linhas if item.get("alerta") == "sem_retorno"]
    if recorte == "atrasadas" or recorte == "acoes_atrasadas":
        return [item for item in linhas if item.get("atrasada")]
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


def _serie_comissao(ganhos, inicio, fim, periodo):
    agrupamento = agrupamento_da_serie(inicio, fim, periodo)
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


def _serie_notas(notas, inicio, fim):
    por_chave: dict[str, dict] = {}
    for nota in notas:
        quando = getattr(nota, "data_emissao", None)
        if not quando:
            continue
        chave, _rotulo = _chave_periodo(timezone.localtime(quando).date().isoformat(), "mes")
        bucket = por_chave.setdefault(chave, {"quantidade": 0, "valor": 0.0})
        bucket["quantidade"] += 1
        bucket["valor"] += float(getattr(nota, "valor", 0) or 0)
    return [
        {
            "data": chave,
            "rotulo": rotulo,
            "quantidade": por_chave.get(chave, {}).get("quantidade", 0),
            "valor": round(por_chave.get(chave, {}).get("valor", 0), 2),
            "vendas": round(por_chave.get(chave, {}).get("valor", 0), 2),
        }
        for chave, rotulo in _buckets_serie(inicio, fim, "mes")
    ]


def _melhor_ponto(serie, campo, agrupamento):
    candidatos = [ponto for ponto in serie if (ponto.get(campo) or 0) > 0]
    if not candidatos:
        return None
    melhor = max(candidatos, key=lambda ponto: ponto.get(campo) or 0)
    chave = str(melhor.get("data") or "")
    return {"rotulo": rotulo_do_ponto(chave, agrupamento), "data": chave, campo: melhor.get(campo)}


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
