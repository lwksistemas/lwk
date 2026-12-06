"""Compat: re-exporta lista, detalhe e fluxo da consulta."""
from .consulta_detail import ConsultaDetailView
from .consulta_fluxo import (
    ConsultaAplicarProtocoloView,
    ConsultaCancelarView,
    ConsultaEmitirNfseView,
    ConsultaEstornarPagamentoView,
    ConsultaFinalizarView,
    ConsultaIniciarView,
    ConsultaReabrirView,
    ConsultaReceberView,
    ConsultaTrocarProfissionalView,
)
from .consulta_list import ConsultaListView, ConsultaResumoFinanceiroView

__all__ = [
    "ConsultaAplicarProtocoloView",
    "ConsultaCancelarView",
    "ConsultaDetailView",
    "ConsultaEmitirNfseView",
    "ConsultaEstornarPagamentoView",
    "ConsultaFinalizarView",
    "ConsultaIniciarView",
    "ConsultaListView",
    "ConsultaTrocarProfissionalView",
    "ConsultaResumoFinanceiroView",
    "ConsultaReabrirView",
    "ConsultaReceberView",
]
