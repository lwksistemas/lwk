"""Encaminha tarefas do LWK Saúde para as filas próprias (core.q_cluster_settings.filas_lwk_saude).

Sem fila (dev/testes) ou com o Redis fora do ar, a função roda na hora, aqui mesmo:
o alerta nunca fica parado por falta de fila.
"""
from __future__ import annotations

import logging

from core.q_cluster_settings import (  # noqa: F401  (reexporta os nomes das filas)
    FILA_SAUDE_ALERTAS,
    FILA_SAUDE_ALERTAS_EMAIL,
    FILA_SAUDE_EMAIL,
    FILA_SAUDE_RELATORIOS,
    FILA_SAUDE_TECNICO,
    FILA_SAUDE_WHATSAPP,
)

logger = logging.getLogger(__name__)


def enfileirar(fila: str, nome: str, func_path: str, *args) -> bool:
    """True se foi para a fila; False se rodou na hora (fila desligada ou indisponível)."""
    from core.task_queue import _resolve_callable, task_queue_enabled

    if task_queue_enabled():
        try:
            from django_q.tasks import async_task

            # save=False: sucesso não vai para a tabela de tarefas (o histórico fica no próprio envio).
            async_task(func_path, *args, task_name=nome, cluster=fila, save=False)
            return True
        except Exception as exc:
            logger.warning("LWK Saúde: fila %s indisponível (%s); executando agora: %s", fila, exc, nome)
    _resolve_callable(func_path)(*args)
    return False
