"""Estado do monitoramento pelo relógio, com o horário em que a situação começou.

Estados (um só por vez, nesta ordem de prioridade):
- sem_comunicacao: o relógio não fala com o servidor há mais de SEM_SINAL. Vale mesmo que ele estivesse
  carregando ou fora do pulso antes: um estado que depende do relógio nunca fica "para sempre".
- carregando: o relógio informou que está no carregador (informação recente). Não mede: monitoramento indisponível.
- fora_do_pulso: o sensor oficial de uso (TYPE_LOW_LATENCY_OFFBODY_DETECT) informou, recentemente, que não está no pulso.
- ativo: há medição de FC recente.
- sem_medicoes: o relógio comunica, mas a última medição é antiga e não há explicação (carregador / fora do pulso).
- desconhecido: sem dados suficientes. Nunca é apresentado como situação normal.

A hora de início (desde) de carregando e fora_do_pulso vem do próprio relógio; as demais, do último dado recebido.
Lembretes de transição ficam no cache: se o Redis for perdido, "desde" cai para o horário do último relato.
"""
from __future__ import annotations

from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import Dispositivo

SEM_SINAL = timedelta(hours=1)  # prazo dos alertas técnicos já existentes; não alterar automaticamente
RELATO_VALIDO = timedelta(minutes=20)  # sensor de uso, bateria, carregamento e diagnóstico
COMUNICACAO_ATUAL = timedelta(minutes=20)
COMUNICACAO_ATRASADA = timedelta(minutes=60)
MEDICAO_RECENTE = timedelta(minutes=15)
MEDICAO_ATRASO = timedelta(minutes=30)
MEDICAO_DESATUALIZADA = timedelta(minutes=60)

ROTULOS = {
    "ativo": "Monitoramento ativo",
    "carregando": "Relógio carregando (monitoramento indisponível)",
    "fora_do_pulso": "Relógio fora do pulso (monitoramento indisponível)",
    "sem_comunicacao": "Relógio sem comunicação",
    "sem_medicoes": "Relógio sem medições recentes",
    "desconhecido": "Estado desconhecido",
    "sem_relogio": "Sem relógio conectado",
}

CHAVE_NO_PULSO = "lwk_saude:no_pulso:{}"


def registrar_no_pulso(dispositivo_id: int, no_pulso, agora, efetivo=None, identificado=None) -> None:
    """Guarda o último relato do sensor de uso e desde quando o valor é o mesmo."""
    if not isinstance(no_pulso, bool):
        return
    try:
        anterior = cache.get(CHAVE_NO_PULSO.format(dispositivo_id)) or {}
        identificado_em = identificado or agora
        efetivo_em = efetivo or identificado_em
        anterior_efetivo = parse_datetime(anterior.get("efetivo_em") or "") if anterior.get("efetivo_em") else None
        if anterior_efetivo and hasattr(efetivo_em, "isoformat") and efetivo_em < anterior_efetivo:
            return
        desde = anterior.get("desde") if anterior.get("valor") is no_pulso else (
            efetivo_em.isoformat() if hasattr(efetivo_em, "isoformat") else agora.isoformat()
        )
        cache.set(
            CHAVE_NO_PULSO.format(dispositivo_id),
            {
                "valor": no_pulso,
                "em": identificado_em.isoformat() if hasattr(identificado_em, "isoformat") else agora.isoformat(),
                "desde": desde or agora.isoformat(),
                "efetivo_em": efetivo_em.isoformat() if hasattr(efetivo_em, "isoformat") else None,
                "recebido_em": agora.isoformat(),
                "atual": True,
            },
            3 * 24 * 3600,
        )
    except Exception:
        pass


def invalidar_pulso_atual(dispositivo_id: int) -> None:
    """Mudança de carga: o estado atual fica desconhecido até um relato novo. O último valor permanece."""
    try:
        atual = cache.get(CHAVE_NO_PULSO.format(dispositivo_id)) or {}
        if not atual:
            return
        atual["atual"] = False
        cache.set(CHAVE_NO_PULSO.format(dispositivo_id), atual, 3 * 24 * 3600)
    except Exception:
        pass


