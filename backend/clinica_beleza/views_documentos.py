"""Views de Documentos Clínicos — Templates e Documentos da Consulta
"""
from django.db.models import Count, Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .documento_service import (
    contexto_preview_ficticio,
    criar_documento,
    criar_documento_paciente,
    duplicar_template,
    placeholders_residuais,
    render_template,
    template_em_uso,
)
from .models import DocumentoClinico, DocumentTemplate, Professional
from .pagination import paginate_queryset
from .permissions import CLINICA_CLINICAL
from .serializers import DocumentoClinicoSerializer, DocumentTemplateSerializer
from .utils import LojaContextHelper
from .views_base import GetObjectMixin, resolve_loja_id_from_request


def _documentos_da_consulta(consulta):
    """Lista documentos da consulta no schema da loja (manager aplica loja_id)."""
    return (
        DocumentoClinico.objects.filter(consulta_id=consulta.id)
        .select_related("professional", "template")
        .order_by("-created_at")
    )


def _get_professional_from_request(request, *, consulta=None, professional_id=None):
    """Resolve o Professional do usuário logado na loja atual.
    Verifica:
    1. ProfissionalUsuario (acesso por vínculo)
    2. Owner da loja (admin habilitado como profissional)
    3. ID explícito (?professional=) ou profissional da consulta em atendimento

    Retorna Professional ou None.
    """
    from superadmin.models import Loja, ProfissionalUsuario

    loja_id = resolve_loja_id_from_request(request)
    if not loja_id:
        return None

    # 1. Vínculo ProfissionalUsuario
    vinculo = ProfissionalUsuario.objects.using("default").filter(
        user=request.user,
        loja_id=loja_id,
    ).first()
    if vinculo:
        prof = Professional.objects.filter(pk=vinculo.professional_id, is_active=True).first()
        if prof:
            return prof

    # 2. Owner da loja — profissional vinculado (admin habilitado) ou email
    try:
        loja = Loja.objects.using("default").get(pk=loja_id)
        if loja.owner_id == request.user.id:
            owner_prof_id = LojaContextHelper.get_owner_professional_id()
            if owner_prof_id:
                prof = Professional.objects.filter(pk=owner_prof_id, is_active=True).first()
                if prof:
                    return prof
            if request.user.email:
                prof = Professional.objects.filter(
                    email=request.user.email, is_active=True, loja_id=loja_id,
                ).first()
                if prof:
                    return prof
    except Loja.DoesNotExist:
        pass

    # 3. Profissional explícito (query ou argumento) — equipe clínica já autorizada
    pid = professional_id or request.query_params.get("professional")
    if pid:
        try:
            prof = Professional.objects.filter(pk=int(pid), is_active=True).first()
            if prof:
                return prof
        except (TypeError, ValueError):
            pass

    # 4. Profissional da consulta em atendimento (admin/recepção atuando na consulta)
    if consulta and consulta.professional_id:
        prof = Professional.objects.filter(
            pk=consulta.professional_id, is_active=True,
        ).first()
        if prof:
            return prof

    return None


def _resumo_templates(professional) -> dict:
    """Indicadores do profissional: situação + contagens por tipo (todas as situações)."""
    base = DocumentTemplate.objects.filter(professional=professional)
    agg = base.aggregate(
        total=Count("id"),
        ativos=Count("id", filter=Q(is_active=True)),
        inativos=Count("id", filter=Q(is_active=False)),
        receituario=Count("id", filter=Q(tipo="receituario")),
        pedido_exame=Count("id", filter=Q(tipo="pedido_exame")),
        atestado=Count("id", filter=Q(tipo="atestado")),
        documento_personalizado=Count("id", filter=Q(tipo="documento_personalizado")),
    )
    return {
        "total": int(agg["total"] or 0),
        "ativos": int(agg["ativos"] or 0),
        "inativos": int(agg["inativos"] or 0),
        "receituario": int(agg["receituario"] or 0),
        "pedido_exame": int(agg["pedido_exame"] or 0),
        "atestado": int(agg["atestado"] or 0),
        "documento_personalizado": int(agg["documento_personalizado"] or 0),
    }


