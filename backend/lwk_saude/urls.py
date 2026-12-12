from django.urls import path

from .views import (
    AlertaListView,
    CelularMedicoesView,
    CelularParearView,
    CelularStatusView,
    ContatoDetailView,
    ContatoListCreateView,
    ContatoTesteView,
    DispositivoListView,
    DispositivoRevogarView,
    PainelView,
    PessoaDestinosView,
    PessoaDetailView,
    PessoaListCreateView,
    PessoaMedicoesView,
    PessoaPareamentoView,
    PessoaPdfView,
    PessoaResumoView,
    PessoaSincronizacaoView,
)

urlpatterns = [
    path("painel/", PainelView.as_view(), name="saude-painel"),
    path("pessoas/", PessoaListCreateView.as_view(), name="saude-pessoas"),
    path("pessoas/<int:pk>/", PessoaDetailView.as_view(), name="saude-pessoa"),
    path("pessoas/<int:pk>/resumo/", PessoaResumoView.as_view(), name="saude-pessoa-resumo"),
    path("pessoas/<int:pk>/relatorio-pdf/", PessoaPdfView.as_view(), name="saude-pessoa-pdf"),
    path("pessoas/<int:pk>/pareamento/", PessoaPareamentoView.as_view(), name="saude-pessoa-pareamento"),
    path("dispositivos/", DispositivoListView.as_view(), name="saude-dispositivos"),
    path("dispositivos/<int:pk>/", DispositivoRevogarView.as_view(), name="saude-dispositivo"),
    path("contatos/", ContatoListCreateView.as_view(), name="saude-contatos"),
    path("contatos/<int:pk>/", ContatoDetailView.as_view(), name="saude-contato"),
    path("contatos/<int:pk>/teste/", ContatoTesteView.as_view(), name="saude-contato-teste"),
    path("pessoas/<int:pk>/destinos/", PessoaDestinosView.as_view(), name="saude-pessoa-destinos"),
    path("pessoas/<int:pk>/medicoes/", PessoaMedicoesView.as_view(), name="saude-pessoa-medicoes"),
    path("pessoas/<int:pk>/sincronizacao/", PessoaSincronizacaoView.as_view(), name="saude-pessoa-sincronizacao"),
    path("alertas/", AlertaListView.as_view(), name="saude-alertas"),
    # Celular (sem JWT). Prefixo público no SecurityIsolationMiddleware.
    path("celular/parear/", CelularParearView.as_view(), name="saude-celular-parear"),
    path("celular/status/", CelularStatusView.as_view(), name="saude-celular-status"),
    path("celular/medicoes/", CelularMedicoesView.as_view(), name="saude-celular-medicoes"),
]
