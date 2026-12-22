"""Uma sessão ativa por usuário no LWK Financeiro.

O login novo encerra a sessão anterior do mesmo usuário, como nos outros apps.
Usuários diferentes da mesma loja continuam com sessões independentes.
A sessão única dos outros aplicativos continua em UserSession.
"""
from __future__ import annotations

import hashlib
import secrets

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from superadmin.session_manager import SESSION_TIMEOUT_MINUTES

LIMITE_APARELHOS = 1
MENSAGEM_OUTRO_APARELHO = "Sessão encerrada — login realizado em outro dispositivo. Faça login novamente."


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
def criar_sessao(user_id: int, token: str, loja_id: int, aparelho: dict | None = None) -> str:
    from superadmin.models import SessaoFinanceiro

    user = User.objects.select_for_update().get(id=user_id)
    _expiradas(user_id)
    SessaoFinanceiro.objects.filter(user_id=user_id).delete()
    dados = aparelho or {}
    sessao = SessaoFinanceiro.objects.create(
        user=user,
        loja_id=loja_id,
        session_id=_novo_id(user_id),
        token_hash=_hash_token(token),
        senha_hash=user.password,
        dispositivo=(dados.get("dispositivo") or "")[:32],
        sistema=(dados.get("sistema") or "")[:64],
        navegador=(dados.get("navegador") or "")[:64],
        last_activity=timezone.now(),
    )
    return sessao.session_id


def validar_sessao(user_id: int, session_id: str, loja_id: int | None = None) -> dict:
    from superadmin.models import Loja, SessaoFinanceiro

    if not session_id:
        return {"encontrada": False, "valid": False, "reason": "NO_SESSION", "message": "Sessão ausente."}
    sessao = SessaoFinanceiro.objects.filter(user_id=user_id, session_id=session_id).first()
    if sessao is None:
        if SessaoFinanceiro.objects.filter(user_id=user_id).exists():
            return {
                "encontrada": True,
                "valid": False,
                "reason": "DIFFERENT_SESSION",
                "message": MENSAGEM_OUTRO_APARELHO,
            }
        return {"encontrada": False, "valid": False, "reason": "NO_SESSION", "message": "Sessão financeira não encontrada."}
    mais_recente = (
        SessaoFinanceiro.objects.filter(user_id=user_id)
        .order_by("-last_activity", "-id")
        .first()
    )
    if mais_recente is not None and mais_recente.session_id != session_id:
        sessao.delete()
        return {
            "encontrada": True,
            "valid": False,
            "reason": "DIFFERENT_SESSION",
            "message": MENSAGEM_OUTRO_APARELHO,
        }
    SessaoFinanceiro.objects.filter(user_id=user_id).exclude(pk=sessao.pk).delete()
    user = User.objects.filter(pk=user_id).first()
    if user is None or not user.is_active:
        sessao.delete()
        return {"encontrada": True, "valid": False, "reason": "USER_BLOCKED", "message": "Usuário bloqueado. Faça login novamente."}
    if sessao.senha_hash != user.password:
        SessaoFinanceiro.objects.filter(user_id=user_id).delete()
        return {"encontrada": True, "valid": False, "reason": "PASSWORD_CHANGED", "message": "A senha foi alterada. Faça login novamente."}
    if sessao.is_expired(SESSION_TIMEOUT_MINUTES):
        sessao.delete()
        return {"encontrada": True, "valid": False, "reason": "TIMEOUT", "message": "Sessão expirou por inatividade. Faça login novamente."}
    loja = Loja.objects.using("default").filter(pk=sessao.loja_id).first()
    if loja is None or not loja.is_active or loja.is_blocked:
        sessao.delete()
        return {"encontrada": True, "valid": False, "reason": "LOJA_BLOQUEADA", "message": "A loja financeira está indisponível."}
    from financeiro.permissao import usuario_ativo

    if not usuario_ativo(user, loja):
        sessao.delete()
        return {"encontrada": True, "valid": False, "reason": "USER_BLOCKED", "message": "Usuário inativo. Faça login novamente."}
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


def listar_sessoes(user_id: int, loja_id: int, session_atual: str) -> dict:
    from superadmin.models import SessaoFinanceiro

    _expiradas(user_id)
    linhas = SessaoFinanceiro.objects.filter(user_id=user_id, loja_id=loja_id).order_by("-last_activity", "id")
    return {
        "limite": LIMITE_APARELHOS,
        "usadas": linhas.count(),
        "sessoes": [
            {
                "id": linha.session_id,
                "atual": linha.session_id == session_atual,
                "dispositivo": linha.dispositivo,
                "sistema": linha.sistema,
                "navegador": linha.navegador,
                "entrada": linha.created_at.isoformat(),
                "ultima_atividade": linha.last_activity.isoformat(),
            }
            for linha in linhas
        ],
    }


def encerrar_sessao(user_id: int, loja_id: int, session_id: str) -> bool:
    from superadmin.models import SessaoFinanceiro

    apagadas, _ = SessaoFinanceiro.objects.filter(
        user_id=user_id, loja_id=loja_id, session_id=session_id
    ).delete()
    return apagadas > 0


def encerrar_outras(user_id: int, loja_id: int, session_atual: str) -> int:
    from superadmin.models import SessaoFinanceiro

    apagadas, _ = (
        SessaoFinanceiro.objects.filter(user_id=user_id, loja_id=loja_id)
        .exclude(session_id=session_atual)
        .delete()
    )
    return apagadas


def rota_aceita_sessao_financeira(path: str) -> bool:
    caminho = (path or "").rstrip("/")
    if caminho.startswith("/api/financeiro/") or caminho.startswith("/financeiro/"):
        return True
    if caminho.endswith("/auth/logout"):
        return True
    return caminho.endswith("/alterar_senha_primeiro_acesso")
