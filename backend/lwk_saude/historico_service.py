"""Detalhe de um alerta: dados da ocorrência, envios por contato e canal e linha do tempo.

Sem inventar: o que não foi gravado (alertas antigos) volta como None e a tela mostra "Não registrado".
Os limites vêm da foto gravada no alerta (contexto), nunca dos limites atuais da pessoa.
Relógio do aparelho adiantado (etapa "depois" com horário antes da anterior): a duração vira None
e a linha do tempo marca a inconsistência, sem tempo negativo.
"""
from django.utils.dateparse import parse_datetime

from .entrega_service import rotulo_estado
from .models import NOME_ALERTA, AlertaEnviado

NOMES_LIMITE = {
    "fc_maxima": ("FC máxima", "bpm"),
    "fc_minima": ("FC mínima", "bpm"),
    "spo2_minima": ("SpO2 mínima", "%"),
    "pa_sistolica_max": ("Sistólica máxima", "mmHg"),
    "pa_sistolica_min": ("Sistólica mínima", "mmHg"),
    "pa_diastolica_max": ("Diastólica máxima", "mmHg"),
    "pa_diastolica_min": ("Diastólica mínima", "mmHg"),
    "bateria_minima": ("Bateria mínima", "%"),
    "sem_medicao_horas": ("Aviso sem medições após", "h"),
}
# Limites que importam para cada tipo de alerta.
LIMITES_DO_TIPO = {
    "fc_alta": ("fc_maxima",),
    "fc_baixa": ("fc_minima",),
    "spo2_baixa": ("spo2_minima",),
    "pa_alta": ("pa_sistolica_max", "pa_diastolica_max"),
    "pa_baixa": ("pa_sistolica_min", "pa_diastolica_min"),
    "bateria_relogio": ("bateria_minima",),
    "bateria_celular": ("bateria_minima",),
    "bateria_ok": ("bateria_minima",),
    "sem_medicao": ("sem_medicao_horas",),
    "medicao_ok": ("sem_medicao_horas",),
}


def _iso(v):
    return v.isoformat() if v else None


def _dt(v):
    return parse_datetime(v) if isinstance(v, str) else v


def _segundos(a, b):
    """b - a em segundos; None se faltar um lado ou ficar negativo (relógio do aparelho fora de hora)."""
    a, b = _dt(a), _dt(b)
    if not a or not b:
        return None
    s = (b - a).total_seconds()
    return round(s, 1) if s >= 0 else None


def _limites(alerta: AlertaEnviado) -> list[dict] | None:
    gravados = (alerta.contexto or {}).get("limites")
    if not gravados:
        return None  # alerta antigo: não registrado
    chaves = LIMITES_DO_TIPO.get(alerta.tipo, ())
    saida = []
    for c in chaves:
        nome, unidade = NOMES_LIMITE[c]
        v = gravados.get(c)
        saida.append({"nome": nome, "valor": f"{v:g} {unidade}" if isinstance(v, (int, float)) else None})
    return saida


def _ocorrencia(alerta: AlertaEnviado) -> dict | None:
    o = alerta.ocorrencia
    if o is None:
        return None
    saida = {
        "tipo": o.tipo,
        "aberta_em": _iso(o.aberta_em),
        "referencia_em": _iso(o.referencia_em),
        "encerrada_em": _iso(o.encerrada_em),
        "situacao": "resolvida" if o.encerrada_em else ("ativa" if o.tipo == "sem_medicao" else "registrada"),
        "encerrada_por": None,
    }
    m = o.encerrada_por
    if m is not None:
        saida["encerrada_por"] = {"valor": f"{m.valor:g} bpm", "momento": _iso(m.momento), "recebido_em": _iso(m.recebido_em), "origem": m.origem}
    if o.tipo == "queda":
        saida["atraso_s"] = o.dados.get("atraso_s")
        saida["localizacao_enviada"] = bool(o.dados.get("local_enviado"))
    return saida


def _envio(e) -> dict:
    tentativas = [h for h in e.historico if "ok" in h]
    eventos = [h for h in e.historico if h.get("origem") == "webhook"]
    primeira = tentativas[0] if tentativas else None
    ultima = tentativas[-1] if tentativas else None
    return {
        "id": e.id,
        "contato": e.contato_nome,
        "contato_id": e.contato_id,
        "canal": e.canal,
        "destino": e.destino,
        "estado": e.estado,
        "estado_nome": rotulo_estado(e),
        "tentativas": e.tentativas,
        "primeira_tentativa_em": (primeira or {}).get("inicio") or (primeira or {}).get("em"),
        # Início real da tentativa (só existe a partir da Etapa B); sem ele, tempo de aceitação não é medido.
        "inicio_primeira": (primeira or {}).get("inicio"),
        "ultima_tentativa_em": (ultima or {}).get("em"),
        "proxima_tentativa_em": _iso(e.proxima_tentativa_em) if e.estado == "aguardando" else None,
        "provedor_id": e.provedor_id or None,
        "erro": e.erro or None,
        "criado_em": _iso(e.criado_em),
        "enviado_em": _iso(e.enviado_em),
        "entregue_em": _iso(e.entregue_em),
        "lido_em": _iso(e.lido_em),
        "historico": e.historico,
        "eventos_provedor": eventos,
        "sequencia": e.sequencia,
        "reenvio_por": e.reenvio_por or None,
        "motivo_reenvio": e.motivo_reenvio or None,
        "mensagem": e.mensagem or None,
    }


