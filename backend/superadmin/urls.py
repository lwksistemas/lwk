from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views_nfse as nfse_views
from .auth_views_secure import SecureLoginView, SecureLogoutView
from .financeiro_views import (
    FinanceiroLojaViewSet as FinanceiroViewSet,
)
from .financeiro_views import (
    PagamentoLojaViewSet as PagamentoViewSet,
)
from .financeiro_views import (
    dashboard_financeiro_loja,
    decidir_degustacao_loja,
    financeiro_unificado,
    nf_baixar_por_payment,
    nf_cancelar_por_payment,
    nf_reenviar_por_payment,
    nf_xml_por_payment,
    renovar_assinatura_loja,
    renovar_financeiro_por_id,
)
from .views import (
    EmailRetryViewSet,
    EstatisticasAuditoriaViewSet,
    FinanceiroLojaViewSet,
    HistoricoAcessoGlobalViewSet,
    LoginConfigSistemaViewSet,  # ✅ NOVO: Configuração de login do sistema
    LojaViewSet,
    PagamentoLojaViewSet,
    PlanoAssinaturaPublicoViewSet,
    PlanoAssinaturaViewSet,
    TipoLojaPublicoViewSet,  # ✅ NOVO: ViewSets públicos
    TipoLojaViewSet,
    UsuarioSistemaViewSet,
    ViolacaoSegurancaViewSet,
    capacidade_alertas,
    capacidade_atual,
    capacidade_servicos,
    capacidade_crescimento,
    capacidade_historico,
    capacidade_midia,
    capacidade_servidores,
    excluir_midia_arquivo,
    health_check,  # ✅ NOVO v750
    listar_midia_arquivos,
    listar_midia_pastas,
    listar_midia_tenants,
    listar_storage_lojas,
    login_config_sistema_publico,
    mercadopago_config,
    mercadopago_test,
    mercadopago_webhook,
    confirmar_recuperacao_senha_loja,
    recuperar_senha_loja,
    sync_mercadopago_loja,
    verificar_storage_loja,  # ✅ NOVO v738
    verificar_storage_todas,
)
from .views import lockouts as lockout_views
from .views.backup_midia_publica import backup_midia_publica
from .views.cora import cora_config, cora_test, cora_webhook
from .views.whatsapp_painel import (
    WhatsappFalhasLojaView,
    WhatsappPainelView,
    WhatsappParceiroChaveRevogarView,
    WhatsappParceiroChaveView,
    WhatsappParceiroCreateView,
)
from .views_security_enhancements import SecurityDashboardViewSet  # ✅ NOVO: Melhorias de segurança

router = DefaultRouter()
router.register(r"tipos-loja", TipoLojaViewSet, basename="tipo-loja")
router.register(r"planos", PlanoAssinaturaViewSet, basename="plano")
router.register(r"lojas", LojaViewSet, basename="loja")
router.register(r"financeiro", FinanceiroLojaViewSet, basename="financeiro")
router.register(r"pagamentos", PagamentoLojaViewSet, basename="pagamento")
router.register(r"usuarios", UsuarioSistemaViewSet, basename="usuario-sistema")
router.register(r"emails-retry", EmailRetryViewSet, basename="email-retry")
router.register(r"historico-acessos", HistoricoAcessoGlobalViewSet, basename="historico-acessos")
router.register(r"violacoes-seguranca", ViolacaoSegurancaViewSet, basename="violacao-seguranca")
router.register(r"estatisticas-auditoria", EstatisticasAuditoriaViewSet, basename="estatisticas-auditoria")
router.register(r"security-dashboard", SecurityDashboardViewSet, basename="security-dashboard")  # ✅ NOVO: Dashboard de segurança
router.register(r"login-config-sistema", LoginConfigSistemaViewSet, basename="login-config-sistema")  # ✅ NOVO: Config login sistema

