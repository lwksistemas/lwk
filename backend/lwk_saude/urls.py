from django.urls import path

from .views import (
    CelularMedicoesView,
    CelularParearView,
    CelularStatusView,
    DispositivoRevogarView,
    PainelView,
    PessoaDetailView,
    PessoaListCreateView,
    PessoaPareamentoView,
    PessoaPdfView,
    PessoaResumoView,
)

urlpatterns = [
    path("painel/", PainelView.as_view(), name="saude-painel"),
    path("pessoas/", PessoaListCreateView.as_view(), name="saude-pessoas"),
    path("pessoas/<int:pk>/", PessoaDetailView.as_view(), name="saude-pessoa"),
    path("pessoas/<int:pk>/resumo/", PessoaResumoView.as_view(), name="saude-pessoa-resumo"),
    path("pessoas/<int:pk>/relatorio-pdf/", PessoaPdfView.as_view(), name="saude-pessoa-pdf"),
    path("pessoas/<int:pk>/pareamento/", PessoaPareamentoView.as_view(), name="saude-pessoa-pareamento"),
    path("dispositivos/<int:pk>/", DispositivoRevogarView.as_view(), name="saude-dispositivo"),
    # Celular (sem JWT). Prefixo público no SecurityIsolationMiddleware.
    path("celular/parear/", CelularParearView.as_view(), name="saude-celular-parear"),
    path("celular/status/", CelularStatusView.as_view(), name="saude-celular-status"),
    path("celular/medicoes/", CelularMedicoesView.as_view(), name="saude-celular-medicoes"),
]
