"""Quem está logado no LWK Financeiro. A foto ainda não existe no cadastro."""
from __future__ import annotations

from core.tenant_access import user_is_loja_admin


def iniciais(nome: str) -> str:
    partes = [parte for parte in (nome or "").split() if parte]
    if not partes:
        return "?"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return f"{partes[0][0]}{partes[-1][0]}".upper()


def nome_exibicao(user) -> str:
    completo = (user.get_full_name() or "").strip()
    if completo:
        return completo
    return (getattr(user, "username", "") or "").strip() or "Usuário"


def perfil_acesso(user, loja) -> str:
    if loja.owner_id == user.id:
        return "Proprietário"
    from .models import PermissaoUsuario

    marca = PermissaoUsuario.objects.filter(user_id=user.id).first()
    if marca and marca.perfil:
        return dict(PermissaoUsuario.PERFIS).get(marca.perfil, "Acesso")
    if user_is_loja_admin(user, loja) or (marca and marca.configurar):
        return "Administrador"
    if marca and (marca.lancar or marca.ver_lancamentos or marca.ver_relatorios):
        return "Operação"
    return "Consulta"


def montar_eu(user, loja) -> dict:
    from .permissao import PERMISSOES, pode

    from .visao_service import opcoes_visao

    nome = nome_exibicao(user)
    visao = opcoes_visao(user, loja)
    return {
        "id": user.id,
        "nome": nome,
        "perfil": perfil_acesso(user, loja),
        "gerenciar_usuarios": pode(user, loja, "gerenciar_usuarios"),
        "assinatura": loja.owner_id == user.id or getattr(user, "is_superuser", False),
        "permissoes": {codigo: pode(user, loja, codigo) for codigo, _rotulo in PERMISSOES},
        "iniciais": iniciais(nome),
        "foto": None,
        "visao": visao,
    }
