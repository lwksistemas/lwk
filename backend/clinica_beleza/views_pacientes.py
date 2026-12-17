"""Views de Pacientes — Clínica da Beleza
"""
import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Patient
from .pagination import paginate_queryset
from .patient_search import apply_patient_search
from .patients_service import (
    aplicar_filtros_extras_pacientes,
    arquivar_paciente,
    reativar_paciente,
    resumo_pacientes,
)
from .acesso_leitura import registrar_leitura_clinica
from .permissions import CLINICA_ADMIN, CLINICA_RECEPCAO
from .serializers import PatientPrazoPagamentoSerializer, PatientSerializer
from .views_base import GetObjectMixin, map_field_names

logger = logging.getLogger(__name__)

# Mapeamento de campos inglês → português
_PATIENT_FIELD_MAP = {
    "name": "nome",
    "phone": "telefone",
    "birth_date": "data_nascimento",
    "address": "endereco",
    "notes": "observacoes",
    "active": "is_active",
    "photo_url": "foto_url",
}
_PATIENT_NULL_FIELDS = ("telefone", "endereco", "observacoes", "cpf", "cidade", "estado", "foto_url")


def _map_patient_data(raw_data):
    """Normaliza campos inglês→português e converte None para '' em campos de texto."""
    return map_field_names(raw_data, _PATIENT_FIELD_MAP, _PATIENT_NULL_FIELDS)


def _loja_atual():
    from superadmin.models import Loja
    from tenants.middleware import get_current_loja_id

    loja_id = get_current_loja_id()
    if not loja_id:
        return None
    return Loja.objects.using("default").filter(pk=loja_id).first()


def _descartar_foto_perfil_anterior(anterior: str, nova: str) -> None:
    """Remove do servidor de mídia a foto de perfil substituída ou retirada."""
    from .foto_paciente_service.upload import descartar_foto_perfil_substituida

    loja = _loja_atual()
    if not loja:
        return
    try:
        descartar_foto_perfil_substituida(loja, anterior, nova)
    except Exception:
        logger.warning("Falha ao remover foto de perfil anterior da mídia", exc_info=True)


_SITUACOES_PACIENTE = ("com_consulta", "ativos", "inativos", "unificados", "todos")


def situacao_lista_pacientes(situacao: str | None, active: str | None = None) -> str:
    """com_consulta, ativos, inativos ou todos.

    Sem ``situacao``, a API segue ativos. ``active=false`` continua listando todos.
    """
    escolha = (situacao or "").strip().lower()
    if escolha in _SITUACOES_PACIENTE:
        return escolha
    if (active or "true").strip().lower() == "false":
        return "todos"
    return "ativos"


def aplicar_situacao_pacientes(queryset, situacao: str):
    """Filtra a lista. A ordenação alfabética por nome fica no queryset de origem."""
    if situacao == "unificados":
        return queryset.filter(unificado_em__isnull=False)
    if situacao == "inativos":
        return queryset.filter(is_active=False, unificado_em__isnull=True)
    if situacao == "todos":
        return queryset
    if situacao == "com_consulta":
        from django.db.models import Exists, OuterRef

        from .models import Consulta

        finalizadas = Consulta.objects.filter(patient_id=OuterRef("pk"), status="COMPLETED")
        return queryset.filter(is_active=True, unificado_em__isnull=True).filter(Exists(finalizadas))
    return queryset.filter(is_active=True, unificado_em__isnull=True)


class PatientResumoView(APIView):
    """GET /clinica-beleza/patients/resumo/ — indicadores da carteira."""

    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        return Response(resumo_pacientes())


