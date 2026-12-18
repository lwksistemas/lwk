"""Limites das páginas públicas da clínica. O IP e a contagem são da plataforma."""
from rest_framework.throttling import AnonRateThrottle

from core.client_ip import client_ip as _get_client_ip
from core.ip_limit import check_rate_limit

__all__ = [
    "PublicConfirmacaoThrottle",
    "PublicPacienteLookupThrottle",
    "PublicPdfThrottle",
    "_get_client_ip",
    "check_rate_limit",
]


class _IpDoProxyMixin:
    def get_ident(self, request):
        return _get_client_ip(request)


class PublicConfirmacaoThrottle(_IpDoProxyMixin, AnonRateThrottle):
    """30 req/min por IP — confirmação de agendamento pelo paciente."""

    scope = "public_confirmacao"
    rate = "30/min"


class PublicPdfThrottle(_IpDoProxyMixin, AnonRateThrottle):
    """30 req/min por IP — PDF público (recibo, orçamento, pedido, termo)."""

    scope = "public_pdf"
    rate = "30/min"


class PublicPacienteLookupThrottle(_IpDoProxyMixin, AnonRateThrottle):
    """10 req/hora por IP — lookup público de paciente no agendamento online."""

    scope = "public_paciente_lookup"
    rate = "10/hour"

