"""Importa o PDF de repasse na emissão da NFS-e e devolve o arquivo na listagem."""
from django.http import HttpResponse
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from nfse_integration.permissoes_loja import PodeOperarNFSe
from tenants.middleware import get_current_loja_id

from .catalogo_pdf import CatalogoPdfError
from .models import RepassePrestadora
from .repasse_service import importar_repasse, texto_do_repasse


class RepassePdfImportarView(APIView):
    """POST /crm-vendas/repasses/importar/ — lê o PDF e grava os beneficiários no repasse."""

    permission_classes = [IsAuthenticated, PodeOperarNFSe]
    parser_classes = [MultiPartParser]
    action = "emitir"

    def post(self, request):
        loja_id = get_current_loja_id()
        if not loja_id:
            return Response({"detail": "Loja não identificada."}, status=400)
        arquivo = request.FILES.get("arquivo") or request.FILES.get("file")
        if arquivo is None:
            return Response({"detail": "Envie o PDF do repasse."}, status=400)
        nome = (arquivo.name or "").lower()
        if arquivo.content_type not in ("application/pdf", "application/octet-stream") and not nome.endswith(".pdf"):
            return Response({"detail": "Envie um arquivo PDF."}, status=400)
        try:
            prestadora_id = int(request.data.get("prestadora_id"))
        except (TypeError, ValueError):
            return Response({"detail": "Escolha a prestadora que receberá a nota."}, status=400)
        try:
            repasse, aviso = importar_repasse(loja_id, prestadora_id, arquivo.read(), arquivo.name or "")
        except CatalogoPdfError as exc:
            return Response({"detail": str(exc)}, status=400)
        linhas = repasse.beneficiarios or []
        return Response({
            "id": repasse.id,
            "numero": repasse.numero,
            "competencia": repasse.competencia,
            "periodo_inicio": repasse.periodo_inicio.isoformat() if repasse.periodo_inicio else "",
            "periodo_fim": repasse.periodo_fim.isoformat() if repasse.periodo_fim else "",
            "valor": f"{repasse.valor_total:.2f}",
            "quantidade": len(linhas),
            "descricao": texto_do_repasse(repasse),
            "aviso": aviso,
            "beneficiarios": [
                {
                    "nome": item.get("nome") or "",
                    "comissao": item.get("comissao") or "",
                    "competencia": item.get("competencia") or "",
                }
                for item in linhas
            ],
        })


def _nome_pdf(repasse: RepassePrestadora) -> str:
    bruto = (repasse.arquivo_nome or "").replace("\\", "/").split("/")[-1]
    seguro = "".join(caractere for caractere in bruto if caractere.isalnum() or caractere in "._- ").strip()
    if not seguro.lower().endswith(".pdf"):
        seguro = f"repasse_{repasse.numero or repasse.id}.pdf"
    return seguro


class RepassePdfNotaView(APIView):
    """GET /crm-vendas/repasses/nota/<nfse_id>/pdf/ — PDF importado naquela nota."""

    permission_classes = [IsAuthenticated, PodeOperarNFSe]
    action = "download_pdf"

    def get(self, request, nfse_id):
        loja_id = get_current_loja_id()
        if not loja_id:
            return Response({"detail": "Loja não identificada."}, status=400)
        repasse = (
            RepassePrestadora.objects.filter(loja_id=loja_id, nfse_id=nfse_id)
            .order_by("-id")
            .first()
        )
        if repasse is None or not repasse.arquivo:
            return Response({"detail": "Esta nota não tem PDF de repasse."}, status=404)
        nome = _nome_pdf(repasse)
        resposta = HttpResponse(bytes(repasse.arquivo), content_type="application/pdf")
        resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        return resposta
