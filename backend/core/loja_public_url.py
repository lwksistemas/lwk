"""URL pública / app da loja (domínio customizado do plano Completo)."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from django.conf import settings
from django.core.cache import cache

_HOST_RE = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$",
    re.IGNORECASE,
)
_CACHE_TTL = 300
_CACHE_KEY_ORIGENS = "lwk:cors:dominios_customizados"
_CACHE_KEY_HOST = "lwk:dominio_customizado:host:{}"


def normalizar_host(valor: str | None) -> str:
    raw = (valor or "").strip().lower()
    if not raw:
        return ""
    if "://" not in raw:
        raw = f"https://{raw}"
    try:
        host = (urlparse(raw).hostname or "").lower().strip(".")
    except ValueError:
        return ""
    return host


def host_valido_dominio(host: str) -> bool:
    h = (host or "").strip().lower()
    if not h or len(h) > 253:
        return False
    if h in {"localhost", "127.0.0.1", "::1"}:
        return False
    if h.endswith(".lwksistemas.com.br") or h in {
        "lwksistemas.com.br",
        "www.lwksistemas.com.br",
        "api.lwksistemas.com.br",
        "beta.lwksistemas.com.br",
        "media.lwksistemas.com.br",
    }:
        return False
    return bool(_HOST_RE.match(h))


def _plano_libera_dominio(loja) -> bool:
    plano = getattr(loja, "plano", None)
    if plano is None:
        return True
    return bool(getattr(plano, "tem_dominio_customizado", False))


def loja_usa_dominio_customizado(loja) -> bool:
    """True se a loja tem host de páginas públicas (agenda)."""
    if loja is None:
        return False
    dominio = normalizar_host(getattr(loja, "dominio_customizado", None))
    if not dominio or not host_valido_dominio(dominio):
        return False
    return _plano_libera_dominio(loja)


def loja_usa_dominio_app(loja) -> bool:
    """True se a loja tem host de login/ERP (app)."""
    if loja is None:
        return False
    dominio = normalizar_host(getattr(loja, "dominio_app", None))
    if not dominio or not host_valido_dominio(dominio):
        return False
    return _plano_libera_dominio(loja)


def frontend_url_padrao() -> str:
    return (getattr(settings, "FRONTEND_URL", None) or "https://lwksistemas.com.br").rstrip("/")


def loja_public_base_url(loja=None, *, loja_id: int | None = None) -> str:
    """Base HTTPS das páginas públicas da loja (domínio agenda ou FRONTEND_URL)."""
    resolved = loja
    if resolved is None and loja_id:
        resolved = _carregar_loja(loja_id)
    if loja_usa_dominio_customizado(resolved):
        return f"https://{normalizar_host(resolved.dominio_customizado)}"
    return frontend_url_padrao()


def loja_app_base_url(loja=None, *, loja_id: int | None = None) -> str:
    """Base HTTPS do login/ERP (domínio app ou FRONTEND_URL)."""
    resolved = loja
    if resolved is None and loja_id:
        resolved = _carregar_loja(loja_id)
    if loja_usa_dominio_app(resolved):
        return f"https://{normalizar_host(resolved.dominio_app)}"
    return frontend_url_padrao()


def url_login_loja(loja) -> str:
    """URL absoluta da página de login da loja."""
    if loja is None:
        return ""
    slug = (getattr(loja, "slug", None) or "").strip()
    if not slug:
        return ""
    if loja_usa_dominio_app(loja):
        return f"{loja_app_base_url(loja)}/login"
    return f"{frontend_url_padrao()}/loja/{slug}/login"


def path_agendamento_online(loja) -> str:
    """Path relativo do agendamento quando sem domínio próprio."""
    atalho = (getattr(loja, "atalho", None) or "").strip()
    slug = (getattr(loja, "slug", None) or "").strip()
    public_id = atalho or slug
    if not public_id:
        return ""
    return f"/loja/{public_id}/agendamento-online"


def url_agendamento_online(loja) -> str:
    """URL absoluta da página de agendamento online."""
    if loja is None:
        return ""
    if loja_usa_dominio_customizado(loja):
        return f"{loja_public_base_url(loja)}/agendamento-online"
    path = path_agendamento_online(loja)
    if not path:
        return ""
    return f"{frontend_url_padrao()}{path}"


def link_publico_agendamento_config(loja) -> str:
    """Valor de link_publico na config: absoluto com domínio próprio, senão path /loja/..."""
    if loja is None:
        return ""
    if loja_usa_dominio_customizado(loja):
        return url_agendamento_online(loja)
    return path_agendamento_online(loja)


def resolver_loja_por_dominio(host: str) -> tuple | None:
    """Retorna (loja, tipo) com tipo 'publico' | 'app', ou None."""
    h = normalizar_host(host)
    if not h or not host_valido_dominio(h):
        return None
    cache_key = _CACHE_KEY_HOST.format(h)
    cached = cache.get(cache_key)
    if cached is False:
        return None
    if isinstance(cached, dict) and cached.get("id") and cached.get("tipo") in ("publico", "app"):
        loja = _carregar_loja(cached["id"])
        if loja:
            return loja, cached["tipo"]
        return None

    from superadmin.models import Loja

    loja_pub = (
        Loja.objects.using("default")
        .select_related("plano")
        .filter(is_active=True, dominio_customizado__iexact=h)
        .first()
    )
    if loja_pub and loja_usa_dominio_customizado(loja_pub):
        cache.set(cache_key, {"id": loja_pub.id, "tipo": "publico"}, _CACHE_TTL)
        return loja_pub, "publico"

    loja_app = (
        Loja.objects.using("default")
        .select_related("plano")
        .filter(is_active=True, dominio_app__iexact=h)
        .first()
    )
    if loja_app and loja_usa_dominio_app(loja_app):
        cache.set(cache_key, {"id": loja_app.id, "tipo": "app"}, _CACHE_TTL)
        return loja_app, "app"

    cache.set(cache_key, False, _CACHE_TTL)
    return None


def origem_dominio_customizado_permitida(origin: str | None) -> bool:
    """True se Origin for https://{dominio_customizado|dominio_app} de loja elegível."""
    host = normalizar_host(origin)
    if not host:
        return False
    try:
        parsed = urlparse(origin if "://" in (origin or "") else f"https://{origin}")
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    return resolver_loja_por_dominio(host) is not None


def listar_origens_dominios_customizados() -> list[str]:
    """Origens https://host para CORS/CSRF (cache curto)."""
    cached = cache.get(_CACHE_KEY_ORIGENS)
    if isinstance(cached, list):
        return cached
    try:
        from superadmin.models import Loja

        qs = (
            Loja.objects.using("default")
            .select_related("plano")
            .filter(is_active=True)
        )
        origens = []
        for loja in qs:
            if loja_usa_dominio_customizado(loja):
                host = normalizar_host(loja.dominio_customizado)
                if host:
                    origens.append(f"https://{host}")
            if loja_usa_dominio_app(loja):
                host = normalizar_host(loja.dominio_app)
                if host:
                    origens.append(f"https://{host}")
        origens = list(dict.fromkeys(origens))
    except Exception:
        origens = []
    cache.set(_CACHE_KEY_ORIGENS, origens, _CACHE_TTL)
    return origens


def invalidar_cache_dominios_customizados() -> None:
    cache.delete(_CACHE_KEY_ORIGENS)


def _carregar_loja(loja_id: int):
    try:
        from superadmin.models import Loja

        return (
            Loja.objects.using("default")
            .select_related("plano")
            .filter(pk=loja_id, is_active=True)
            .first()
        )
    except Exception:
        return None
