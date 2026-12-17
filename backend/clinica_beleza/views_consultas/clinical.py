"""Anamnese, evolução, histórico e PDF de consulta."""
import logging

from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Consulta, ConsultaEvolucao, PatientAnamnese
from ..pagination import paginate_queryset
from ..acesso_leitura import registrar_leitura_clinica
from ..permissions import CLINICA_CLINICAL, CLINICA_CONSULTA_OPERACIONAL
from ..serializers import ConsultaEvolucaoSerializer, PatientAnamneseSerializer
from ..views_base import MSG_ERRO_PDF, resposta_erro_interno
from .helpers import get_patient_or_404


def _anamnese_editavel(patient, *, criar: bool):
    """A ficha editável é a do próprio cadastro. A preservada na unificação não é reescrita."""
    atual = (
        PatientAnamnese.objects.filter(patient_id=patient.id, cadastro_origem_id__isnull=True)
        .order_by("id")
        .first()
    )
    if atual is not None:
        return atual
    if getattr(patient, "unificado_em_id", None):
        return None
    if not criar or PatientAnamnese.objects.filter(patient_id=patient.id).exists():
        return None
    return PatientAnamnese.objects.create(patient_id=patient.id, loja_id=patient.loja_id)


def _anamnese_vazia(patient_id: int) -> dict:
    return {
        "id": None,
        "patient": patient_id,
        "patient_name": "",
        "queixa_principal": "",
        "historico_medico": "",
        "medicamentos_uso": "",
        "alergias": "",
        "condicoes_clinicas": "",
        "tipo_pele": "",
        "pressao_arterial": "",
        "peso": None,
        "altura": None,
        "observacoes": "",
        "created_at": None,
        "updated_at": None,
    }


