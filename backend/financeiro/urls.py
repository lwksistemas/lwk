from django.urls import path

from .views import (
    CategoriaSituacaoView,
    CategoriaView,
    CategoriasImportarView,
    CategoriasSugestoesView,
    CategoriasView,
    ContaExtratoView,
    ContaSituacaoView,
    ContaView,
    ContasView,
    EncerrarOutrasSessoesView,
    EncerrarSessaoView,
    EuView,
    InstituicoesView,
    PainelView,
    SessoesView,
)

urlpatterns = [
    path("eu/", EuView.as_view(), name="financeiro-eu"),
    path("painel/", PainelView.as_view(), name="financeiro-painel"),
    path("instituicoes/", InstituicoesView.as_view(), name="financeiro-instituicoes"),
    path("categorias/", CategoriasView.as_view(), name="financeiro-categorias"),
    path("categorias/sugestoes/", CategoriasSugestoesView.as_view(), name="financeiro-categorias-sugestoes"),
    path("categorias/importar/", CategoriasImportarView.as_view(), name="financeiro-categorias-importar"),
    path("categorias/<int:pk>/", CategoriaView.as_view(), name="financeiro-categoria"),
    path("categorias/<int:pk>/situacao/", CategoriaSituacaoView.as_view(), name="financeiro-categoria-situacao"),
    path("contas/", ContasView.as_view(), name="financeiro-contas"),
    path("contas/<int:pk>/", ContaView.as_view(), name="financeiro-conta"),
    path("contas/<int:pk>/situacao/", ContaSituacaoView.as_view(), name="financeiro-conta-situacao"),
    path("contas/<int:pk>/extrato/", ContaExtratoView.as_view(), name="financeiro-conta-extrato"),
    path("sessoes/", SessoesView.as_view(), name="financeiro-sessoes"),
    path("sessoes/encerrar-outras/", EncerrarOutrasSessoesView.as_view(), name="financeiro-sessoes-outras"),
    path("sessoes/<str:session_id>/encerrar/", EncerrarSessaoView.as_view(), name="financeiro-sessoes-encerrar"),
]
