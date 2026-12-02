"""Prescrições Memed vinculadas à consulta."""
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Consulta, PrescricaoMemed, Professional
from ..permissions import CLINICA_CLINICAL
from ..acesso_leitura import registrar_leitura_clinica
from ..serializers import PrescricaoMemedSerializer
from ..views_base import GetObjectMixin


def remover_pdf_media_prescricao(prescricao) -> None:
    """Apaga o PDF arquivado da prescrição no servidor de mídia (best-effort).

    Evita arquivo órfão ao excluir a prescrição. Só remove o arquivo específico
    (não a pasta), pois {paciente}/pdf pode conter outros documentos.
    """
    url = (getattr(prescricao, "pdf_url", "") or "").strip()
    if not url:
        return
    try:
        from core.media_storage import media_delete_by_url

        media_delete_by_url(url)
    except Exception:  # noqa: BLE001 — limpeza best-effort não pode quebrar o delete.
        import logging

        logging.getLogger(__name__).warning(
            "Falha ao remover PDF da prescrição %s no media", getattr(prescricao, "id", "?"),
        )


def _preparar_dados_prescricao(request, consulta) -> tuple[dict, str, object, object]:
    """Retorna (data, pdf_url, loja, professional) a partir da request e consulta."""
    from superadmin.models import Loja

    from ..memed_prescricao_service import nome_arquivo_pdf_prescricao, resolver_pdf_prescricao
    itens = request.data.get("itens") or []
    if not isinstance(itens, list):
        itens = []
    prescricao_id = str(request.data.get("prescricao_id") or "")[:64]
    prof_id = request.data.get("professional") or consulta.professional_id
    professional = consulta.professional
    if prof_id and (not professional or professional.id != prof_id):
        professional = Professional.objects.filter(pk=prof_id).first() or professional
    loja = Loja.objects.using("default").filter(id=consulta.loja_id).first()
    pdf_url = ""
    if loja and prescricao_id:
        pdf_url = resolver_pdf_prescricao(
            loja,
            professional,
            prescricao_id,
            str(request.data.get("pdf_url") or ""),
            patient=consulta.patient,
            filename=nome_arquivo_pdf_prescricao(prescricao_id),
        )
    data = {
        "consulta": consulta.id,
        "patient": consulta.patient_id,
        "professional": prof_id,
        "prescricao_id": prescricao_id,
        "resumo": request.data.get("resumo") or "",
        "itens": itens,
        "pdf_url": pdf_url,
    }
    return data, pdf_url, loja, professional


def _atualizar_prescricao_existente(existente, data: dict, pdf_url: str, loja, professional, prescricao_id: str, prof_id) -> None:
    """Atualiza campos de uma PrescricaoMemed existente e salva."""
    from ..memed_prescricao_service import nome_arquivo_pdf_prescricao, resolver_pdf_prescricao
    existente.resumo = data["resumo"] or existente.resumo
    existente.itens = data["itens"] or existente.itens
    if pdf_url:
        existente.pdf_url = pdf_url
    elif not existente.pdf_url and loja and prescricao_id:
        paciente = existente.patient
        if not paciente and existente.consulta_id:
            paciente = getattr(existente.consulta, "patient", None)
        novo_pdf = resolver_pdf_prescricao(
            loja,
            professional,
            prescricao_id,
            "",
            patient=paciente,
            filename=nome_arquivo_pdf_prescricao(prescricao_id, existente.pk),
        )
        if novo_pdf:
            existente.pdf_url = novo_pdf
    if prof_id:
        existente.professional_id = prof_id
    existente.save()


