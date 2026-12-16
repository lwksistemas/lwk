"""Encaminha tarefas do LWK Saúde para as filas próprias (core.q_cluster_settings.filas_lwk_saude).

Contingência (Redis ou fila fora do ar): a tarefa roda numa thread de segundo plano, uma por
tarefa. Quem chamou (ex.: a requisição do relógio) não espera o provedor responder.
As tarefas já estão gravadas no banco antes daqui (EnvioNotificacao "aguardando"); se o
processo cair no meio, a recuperação as encontra.
Sem fila configurada (dev/testes), roda na hora, aqui mesmo.
"""
from __future__ import annotations

import logging
import threading

from core.q_cluster_settings import (  # noqa: F401  (reexporta os nomes das filas)
    FILA_SAUDE_ALERTAS,
    FILA_SAUDE_ALERTAS_EMAIL,
    FILA_SAUDE_EMAIL,
    FILA_SAUDE_RELATORIOS,
    FILA_SAUDE_TECNICO,
    FILA_SAUDE_WHATSAPP,
)

logger = logging.getLogger(__name__)

# Depois de uma falha do Redis, as próximas chamadas deste processo pulam direto para a
# contingência por este tempo: um Redis travado não soma 5 s de espera por contato.
PAUSA_REDIS_S = 30
_redis_falhou_em = 0.0


def redis_em_pausa() -> bool:
    import time

    return time.monotonic() - _redis_falhou_em < PAUSA_REDIS_S


def marcar_falha_redis() -> None:
    global _redis_falhou_em
    import time

    _redis_falhou_em = time.monotonic()


def _em_segundo_plano(nome: str, func, args) -> None:
    def rodar():
        from django.db import connections

        try:
            func(*args)
        except Exception:
            logger.exception("LWK Saúde: tarefa de contingência %s falhou", nome)
        finally:
            connections.close_all()

    threading.Thread(target=rodar, name=f"saude-{nome}"[:60], daemon=True).start()


def enfileirar(fila: str, nome: str, func_path: str, *args) -> bool:
    """True se foi para a fila; False se rodou fora dela (contingência ou fila desligada)."""
    from core.task_queue import _resolve_callable, task_queue_enabled

    func = _resolve_callable(func_path)
    if not task_queue_enabled():
        func(*args)
        return False
    if redis_em_pausa():
        _em_segundo_plano(nome, func, args)
        return False
    try:
        from django_q.tasks import async_task

        # save=False: sucesso não vai para a tabela de tarefas (o histórico fica no próprio envio).
        async_task(func_path, *args, task_name=nome, cluster=fila, save=False)
        return True
    except Exception as exc:
        marcar_falha_redis()
        logger.warning("LWK Saúde: fila %s indisponível (%s); contingência em segundo plano: %s", fila, exc, nome)
        _em_segundo_plano(nome, func, args)
        return False


def liberar_conexoes() -> int:
    """Fecha as conexões do banco ao fim de uma tarefa prioritária, só em processo de worker.

    - Só fecha conexão fora de transação (nunca no meio de uma): se houver transação aberta, ela é
      desfeita antes (a tarefa já terminou), e então a conexão fecha.
    - Roda em `finally`: libera mesmo quando a tarefa levantou exceção.
    - A próxima tarefa reabre pelo settings (inclusive o search_path da loja): isolamento preservado.
    - Fora de worker (requisição web, testes, contingência), não faz nada.
    """
    import os

    if os.getenv("LWK_PROCESS_ROLE") != "worker" or os.getenv("LWK_SAUDE_FECHAR_CONEXOES", "1") == "0":
        return 0
    from django.db import connections

    fechadas = 0
    for conn in list(connections.all()):
        try:
            if conn.connection is None:
                continue
            if conn.in_atomic_block:
                continue  # não é nossa transação: deixa quem abriu terminar
            if not conn.get_autocommit():
                conn.rollback()
            conn.close()
            fechadas += 1
        except Exception:
            logger.warning("LWK Saúde: conexão não pôde ser fechada", exc_info=True)
    return fechadas


def liberando_conexoes(func):
    """Decorador: libera as conexões ao fim da tarefa (também quando ela levanta exceção)."""
    import functools

    @functools.wraps(func)
    def interno(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        finally:
            liberar_conexoes()

    return interno
