"""Quem entra no LWK Saúde. Nesta fase, só o dono da conta (quem comprou).

Acompanhantes com acesso entram numa próxima etapa, com permissão por pessoa.
"""
from rest_framework.permissions import BasePermission

from superadmin.models import Loja

APP_LABEL = "lwk_saude"


def loja_e_saude(loja) -> bool:
    from superadmin.services.database_schema_service import tipo_usa_app

    tipo = getattr(loja, "tipo_loja", None)
    return bool(tipo) and tipo_usa_app(getattr(tipo, "slug", "") or "", APP_LABEL)


def contexto_saude(request):
    """Loja LWK Saúde do pedido, se o usuário for o dono. Guarda no request."""
    cache = "_saude_loja_ctx"
    if hasattr(request, cache):
        return getattr(request, cache)
    loja = None
    if request.user and request.user.is_authenticated:
        from core.loja_request import resolve_loja_id_from_request

        loja_id = resolve_loja_id_from_request(request)
        if loja_id:
            candidata = Loja.objects.select_related("tipo_loja").filter(pk=loja_id, is_active=True).first()
            if candidata and loja_e_saude(candidata) and candidata.owner_id == request.user.id:
                loja = candidata
    setattr(request, cache, loja)
    return loja


class IsSaudeDono(BasePermission):
    message = "Acesso permitido apenas ao responsável por esta conta LWK Saúde."

    def has_permission(self, request, view):
        return contexto_saude(request) is not None
