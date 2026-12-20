"""A permissão vale no servidor. A tela esconder um botão não libera a API."""
from core.tenant_access import user_can_access_loja, user_is_loja_admin

CODIGOS = ("ver_painel", "ver_lancamentos", "lancar", "ver_relatorios", "configurar")


def loja_e_financeira(loja) -> bool:
    slug = ""
    tipo = getattr(loja, "tipo_loja", None)
    if tipo is not None:
        slug = (getattr(tipo, "slug", "") or "").strip().lower()
    if slug == "financeiro":
        return True
    nome = (getattr(tipo, "nome", "") or "").lower()
    return "financeiro" in nome and "clinica" not in nome


def pode(user, loja, codigo: str) -> bool:
    if codigo not in CODIGOS:
        return False
    if not user_can_access_loja(user, loja) or not loja_e_financeira(loja):
        return False
    if user_is_loja_admin(user, loja):
        return True
    from .models import PermissaoUsuario

    marca = PermissaoUsuario.objects.filter(user_id=user.id).first()
    return bool(marca and getattr(marca, codigo, False))