class PatientListView(APIView):
    """Listagem e criação de pacientes
    GET /clinica-beleza/patients/
    POST /clinica-beleza/patients/
    """

    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        queryset = Patient.objects.select_related("convenio").order_by("nome")
        situacao = situacao_lista_pacientes(
            request.query_params.get("situacao"),
            request.query_params.get("active"),
        )
        queryset = aplicar_situacao_pacientes(queryset, situacao)
        queryset = aplicar_filtros_extras_pacientes(queryset, request.query_params)
        from core.search_utils import sanitize_search_term

        search = sanitize_search_term(request.query_params.get("search"))
        if search:
            from .codigo_cliente import id_da_busca_por_codigo

            queryset = apply_patient_search(queryset, search)
            ident = id_da_busca_por_codigo(search)
            if ident:
                queryset = (queryset | Patient.objects.filter(pk=ident)).distinct().order_by("nome")
        return paginate_queryset(queryset, request, PatientSerializer)

    def post(self, request):
        data = _map_patient_data(request.data)
        serializer = PatientSerializer(data=data, context={"request": request})
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        logger.warning(
            "Erro ao criar paciente: erros=%s, campos=%s",
            serializer.errors, sorted(data.keys()),
        )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PatientDetailView(GetObjectMixin, APIView):
    """GET /clinica-beleza/patients/<id>/  PUT  DELETE (arquivar)"""

    permission_classes = CLINICA_RECEPCAO
    model_class = Patient
    not_found_message = "Paciente não encontrado"
    select_related_fields = ("convenio",)

    def get(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        registrar_leitura_clinica(request, pk, "Paciente")
        return Response(PatientSerializer(obj).data)

    def put(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        if obj.unificado_em_id:
            return Response(
                {"detail": "Este cadastro foi unificado e não pode ser alterado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        data = _map_patient_data(request.data)
        foto_anterior = (obj.foto_url or "").strip()
        serializer = PatientSerializer(obj, data=data, partial=True, context={"request": request})
        if serializer.is_valid():
            serializer.save()
            if "foto_url" in data:
                _descartar_foto_perfil_anterior(foto_anterior, serializer.instance.foto_url or "")
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        """Arquiva o cliente (soft-delete). Nunca remove histórico."""
        obj, err = self.object_or_404(pk)
        if err:
            return err
        return Response(arquivar_paciente(obj), status=status.HTTP_200_OK)


class PatientReativarView(GetObjectMixin, APIView):
    """POST /clinica-beleza/patients/<id>/reativar/"""

    permission_classes = CLINICA_RECEPCAO
    model_class = Patient
    not_found_message = "Paciente não encontrado"

    def post(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        try:
            data = reativar_paciente(obj)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        data.update(PatientSerializer(obj).data)
        return Response(data, status=status.HTTP_200_OK)


class PatientPrazoPagamentoView(GetObjectMixin, APIView):
    """Política de prazo de pagamento do paciente (só administrador).

    GET  /clinica-beleza/patients/<id>/prazo-pagamento/  → lê a política
    PUT  /clinica-beleza/patients/<id>/prazo-pagamento/  → configura a política
    """

    permission_classes = CLINICA_ADMIN
    model_class = Patient
    not_found_message = "Paciente não encontrado"

    def get(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        obj = Patient.objects.select_related("prazo_opcao").get(pk=obj.pk)
        return Response(PatientPrazoPagamentoSerializer(obj).data)

    def put(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        if "prazo_opcao_id" in request.data:
            from .models import PrazoPagamentoClinica
            from .prazo_service import aplicar_prazo_escolhido

            raw = request.data.get("prazo_opcao_id")
            if raw in (None, "", 0, "0"):
                aplicar_prazo_escolhido(obj, None)
            else:
                opcao = PrazoPagamentoClinica.objects.filter(pk=raw).first()
                if opcao is None:
                    return Response(
                        {"prazo_opcao_id": "Prazo não encontrado."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                try:
                    aplicar_prazo_escolhido(obj, opcao)
                except ValueError as exc:
                    return Response({"prazo_opcao_id": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            obj.save()
            obj = Patient.objects.select_related("prazo_opcao").get(pk=obj.pk)
            return Response(PatientPrazoPagamentoSerializer(obj).data)
        serializer = PatientPrazoPagamentoSerializer(obj, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            obj = Patient.objects.select_related("prazo_opcao").get(pk=obj.pk)
            return Response(PatientPrazoPagamentoSerializer(obj).data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PatientPrevencaoView(APIView):
    """GET /clinica-beleza/patients/prevencao/ — CPF bloqueia; o restante só avisa."""

    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        from datetime import datetime

        from .cpf_paciente import sugerir_duplicidades

        nascimento = None
        bruto = (request.query_params.get("nascimento") or "").strip()
        if bruto:
            for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
                try:
                    nascimento = datetime.strptime(bruto, fmt).date()
                    break
                except ValueError:
                    continue
        exclude = request.query_params.get("exclude")
        try:
            exclude_pk = int(exclude) if exclude else None
        except (TypeError, ValueError):
            exclude_pk = None
        return Response(sugerir_duplicidades(
            nome=request.query_params.get("nome") or "",
            telefone=request.query_params.get("telefone") or "",
            email=request.query_params.get("email") or "",
            nascimento=nascimento,
            cpf=request.query_params.get("cpf") or "",
            exclude_pk=exclude_pk,
        ))


class ClinicaCadastroConfigView(APIView):
    """GET/PUT /clinica-beleza/cadastro-config/ — CPF obrigatório começa desligado."""

    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        from .models import ClinicaCadastroConfig

        config = ClinicaCadastroConfig.objects.order_by("id").first()
        return Response({
            "exigir_cpf_novos_clientes": bool(config and config.exigir_cpf_novos_clientes),
        })

    def put(self, request):
        from .permissions import IsClinicaAdmin

        if not IsClinicaAdmin().has_permission(request, self):
            return Response(
                {"detail": "Acesso permitido apenas para administrador da clínica."},
                status=status.HTTP_403_FORBIDDEN,
            )
        from .models import ClinicaCadastroConfig

        config = ClinicaCadastroConfig.objects.order_by("id").first()
        if config is None:
            config = ClinicaCadastroConfig(exigir_cpf_novos_clientes=False)
        config.exigir_cpf_novos_clientes = bool(request.data.get("exigir_cpf_novos_clientes"))
        config.save()
        return Response({"exigir_cpf_novos_clientes": config.exigir_cpf_novos_clientes})