class PatientAnamneseView(APIView):
    """GET / PUT /clinica-beleza/patients/<patient_id>/anamnese/"""

    permission_classes = CLINICA_CLINICAL

    def get(self, request, patient_id):
        patient, error = get_patient_or_404(patient_id)
        if error:
            return error
        obj = _anamnese_editavel(patient, criar=True)
        registrar_leitura_clinica(request, patient_id, "Anamnese")
        if obj is None:
            return Response(_anamnese_vazia(patient.id))
        return Response(PatientAnamneseSerializer(obj).data)

    def put(self, request, patient_id):
        patient, error = get_patient_or_404(patient_id)
        if error:
            return error
        if getattr(patient, "unificado_em_id", None):
            return Response(
                {"error": "Este cadastro foi unificado e não recebe novas movimentações."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        obj = _anamnese_editavel(patient, criar=True)
        if obj is None:
            obj = PatientAnamnese(patient_id=patient.id, loja_id=patient.loja_id)
        serializer = PatientAnamneseSerializer(obj, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        import logging
        logger = logging.getLogger(__name__)
        logger.warning("Anamnese PUT 400 patient_id=%s errors=%s data_keys=%s", patient_id, serializer.errors, list(request.data.keys()))
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ConsultaEvolucaoListView(APIView):
    """GET / POST /clinica-beleza/consultas/<consulta_id>/evolucoes/"""

    permission_classes = CLINICA_CLINICAL

    def get(self, request, consulta_id):
        from ..permissions import recusar_andamento_alheio

        consulta = Consulta.objects.filter(pk=consulta_id).only(
            "status", "professional_id", "patient_id",
        ).first()
        if consulta is None:
            return Response({"error": "Consulta não encontrada"}, status=status.HTTP_404_NOT_FOUND)
        if bloqueio := recusar_andamento_alheio(request, consulta):
            return bloqueio
        qs = (
            ConsultaEvolucao.objects.filter(consulta_id=consulta_id)
            .select_related(
                "patient",
                "professional",
                "consulta",
                "consulta__appointment",
                "consulta__procedure",
            )
            .prefetch_related("consulta__appointment__appointment_procedures__procedure")
            .order_by("-created_at")
        )
        registrar_leitura_clinica(request, consulta.patient_id, "Evolução")
        return Response(ConsultaEvolucaoSerializer(qs, many=True).data)

    def post(self, request, consulta_id):
        try:
            consulta = Consulta.objects.get(pk=consulta_id)
        except Consulta.DoesNotExist:
            return Response({"error": "Consulta não encontrada"}, status=status.HTTP_404_NOT_FOUND)

        from ..permissions import recusar_andamento_alheio

        if bloqueio := recusar_andamento_alheio(request, consulta):
            return bloqueio

        if consulta.status == "COMPLETED":
            return Response(
                {"error": "Consulta finalizada não permite novas evoluções."},
                status=status.HTTP_403_FORBIDDEN,
            )

        data = {
            **request.data,
            "consulta": consulta.id,
            "patient": consulta.patient_id,
            "professional": request.data.get("professional") or consulta.professional_id,
        }
        serializer = ConsultaEvolucaoSerializer(data=data)
        if serializer.is_valid():
            serializer.save(loja_id=consulta.loja_id)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ConsultaReciboPdfView(APIView):
    """GET /clinica-beleza/consultas/<id>/recibo-pdf/ — mesmo PDF da página de consultas."""

    permission_classes = CLINICA_CONSULTA_OPERACIONAL

    def get(self, request, pk):
        from ..recibo.pdf import gerar_pdf_recibo_da_consulta
        from .helpers import get_consulta_or_404

        consulta, error = get_consulta_or_404(pk, select_related=(
            "patient",
            "professional",
            "appointment",
            "appointment__patient",
            "appointment__professional",
            "appointment__procedure",
            "appointment__local_atendimento",
            "appointment__convenio",
            "local_atendimento",
        ))
        if error:
            return error
        if consulta.status != "COMPLETED":
            return Response(
                {"error": "O comprovante fica disponível após finalizar a consulta."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            pdf = gerar_pdf_recibo_da_consulta(consulta)
        except Exception as exc:
            return resposta_erro_interno(
                logging.getLogger(__name__),
                f"Erro PDF recibo consulta {pk}",
                exc,
                error=MSG_ERRO_PDF,
            )
        payload = pdf.getvalue() if hasattr(pdf, "getvalue") else pdf
        response = HttpResponse(payload, content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="recibo_consulta_{pk}.pdf"'
        return response


class ConsultaSecaoPDFView(APIView):
    """GET /clinica-beleza/consultas/<consulta_id>/pdf/?secao=atendimento|produtos|anamnese|evolucao
    Gera PDF da seção com logo ou papel timbrado da clínica.
    """

    permission_classes = CLINICA_CLINICAL

    def get(self, request, consulta_id):
        from ..consulta_queries import get_consulta_for_tenant

        consulta = get_consulta_for_tenant(
            consulta_id,
            select_related=(
                "patient",
                "professional",
                "procedure",
                "protocol",
                "appointment",
            ),
        )
        if not consulta:
            return Response({"error": "Consulta não encontrada."}, status=status.HTTP_404_NOT_FOUND)

        from ..permissions import recusar_andamento_alheio

        if bloqueio := recusar_andamento_alheio(request, consulta):
            return bloqueio

        secao = request.query_params.get("secao", "atendimento")
        try:
            from ..prontuario_pdf import gerar_pdf_consulta_secao
            buffer = gerar_pdf_consulta_secao(consulta, secao)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return resposta_erro_interno(
                logging.getLogger(__name__),
                f"Erro PDF consulta {consulta_id} secao {secao}",
                e,
                error=MSG_ERRO_PDF,
            )

        from clinica_beleza.prontuario_pdf.generators import (
            content_disposition_pdf,
            nome_arquivo_pdf_consulta_secao,
        )

        filename = nome_arquivo_pdf_consulta_secao(consulta, secao)
        from clinica_beleza.media_docs_service import arquivar_pdf_gerado
        arquivar_pdf_gerado(consulta.loja_id, consulta.patient, buffer.getvalue(), filename)
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = content_disposition_pdf(filename)
        response["Access-Control-Expose-Headers"] = "Content-Disposition"
        return response


class PatientHistoricoConsultasView(APIView):
    """GET /clinica-beleza/patients/<patient_id>/consultas/ — histórico do cliente."""

    permission_classes = CLINICA_CLINICAL

    def get(self, request, patient_id):
        from django.db.models import Count

        from ..serializers import ConsultaListSerializer

        qs = Consulta.objects.filter(patient_id=patient_id).select_related(
            "professional", "procedure", "protocol", "appointment", "patient",
        ).prefetch_related(
            "appointment__appointment_procedures__procedure",
            # Alinhado à tela de Consultas: resolve payment_status/valor_restante sem
            # depender do fallback por query (que decide o badge de pagamento).
            "appointment__payment_set",
            "appointment__payment_set__parcelas",
        ).annotate(
            total_evolucoes_count=Count("evolucoes"),
        ).order_by("-data_inicio", "-created_at")
        return paginate_queryset(
            qs, request, ConsultaListSerializer, serializer_context={"request": request},
        )
