from datetime import timedelta
from urllib.parse import quote, urlparse

from django.conf import settings
from django.core.signing import dumps, loads
from django.utils import timezone

from core.ambiente import resolve_ambiente_segment
from core.mfa_service import qr_code_base64

from .constants import MODULO, TOKEN_EXPIRACAO_HORAS


def gerar_token_foto(
    consulta_id: int,
    patient_id: int,
    loja_id: int,
    ambiente: str | None = None,
) -> str:
    amb = ambiente if ambiente in ("beta", "producao") else resolve_ambiente_segment()
    payload = {
        "doc_type": "foto_paciente",
        "consulta_id": consulta_id,
        "patient_id": patient_id,
        "loja_id": loja_id,
        "modulo": MODULO,
        "ambiente": amb,
        "exp": int((timezone.now() + timedelta(hours=TOKEN_EXPIRACAO_HORAS)).timestamp()),
    }
    return dumps(payload)


def decodificar_token_foto(token: str) -> dict | None:
    from django.core.signing import BadSignature, SignatureExpired

    from core.assinatura_service import normalizar_token_url

    token = normalizar_token_url(token)
    if not token:
        return None
    try:
        # max_age reforça o exp do payload (TTL alinhado à consulta).
        payload = loads(token, max_age=TOKEN_EXPIRACAO_HORAS * 3600)
    except (BadSignature, SignatureExpired, Exception):
        return None
    if payload.get("doc_type") != "foto_paciente":
        return None
    if payload.get("modulo") != MODULO:
        return None
    exp = payload.get("exp")
    if not exp or timezone.now().timestamp() > exp:
        return None
    for key in ("consulta_id", "patient_id", "loja_id"):
        if not payload.get(key):
            return None
    return payload


def build_link_foto(token: str, frontend_base: str | None = None, *, loja_id: int | None = None) -> str:
    """Link público com token na query (?t=); encurta para QR quando possível."""
    if frontend_base:
        base = frontend_base.rstrip("/")
    elif loja_id:
        from core.loja_public_url import loja_public_base_url

        base = loja_public_base_url(loja_id=loja_id)
    else:
        base = default_frontend_base_foto()
    full_url = f"{base}/enviar-foto?t={quote(token, safe='')}"
    try:
        from core.short_link import build_short_url

        short = build_short_url(full_url, ttl_days=1)
        if short and "/r/" in short:
            return short
    except Exception:
        pass
    return full_url


def frontend_base_permitido(origin: str | None) -> str | None:
    """Aceita origens LWK ou domínio customizado cadastrado."""
    raw = (origin or "").strip()
    if not raw:
        return None
    if "://" not in raw:
        raw = f"https://{raw.lstrip('/')}"
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    host = (parsed.hostname or "").lower()
    if host in (
        "beta.lwksistemas.com.br",
        "lwksistemas.com.br",
        "www.lwksistemas.com.br",
        "localhost",
        "127.0.0.1",
    ) or host.endswith(".lwksistemas.com.br"):
        return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    from core.loja_public_url import origem_dominio_customizado_permitida

    if origem_dominio_customizado_permitida(f"{parsed.scheme}://{parsed.netloc}"):
        return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    return None


def default_frontend_base_foto() -> str:
    """Retorna URL base do frontend para fotos quando não há Origin na requisição."""
    env = (getattr(settings, "LWK_ENVIRONMENT", "") or "").strip().lower()
    if env in ("staging", "beta", "homologacao", "homologação"):
        return "https://beta.lwksistemas.com.br"
    from core.loja_public_url import frontend_url_padrao

    return frontend_url_padrao()


def resolver_frontend_base_qr(request=None, frontend_origin: str | None = None) -> str | None:
    """Prioriza origem enviada pelo painel (beta vs produção)."""
    if request is not None:
        for candidate in (
            frontend_origin,
            getattr(request, "headers", {}).get("Origin") if hasattr(request, "headers") else None,
        ):
            base = frontend_base_permitido(candidate)
            if base:
                return base
        referer = getattr(request, "META", {}).get("HTTP_REFERER", "")
        if referer:
            ref = urlparse(referer)
            if ref.scheme and ref.netloc:
                base = frontend_base_permitido(f"{ref.scheme}://{ref.netloc}")
                if base:
                    return base
    elif frontend_origin:
        return frontend_base_permitido(frontend_origin)
    return None


def gerar_qr_foto(consulta, frontend_base: str | None = None) -> dict:
    from core.loja_public_url import loja_public_base_url, loja_usa_dominio_customizado
    from superadmin.models import Loja

    loja = None
    loja_id = getattr(consulta, "loja_id", None)
    if loja_id:
        loja = Loja.objects.using("default").select_related("plano").filter(pk=loja_id).first()
    # Domínio próprio da loja tem prioridade sobre Origin do painel.
    if loja_usa_dominio_customizado(loja):
        frontend_base = loja_public_base_url(loja)
    ambiente = resolve_ambiente_segment(frontend_base)
    token = gerar_token_foto(
        consulta.id,
        consulta.patient_id,
        consulta.loja_id,
        ambiente=ambiente,
    )
    url = build_link_foto(token, frontend_base, loja_id=loja_id)
    return {
        "token": token,
        "url": url,
        "qr_base64": qr_code_base64(url),
        "expira_em_horas": TOKEN_EXPIRACAO_HORAS,
    }


def ambiente_do_token_foto(payload: dict, request=None) -> str:
    """Ambiente do token QR (beta/producao); fallback pela origem da requisição."""
    amb = payload.get("ambiente")
    if amb in ("beta", "producao"):
        return amb
    base = resolver_frontend_base_qr(request) if request is not None else None
    return resolve_ambiente_segment(base)
