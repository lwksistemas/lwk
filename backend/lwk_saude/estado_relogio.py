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

SEM_SINAL = timedelta(hours=1)
RELATO_VALIDO = timedelta(minutes=45)  # carregando / no pulso: relato mais velho que isso não vale
MEDICAO_RECENTE = timedelta(minutes=60)  # o Wear OS entrega a FC em lotes: p95 do atraso normal ~40 min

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


def registrar_no_pulso(dispositivo_id: int, no_pulso, agora) -> None:
    """Guarda o último relato do sensor de uso e desde quando o valor é o mesmo."""
    if not isinstance(no_pulso, bool):
        return
    try:
        anterior = cache.get(CHAVE_NO_PULSO.format(dispositivo_id)) or {}
        desde = anterior.get("desde") if anterior.get("valor") is no_pulso else agora.isoformat()
        cache.set(
            CHAVE_NO_PULSO.format(dispositivo_id),
            {"valor": no_pulso, "em": agora.isoformat(), "desde": desde or agora.isoformat()},
            3 * 24 * 3600,
        )
    except Exception:
        pass


def _no_pulso(dispositivo_id: int):
    try:
        d = cache.get(CHAVE_NO_PULSO.format(dispositivo_id)) or {}
    except Exception:
        return None
    return {"valor": d.get("valor"), "em": parse_datetime(d.get("em") or ""), "desde": parse_datetime(d.get("desde") or "")} if d else None


def estado_relogio(pessoa, agora=None) -> dict:
    from .dispositivo_service import inicio_carregador
    from .resumo_service import _ultima_do_relogio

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
    ultima = _ultima_do_relogio(pessoa)
    base = {
        "ultima_medicao_em": ultima.isoformat() if ultima else None,
        "ultimo_contato_em": relogio.ultimo_contato_em.isoformat() if relogio.ultimo_contato_em else None,
    }
    if relogio.ultimo_contato_em is None:
        return saida("desconhecido")
    if agora - relogio.ultimo_contato_em > SEM_SINAL:
        return saida("sem_comunicacao", relogio.ultimo_contato_em)
    bateria_em = relogio.bateria_relogio_em
    if relogio.relogio_carregando and bateria_em and agora - bateria_em <= RELATO_VALIDO:
        return saida("carregando", inicio_carregador(relogio.id) or bateria_em)
    pulso = _no_pulso(relogio.id)
    if pulso and pulso["valor"] is False and pulso["em"] and agora - pulso["em"] <= RELATO_VALIDO:
        return saida("fora_do_pulso", pulso["desde"] or pulso["em"])
    if ultima is None:
        return saida("desconhecido")
    if agora - ultima <= MEDICAO_RECENTE:
        return saida("ativo")  # início não é rastreado: vale ultima_medicao_em
    return saida("sem_medicoes", ultima)
