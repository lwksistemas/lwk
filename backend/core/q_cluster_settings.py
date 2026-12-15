"""Configuração compartilhada do django-q (fila de tarefas)."""
from __future__ import annotations

from urllib.parse import urlparse


def parse_redis_url(redis_url: str) -> dict:
    """Converte REDIS_URL (redis:// ou rediss://) para dict do django-q."""
    try:
        import redis

        pool_kwargs = redis.ConnectionPool.from_url(redis_url).connection_kwargs
        cfg = {
            "host": pool_kwargs.get("host") or "localhost",
            "port": pool_kwargs.get("port") or 6379,
            "db": pool_kwargs.get("db") or 0,
        }
        if pool_kwargs.get("password"):
            cfg["password"] = pool_kwargs["password"]
        if pool_kwargs.get("username"):
            cfg["username"] = pool_kwargs["username"]
        if redis_url.startswith("rediss://") or pool_kwargs.get("ssl"):
            cfg["ssl"] = True
        return cfg
    except Exception:
        parsed = urlparse(redis_url)
        db = 0
        if parsed.path and parsed.path != "/":
            try:
                db = int(parsed.path.lstrip("/"))
            except ValueError:
                db = 0
        cfg = {
            "host": parsed.hostname or "localhost",
            "port": parsed.port or 6379,
            "db": db,
        }
        if parsed.password:
            cfg["password"] = parsed.password
        if parsed.username:
            cfg["username"] = parsed.username
        if parsed.scheme == "rediss":
            cfg["ssl"] = True
        return cfg


def build_q_cluster(*, workers: int = 4, redis_url: str | None = None) -> dict:
    """Fila django-q: Redis quando disponível (produção), senão ORM (dev/test).
    """
    cluster = {
        "name": "LWKSistemas",
        "workers": workers,
        "recycle": 500,
        "timeout": 300,
        "compress": True,
        "save_limit": 250,
        "queue_limit": 500,
        "cpu_affinity": 1,
        "label": "Django Q",
        "catch_up": True,
        "sync": False,
        "ack_failures": True,
        "max_attempts": 3,
        "retry": 360,
    }
    if redis_url:
        # Redis fora do ar: enfileirar falha em ~2 s em vez de travar quem chamou
        # (a leitura da fila usa BLPOP de 1 s, abaixo do socket_timeout).
        cluster["redis"] = {**parse_redis_url(redis_url), "socket_connect_timeout": 2, "socket_timeout": 5}
    else:
        cluster["redis"] = None
        cluster["orm"] = "default"
    cluster["ALT_CLUSTERS"] = filas_lwk_saude()
    return cluster


# --- Filas próprias do LWK Saúde ---------------------------------------------------------
# Cada nome é uma fila (lista no Redis) com processos próprios, em containers próprios
# (worker-saude-alertas e worker-saude). Os alertas prioritários nunca esperam atrás de
# relatórios, PDFs, NFS-e, lembretes ou mensagens dos outros apps.
# Sobe com: Q_CLUSTER_NAME=<nome> python manage.py qcluster
FILA_SAUDE_ALERTAS = "saude_alertas"
# E-mail dos prioritários em processos à parte: WhatsApp lento não atrasa o e-mail do mesmo alerta.
FILA_SAUDE_ALERTAS_EMAIL = "saude_alertas_email"
FILA_SAUDE_WHATSAPP = "saude_whatsapp"
FILA_SAUDE_EMAIL = "saude_email"
FILA_SAUDE_TECNICO = "saude_tecnico"
FILA_SAUDE_RELATORIOS = "saude_relatorios"


def _workers(env: str, padrao: int) -> int:
    import os

    try:
        return max(1, int(os.getenv(env, padrao)))
    except (TypeError, ValueError):
        return padrao


def filas_lwk_saude() -> dict:
    # max_attempts=1: o broker Redis não reentrega; quem garante a nova tentativa é a tarefa
    # persistida (EnvioNotificacao) e a rodada de recuperação, sem envio duplicado.
    base = {"max_attempts": 1, "recycle": 200, "catch_up": False}
    return {
        FILA_SAUDE_ALERTAS: {**base, "workers": _workers("LWK_SAUDE_ALERTAS_WORKERS", 6), "timeout": 90, "retry": 120},
        FILA_SAUDE_ALERTAS_EMAIL: {**base, "workers": _workers("LWK_SAUDE_ALERTAS_EMAIL_WORKERS", 8), "timeout": 90, "retry": 120},
        FILA_SAUDE_WHATSAPP: {**base, "workers": _workers("LWK_SAUDE_WHATSAPP_WORKERS", 2), "timeout": 90, "retry": 120},
        FILA_SAUDE_EMAIL: {**base, "workers": _workers("LWK_SAUDE_EMAIL_WORKERS", 2), "timeout": 90, "retry": 120},
        FILA_SAUDE_TECNICO: {**base, "workers": _workers("LWK_SAUDE_TECNICO_WORKERS", 2), "timeout": 90, "retry": 120},
        FILA_SAUDE_RELATORIOS: {**base, "workers": _workers("LWK_SAUDE_RELATORIOS_WORKERS", 1), "timeout": 300, "retry": 360},
    }
