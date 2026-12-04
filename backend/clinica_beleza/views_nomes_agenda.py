"""Views de Nomes de Agenda — Clínica da Beleza"""
import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .is_padrao_service import exclusivizar_padrao, garantir_primeiro_padrao
from .models import NomeAgenda
from .permissions import CLINICA_RECEPCAO
from .procedimentos_catalogo import is_tipo_agenda_sistema
from .serializers import NomeAgendaSerializer
from .views_base import GetObjectMixin

logger = logging.getLogger(__name__)


class NomeAgendaListView(APIView):
    """GET /clinica-beleza/nomes-agenda/ — lista nomes ativos da loja
    POST /clinica-beleza/nomes-agenda/ — cria novo nome
    """

    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        from core.loja_request import resolve_loja_id_from_request
        from tenants.middleware import get_current_tenant_db

        from .catalogo_service import garantir_nomes_agenda_padrao

        loja_id = resolve_loja_id_from_request(request)
        tenant_db = get_current_tenant_db()
        # O alias "default" é o schema público. A tabela da clínica fica no banco da loja.
        if loja_id and tenant_db and tenant_db != "default":
            try:
                garantir_nomes_agenda_padrao(tenant_db, int(loja_id))
            except Exception:
                logger.exception("Falha ao garantir tipos de agenda da loja %s", loja_id)
        queryset = NomeAgenda.objects.filter(is_active=True).order_by("nome")
        return Response(NomeAgendaSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = NomeAgendaSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            garantir_primeiro_padrao(NomeAgenda, instance)
            return Response(NomeAgendaSerializer(instance).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class NomeAgendaDetailView(GetObjectMixin, APIView):
    """GET / PUT / PATCH / DELETE /clinica-beleza/nomes-agenda/<pk>/"""

    permission_classes = CLINICA_RECEPCAO
    model_class = NomeAgenda
    not_found_message = "Tipo de agenda não encontrado"

    def get(self, request, pk):
        obj, error = self.object_or_404(pk)
        if error:
            return error
        return Response(NomeAgendaSerializer(obj).data)

    def _update(self, request, pk):
        obj, error = self.object_or_404(pk)
        if error:
            return error
        serializer = NomeAgendaSerializer(obj, data=request.data, partial=True)
        if serializer.is_valid():
            instance = serializer.save()
            exclusivizar_padrao(NomeAgenda, instance)
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, pk):
        return self._update(request, pk)

    def patch(self, request, pk):
        return self._update(request, pk)

    def delete(self, request, pk):
        obj, error = self.object_or_404(pk)
        if error:
            return error
        if is_tipo_agenda_sistema(obj.nome):
            return Response(
                {"detail": "Consulta, Retorno, Protocolo e Pacote são tipos padrão do sistema e não podem ser removidos."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        obj.is_active = False
        obj.save(update_fields=["is_active", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)
