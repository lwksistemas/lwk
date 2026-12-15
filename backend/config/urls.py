from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse, HttpResponseNotFound, HttpResponseRedirect, JsonResponse
from django.urls import include, path

from core.media_views import media_delete, media_upload
from core.views_dominio import DominioCustomizadoResolveView


def favicon_empty(_request):
    """Evita 500 quando browser/bots pedem /favicon.ico na API."""
    return HttpResponse(status=204)


def short_link_redirect(_request, code: str):
    """Redireciona /r/<code>/ para a URL completa correspondente.
    Usado para encurtar links longos de assinatura enviados via WhatsApp.
    """
    from clinica_beleza.throttles import check_rate_limit
    if not check_rate_limit(_request, "short_link", "60/min"):
        return HttpResponse("Muitas tentativas.", status=429)
    from core.short_link import resolve_short_link
    full_url = resolve_short_link(code)
    if not full_url:
        return HttpResponseNotFound("Link expirado ou inválido.")
    return HttpResponseRedirect(full_url)
from config.api_schema_views import (
    ProtectedSpectacularAPIView,
    ProtectedSpectacularSwaggerView,
)
from superadmin.token_refresh_view import SessionAwareTokenRefreshView
from superadmin.views import atalho_redirect  # ✅ NOVO v1421: Redirecionamento por atalho


def api_root(request):
    """API Root - Informações do sistema"""
    payload = {
        "sistema": "LWK Sistemas",
        "versao": "1.0.0",
        "status": "online",
        "endpoints": {
            "admin": "/admin/",
            "auth": {
                "superadmin_login": "/api/auth/superadmin/login/",
                "suporte_login": "/api/auth/suporte/login/",
                "loja_login": "/api/auth/loja/login/",
                "refresh": "/api/auth/token/refresh/",
                "logout": "/api/auth/logout/",
            },
            "superadmin": "/api/superadmin/",
            "suporte": "/api/suporte/",
            "stores": "/api/stores/",
            "products": "/api/products/",
            "asaas": "/api/asaas/",
            "clinica_beleza": "/api/clinica-beleza/",
            "salao_cabeleireiro": "/api/salao-cabeleireiro/",
            "lwk_saude": "/api/lwk-saude/",
            "notificacoes": "/api/notificacoes/",
            "push": "/api/push/",
            "crm_vendas": "/api/crm-vendas/",
            "homepage": "/api/homepage/",
            "whatsapp": "/api/whatsapp/",
            "whatsapp_v1": "/api/whatsapp/v1/me/",
            "whatsapp_v1_numeros": "/api/whatsapp/v1/numeros/",
            "whatsapp_v1_mensagens": "/api/whatsapp/v1/mensagens/",
        },
        "documentacao": "Sistema Multi-Tenant para gestão de lojas",
    }
    if getattr(settings, "SERVE_API_SCHEMA", settings.DEBUG):
        payload["schema"] = "/api/schema/"
        payload["swagger_ui"] = "/api/schema/swagger-ui/"
    return JsonResponse(payload)

from lwk_saude.views import ConfirmarCurtoView  # noqa: E402  link curto do familiar

urlpatterns = [
    path("favicon.ico", favicon_empty, name="favicon"),
    path("r/<str:code>/", short_link_redirect, name="short_link_redirect"),
    path("", api_root, name="api_root"),  # Rota raiz
    path("api/", api_root, name="api_info"),  # Informações da API
    path("admin/", admin.site.urls),

    # Autenticação JWT SEGURA com isolamento por grupo
    path("api/auth/", include("config.urls_auth")),  # Rotas de autenticação
    path("api/auth/token/refresh/", SessionAwareTokenRefreshView.as_view(), name="token_refresh"),

    # APIs
    path("api/stores/", include("stores.urls")),
    path("api/products/", include("products.urls")),
    path("api/suporte/", include("suporte.urls")),
    path("api/superadmin/", include("superadmin.urls")),  # API Super Admin
    path("api/asaas/", include("asaas_integration.urls")),  # API Asaas

    # APIs dos tipos de app
    path("api/clinica-beleza/", include("clinica_beleza.urls")),
    path("api/salao-cabeleireiro/", include("salao_cabeleireiro.urls")),
    path("api/lwk-saude/", include("lwk_saude.urls")),
    # Link curto de confirmação do familiar (LWK Saúde).
    path("api/c/<str:codigo>/", ConfirmarCurtoView.as_view(), name="saude-confirmar-curto"),
    path("api/whatsapp/", include("whatsapp.urls")),
    path("api/notificacoes/", include("notificacoes.urls")),
    path("api/push/", include("push.urls")),
    path("api/crm-vendas/", include("crm_vendas.urls")),
    path("api/homepage/", include("homepage.urls")),
    path("api/site/", include("homepage.urls_site")),
    path("api/", include("nfse_integration.urls")),  # API NFS-e

    # API de mídia
    path("api/media/upload/", media_upload, name="media-upload"),
    path("api/media/delete/", media_delete, name="media-delete"),
    path(
        "api/core/dominio-customizado/",
        DominioCustomizadoResolveView.as_view(),
        name="dominio-customizado-resolve",
    ),

    # ✅ NOVO v1421: Redirecionamento por atalho (deve vir por último)
    # Esta rota captura atalhos simples como /felix, /harmonis, etc.
    # e redireciona para a URL completa da loja
    # IMPORTANTE: Vem por último para não conflitar com outras rotas
    path("<str:atalho>/", atalho_redirect, name="atalho_redirect"),
]

if getattr(settings, "SERVE_API_SCHEMA", settings.DEBUG):
    urlpatterns = [
        path("api/schema/", ProtectedSpectacularAPIView.as_view(), name="schema"),
        path(
            "api/schema/swagger-ui/",
            ProtectedSpectacularSwaggerView.as_view(url_name="schema"),
            name="swagger-ui",
        ),
    ] + urlpatterns