def _linha_do_tempo(alerta: AlertaEnviado, envios: list[dict]) -> tuple[list[dict], bool]:
    """Etapas em ordem de processamento. Devolve (etapas, inconsistente)."""
    e_queda = alerta.tipo.startswith("queda")
    etapas = [
        ("Ocorrência detectada pelo dispositivo" if e_queda else "Medição / referência", alerta.medido_em),
        ("Enviado pelo dispositivo", alerta.enviado_aparelho_em),
        ("Recebido pelo servidor", alerta.recebido_em),
        ("Alerta gerado", alerta.criado_em),
    ]
    saida = []
    anterior = None
    inconsistente = False
    for nome, quando in etapas:
        if not quando:
            saida.append({"etapa": nome, "em": None})
            continue
        if anterior and quando < anterior:
            inconsistente = True
        saida.append({"etapa": nome, "em": _iso(quando), "fora_de_ordem": bool(anterior and quando < anterior)})
        anterior = max(anterior, quando) if anterior else quando
    for e in envios:
        canal = "WhatsApp" if e["canal"] == "whatsapp" else "E-mail"
        for nome, quando in (
            ("Na fila", e["criado_em"]),
            ("Primeira tentativa", e["primeira_tentativa_em"]),
            ("Aceito pelo provedor", e["enviado_em"]),
            ("Entregue", e["entregue_em"]),
            ("Lido", e["lido_em"]),
        ):
            if quando:
                saida.append({"etapa": f"{nome} · {e['contato']} · {canal}", "em": quando})
    return saida, inconsistente


def _tempos(alerta: AlertaEnviado, envios: list[dict]) -> dict:
    """Tempo de cada etapa, em segundos (None quando não dá para medir)."""
    whatsapp = [e for e in envios if e["canal"] == "whatsapp"]

    def primeiro(campo, lista=envios):
        valores = sorted(_dt(e[campo]) for e in lista if e.get(campo))
        return valores[0] if valores else None

    entregue = primeiro("entregue_em", whatsapp)
    return {
        "ocorrencia_ate_servidor": _segundos(alerta.medido_em, alerta.recebido_em),
        "aparelho_ate_servidor": _segundos(alerta.enviado_aparelho_em, alerta.recebido_em),
        "processamento": _segundos(alerta.recebido_em, alerta.criado_em),
        "espera_na_fila": _segundos(alerta.criado_em, primeiro("inicio_primeira")),
        "aceitacao_provedor": _segundos(primeiro("inicio_primeira"), primeiro("enviado_em")),
        "ate_entrega": _segundos(primeiro("enviado_em", whatsapp), entregue),
        "ate_leitura": _segundos(entregue, primeiro("lido_em", whatsapp)),
        "total_ate_entrega": _segundos(alerta.medido_em, entregue),
    }


def detalhe_alerta(alerta: AlertaEnviado) -> dict:
    from .confirmacao_service import confirmacoes_do_alerta
    from .views import _categoria

    envios = [_envio(e) for e in alerta.notificacoes.select_related("contato").order_by("contato_nome", "canal")]
    ctx = alerta.contexto or {}
    linha, inconsistente = _linha_do_tempo(alerta, envios)
    return {
        "id": alerta.id,
        "tipo": alerta.tipo,
        "tipo_nome": NOME_ALERTA.get(alerta.tipo, alerta.tipo),
        "categoria": _categoria(alerta.tipo),
        "teste": bool(ctx.get("teste")),
        "pessoa_id": alerta.pessoa_id,
        "pessoa": alerta.pessoa.nome,
        "valor": alerta.valor or None,
        "dispositivo": ctx.get("dispositivo") or None,
        "limites": _limites(alerta),
        "medido_em": _iso(alerta.medido_em),
        "enviado_aparelho_em": _iso(alerta.enviado_aparelho_em),
        "recebido_em": _iso(alerta.recebido_em),
        "criado_em": _iso(alerta.criado_em),
        "ocorrencia": _ocorrencia(alerta),
        "localizacao": ctx.get("localizacao") or None,
        "mensagem": alerta.mensagem,
        "mensagem_html": alerta.mensagem_html or None,
        # Alertas de antes da Etapa A não têm tarefas: mostra o resumo antigo.
        "envios": envios,
        "envios_antigos": alerta.envios if not envios else [],
        "linha_do_tempo": linha,
        "horario_inconsistente": inconsistente,
        "tempos": _tempos(alerta, envios),
        "confirmacoes": confirmacoes_do_alerta(alerta),
        "pode_reenviar": [
            {"contato_id": d.contato_id, "nome": d.contato.nome, "whatsapp": bool(d.por_whatsapp and d.contato.whatsapp), "email": bool(d.por_email and d.contato.email)}
            for d in alerta.pessoa.destinos.select_related("contato").filter(contato__ativo=True).order_by("ordem")
        ],
    }
