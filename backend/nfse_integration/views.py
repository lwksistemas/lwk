"""Views para NFS-e
"""
import logging

from django.db import models
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from superadmin.models import Loja
from tenants.middleware import get_current_loja_id, get_current_tenant_db

from .emissao import ContaTomadorNaoEncontrada
from .mensagens_erro import ERR_NFSE_OPERACAO, ERR_NFSE_PDF
from .loja_nfse_api import (
    ExclusaoNFSeLojaError,
    ReenvioNFSeLojaError,
    enviar_whatsapp_nfse_loja,
    processar_cancelamento_nfse_loja,
    processar_emissao_nfse_loja,
    recuperar_nfse_issnet_loja,
    reenviar_email_nfse_loja,
    sincronizar_nfse_asaas_loja,
    sincronizar_nfse_issnet_loja,
    validar_exclusao_nfse_loja,
    xml_nfse_conteudo,
)
from .models import NFSe
from .pdf_download import resolver_download_pdf_loja
from .permissoes_loja import PodeOperarNFSe
from .serializers import CancelarNFSeSerializer, EmitirNFSeSerializer, NFSeSerializer
from .tomador_busca import buscar_tomador_nfse_loja
from .xml_nfse_loja import resolver_xml_nfse_loja

logger = logging.getLogger(__name__)


def _anotar_repasse_se_houver(queryset, loja_id: int):
    """Marca nota com PDF de repasse só no CRM, e só se a tabela já existir.

    Clínica não tem esse cadastro. Sem a tabela, a lista inteira quebrava.
    """
    try:
        from superadmin.models import Loja
        from superadmin.services.database_schema_service import tipo_usa_app

        loja = Loja.objects.using("default").select_related("tipo_loja").filter(pk=loja_id).first()
        slug = (loja.tipo_loja.slug if loja and loja.tipo_loja else "") or ""
        if not tipo_usa_app(slug, "crm_vendas"):
            return queryset
        from django.db import connections
        from tenants.middleware import get_current_tenant_db

        db = get_current_tenant_db()
        if not db or db == "default":
            return queryset
        with connections[db].cursor() as cur:
            cur.execute("SELECT to_regclass(%s)", ["crm_repasse_prestadora"])
            row = cur.fetchone()
            if not row or not row[0]:
                return queryset
    except Exception:
        logger.exception("NFSe: repasse indisponível na loja %s", loja_id)
        return queryset

    from django.db.models import Exists, OuterRef
    from crm_vendas.models import RepassePrestadora

    return queryset.annotate(
        tem_repasse=Exists(
            RepassePrestadora.objects.filter(loja_id=loja_id, nfse_id=OuterRef("pk")),
        ),
    )


class NFSeViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet para NFS-e.

    Endpoints:
    - GET /api/nfse/ - Listar NFS-e emitidas
    - GET /api/nfse/{id}/ - Detalhes de uma NFS-e
    - POST /api/nfse/emitir/ - Emitir nova NFS-e
    - POST /api/nfse/{id}/cancelar/ - Cancelar NFS-e
    - POST /api/nfse/{id}/reenviar_email/ - Reenviar email da NFS-e
    - POST /api/nfse/{id}/enviar_whatsapp/ - Enviar link oficial da NFS-e por WhatsApp
    - DELETE /api/nfse/{id}/ - Excluir NFS-e (apenas da loja atual)
    """

    serializer_class = NFSeSerializer
    permission_classes = [IsAuthenticated, PodeOperarNFSe]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        db_name = get_current_tenant_db()
        if db_name and db_name != "default":
            try:
                from .schema_patch import patch_nfse_asaas_columns_if_missing

                patch_nfse_asaas_columns_if_missing(db_name)
            except Exception as e:
                logger.exception(
                    "NFSe: falha ao aplicar patch de colunas Asaas no tenant %s: %s",
                    db_name,
                    e,
                )

    def get_queryset(self):
        loja_id = get_current_loja_id()
        if not loja_id:
            return NFSe.objects.none()

        queryset = NFSe.objects.filter(loja_id=loja_id).order_by("-data_emissao")
        queryset = _anotar_repasse_se_houver(queryset, loja_id)

        status_filter = self.request.query_params.get("status")
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        from core.search_utils import sanitize_search_term

        tomador = self.request.query_params.get("tomador")
        busca = sanitize_search_term(self.request.query_params.get("busca") or tomador)
        if busca:
            queryset = queryset.filter(
                models.Q(tomador_nome__icontains=busca)
                | models.Q(tomador_cpf_cnpj__icontains=busca)
                | models.Q(numero_nf__icontains=busca),
            )

        return queryset

    @action(detail=False, methods=["get"], url_path="buscar-tomador")
    def buscar_tomador(self, request):
        """Busca tomador por CPF/CNPJ no CRM ou em NFS-e já emitidas."""
        from tenants.middleware import ensure_loja_context

        ensure_loja_context(request)
        loja_id = get_current_loja_id()
        if not loja_id:
            return Response(
                {"encontrado": False, "error": "Loja não identificada"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        documento = (request.query_params.get("documento") or "").strip()
        if not documento:
            return Response(
                {"encontrado": False, "error": "Informe o CPF ou CNPJ do tomador."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            resultado = buscar_tomador_nfse_loja(loja_id, documento)
            if resultado:
                return Response(resultado)
            return Response({"encontrado": False})
        except Exception as e:
            logger.exception("Erro ao buscar tomador NFS-e: %s", e)
            return Response(
                {"encontrado": False, "error": "Erro ao buscar cliente no cadastro."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _obter_loja_atual(self):
        loja_id = get_current_loja_id()
        if not loja_id:
            return None, None
        return loja_id, Loja.objects.get(id=loja_id)

    @action(detail=False, methods=["post"])
    def emitir(self, request):
        serializer = EmitirNFSeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            loja_id, loja = self._obter_loja_atual()
            if not loja_id:
                return Response(
                    {"error": "Loja não identificada"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            body, http_status = processar_emissao_nfse_loja(
                loja, loja_id, serializer.validated_data,
            )
            return Response(body, status=http_status)

        except ContaTomadorNaoEncontrada as exc:
            return Response(
                {"error": f"Conta {exc.conta_id} não encontrada"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            logger.exception("Erro ao emitir NFS-e: %s", e)
            return Response({"error": "Não foi possível concluir a operação da nota. Tente de novo. Se repetir, avise o suporte."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=False, methods=["post"], url_path="recuperar-issnet")
    def recuperar_issnet(self, request):
        """Recupera NFS-e emitida no ISSNet que não consta no CRM (por RPS ou número da NF)."""
        try:
            loja_id, loja = self._obter_loja_atual()
            if not loja_id:
                return Response(
                    {"error": "Loja não identificada"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            numero_rps = request.data.get("numero_rps")
            numero_nf = (request.data.get("numero_nf") or "").strip() or None
            rps_int = None
            if numero_rps is not None and str(numero_rps).strip() != "":
                try:
                    rps_int = int(numero_rps)
                except (TypeError, ValueError):
                    return Response(
                        {"error": "Número do RPS inválido."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            body, http_status = recuperar_nfse_issnet_loja(
                loja,
                loja_id,
                numero_rps=rps_int,
                numero_nf=numero_nf,
            )
            return Response(body, status=http_status)
        except Exception as e:
            logger.exception("Erro ao recuperar NFS-e do ISSNet: %s", e)
            return Response({"error": "Não foi possível concluir a operação da nota. Tente de novo. Se repetir, avise o suporte."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        serializer = CancelarNFSeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            nfse = self.get_object()
            _, loja = self._obter_loja_atual()
            body, http_status = processar_cancelamento_nfse_loja(
                loja,
                nfse,
                serializer.validated_data["motivo"],
                request.data.get("codigo_cancelamento", "1"),
            )
            return Response(body, status=http_status)
        except Exception as e:
            logger.exception("Erro ao cancelar NFS-e: %s", e)
            return Response({"error": "Não foi possível concluir a operação da nota. Tente de novo. Se repetir, avise o suporte."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=["post"], url_path="sincronizar-asaas")
    def sincronizar_asaas(self, request, pk=None):
        try:
            nfse = self.get_object()
            loja_id, _loja = self._obter_loja_atual()
            body, http_status = sincronizar_nfse_asaas_loja(nfse, loja_id)
            return Response(body, status=http_status)
        except Exception as e:
            logger.exception("Erro ao sincronizar NFS-e com Asaas: %s", e)
            return Response({"error": "Não foi possível concluir a operação da nota. Tente de novo. Se repetir, avise o suporte."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=["post"], url_path="sincronizar-issnet")
    def sincronizar_issnet(self, request, pk=None):
        try:
            nfse = self.get_object()
            loja_id, loja = self._obter_loja_atual()
            if not loja_id:
                return Response(
                    {"error": "Loja não identificada"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            body, http_status = sincronizar_nfse_issnet_loja(nfse, loja, loja_id)
            return Response(body, status=http_status)
        except Exception as e:
            logger.exception("Erro ao sincronizar NFS-e com ISSNet: %s", e)
            return Response({"error": "Não foi possível concluir a operação da nota. Tente de novo. Se repetir, avise o suporte."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=["get"], url_path="download_pdf")
    def download_pdf(self, request, pk=None):
        try:
            nfse = self.get_object()
            loja_id, loja = self._obter_loja_atual()
            resultado = resolver_download_pdf_loja(nfse, loja, loja_id)

            if resultado.tipo == "url":
                if not (resultado.url or "").strip():
                    return Response(
                        {
                            "error": (
                                "Link oficial da DANFE ainda não está salvo. "
                                "Cole o link do e-mail do ISSNet (Nota_Digital_Nacional.aspx) "
                                "no ícone de colar link desta nota."
                            ),
                            "precisa_colar_link": True,
                        },
                        status=status.HTTP_404_NOT_FOUND,
                    )
                return Response({"url": resultado.url})

            response = HttpResponse(resultado.conteudo_pdf, content_type="application/pdf")
            response["Content-Disposition"] = (
                f'{resultado.content_disposition}; filename="{resultado.nome_arquivo}"'
            )
            return response

        except Exception as e:
            logger.exception("Erro ao gerar PDF da NFS-e: %s", e)
            return Response(
                {"error": ERR_NFSE_PDF},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @action(detail=True, methods=["get"], url_path="download_xml")
    def download_xml(self, request, pk=None):
        try:
            nfse = self.get_object()
            _, loja = self._obter_loja_atual()
            loja_id = get_current_loja_id()
            xml_content = resolver_xml_nfse_loja(nfse, loja, loja_id) or xml_nfse_conteudo(nfse)
            if not xml_content:
                return Response(
                    {"error": "XML não disponível para esta NFS-e"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            filename = f"nfse_{nfse.numero_nf or nfse.id}.xml"
            response = HttpResponse(xml_content, content_type="application/xml")
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            return response

        except Exception as e:
            logger.exception("Erro ao baixar XML da NFS-e: %s", e)
            return Response({"error": "Não foi possível concluir a operação da nota. Tente de novo. Se repetir, avise o suporte."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=["post"], url_path="salvar_url")
    def salvar_url(self, request, pk=None):
        """Salva a URL oficial da nota (ex: link do email do ISSNet) para uso no PDF/email."""
        try:
            from nfse_integration.danfe import url_e_portal_oficial, url_xml_download_from_danfe

            nfse = self.get_object()

            url = (request.data.get("url") or "").strip()
            if not url_e_portal_oficial(url):
                return Response(
                    {
                        "error": (
                            "Use o link oficial da nota "
                            "(nfse.gov.br, ISSNet, Nota Eletrônica ou Asaas)."
                        ),
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            nfse.pdf_url = url[:2000]
            update_fields = ["pdf_url", "updated_at"]
            xml_url = url_xml_download_from_danfe(url)
            if xml_url:
                nfse.xml_url = xml_url[:2000]
                update_fields.append("xml_url")
            nfse.save(update_fields=update_fields)
            logger.info("NFS-e %s: pdf_url salva manualmente (%s...)", nfse.numero_nf, url[:60])
            return Response({"success": True, "url": url, "xml_url": xml_url or ""})
        except Exception as e:
            logger.exception("Erro ao salvar URL da NFS-e: %s", e)
            return Response({"error": "Não foi possível concluir a operação da nota. Tente de novo. Se repetir, avise o suporte."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=["post"])
    def enviar_whatsapp(self, request, pk=None):
        try:
            nfse = self.get_object()
            loja_id, loja = self._obter_loja_atual()
            telefone = (request.data.get("telefone") or "").strip()
            destino = enviar_whatsapp_nfse_loja(nfse, loja, loja_id, telefone, request)
            return Response({
                "success": True,
                "message": f"NFS-e enviada por WhatsApp para {destino}",
            })
        except ReenvioNFSeLojaError as exc:
            return Response({"error": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.exception("Erro ao enviar NFS-e por WhatsApp: %s", e)
            return Response({"error": "Não foi possível concluir a operação da nota. Tente de novo. Se repetir, avise o suporte."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=["post"])
    def reenviar_email(self, request, pk=None):
        try:
            nfse = self.get_object()
            loja_id, loja = self._obter_loja_atual()
            email = reenviar_email_nfse_loja(nfse, loja, loja_id)
            return Response({
                "success": True,
                "message": f"Email reenviado para {email}",
            })
        except ReenvioNFSeLojaError as exc:
            return Response({"error": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.exception("Erro ao reenviar email: %s", e)
            return Response({"error": "Não foi possível concluir a operação da nota. Tente de novo. Se repetir, avise o suporte."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def destroy(self, request, pk=None):
        loja_id = get_current_loja_id()
        if not loja_id:
            return Response(
                {"error": "Contexto de loja não encontrado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            nfse = NFSe.objects.filter(id=pk, loja_id=loja_id).first()
            if not nfse:
                return Response(
                    {"error": "NFS-e não encontrada ou não pertence a esta loja."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            validar_exclusao_nfse_loja(nfse)
            numero = nfse.numero_nf
            nfse.delete()
            logger.info(
                "NFS-e %s (id=%s) excluída por user_id=%s loja_id=%s",
                numero,
                pk,
                request.user.id,
                loja_id,
            )
            return Response(
                {"success": True, "message": f"NFS-e {numero} excluída com sucesso."},
                status=status.HTTP_200_OK,
            )
        except ExclusaoNFSeLojaError as exc:
            return Response({"error": exc.message}, status=exc.http_status)
        except Exception as e:
            logger.exception("Erro ao excluir NFS-e id=%s: %s", pk, e)
            return Response(
                {"error": ERR_NFSE_OPERACAO},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
