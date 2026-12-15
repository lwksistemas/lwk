"""Vigia técnico (cron do servidor, independente do django-q).

A cada 5 s: Redis, processos das filas prioritárias, alertas prioritários sem início há >30 s.
A cada 15 s: Evolutions (situação gravada pela VM whatsappnova).
Problema novo ou resolvido → aviso no Telegram da equipe (só dados técnicos).
Tudo normal no fim do minuto → sinal ao serviço externo de batimento (HEALTHCHECKS_PING_URL);
se o servidor parar, o serviço externo avisa por conta própria.

Configuração (variáveis de ambiente): TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, HEALTHCHECKS_PING_URL.
Sem elas, só registra no log.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import timedelta
from pathlib import Path

import requests
from django.utils import timezone

logger = logging.getLogger(__name__)

ESTADO = Path(os.getenv("LWK_VIGIA_ESTADO", "/app/media/.lwk_vigia_estado.json"))
INTERVALO_S = 5
DURACAO_S = 50


def _telegram(texto: str) -> bool:
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    chat = (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    if not token or not chat:
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": texto[:3500], "disable_web_page_preview": True},
            timeout=8,
        )
        return r.ok
    except requests.RequestException as exc:
        logger.warning("Vigia: Telegram indisponível: %s", type(exc).__name__)
        return False


def _batimento_externo(ok: bool, resumo: str) -> None:
    url = (os.getenv("HEALTHCHECKS_PING_URL") or "").strip().rstrip("/")
    if not url:
        return
    try:
        requests.post(url if ok else f"{url}/fail", data=resumo[:1000].encode(), timeout=8)
    except requests.RequestException:
        pass


def _checar_redis() -> str | None:
    try:
        from django_q.brokers import get_broker

        from .filas import FILA_SAUDE_ALERTAS

        return None if get_broker(FILA_SAUDE_ALERTAS).ping() else "Redis sem resposta"
    except Exception as exc:
        return f"Redis indisponível ({type(exc).__name__})"


def _checar_processos() -> list[str]:
    from .monitor_service import filas

    problemas = []
    for f in filas():
        if not f["prioritaria"]:
            if f["situacao"] == "parada":
                problemas.append(f"Fila {f['fila']} parada (batimento há {f['batimento_ha_s']} s)")
            continue
        if f["situacao"] != "ativa":
            problemas.append(f"Fila prioritária {f['fila']}: processos parados")
        elif (f["processos_ativos"] or 0) < (f["processos_esperados"] or 0):
            problemas.append(f"Fila prioritária {f['fila']}: {f['processos_ativos']}/{f['processos_esperados']} processos")
        if (f["aguardando"] or 0) > 50:
            problemas.append(f"Fila prioritária {f['fila']} congestionada ({f['aguardando']} aguardando)")
    return problemas


def _checar_atrasos() -> list[str]:
    """Prioritários sem início de envio há mais que o limite crítico. Só contagem."""
    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .models import EnvioNotificacao
    from .monitor_service import limites_s
    from .permissions import loja_e_saude

    _, critico = limites_s()
    limite = timezone.now() - timedelta(seconds=critico)
    total = incertos = 0
    for loja in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja"):
        if not loja_e_saude(loja):
            continue
        with contexto_da_loja(loja):
            total += EnvioNotificacao.objects.filter(
                estado="aguardando", tentativas=0, prioritario=True, criado_em__lt=limite,
            ).count()
            incertos += EnvioNotificacao.objects.filter(
                estado="incerto", prioritario=True, criado_em__gte=timezone.now() - timedelta(hours=1),
            ).count()
    out = []
    if total:
        out.append(f"{total} alerta(s) prioritário(s) sem início de envio há mais de {critico} s")
    if incertos:
        out.append(f"{incertos} envio(s) prioritário(s) com resultado incerto na última hora")
    return out


def _checar_evolution() -> list[str]:
    try:
        from superadmin.capacidade_servidores import coletar_servicos_whatsappnova

        evo = coletar_servicos_whatsappnova()
    except Exception as exc:
        return [f"Evolution: verificação falhou ({type(exc).__name__})"]
    if evo["status"] == "indisponivel":
        return ["VM whatsappnova sem resposta"]
    if evo["status"] == "verificacao_vencida":
        return [f"Evolution: verificação vencida (há {evo.get('verificado_ha_s')} s)"]
    out = []
    for s in evo["servicos"]:
        nome = s["nome"]
        if s["situacao"] != "disponivel":
            out.append(f"{nome} indisponível")
        if s.get("postgres_ok") is False:
            out.append(f"{nome}: PostgreSQL sem resposta")
        if s.get("redis_gravacao_ok") is False or (s.get("redis_oom") or 0) > 0:
            out.append(f"{nome}: falha de persistência no Redis")
        if (s.get("redis_memoria_pct") or 0) >= 80:
            out.append(f"{nome}: Redis em {s['redis_memoria_pct']}% da memória")
        if (s.get("conversas_gravadas") or 0) > 0:
            out.append(f"{nome}: voltou a gravar conversas ({s['conversas_gravadas']})")
    return out


def _ler_estado() -> dict:
    try:
        return json.loads(ESTADO.read_text())
    except (OSError, ValueError):
        return {}


def _gravar_estado(d: dict) -> None:
    try:
        ESTADO.write_text(json.dumps(d))
    except OSError:
        pass


def rodar(duracao_s: int = DURACAO_S) -> dict:
    """Um minuto de vigia. Retorna o último conjunto de problemas."""
    fim = time.monotonic() + duracao_s
    problemas_evo: list[str] = []
    ciclo = 0
    vistos: set[str] = set()
    while True:
        atuais: list[str] = []
        r = _checar_redis()
        if r:
            atuais.append(r)
        else:
            try:
                atuais += _checar_processos()
            except Exception as exc:
                atuais.append(f"Filas: verificação falhou ({type(exc).__name__})")
        try:
            atuais += _checar_atrasos()
        except Exception as exc:
            atuais.append(f"Banco: verificação dos alertas falhou ({type(exc).__name__})")
        if ciclo % 3 == 0:
            problemas_evo = _checar_evolution()
        atuais += problemas_evo
        vistos |= set(atuais)
        _avisar(atuais)
        ciclo += 1
        if time.monotonic() + INTERVALO_S > fim:
            break
        time.sleep(INTERVALO_S)
    _batimento_externo(not atuais, "; ".join(atuais) or "ok")
    return {"problemas": atuais, "vistos_no_minuto": sorted(vistos)}


def _avisar(atuais: list[str]) -> None:
    """Telegram só quando muda: problema novo ou problema resolvido (sem repetir a cada 5 s)."""
    estado = _ler_estado()
    antes = set(estado.get("abertos", []))
    agora = set(atuais)
    novos, resolvidos = agora - antes, antes - agora
    if not novos and not resolvidos:
        return
    hora = timezone.localtime().strftime("%d/%m %H:%M:%S")
    linhas = [f"LWK — vigia técnico {hora}"]
    linhas += [f"🔴 {p}" for p in sorted(novos)]
    linhas += [f"🟢 Resolvido: {p}" for p in sorted(resolvidos)]
    for p in novos:
        logger.warning("Vigia: %s", p)
    _telegram("\n".join(linhas))
    _gravar_estado({"abertos": sorted(agora), "em": timezone.now().isoformat()})