class ConsultaPrescricaoView(APIView):
    """GET  /clinica-beleza/consultas/<consulta_id>/prescricoes/ — lista prescrições da consulta.
    POST /clinica-beleza/consultas/<consulta_id>/prescricoes/ — registra uma prescrição emitida
         na Memed (a partir do evento prescricaoImpressa).
    DELETE /clinica-beleza/consultas/<consulta_id>/prescricoes/<prescricao_id>/ — exclui prescrição.
    """

    permission_classes = CLINICA_CLINICAL

    def get(self, request, consulta_id):
        from ..models import Consulta
        from ..permissions import recusar_andamento_alheio

        consulta = Consulta.objects.filter(pk=consulta_id).only(
            "status", "professional_id", "patient_id",
        ).first()
        if consulta is None:
            return Response({"error": "Consulta não encontrada"}, status=status.HTTP_404_NOT_FOUND)
        if bloqueio := recusar_andamento_alheio(request, consulta):
            return bloqueio
        qs = PrescricaoMemed.objects.filter(consulta_id=consulta_id).select_related(
            "patient", "professional",
        ).order_by("-created_at")
        registrar_leitura_clinica(request, consulta.patient_id, "Prescrição")
        return Response(PrescricaoMemedSerializer(qs, many=True).data)

    def post(self, request, consulta_id):
        from superadmin.plano_features import loja_plano_permite_memed

        try:
            consulta = Consulta.objects.select_related("professional", "patient").get(pk=consulta_id)
        except Consulta.DoesNotExist:
            return Response({"error": "Consulta não encontrada"}, status=status.HTTP_404_NOT_FOUND)

        from ..permissions import recusar_andamento_alheio

        if bloqueio := recusar_andamento_alheio(request, consulta):
            return bloqueio

        ok, err = loja_plano_permite_memed(consulta.loja_id)
        if not ok:
            return Response({"error": err}, status=status.HTTP_403_FORBIDDEN)

        data, pdf_url, loja, professional = _preparar_dados_prescricao(request, consulta)
        prescricao_id = data["prescricao_id"]
        prof_id = data["professional"]

        if prescricao_id:
            existente = PrescricaoMemed.objects.filter(
                consulta_id=consulta.id, prescricao_id=prescricao_id,
            ).first()
            if existente:
                _atualizar_prescricao_existente(existente, data, pdf_url, loja, professional, prescricao_id, prof_id)
                return Response(PrescricaoMemedSerializer(existente).data, status=status.HTTP_200_OK)

        serializer = PrescricaoMemedSerializer(data=data)
        if serializer.is_valid():
            serializer.save(loja_id=consulta.loja_id)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ConsultaPrescricaoDeleteView(GetObjectMixin, APIView):
    """DELETE /clinica-beleza/consultas/<consulta_id>/prescricoes/<pk>/ — exclui prescrição Memed."""

    permission_classes = CLINICA_CLINICAL
    model_class = PrescricaoMemed
    not_found_message = "Prescrição não encontrada."
    select_related_fields = ("consulta", "consulta__appointment")

    def delete(self, request, consulta_id, pk):
        from ..consulta_service.messages import consulta_esta_concluida

        prescricao, error = self.object_or_404(pk)
        if error:
            return error
        if prescricao.consulta_id != consulta_id:
            return Response({"error": "Prescrição não encontrada."}, status=status.HTTP_404_NOT_FOUND)

        # Consulta finalizada: prontuário imutável — só visualizar, não excluir.
        if prescricao.consulta and consulta_esta_concluida(prescricao.consulta):
            return Response(
                {"error": "Consulta finalizada — a receita não pode ser excluída, apenas visualizada."},
                status=status.HTTP_403_FORBIDDEN,
            )

        remover_pdf_media_prescricao(prescricao)
        prescricao.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PatientPrescricaoView(APIView):
    """GET /clinica-beleza/patients/<patient_id>/prescricoes/ — prescrições do cliente (histórico)."""

    permission_classes = CLINICA_CLINICAL

    def get(self, request, patient_id):
        qs = PrescricaoMemed.objects.filter(patient_id=patient_id).select_related(
            "professional", "consulta",
        ).order_by("-created_at")
        registrar_leitura_clinica(request, patient_id, "Prescrição")
        return Response(PrescricaoMemedSerializer(qs, many=True).data)


