"""Resolução pública de domínio customizado → loja."""
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.loja_public_url import normalizar_host, resolver_loja_por_dominio


class DominioCustomizadoResolveView(APIView):
    """GET /api/core/dominio-customizado/?host=app.clinicaharmonis.com.br"""

    permission_classes = [AllowAny]
    authentication_classes = []
    # Middleware Next chama a cada navegação — não usar o teto anon global.
    throttle_classes = []

    def get(self, request):
        host = normalizar_host(
            request.query_params.get("host")
            or request.META.get("HTTP_X_FORWARDED_HOST")
            or request.get_host()
        )
        if not host:
            return Response({"detail": "Informe host."}, status=400)
        resolved = resolver_loja_por_dominio(host)
        if not resolved:
            return Response({"detail": "Domínio não encontrado."}, status=404)
        loja, tipo = resolved
        resp = Response({
            "slug": loja.slug,
            "atalho": loja.atalho or "",
            "dominio": host,
            "nome": loja.nome,
            "tipo": tipo,
        })
        resp["Cache-Control"] = "public, max-age=120"
        return resp
