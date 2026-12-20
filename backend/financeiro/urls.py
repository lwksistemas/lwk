from django.urls import path

from .views import EuView, PainelView

urlpatterns = [
    path("eu/", EuView.as_view(), name="financeiro-eu"),
    path("painel/", PainelView.as_view(), name="financeiro-painel"),
]
