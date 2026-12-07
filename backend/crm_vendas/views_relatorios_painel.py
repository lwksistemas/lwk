"""GET /crm-vendas/relatorios/painel/ — uma aba por vez, só leitura."""
import logging

from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from tenants.middleware import get_current_loja_id

from .permissions import IsCrmTipoLoja
from .relatorios_painel import PainelRelatorioErro, montar_painel
from .relatorios_painel_xlsx import planilha_da_aba

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsCrmTipoLoja])
def relatorios_painel(request):
    if not get_current_loja_id():
        return Response({"detail": "Loja não identificada."}, status=400)
    formato = (request.query_params.get("formato") or "json").strip().lower()
    try:
        payload = montar_painel(request, request.query_params, para_excel=formato == "xlsx")
    except PainelRelatorioErro as exc:
        return Response({"detail": str(exc)}, status=exc.status)
    except Exception:
        logger.exception("Erro ao montar o painel de relatórios")
        return Response({"detail": "Não foi possível consultar o relatório."}, status=500)

    if formato == "xlsx":
        conteudo = planilha_da_aba(payload)
        resposta = HttpResponse(
            conteudo,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        aba = payload.get("aba") or "relatorio"
        resposta["Content-Disposition"] = f'attachment; filename="relatorio_{aba}.xlsx"'
        return resposta
    return Response(payload)