# --- Rota de comunicação e períodos sem conexão (relatados pelo próprio relógio) -----------------

CHAVE_REDE = "lwk_saude:rede:{}"
ROTAS = {
    "wifi": "Wi-Fi do relógio",
    "bluetooth": "Internet do celular (Bluetooth)",
    "celular": "Rede móvel do relógio",
    "outra": "Outra conexão",
    "sem_conexao": "Sem conexão",
}
MAX_INTERRUPCOES = 30
# Oscilação de segundos não explica atraso de minutos: só conta período sem conexão a partir disso.
INTERRUPCAO_MINIMA = timedelta(seconds=30)


def _iso(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


def registrar_rede(dispositivo_id: int, rota, sem_conexao_desde, agora) -> None:
    """Guarda a rota usada no envio e, se o relógio relatou que ficou sem internet, o período sem conexão.

    sem_conexao_desde: primeiro instante em que o relógio tentou enviar e não tinha rede (vem só no envio
    que deu certo depois da falha). O período vai de lá até este envio (reconexão).
    """
    if rota not in ROTAS and sem_conexao_desde is None:
        return
    try:
        chave = CHAVE_REDE.format(dispositivo_id)
        d = cache.get(chave) or {}
        if rota in ROTAS:
            d.update({"rota": rota, "em": agora.isoformat()})
        inicio = parse_datetime(sem_conexao_desde) if isinstance(sem_conexao_desde, str) else sem_conexao_desde
        if inicio and inicio <= agora:
            lista = [p for p in d.get("interrupcoes", []) if p.get("inicio") != inicio.isoformat()]
            lista.append({"inicio": inicio.isoformat(), "fim": agora.isoformat()})
            d["interrupcoes"] = lista[-MAX_INTERRUPCOES:]
        cache.set(chave, d, 7 * 24 * 3600)
    except Exception:
        pass


def rede_dispositivo(dispositivo_id: int) -> dict:
    try:
        return cache.get(CHAVE_REDE.format(dispositivo_id)) or {}
    except Exception:
        return {}


def _instante_atraso(valor):
    if isinstance(valor, str):
        return parse_datetime(valor)
    return valor


def motivo_atraso(pessoa, ocorrido_em, recebido_em, rede_no_evento=None, lido_app_em=None, enviado_aparelho_em=None) -> str:
    """Motivo do atraso só quando comprovado. Sem prova suficiente: causa indeterminada.

    Nunca afirma falta de internet, DNS ou falha de transmissão sem relato ou horário correspondente.
    """
    from .mensagem_service import hora_seg

    ocorrido_em = _instante_atraso(ocorrido_em)
    recebido_em = _instante_atraso(recebido_em)
    if not ocorrido_em or not recebido_em:
        return ""
    causas = []
    lido = _instante_atraso(lido_app_em)
    enviado = _instante_atraso(enviado_aparelho_em)
    if lido and (lido - ocorrido_em).total_seconds() >= 120:
        causas.append(f"entrega tardia pelo Health Services: o sistema do relógio entregou a medição ao aplicativo LWK Saúde só às {hora_seg(lido)}")
    if lido and enviado and (enviado - lido).total_seconds() >= 120:
        causas.append(f"espera na fila local: o aplicativo só transmitiu às {hora_seg(enviado)}")
    elif not lido and enviado and (enviado - ocorrido_em).total_seconds() >= 120:
        causas.append(f"espera na fila local: o aplicativo só transmitiu às {hora_seg(enviado)}")
    if rede_no_evento == "dns":
        causas.append("falha de DNS relatada pelo relógio")
    if rede_no_evento == "sem_conexao":
        causas.append("falha de conexão comprovada: o relógio estava sem conexão com a internet no momento da ocorrência e enviou ao reconectar")
    relogio = Dispositivo.objects.filter(pessoa=pessoa, tipo="relogio", revogado_em__isnull=True).order_by("-ultimo_contato_em").first()
    interrupcoes = []
    if relogio is not None:
        for p in rede_dispositivo(relogio.id).get("interrupcoes", []):
            ini, fim = parse_datetime(p.get("inicio") or ""), parse_datetime(p.get("fim") or "")
            if ini and fim and ini <= recebido_em and fim >= ocorrido_em and (fim - ini) >= INTERRUPCAO_MINIMA:
                interrupcoes.append((ini, fim))
    if len(interrupcoes) >= 2:
        causas.append("conectividade intermitente: o relógio relatou mais de um período sem conexão entre a medição e o recebimento")
    elif len(interrupcoes) == 1:
        ini, fim = interrupcoes[0]
        causas.append(f"falha de conexão comprovada: o relógio ficou sem conexão com a internet entre {hora_seg(ini)} e {hora_seg(fim)}")
    if enviado and (recebido_em - enviado).total_seconds() >= 120:
        causas.append(f"falha de transmissão: o servidor só recebeu a medição às {hora_seg(recebido_em)}, depois do envio às {hora_seg(enviado)}")
    atraso_total = (recebido_em - ocorrido_em).total_seconds()
    if not causas:
        return "causa indeterminada" if atraso_total >= 120 else ""
    if len(causas) > 1:
        return "causas múltiplas: " + "; ".join(causas)
    explicado = 0
    if lido:
        explicado += max(0, (lido - ocorrido_em).total_seconds())
    if lido and enviado:
        explicado += max(0, (enviado - lido).total_seconds())
    if enviado:
        explicado += max(0, (recebido_em - enviado).total_seconds())
    if interrupcoes or rede_no_evento in ("sem_conexao", "dns"):
        explicado = max(explicado, atraso_total)
    if atraso_total >= 120 and explicado + 30 < atraso_total:
        return "causa parcialmente identificada: " + causas[0]
    return causas[0]


CHAVE_ENERGIA = "lwk_saude:energia:{}"


def registrar_energia(dispositivo_id: int, economia, economia_desde, baixa_sistema, nivel, agora) -> None:
    """Economia de energia (PowerManager.isPowerSaveMode) e o percentual em que o sistema marcou bateria baixa
    (BatteryManager.EXTRA_BATTERY_LOW). Só o que o relógio informou; sem relato, nada é presumido."""
    try:
        chave = CHAVE_ENERGIA.format(dispositivo_id)
        d = cache.get(chave) or {}
        if isinstance(economia, bool):
            if economia and not d.get("economia"):
                d["economia_desde"] = economia_desde if isinstance(economia_desde, str) else agora.isoformat()
            if not economia:
                d.pop("economia_desde", None)
            d["economia"] = economia
            d["economia_em"] = agora.isoformat()
        if baixa_sistema is True and nivel is not None and not d.get("baixa_sistema_pct_atual"):
            # Primeiro relato da descarga com o aviso oficial de bateria baixa: guarda o percentual.
            d["baixa_sistema_pct_atual"] = nivel
            d["baixa_sistema_observado"] = [*(d.get("baixa_sistema_observado") or [])[-9:], {"pct": nivel, "em": agora.isoformat()}]
        elif baixa_sistema is False:
            d.pop("baixa_sistema_pct_atual", None)
        cache.set(chave, d, 30 * 24 * 3600)
    except Exception:
        pass


def energia_dispositivo(dispositivo_id: int) -> dict:
    try:
        return cache.get(CHAVE_ENERGIA.format(dispositivo_id)) or {}
    except Exception:
        return {}


def _no_pulso(dispositivo_id: int):
    try:
        d = cache.get(CHAVE_NO_PULSO.format(dispositivo_id)) or {}
    except Exception:
        return None
    if not d:
        return None
    return {
        "valor": d.get("valor"),
        "em": parse_datetime(d.get("em") or ""),
        "desde": parse_datetime(d.get("desde") or ""),
        "efetivo_em": parse_datetime(d.get("efetivo_em") or "") if d.get("efetivo_em") else None,
        "recebido_em": parse_datetime(d.get("recebido_em") or "") if d.get("recebido_em") else None,
        "atual": d.get("atual", True) is not False,
    }


def _energia_saida(dispositivo_id: int, agora) -> dict:
    e = energia_dispositivo(dispositivo_id)
    em = parse_datetime(e.get("economia_em") or "")
    if not isinstance(e.get("economia"), bool) or em is None:
        return {"economia": None}  # o relógio ainda não informou (app antigo)
    return {
        "economia": e["economia"],
        "economia_desde": e.get("economia_desde"),
        "economia_em": e.get("economia_em"),
        # Relato antigo: o painel mostra "informado às HH:MM", não como situação atual.
        "economia_atual": agora - em <= RELATO_VALIDO,
        "bateria_baixa_sistema_pct": [o["pct"] for o in e.get("baixa_sistema_observado") or []],
    }


def estado_relogio(pessoa, agora=None) -> dict:
    from .dispositivo_service import inicio_carregador
    from .resumo_service import _ultima_fc_do_app

    agora = agora or timezone.now()
    relogio = Dispositivo.objects.filter(pessoa=pessoa, tipo="relogio", revogado_em__isnull=True).order_by("-ultimo_contato_em").first()
    base = {"ultima_medicao_em": None, "ultimo_contato_em": None}

    def saida(estado, desde=None, **mais):
        return {
            "estado": estado, "rotulo": ROTULOS[estado], "desde": desde.isoformat() if desde else None,
            "monitoramento_disponivel": estado == "ativo", **{**base, **mais},
        }

    if relogio is None:
        return saida("sem_relogio")
    # Passos e a cópia do Samsung Health não provam que o app do relógio está medindo o pulso.
    ultima = _ultima_fc_do_app(pessoa)
    rede = rede_dispositivo(relogio.id)
    base = {
        "ultima_medicao_em": ultima.isoformat() if ultima else None,
        "ultimo_contato_em": relogio.ultimo_contato_em.isoformat() if relogio.ultimo_contato_em else None,
        # Diagnóstico: rota do último envio (Wi-Fi, celular via Bluetooth, rede móvel), quando o relógio informa.
        "rota": ROTAS.get(rede.get("rota"), "") if rede.get("rota") else "",
        "rota_em": rede.get("em"),
        # Bateria com o horário do relato: "bateria_atual" falso = relato antigo (não mostrar como atual).
        "bateria": relogio.bateria_relogio,
        "carregando": bool(relogio.relogio_carregando),
        "bateria_em": relogio.bateria_relogio_em.isoformat() if relogio.bateria_relogio_em else None,
        "bateria_atual": bool(relogio.bateria_relogio_em and agora - relogio.bateria_relogio_em <= RELATO_VALIDO),
        # Informação complementar (não muda o estado): economia de energia relatada pelo relógio.
        **_energia_saida(relogio.id, agora),
    }
    if relogio.ultimo_contato_em is None:
        return saida("desconhecido")
    if agora - relogio.ultimo_contato_em > SEM_SINAL:
        return saida("sem_comunicacao", relogio.ultimo_contato_em)
    bateria_em = relogio.bateria_relogio_em
    if relogio.relogio_carregando and bateria_em and agora - bateria_em <= RELATO_VALIDO:
        return saida("carregando", inicio_carregador(relogio.id) or bateria_em)
    pulso = _no_pulso(relogio.id)
    pulso_atual = bool(pulso and pulso.get("atual") and pulso.get("em") and agora - pulso["em"] <= RELATO_VALIDO)
    if pulso_atual and pulso["valor"] is False:
        return saida("fora_do_pulso", pulso["desde"] or pulso["em"])
    if ultima is None:
        return saida("desconhecido")
    if agora - ultima <= MEDICAO_RECENTE:
        return saida("ativo")  # início não é rastreado: vale ultima_medicao_em
    return saida("sem_medicoes", ultima)
