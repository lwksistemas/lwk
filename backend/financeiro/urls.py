from django.urls import path

from .views import EncerrarOutrasSessoesView, EncerrarSessaoView, EuView, PainelView, SessoesView

urlpatterns = [
    path("eu/", EuView.as_view(), name="financeiro-eu"),
    path("painel/", PainelView.as_view(), name="financeiro-painel"),
    path("sessoes/", SessoesView.as_view(), name="financeiro-sessoes"),
    path("sessoes/encerrar-outras/", EncerrarOutrasSessoesView.as_view(), name="financeiro-sessoes-outras"),
    path("sessoes/<str:session_id>/encerrar/", EncerrarSessaoView.as_view(), name="financeiro-sessoes-encerrar"),
]
