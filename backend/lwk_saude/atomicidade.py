"""Transação no alias da loja. O schema não usa a conexão default."""
from __future__ import annotations

from django.db import transaction


def banco_da_gravacao(obj=None) -> str:
    db = getattr(getattr(obj, "_state", None), "db", None)
    if db:
        return db
    from tenants.middleware import get_current_tenant_db

    return get_current_tenant_db() or "default"


def atomic_loja(obj=None):
    return transaction.atomic(using=banco_da_gravacao(obj))


def apos_commit(func, obj=None) -> None:
    """Só dispara fila ou envio depois que o schema da loja confirmou a gravação."""
    db = banco_da_gravacao(obj)
    if transaction.get_connection(using=db).in_atomic_block:
        transaction.on_commit(func, using=db)
        return
    func()
