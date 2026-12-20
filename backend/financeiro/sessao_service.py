"""Até três aparelhos no LWK Financeiro.

A sessão única dos outros aplicativos continua em UserSession.
"""
from __future__ import annotations

import hashlib
import secrets

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from superadmin.session_manager import SESSION_TIMEOUT_MINUTES

LIMITE_APARELHOS = 3


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _novo_id(user_id: int) -> str:
    return hashlib.sha256(f"financeiro:{user_id}:{secrets.token_hex(16)}".encode()).hexdigest()


def _expiradas(user_id: int):
    from datetime import timedelta

    from superadmin.models import SessaoFinanceiro

    limite = timezone.now() - timedelta(minutes=SESSION_TIMEOUT_MINUTES)
    SessaoFinanceiro.objects.filter(user_id=user_id, last_activity__lt=limite).delete()


@transaction.atomic
def criar_sessao(user_id: int, token: str, loja_id: int) -> str:
    from superadmin.models import SessaoFinanceiro

    user = User.objects.select_for_update().get(id=user_id)
    _expiradas(user_id)
    ativas = list(SessaoFinanceiro.objects.filter(user_id=user_id).order_by("last_activity", "id"))
    while len(ativas) >= LIMITE_APARELHOS:
        ativas.pop(0).delete()
    sessao = SessaoFinanceiro.objects.create(
        user=user,
        loja_id=loja_id,
        session_id=_novo_id(user_id),
        token_hash=_hash_token(token),
        senha_hash=user.password,
        last_activity=timezone.now(),
    )
    return sessao.session_id


def validar_sessao(user_id: int, session_id: str, loja_id: int | None = None) -> dict:
    from superadmin.models import Loja, SessaoFinanceiro

    if not session_id:
        return {"encontrada": False, "valid": False, "reason": "NO_SESSION", "message": "Sessão ausente."}
    sessao = SessaoFinanceiro.objects.filter(user_id=user_id, session_id=session_id).first()
    if sessao is None:
        return {"encontrada": False, "valid": False, "reason": "NO_SESSION", "message": "Sessão financeira não encontrada."}
    user = User.objects.filter(pk=user_id).only("is_active", "password").first()
    if user is None or not user.is_active:
        sessao.delete()
        return {"encontrada": True, "valid": False, "reason": "USER_BLOCKED", "message": "Usuário bloqueado. Faça login novamente."}
    if sessao.senha_hash != user.password:
        SessaoFinanceiro.objects.filter(user_id=user_id).delete()
        return {"encontrada": True, "valid": False, "reason": "PASSWORD_CHANGED", "message": "A senha foi alterada. Faça login novamente."}
    if sessao.is_expired(SESSION_TIMEOUT_MINUTES):
        sessao.delete()
        return {"encontrada": True, "valid": False, "reason": "TIMEOUT", "message": "Sessão expirou por inatividade. Faça login novamente."}
    loja = Loja.objects.using("default").filter(pk=sessao.loja_id).only("is_active", "is_blocked").first()
    if loja is None or not loja.is_active or loja.is_blocked:
        sessao.delete()
        return {"encontrada": True, "valid": False, "reason": "LOJA_BLOQUEADA", "message": "A loja financeira está indisponível."}
    if loja_id and loja_id != sessao.loja_id:
        return {"encontrada": True, "valid": False, "reason": "OUTRA_LOJA", "message": "Esta sessão não vale para esta loja."}
    sessao.last_activity = timezone.now()
    sessao.save(update_fields=["last_activity"])
    return {"encontrada": True, "valid": True, "loja_id": sessao.loja_id}


def revogar_sessao(user_id: int, session_id: str | None = None) -> None:
    from superadmin.models import SessaoFinanceiro

    qs = SessaoFinanceiro.objects.filter(user_id=user_id)
    if session_id:
        qs = qs.filter(session_id=session_id)
    qs.delete()


def rota_aceita_sessao_financeira(path: str) -> bool:
    caminho = (path or "").rstrip("/")
    if caminho.startswith("/api/financeiro/") or caminho.startswith("/financeiro/"):
        return True
    if caminho.endswith("/auth/logout"):
        return True
    return caminho.endswith("/alterar_senha_primeiro_acesso")
