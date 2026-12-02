"""API — biblioteca de Termos de Consentimento (simples e TCLE Interativo)."""
from django.db.models import Count, Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import TermoConsentimentoTemplate
from .models.termos_consentimento import TermoConsentimentoTemplateVersion
from .pagination import paginate_queryset
from .permissions import CLINICA_RECEPCAO
from .serializers.termos_consentimento import (
    TermoConsentimentoConfigSerializer,
    TermoConsentimentoTemplateSerializer,
)
from .termos_consentimento_service import (
    TermoComDocumentosError,
    TermoComVinculosPendentesError,
    arquivar_termo_template,
    contar_documentos_do_template,
    descrever_alteracao_versao,
    duplicar_termo_template,
    excluir_termo_template_definitivo,
    nomes_usuarios_por_ids,
    obter_config_termo,
    obter_versao_template,
    reativar_termo_template,
    resumo_biblioteca_termos,
    serializar_versao_template,
    template_tem_documentos_atendimento,
    ultima_versao_template,
)
from .views_base import GetObjectMixin, resolve_loja_id_from_request


def _usuario_id(request) -> int | None:
    user = getattr(request, "user", None)
    uid = getattr(user, "id", None) if getattr(user, "is_authenticated", False) else None
    return int(uid) if uid else None


class TermoConsentimentoTemplateListView(APIView):
    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        qs = TermoConsentimentoTemplate.objects.all().order_by("nome")
        tipo = (request.query_params.get("tipo") or "").strip()
        if tipo:
            qs = qs.filter(tipo=tipo)
        active = (request.query_params.get("active") or "true").strip().lower()
        if active == "true":
            qs = qs.filter(is_active=True)
        elif active == "false":
            qs = qs.filter(is_active=False)
        # active=all → não filtra

        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(nome__icontains=q)

        obr = (request.query_params.get("obrigatorio") or "").strip().lower()
        if obr in ("true", "1", "sim"):
            qs = qs.filter(obrigatorio=True)
        elif obr in ("false", "0", "nao", "não"):
            qs = qs.filter(obrigatorio=False)

        vinculo = (request.query_params.get("vinculo") or "").strip().lower()
        if vinculo in ("com", "com_vinculo", "vinculados"):
            qs = qs.annotate(
                nproc=Count("procedimentos", filter=Q(procedimentos__is_active=True)),
            ).filter(nproc__gt=0)
        elif vinculo in ("sem", "sem_vinculo", "sem_procedimentos"):
            qs = qs.annotate(
                nproc=Count("procedimentos", filter=Q(procedimentos__is_active=True)),
            ).filter(nproc=0)

        return paginate_queryset(qs, request, TermoConsentimentoTemplateSerializer)

    def post(self, request):
        serializer = TermoConsentimentoTemplateSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        obj = serializer.save()
        return Response(
            TermoConsentimentoTemplateSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


class TermoConsentimentoResumoView(APIView):
    """GET — indicadores da biblioteca (total / obrigatórios / informativos / sem vínculo)."""

    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        return Response(resumo_biblioteca_termos())


class TermoConsentimentoTemplateDetailView(GetObjectMixin, APIView):
    permission_classes = CLINICA_RECEPCAO
    model_class = TermoConsentimentoTemplate

    def get(self, request, pk):
        obj = self.get_object(pk)
        if not obj:
            return Response({"error": "Termo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        data = TermoConsentimentoTemplateSerializer(obj).data
        docs = contar_documentos_do_template(obj)
        data["pode_excluir"] = docs == 0
        data["documentos_count"] = docs
        return Response(data)

    def put(self, request, pk):
        obj = self.get_object(pk)
        if not obj:
            return Response({"error": "Termo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        serializer = TermoConsentimentoTemplateSerializer(
            obj, data=request.data, partial=True, context={"request": request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(TermoConsentimentoTemplateSerializer(obj).data)

    def delete(self, request, pk):
        """Exclusão definitiva (só sem documentos). Prefira POST …/arquivar/."""
        obj = self.get_object(pk)
        if not obj:
            return Response({"error": "Termo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        try:
            excluir_termo_template_definitivo(obj)
        except TermoComDocumentosError as exc:
            return Response(
                {"error": str(exc), "pode_arquivar": True, "pode_excluir": False},
                status=status.HTTP_409_CONFLICT,
            )
        except TermoComVinculosPendentesError as exc:
            return Response(
                {
                    "error": str(exc),
                    "procedimentos": exc.procedimentos,
                    "pode_arquivar": True,
                    "pode_excluir": False,
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class TermoConsentimentoArquivarView(GetObjectMixin, APIView):
    """POST — arquiva o modelo. Exige revisão/desvinculação se houver procedimentos."""

    permission_classes = CLINICA_RECEPCAO
    model_class = TermoConsentimentoTemplate

    def post(self, request, pk):
        obj = self.get_object(pk)
        if not obj:
            return Response({"error": "Termo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        body = request.data if isinstance(request.data, dict) else {}
        try:
            arquivar_termo_template(
                obj,
                confirmar_revisao_vinculos=bool(body.get("confirmar_revisao_vinculos")),
                desvincular=bool(body.get("desvincular")),
            )
        except TermoComVinculosPendentesError as exc:
            return Response(
                {
                    "error": str(exc),
                    "precisa_revisao_vinculos": True,
                    "procedimentos": exc.procedimentos,
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(TermoConsentimentoTemplateSerializer(obj).data)


class TermoConsentimentoReativarView(GetObjectMixin, APIView):
    permission_classes = CLINICA_RECEPCAO
    model_class = TermoConsentimentoTemplate

    def post(self, request, pk):
        obj = self.get_object(pk)
        if not obj:
            return Response({"error": "Termo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        reativar_termo_template(obj)
        return Response(TermoConsentimentoTemplateSerializer(obj).data)


class TermoConsentimentoDuplicarView(GetObjectMixin, APIView):
    """POST — copia conteúdo/config; sem vínculos, docs, assinaturas ou histórico."""

    permission_classes = CLINICA_RECEPCAO
    model_class = TermoConsentimentoTemplate

    def post(self, request, pk):
        obj = self.get_object(pk)
        if not obj:
            return Response({"error": "Termo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        novo = duplicar_termo_template(obj, created_by_id=_usuario_id(request))
        return Response(
            TermoConsentimentoTemplateSerializer(novo).data,
            status=status.HTTP_201_CREATED,
        )


class TermoConsentimentoConfigView(APIView):
    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        loja_id = resolve_loja_id_from_request(request)
        cfg = obter_config_termo(loja_id)
        return Response(TermoConsentimentoConfigSerializer(cfg).data)

    def put(self, request):
        loja_id = resolve_loja_id_from_request(request)
        cfg = obter_config_termo(loja_id)
        serializer = TermoConsentimentoConfigSerializer(cfg, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(TermoConsentimentoConfigSerializer(cfg).data)


class TermoConsentimentoPreviewPdfView(APIView):
    """POST — PDF de pré-visualização com dados fictícios (não grava, não assina)."""

    permission_classes = CLINICA_RECEPCAO

    def post(self, request):
        loja_id = resolve_loja_id_from_request(request)
        if not loja_id:
            return Response({"error": "Loja não identificada."}, status=status.HTTP_400_BAD_REQUEST)
        from .termo_consentimento_preview import resposta_pdf_preview

        return resposta_pdf_preview(loja_id, request.data if isinstance(request.data, dict) else {})


class TermoConsentimentoVersoesView(GetObjectMixin, APIView):
    """GET — histórico de versões do modelo (somente leitura)."""

    permission_classes = CLINICA_RECEPCAO
    model_class = TermoConsentimentoTemplate

    def get(self, request, pk):
        obj = self.get_object(pk)
        if not obj:
            return Response({"error": "Termo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        versoes = list(
            TermoConsentimentoTemplateVersion.objects.filter(template_id=obj.id)
            .order_by("-versao")
        )
        por_numero = {v.versao: v for v in versoes}
        nomes = nomes_usuarios_por_ids([v.created_by_id for v in versoes if v.created_by_id])
        atual = versoes[0].versao if versoes else None
        data = []
        for v in versoes:
            anterior = por_numero.get(v.versao - 1)
            data.append(
                serializar_versao_template(
                    v,
                    is_atual=(v.versao == atual),
                    descricao=descrever_alteracao_versao(anterior, v),
                    created_by_nome=nomes.get(v.created_by_id) if v.created_by_id else None,
                    incluir_conteudo=False,
                ),
            )
        return Response({"versao_atual": atual, "results": data})


class TermoConsentimentoVersaoDetailView(GetObjectMixin, APIView):
    """GET — conteúdo completo de uma versão (somente consulta)."""

    permission_classes = CLINICA_RECEPCAO
    model_class = TermoConsentimentoTemplate

    def get(self, request, pk, versao):
        obj = self.get_object(pk)
        if not obj:
            return Response({"error": "Termo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        snap = obter_versao_template(obj.id, int(versao))
        if not snap:
            return Response({"error": "Versão não encontrada."}, status=status.HTTP_404_NOT_FOUND)
        anterior = obter_versao_template(obj.id, snap.versao - 1) if snap.versao > 1 else None
        atual = ultima_versao_template(obj)
        nomes = nomes_usuarios_por_ids([snap.created_by_id] if snap.created_by_id else [])
        return Response(
            serializar_versao_template(
                snap,
                is_atual=bool(atual and atual.versao == snap.versao),
                descricao=descrever_alteracao_versao(anterior, snap),
                created_by_nome=nomes.get(snap.created_by_id) if snap.created_by_id else None,
            ),
        )


class TermoConsentimentoVersaoPdfView(GetObjectMixin, APIView):
    """GET — PDF do modelo da versão (dados fictícios, sem assinatura)."""

    permission_classes = CLINICA_RECEPCAO
    model_class = TermoConsentimentoTemplate

    def get(self, request, pk, versao):
        from .models import Procedure
        from .termo_consentimento_preview import resposta_pdf_preview

        obj = self.get_object(pk)
        if not obj:
            return Response({"error": "Termo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        loja_id = resolve_loja_id_from_request(request)
        if not loja_id:
            return Response({"error": "Loja não identificada."}, status=status.HTTP_400_BAD_REQUEST)
        snap = obter_versao_template(obj.id, int(versao))
        if not snap:
            return Response({"error": "Versão não encontrada."}, status=status.HTTP_404_NOT_FOUND)
        nomes_proc = list(
            Procedure.objects.filter(termo_template_id=obj.id, is_active=True)
            .order_by("nome")
            .values_list("nome", flat=True)[:20]
        )
        payload = {
            "nome": f"{snap.nome} modelo v{snap.versao}",
            "tipo": snap.tipo,
            "introducao": snap.introducao or "",
            "conteudo": snap.conteudo or "",
            "secoes": snap.secoes or [],
            "procedimento_nomes": nomes_proc or ["Procedimento exemplo"],
        }
        return resposta_pdf_preview(
            loja_id,
            payload,
            disposition="attachment",
            filename_prefix=f"Modelo_v{snap.versao}",
        )
