"""Resolução pública de domínio customizado → loja."""
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.loja_public_url import normalizar_host, resolver_loja_por_dominio


class DominioCustomizadoResolveView(APIView):
    """GET /api/core/dominio-customizado/?host=agenda.clinicaharmonis.com.br"""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        host = normalizar_host(
            request.query_params.get("host")
            or request.META.get("HTTP_X_FORWARDED_HOST")
            or request.get_host()
        )
        if not host:
            return Response({"detail": "Informe host."}, status=400)
        loja = resolver_loja_por_dominio(host)
        if not loja:
            return Response({"detail": "Domínio não encontrado."}, status=404)
        return Response({
            "slug": loja.slug,
            "atalho": loja.atalho or "",
            "dominio": normalizar_host(loja.dominio_customizado),
            "nome": loja.nome,
        })