# Rotas específicas para dashboard financeiro das lojas
router.register(r"loja-financeiro", FinanceiroViewSet, basename="loja-financeiro")
router.register(r"loja-pagamentos", PagamentoViewSet, basename="loja-pagamentos")

# ✅ NOVO: Router público para cadastro de lojas (sem autenticação)
public_router = DefaultRouter()
public_router.register(r"tipos-loja", TipoLojaPublicoViewSet, basename="public-tipo-loja")
public_router.register(r"planos", PlanoAssinaturaPublicoViewSet, basename="public-plano")

# IMPORTANTE: Rotas públicas devem vir ANTES do include do router
urlpatterns = [
    # Health Check (público para load balancer)
    path("health/", health_check, name="health-check"),

    # Autenticação
    path("login/", SecureLoginView.as_view(), name="superadmin-login"),
    path("logout/", SecureLogoutView.as_view(), name="superadmin-logout"),

    # ✅ NOVO: Rotas públicas para cadastro de lojas (sem autenticação)
    path("public/", include(public_router.urls)),

    # ✅ NOVO: Endpoint público para configuração de login do sistema
    path("public/login-config-sistema/<str:tipo>/", login_config_sistema_publico, name="login-config-sistema-publico"),
    path("public/backup-midia/<path:token>/", backup_midia_publica, name="backup-midia-publica"),

    # Outras rotas públicas
    path("lojas/recuperar_senha/", recuperar_senha_loja, name="loja-recuperar-senha"),
    path(
        "lojas/confirmar_recuperacao_senha/",
        confirmar_recuperacao_senha_loja,
        name="loja-confirmar-recuperacao-senha",
    ),
    path("loja/<str:loja_slug>/financeiro/renovar/", renovar_assinatura_loja, name="renovar-financeiro-loja"),
    path("loja/<str:loja_slug>/financeiro/degustacao/", decidir_degustacao_loja, name="decidir-degustacao-loja"),
    path("loja/<str:loja_slug>/financeiro/", dashboard_financeiro_loja, name="dashboard-financeiro-loja"),
    path("loja-financeiro/<int:financeiro_id>/renovar/", renovar_financeiro_por_id, name="loja-financeiro-renovar"),
    path("financeiro-unificado/", financeiro_unificado, name="financeiro-unificado"),

    # Endpoints de Nota Fiscal por payment_id (para histórico de pagamentos)
    path("nf/<str:payment_id>/baixar/", nf_baixar_por_payment, name="nf-baixar-por-payment"),
    path("nf/<str:payment_id>/reenviar/", nf_reenviar_por_payment, name="nf-reenviar-por-payment"),
    path("nf/<str:payment_id>/cancelar/", nf_cancelar_por_payment, name="nf-cancelar-por-payment"),
    path("nf/<str:payment_id>/xml/", nf_xml_por_payment, name="nf-xml-por-payment"),

    # NFS-e emitidas (listagem superadmin)
    path("nfse-emitidas/", nfse_views.listar_nfse_emitidas, name="nfse-emitidas"),
    path("nfse-emitidas/emitir-manual/", nfse_views.emitir_nfse_manual, name="nfse-emitir-manual"),
    path("nfse-emitidas/lojas/", nfse_views.listar_lojas_para_nfse, name="nfse-lojas"),
    path("nfse-emitidas/<int:nfse_id>/xml/", nfse_views.nfse_xml, name="nfse-xml"),
    path("nfse-emitidas/<int:nfse_id>/debug/", nfse_views.nfse_debug, name="nfse-debug"),
    path("nfse-emitidas/<int:nfse_id>/cancelar/", nfse_views.nfse_cancelar, name="nfse-cancelar"),
    path("nfse-emitidas/<int:nfse_id>/pdf/", nfse_views.nfse_download_pdf, name="nfse-download-pdf"),
    path("nfse-emitidas/<int:nfse_id>/reenviar/", nfse_views.nfse_reenviar, name="nfse-reenviar"),
    path("nfse-emitidas/<int:nfse_id>/whatsapp/", nfse_views.nfse_enviar_whatsapp, name="nfse-whatsapp"),
    path("nfse-emitidas/<int:nfse_id>/excluir/", nfse_views.nfse_excluir, name="nfse-excluir"),
    path("nfse-emitidas/<int:nfse_id>/debug-url/", nfse_views.nfse_debug_url, name="nfse-debug-url"),
    path("mercadopago-config/", mercadopago_config, name="mercadopago-config"),
    path("mercadopago-config/test/", mercadopago_test, name="mercadopago-config-test"),
    path("mercadopago-webhook/", mercadopago_webhook, name="mercadopago-webhook"),
    path("cora-config/", cora_config, name="cora-config"),
    path("cora-config/test/", cora_test, name="cora-config-test"),
    path("cora-webhook", cora_webhook),
    path("cora-webhook/", cora_webhook, name="cora-webhook"),
    path("sync-mercadopago/", sync_mercadopago_loja, name="sync-mercadopago"),

    # ✅ Lockouts (bloqueios de login)
    path("lockouts/", lockout_views.listar_lockouts, name="lockouts-list"),
    path("lockouts/<str:username>/", lockout_views.desbloquear_conta, name="lockouts-unlock"),

    # ✅ NOVO v738: Rotas de monitoramento de storage
    path("lojas/<int:loja_id>/verificar-storage/", verificar_storage_loja, name="verificar-storage-loja"),
    path("storage/verificar-todas/", verificar_storage_todas, name="verificar-storage-todas"),
    path("storage/", listar_storage_lojas, name="listar-storage-lojas"),

    # Capacidade dos servidores Magalu (CPU/RAM/disco) — só superadmin
    path("capacidade/servidores/", capacidade_servidores, name="capacidade-servidores"),
    path("capacidade/atual/", capacidade_atual, name="capacidade-atual"),
    path("capacidade/servicos/", capacidade_servicos, name="capacidade-servicos"),
    path("capacidade/historico/", capacidade_historico, name="capacidade-historico"),
    path("capacidade/alertas/", capacidade_alertas, name="capacidade-alertas"),
    path("capacidade/crescimento/", capacidade_crescimento, name="capacidade-crescimento"),
    path("capacidade/midia/", capacidade_midia, name="capacidade-midia"),

    # Servidor de mídia (pastas por CPF/CNPJ)
    path("midia/", listar_midia_tenants, name="listar-midia-tenants"),
    path("midia/<str:tenant>/", listar_midia_pastas, name="listar-midia-pastas"),
    path("midia/<str:tenant>/delete/<path:filepath>/", excluir_midia_arquivo, name="excluir-midia-arquivo"),
    path("midia/<str:tenant>/<path:folder>/", listar_midia_arquivos, name="listar-midia-arquivos"),

    # WhatsApp (Evolution dedicada + parceiros)
    path("whatsapp/painel/", WhatsappPainelView.as_view(), name="whatsapp-painel"),
    path("whatsapp/falhas/<int:loja_id>/", WhatsappFalhasLojaView.as_view(), name="whatsapp-falhas-loja"),
    path("whatsapp/parceiros/", WhatsappParceiroCreateView.as_view(), name="whatsapp-parceiros-create"),
    path("whatsapp/parceiros/<int:customer_id>/chaves/", WhatsappParceiroChaveView.as_view(), name="whatsapp-parceiros-chave"),
    path(
        "whatsapp/parceiros/<int:customer_id>/chaves/<int:key_id>/revogar/",
        WhatsappParceiroChaveRevogarView.as_view(),
        name="whatsapp-parceiros-chave-revogar",
    ),

    # Configuração da Homepage (CRUD)
    path("homepage/", include("homepage.urls_admin")),

    path("", include(router.urls)),
]