class PrescricaoMemedPdfView(APIView):
    """POST /clinica-beleza/prescricoes-memed/<pk>/pdf/
    Busca o PDF na Memed (se ainda não salvo), arquiva no servidor de mídia e retorna a URL.
    """

    permission_classes = CLINICA_CLINICAL

    def post(self, request, pk):
        from core.media_storage import arquivo_midia_disponivel
        from superadmin.models import Loja

        from ..memed_prescricao_service import (
            nome_arquivo_pdf_prescricao,
            pdf_midia_estavel,
            resolver_pdf_prescricao,
            url_link_temporario_memed,
        )

        try:
            presc = PrescricaoMemed.objects.select_related(
                "professional", "patient", "consulta", "consulta__professional", "consulta__patient",
            ).get(pk=pk)
        except PrescricaoMemed.DoesNotExist:
            return Response({"error": "Prescrição não encontrada."}, status=status.HTTP_404_NOT_FOUND)

        loja = Loja.objects.using("default").filter(id=presc.loja_id).first()
        if not loja:
            return Response({"error": "Loja não encontrada."}, status=status.HTTP_400_BAD_REQUEST)

        prescricao_id = (presc.prescricao_id or "").strip()
        professional = presc.professional or (
            presc.consulta.professional if presc.consulta_id else None
        )
        paciente = presc.patient or (
            presc.consulta.patient if presc.consulta_id else None
        )
        filename = nome_arquivo_pdf_prescricao(prescricao_id, presc.pk)
        url_atual = (presc.pdf_url or "").strip()

        def _quer_json() -> bool:
            raw = ""
            try:
                raw = str((request.query_params or {}).get("format") or "")
            except Exception:
                raw = ""
            if not raw:
                try:
                    data = request.data if hasattr(request, "data") else {}
                    if isinstance(data, dict):
                        raw = str(data.get("format") or "")
                except Exception:
                    raw = ""
            return raw.strip().lower() == "json"

        def entregar(url):
            """JSON assinado (compat) ou bytes do PDF (evita CORS/Failed to fetch no browser)."""
            from django.http import HttpResponse

            from core.media_storage import assinar_url_midia, media_baixar_arquivo

            registrar_leitura_clinica(request, presc.patient_id, "Prescrição PDF")
            if _quer_json():
                return Response({"pdf_url": assinar_url_midia(url)})
            conteudo = media_baixar_arquivo(url)
            if not conteudo:
                return Response(
                    {"error": "PDF não disponível no servidor de mídia."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            resp = HttpResponse(conteudo, content_type="application/pdf")
            resp["Content-Disposition"] = f'inline; filename="{filename}"'
            return resp

        if (
            prescricao_id
            and pdf_midia_estavel(url_atual, filename)
            and arquivo_midia_disponivel(url_atual)
        ):
            return entregar(url_atual)

        pdf_url = ""
        if prescricao_id:
            # UUID/local.pdf ainda reconsulta a Memed (PDF assinado pode chegar depois).
            # prescricao_{id}.pdf já no Magalu não grava de novo.
            pdf_url = resolver_pdf_prescricao(
                loja, professional, prescricao_id, "", patient=paciente, filename=filename,
            )

        if pdf_url:
            if pdf_url != url_atual:
                presc.pdf_url = pdf_url
                presc.save(update_fields=["pdf_url"])
                if url_atual:
                    try:
                        from core.media_storage import is_media_url, media_delete_by_url

                        if is_media_url(url_atual) and not pdf_midia_estavel(url_atual, filename):
                            media_delete_by_url(url_atual)
                    except Exception:  # noqa: BLE001
                        pass
            return entregar(pdf_url)

        if url_atual and not url_link_temporario_memed(url_atual) and arquivo_midia_disponivel(url_atual):
            return entregar(url_atual)

        from ..memed_prescricao_service import (
            arquivar_pdf_bytes_media,
            nome_arquivo_pdf_prescricao_lwk,
        )
        from ..prontuario_pdf import gerar_pdf_prescricao_memed

        try:
            # Nunca arquivar o resumo LWK com o nome estável da Memed.
            buffer = gerar_pdf_prescricao_memed(presc)
            pdf_url = arquivar_pdf_bytes_media(
                loja,
                buffer.getvalue(),
                patient=paciente,
                filename=nome_arquivo_pdf_prescricao_lwk(prescricao_id, presc.pk),
            )
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "Falha ao gerar PDF local da prescrição Memed %s", pk,
            )
            pdf_url = ""

        if not pdf_url:
            return Response(
                {
                    "error": (
                        "PDF não disponível na Memed. Verifique o certificado BirdID da profissional "
                        "ou reemita na aba Documentos."
                    ),
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        presc.pdf_url = pdf_url
        presc.save(update_fields=["pdf_url"])
        return entregar(pdf_url)