def _filtrar_templates(qs, request):
    tipo = (request.query_params.get("tipo") or "").strip()
    if tipo:
        qs = qs.filter(tipo=tipo)

    q = (request.query_params.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(nome__icontains=q) | Q(descricao__icontains=q))

    situacao = (request.query_params.get("situacao") or "ativos").strip().lower()
    if situacao in ("ativo", "ativos"):
        qs = qs.filter(is_active=True)
    elif situacao in ("inativo", "inativos"):
        qs = qs.filter(is_active=False)
    # "todos" → sem filtro de is_active
    return qs


def _serializer_context_templates(qs, request) -> dict:
    ids = list(qs.values_list("id", flat=True)[:500])
    em_uso_ids = set(
        DocumentoClinico.objects.filter(template_id__in=ids)
        .values_list("template_id", flat=True)
        .distinct(),
    )
    return {"request": request, "em_uso_ids": em_uso_ids}


class DocumentTemplateListView(APIView):
    """GET  /clinica-beleza/templates/ — lista templates do profissional logado.
    POST /clinica-beleza/templates/ — cria novo template.

    Query params:
        ?tipo=receituario
        ?q=nome
        ?situacao=ativos|inativos|todos (default: ativos)
        ?resumo=1 — inclui indicadores
        ?page=1&page_size=20
    """

    permission_classes = CLINICA_CLINICAL

    def get(self, request):
        from .documento_service import garantir_template_declaracao_comparecimento
        from .schema_ensure import ensure_document_template_descricao_for_tenant

        ensure_document_template_descricao_for_tenant()

        professional = _get_professional_from_request(request)
        if not professional:
            return Response(
                {"error": "Profissional não encontrado para o usuário logado."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            garantir_template_declaracao_comparecimento(professional)
        except Exception:
            pass

        base = DocumentTemplate.objects.filter(professional=professional).order_by("-updated_at")
        qs = _filtrar_templates(base, request)
        ctx = _serializer_context_templates(qs, request)
        response = paginate_queryset(
            qs, request, DocumentTemplateSerializer, serializer_context=ctx,
        )
        if (request.query_params.get("resumo") or "").strip() in ("1", "true", "yes"):
            data = response.data
            if isinstance(data, dict):
                data = {**data, "resumo": _resumo_templates(professional)}
                return Response(data)
        return response

    def post(self, request):
        from .schema_ensure import ensure_document_template_descricao_for_tenant

        ensure_document_template_descricao_for_tenant()

        professional = _get_professional_from_request(request)
        if not professional:
            return Response(
                {"error": "Profissional não encontrado para o usuário logado."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = DocumentTemplateSerializer(data=request.data, context={"request": request})
        if serializer.is_valid():
            serializer.save(professional=professional)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


def _verificar_template_do_profissional(request, obj):
    """Garante que o template pertence ao profissional logado (evita IDOR)."""
    professional = _get_professional_from_request(request)
    if not professional:
        return Response(
            {"error": "Profissional não encontrado para o usuário logado."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if obj.professional_id != professional.id:
        return Response({"error": "Template não encontrado."}, status=status.HTTP_404_NOT_FOUND)
    return None


class DocumentTemplateDetailView(GetObjectMixin, APIView):
    """GET    /clinica-beleza/templates/<id>/ — detalhe do template
    PUT    /clinica-beleza/templates/<id>/ — atualiza template
    DELETE /clinica-beleza/templates/<id>/ — soft-delete (is_active=False)
    """

    permission_classes = CLINICA_CLINICAL
    model_class = DocumentTemplate
    not_found_message = "Template não encontrado"

    def get(self, request, pk):
        obj, error = self.object_or_404(pk)
        if error:
            return error
        erro_owner = _verificar_template_do_profissional(request, obj)
        if erro_owner:
            return erro_owner
        return Response(DocumentTemplateSerializer(obj).data)

    def put(self, request, pk):
        obj, error = self.object_or_404(pk)
        if error:
            return error
        erro_owner = _verificar_template_do_profissional(request, obj)
        if erro_owner:
            return erro_owner
        serializer = DocumentTemplateSerializer(obj, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        """Por padrão inativa. Com ?permanente=1 exclui de verdade se não estiver em uso."""
        obj, error = self.object_or_404(pk)
        if error:
            return error
        erro_owner = _verificar_template_do_profissional(request, obj)
        if erro_owner:
            return erro_owner

        permanente = (request.query_params.get("permanente") or "").strip().lower() in (
            "1", "true", "yes",
        )
        if permanente:
            if template_em_uso(obj):
                return Response(
                    {
                        "error": (
                            "Este modelo já foi usado em documentos clínicos. "
                            "Inative-o para preservar o histórico."
                        ),
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            obj.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)

        obj.is_active = False
        obj.save(update_fields=["is_active", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class DocumentTemplateDuplicarView(GetObjectMixin, APIView):
    """POST /clinica-beleza/templates/<id>/duplicar/"""

    permission_classes = CLINICA_CLINICAL
    model_class = DocumentTemplate
    not_found_message = "Template não encontrado"

    def post(self, request, pk):
        obj, error = self.object_or_404(pk)
        if error:
            return error
        erro_owner = _verificar_template_do_profissional(request, obj)
        if erro_owner:
            return erro_owner
        novo = duplicar_template(obj)
        return Response(
            DocumentTemplateSerializer(novo, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class DocumentTemplatePreviewView(APIView):
    """POST /clinica-beleza/templates/preview/

    Body: { conteudo, consulta_id? } — renderiza placeholders (real ou fictício).
    """

    permission_classes = CLINICA_CLINICAL

    def post(self, request):
        conteudo = request.data.get("conteudo")
        if conteudo is None and request.data.get("template_id"):
            tpl = DocumentTemplate.objects.filter(pk=request.data.get("template_id")).first()
            if not tpl:
                return Response({"error": "Template não encontrado."}, status=status.HTTP_404_NOT_FOUND)
            erro_owner = _verificar_template_do_profissional(request, tpl)
            if erro_owner:
                return erro_owner
            conteudo = tpl.conteudo
        if not isinstance(conteudo, str):
            return Response({"error": "Informe o conteúdo do modelo."}, status=status.HTTP_400_BAD_REQUEST)

        consulta_id = request.data.get("consulta_id")
        patient_id = request.data.get("patient_id")
        if consulta_id:
            consulta = _get_consulta_or_none(consulta_id)
            if not consulta:
                return Response({"error": "Consulta não encontrada."}, status=status.HTTP_404_NOT_FOUND)
            professional = _get_professional_from_request(request, consulta=consulta)
            if not professional:
                return Response(
                    {"error": "Profissional não encontrado para o usuário logado."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            context = {
                "patient": consulta.patient,
                "professional": professional,
                "consulta": consulta,
            }
            ficticio = False
        elif patient_id:
            from .models import Patient

            patient = Patient.objects.filter(pk=patient_id).first()
            if not patient:
                return Response({"error": "Paciente não encontrado."}, status=status.HTTP_404_NOT_FOUND)
            professional = _get_professional_from_request(request)
            if not professional:
                return Response(
                    {"error": "Profissional não encontrado para o usuário logado."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            context = {
                "patient": patient,
                "professional": professional,
                "consulta": None,
            }
            ficticio = False
        else:
            context = contexto_preview_ficticio()
            ficticio = True

        rendered = render_template(conteudo, context)
        return Response({
            "conteudo": rendered,
            "ficticio": ficticio,
            "residuais": placeholders_residuais(rendered),
        })


# ═══════════════════════════════════════════════════════════════════════════════
# DOCUMENTOS DA CONSULTA
# ═══════════════════════════════════════════════════════════════════════════════


def _get_consulta_or_none(consulta_id):
    from .consulta_queries import get_consulta_for_tenant

    return get_consulta_for_tenant(
        consulta_id,
        select_related=("patient", "professional", "procedure"),
    )


class ConsultaDocumentoListView(APIView):
    """GET  /clinica-beleza/consultas/<consulta_id>/documentos/ — lista documentos da consulta.
    POST /clinica-beleza/consultas/<consulta_id>/documentos/ — cria documento na consulta.
    """

    permission_classes = CLINICA_CLINICAL

    def get(self, request, consulta_id):
        consulta = _get_consulta_or_none(consulta_id)
        if not consulta:
            return Response({"error": "Consulta não encontrada."}, status=status.HTTP_404_NOT_FOUND)

        from .permissions import recusar_andamento_alheio

        if bloqueio := recusar_andamento_alheio(request, consulta):
            return bloqueio

        documentos = _documentos_da_consulta(consulta)
        serializer = DocumentoClinicoSerializer(documentos, many=True)
        return Response(serializer.data)

    def post(self, request, consulta_id):
        consulta = _get_consulta_or_none(consulta_id)
        if not consulta:
            return Response({"error": "Consulta não encontrada."}, status=status.HTTP_404_NOT_FOUND)

        from .permissions import recusar_andamento_alheio

        if bloqueio := recusar_andamento_alheio(request, consulta):
            return bloqueio

        if consulta.status != "IN_PROGRESS":
            return Response(
                {"error": "Documentos só podem ser criados em consultas em atendimento (IN_PROGRESS)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        professional = _get_professional_from_request(request, consulta=consulta)
        if not professional:
            return Response(
                {"error": "Profissional não encontrado para o usuário logado."},
                status=status.HTTP_403_FORBIDDEN,
            )

        data = request.data
        tipo = data.get("tipo", "")
        titulo = data.get("titulo", "")
        template_id = data.get("template_id")
        conteudo_enviado = data.get("conteudo")
        conteudo = conteudo_enviado if isinstance(conteudo_enviado, str) else ""

        template_obj = None
        if template_id:
            try:
                template_obj = DocumentTemplate.objects.get(
                    pk=template_id, is_active=True, professional=professional,
                )
            except DocumentTemplate.DoesNotExist:
                return Response({"error": "Template não encontrado."}, status=status.HTTP_404_NOT_FOUND)

            if tipo and template_obj.tipo != tipo:
                return Response(
                    {"error": "O tipo do modelo não corresponde ao documento selecionado."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not tipo:
                tipo = template_obj.tipo

            # Se o profissional já revisou o texto, respeita o conteúdo enviado.
            if not (isinstance(conteudo_enviado, str) and conteudo_enviado.strip()):
                context = {
                    "patient": consulta.patient,
                    "professional": professional,
                    "consulta": consulta,
                }
                conteudo = render_template(template_obj.conteudo, context)

        try:
            documento = criar_documento(
                consulta=consulta,
                professional=professional,
                tipo=tipo,
                conteudo=conteudo,
                template=template_obj,
                titulo=titulo,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        serializer = DocumentoClinicoSerializer(documento)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ConsultaDocumentoDeleteView(GetObjectMixin, APIView):
    """DELETE /clinica-beleza/consultas/<consulta_id>/documentos/<doc_id>/ — exclui documento.
    Só permite exclusão se a consulta está IN_PROGRESS.
    """

    permission_classes = CLINICA_CLINICAL
    model_class = DocumentoClinico
    not_found_message = "Documento não encontrado"
    select_related_fields = ["consulta"]

    def delete(self, request, consulta_id, doc_id):
        consulta = _get_consulta_or_none(consulta_id)
        if not consulta:
            return Response({"error": "Consulta não encontrada."}, status=status.HTTP_404_NOT_FOUND)

        obj = _documentos_da_consulta(consulta).filter(pk=doc_id).first()
        if not obj:
            return Response({"error": "Documento não encontrado."}, status=status.HTTP_404_NOT_FOUND)

        # Valida que a consulta está IN_PROGRESS
        if obj.consulta_id is None or obj.consulta.status != "IN_PROGRESS":
            return Response(
                {"error": "Só é possível excluir documentos de consultas em atendimento (IN_PROGRESS)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PatientDocumentosView(APIView):
    """GET /clinica-beleza/patients/<patient_id>/documentos/

    Uma consulta traz os documentos de todas as consultas visíveis do paciente.
    """

    permission_classes = CLINICA_CLINICAL
    _LIMITE = 400

    def get(self, request, patient_id):
        from .models import Patient
        from .permissions import recusar_andamento_alheio

        if not Patient.objects.filter(pk=patient_id).exists():
            return Response({"error": "Paciente não encontrado."}, status=status.HTTP_404_NOT_FOUND)

        documentos = list(
            DocumentoClinico.objects.filter(patient_id=patient_id)
            .select_related("professional", "template", "consulta")
            .order_by("-created_at")[: self._LIMITE + 1],
        )
        truncado = len(documentos) > self._LIMITE
        if truncado:
            documentos = documentos[: self._LIMITE]

        por_consulta: dict[str, list] = {}
        for documento in documentos:
            if recusar_andamento_alheio(request, documento.consulta):
                continue
            chave = str(documento.consulta_id)
            por_consulta.setdefault(chave, []).append(documento)

        serializado = {
            chave: DocumentoClinicoSerializer(itens, many=True).data
            for chave, itens in por_consulta.items()
        }
        return Response({"por_consulta": serializado, "truncated": truncado})

    def post(self, request, patient_id):
        """Emite receita ou pedido de exame no prontuário, sem consulta."""
        from .models import Patient

        patient = Patient.objects.filter(pk=patient_id).first()
        if not patient:
            return Response({"error": "Paciente não encontrado."}, status=status.HTTP_404_NOT_FOUND)

        professional = _get_professional_from_request(request)
        if not professional:
            return Response(
                {"error": "Profissional não encontrado para o usuário logado."},
                status=status.HTTP_403_FORBIDDEN,
            )

        data = request.data
        tipo = data.get("tipo", "")
        if tipo not in ("receituario", "pedido_exame"):
            return Response(
                {"error": "No prontuário, use receita ou pedido de exame. Atestado continua no atendimento."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        titulo = data.get("titulo", "")
        template_id = data.get("template_id")
        conteudo_enviado = data.get("conteudo")
        conteudo = conteudo_enviado if isinstance(conteudo_enviado, str) else ""

        template_obj = None
        if template_id:
            try:
                template_obj = DocumentTemplate.objects.get(
                    pk=template_id, is_active=True, professional=professional,
                )
            except DocumentTemplate.DoesNotExist:
                return Response({"error": "Template não encontrado."}, status=status.HTTP_404_NOT_FOUND)
            if template_obj.tipo != tipo:
                return Response(
                    {"error": "O tipo do modelo não corresponde ao documento selecionado."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not (isinstance(conteudo_enviado, str) and conteudo_enviado.strip()):
                conteudo = render_template(
                    template_obj.conteudo,
                    {"patient": patient, "professional": professional, "consulta": None},
                )

        try:
            documento = criar_documento_paciente(
                patient=patient,
                professional=professional,
                tipo=tipo,
                conteudo=conteudo,
                template=template_obj,
                titulo=titulo,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DocumentoClinicoSerializer(documento).data, status=status.HTTP_201_CREATED)
