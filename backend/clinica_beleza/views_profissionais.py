"""Views de Profissionais e Horários de Trabalho — Clínica da Beleza
"""
import json
import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Appointment,
    BloqueioHorario,
    HorarioTrabalhoProfissional,
    Professional,
    ProfessionalCommission,
)
from .pagination import paginate_queryset
from .permissions import CLINICA_ADMIN, CLINICA_AGENDA
from .serializers import (
    HorarioTrabalhoProfissionalSerializer,
    ProfessionalCommissionSerializer,
    ProfessionalCreateWithUserSerializer,
    ProfessionalSerializer,
)
from .utils import LojaContextHelper
from .views_base import GetObjectMixin, map_field_names

logger = logging.getLogger(__name__)


def _criar_acesso_se_pedido(professional, *, criar_acesso, username, perfil):
    """Cria login de um profissional que já existe. None quando não foi pedido ou deu certo."""
    if not criar_acesso:
        return None
    if not username:
        return Response(
            {"detail": "Usuário para login é obrigatório."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    email = (getattr(professional, "email", None) or "").strip()
    if not email:
        return Response(
            {"detail": "E-mail é obrigatório para enviar a senha."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    from superadmin.models import ProfissionalUsuario
    from tenants.middleware import get_current_loja_id

    loja_id = get_current_loja_id()
    if loja_id and ProfissionalUsuario.objects.using("default").filter(
        loja_id=loja_id, professional_id=professional.id,
    ).exists():
        return Response(
            {"detail": "Este profissional já tem acesso ao sistema."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    from .professional_service import ProfessionalAccessError, criar_profissional_com_acesso

    try:
        criar_profissional_com_acesso(
            professional,
            email=email,
            username=username,
            name=getattr(professional, "nome", "") or "",
            perfil=perfil,
        )
    except ProfessionalAccessError as e:
        return Response({e.field: e.message, "detail": e.message}, status=status.HTTP_400_BAD_REQUEST)
    return None


def _sync_memed(professional):
    """Dispara o auto-cadastro do prescritor na Memed (best-effort; nunca quebra o save)."""
    try:
        from .memed_service import sincronizar_prescritor
        resultado = sincronizar_prescritor(professional)
        if resultado.get("ok") is False and resultado.get("status"):
            logger.info("Memed auto-cadastro prof %s: %s", getattr(professional, "id", None), resultado)
    except Exception as e:  # noqa: BLE001 — sincronização é opcional.
        logger.warning("Memed auto-cadastro ignorado (prof %s): %s", getattr(professional, "id", None), e)


_PROFESSIONAL_FIELD_MAP = {
    "name": "nome",
    "specialty": "especialidade",
    "phone": "telefone",
    "active": "is_active",
}

# Campos operacionais que o profissional-admin da loja pode alterar (PUT parcial).
_OWNER_PROFESSIONAL_EDITABLE_FIELDS = frozenset({
    "tempo_consulta_minutos",
    "intervalo_agenda_minutos",
    "registro_profissional", "conselho", "conselho_uf",
    "especialidade", "telefone", "email",
    "cpf", "data_nascimento", "sexo",
    "nome", "specialty", "name", "phone",
    "registro", "uf", "is_profissional", "pode_alterar_valor_procedimento",
    "is_active", "active", "foto_url",
})

def _map_professional_data(raw_data):
    """Normaliza campos legados (inglês) para os nomes do model."""
    data = raw_data.copy() if hasattr(raw_data, "copy") else dict(raw_data)
    data = {k: (v[0] if isinstance(v, list) and len(v) == 1 else v) for k, v in data.items()}

    def _empty_to_none(v):
        if isinstance(v, list):
            v = v[0] if len(v) == 1 else None
        if isinstance(v, str) and (v.strip() == "" or v.strip().lower() == "null"):
            return None
        return v

    data = map_field_names(data, _PROFESSIONAL_FIELD_MAP)

    for key in ("email", "telefone", "data_nascimento", "sexo"):
        if key in data:
            data[key] = _empty_to_none(data[key])
    if "telefone" in data and data["telefone"] is None:
        data["telefone"] = ""

    for key in ("nome", "especialidade"):
        if key in data and isinstance(data[key], str):
            data[key] = data[key].strip() or None

    if "is_active" in data and isinstance(data["is_active"], str):
        data["is_active"] = data["is_active"].strip().lower() in ("1", "true", "yes", "on")

    if "is_profissional" in data and isinstance(data["is_profissional"], str):
        data["is_profissional"] = data["is_profissional"].strip().lower() in ("1", "true", "yes", "on")

    if "pode_alterar_valor_procedimento" in data and isinstance(data["pode_alterar_valor_procedimento"], str):
        data["pode_alterar_valor_procedimento"] = data["pode_alterar_valor_procedimento"].strip().lower() in (
            "1", "true", "yes", "on",
        )

    for key in ("criar_acesso", "perfil"):
        data.pop(key, None)

    return data


class ProfessionalListView(APIView):
    """Listagem e criação de profissionais
    GET /clinica-beleza/professionals/
    POST /clinica-beleza/professionals/
    """

    permission_classes = CLINICA_ADMIN

    def get_permissions(self):
        if self.request.method == "GET":
            scheduling = self.request.query_params.get("scheduling", "").lower() == "true"
            if scheduling:
                return [perm() for perm in CLINICA_AGENDA]
        return [perm() for perm in CLINICA_ADMIN]

    def get(self, request):
        active_only = request.query_params.get("active", "true").lower() == "true"
        with_schedule = request.query_params.get("with_schedule", "false").lower() == "true"

        queryset = Professional.objects.all().order_by("nome")
        if active_only:
            queryset = queryset.filter(is_active=True)
        # Filtrar apenas profissionais que atendem (is_profissional=True)
        # para agenda e agendamentos
        scheduling = request.query_params.get("scheduling", "").lower() == "true"
        if with_schedule or scheduling:
            queryset = queryset.filter(is_profissional=True)

        # Na agenda: exibir apenas profissionais com horário de trabalho ativo
        if with_schedule or scheduling:
            queryset = queryset.filter(
                id__in=HorarioTrabalhoProfissional.objects.filter(ativo=True)
                .values_list("professional_id", flat=True).distinct(),
            )

        admin_professional_ids = LojaContextHelper.get_admin_professional_ids()
        owner_professional_id = LojaContextHelper.get_owner_professional_id()

        # Na agenda: administradores com is_profissional=False não aparecem
        if (with_schedule or scheduling) and admin_professional_ids:
            admin_not_professional = Professional.objects.filter(
                id__in=admin_professional_ids, is_profissional=False,
            ).values_list("id", flat=True)
            queryset = queryset.exclude(id__in=admin_not_professional)

        return paginate_queryset(
            queryset,
            request,
            ProfessionalSerializer,
            serializer_context={
                "admin_professional_ids": admin_professional_ids,
                "owner_professional_id": owner_professional_id,
                "login_username_by_professional_id": LojaContextHelper.get_login_username_by_professional_id(),
            },
        )

    def post(self, request):
        raw = request.data if isinstance(request.data, dict) else dict(request.data)

        # Criar com acesso (usuário Django) — serializer usa campos em inglês
        data = {k: (v[0] if isinstance(v, list) and len(v) == 1 else v) for k, v in raw.items()}
        if data.get("criar_acesso") and data.get("email"):
            serializer = ProfessionalCreateWithUserSerializer(data=data)
            if serializer.is_valid():
                professional = serializer.save()
                _sync_memed(professional)
                return Response(
                    ProfessionalSerializer(professional).data,
                    status=status.HTTP_201_CREATED,
                )
            err_payload = dict(serializer.errors)
            for v in serializer.errors.values():
                msg = v[0] if isinstance(v, list) and v else (v if isinstance(v, str) else None)
                if msg:
                    err_payload["detail"] = msg
                    break
            return Response(err_payload, status=status.HTTP_400_BAD_REQUEST)

        payload = _map_professional_data(raw)
        name_val = (payload.get("nome") or "").strip()
        specialty_val = (payload.get("especialidade") or "").strip()
        if not name_val or not specialty_val:
            missing = [f for f, v in [("nome", name_val), ("especialidade", specialty_val)] if not v]
            return Response({"detail": f'Preencha {", ".join(missing)}.'}, status=status.HTTP_400_BAD_REQUEST)

        payload["nome"] = name_val
        payload["especialidade"] = specialty_val
        payload.setdefault("is_active", True)

        serializer = ProfessionalSerializer(data=payload)
        if serializer.is_valid():
            professional = serializer.save()
            _sync_memed(professional)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        logger.error("POST professionals 400 payload=%s errors=%s", payload, json.dumps(serializer.errors, ensure_ascii=False))
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ProfessionalDetailView(GetObjectMixin, APIView):
    """GET /clinica-beleza/professionals/<id>/  PUT  DELETE"""

    permission_classes = CLINICA_ADMIN
    model_class = Professional
    not_found_message = "Profissional não encontrado"

    def get(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        admin_professional_ids = LojaContextHelper.get_admin_professional_ids()
        owner_professional_id = LojaContextHelper.get_owner_professional_id()
        return Response(ProfessionalSerializer(obj, context={
            "admin_professional_ids": admin_professional_ids,
            "owner_professional_id": owner_professional_id,
            "login_username_by_professional_id": LojaContextHelper.get_login_username_by_professional_id(),
        }).data)

    def put(self, request, pk):
        owner_professional_id = LojaContextHelper.get_owner_professional_id()
        raw = request.data if isinstance(request.data, dict) else dict(request.data)
        raw = {k: (v[0] if isinstance(v, list) and len(v) == 1 else v) for k, v in raw.items()}
        criar_acesso = raw.pop("criar_acesso", False)
        if isinstance(criar_acesso, str):
            criar_acesso = criar_acesso.strip().lower() in ("1", "true", "yes", "on")
        username_acesso = (raw.pop("username", "") or "").strip()
        perfil_acesso = (raw.pop("perfil", "") or "profissional").strip() or "profissional"
        data = _map_professional_data(raw)
        if owner_professional_id is not None and int(pk) == owner_professional_id:
            # Bloquear desativação do owner
            if "is_active" in data and data["is_active"] is False:
                return Response(
                    {"error": "O administrador vinculado à loja não pode ser desativado."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            keys = set(data.keys())
            if not keys or not keys.issubset(_OWNER_PROFESSIONAL_EDITABLE_FIELDS):
                return Response(
                    {"error": "O administrador vinculado à loja não pode ser editado."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        obj, err = self.object_or_404(pk)
        if err:
            return err
        estava_ativo = bool(obj.is_active)
        foto_anterior = (obj.foto_url or "").strip()
        serializer = ProfessionalSerializer(obj, data=data, partial=True)
        if serializer.is_valid():
            professional = serializer.save()
            from tenants.middleware import get_current_loja_id
            from superadmin.models import Loja
            from .acesso_profissional import aplicar_situacao_acesso_profissional

            loja_id = get_current_loja_id()
            loja = Loja.objects.filter(pk=loja_id).first() if loja_id else None
            aplicar_situacao_acesso_profissional(loja, professional, estava_ativo=estava_ativo)
            if "foto_url" in data:
                from .views_pacientes import _descartar_foto_perfil_anterior

                _descartar_foto_perfil_anterior(foto_anterior, professional.foto_url or "")
            acesso_erro = _criar_acesso_se_pedido(
                professional,
                criar_acesso=bool(criar_acesso),
                username=username_acesso,
                perfil=perfil_acesso,
            )
            if acesso_erro is not None:
                return acesso_erro
            _sync_memed(professional)
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request, pk):
        return self.put(request, pk)

    def delete(self, request, pk):
        owner_professional_id = LojaContextHelper.get_owner_professional_id()
        if owner_professional_id is not None and int(pk) == owner_professional_id:
            return Response({"error": "O administrador vinculado à loja não pode ser excluído."}, status=status.HTTP_403_FORBIDDEN)
        obj, err = self.object_or_404(pk)
        if err:
            return err
        from django.utils import timezone
        agora = timezone.now()

        # Exclui apenas agendamentos futuros SEM consulta finalizada ou em andamento
        future_appointments = Appointment.objects.filter(professional=obj, date__gte=agora)
        safe_to_delete = future_appointments.exclude(
            consulta__status__in=("COMPLETED", "IN_PROGRESS"),
        )
        count = safe_to_delete.count()
        safe_to_delete.delete()

        HorarioTrabalhoProfissional.objects.filter(professional=obj).delete()
        BloqueioHorario.objects.filter(professional=obj).delete()
        estava_ativo = bool(obj.is_active)
        obj.is_active = False
        obj.save()
        from tenants.middleware import get_current_loja_id
        from superadmin.models import Loja
        from .acesso_profissional import aplicar_situacao_acesso_profissional

        loja_id = get_current_loja_id()
        loja = Loja.objects.filter(pk=loja_id).first() if loja_id else None
        aplicar_situacao_acesso_profissional(loja, obj, estava_ativo=estava_ativo)
        return Response({
            "message": (
                f"Profissional desativado e acesso à clínica bloqueado. "
                f"{count} agendamento(s) futuro(s) excluído(s)."
            ),
        }, status=status.HTTP_200_OK)


class HorarioTrabalhoProfissionalView(GetObjectMixin, APIView):
    """Dias e horários de trabalho do profissional.
    GET /clinica-beleza/professionals/<id>/horarios-trabalho/
    PUT /clinica-beleza/professionals/<id>/horarios-trabalho/
    """

    permission_classes = CLINICA_ADMIN
    model_class = Professional
    not_found_message = "Profissional não encontrado"

    def get(self, request, pk):
        professional, err = self.object_or_404(pk)
        if err:
            return err
        queryset = HorarioTrabalhoProfissional.objects.filter(professional_id=pk).order_by("dia_semana")
        return Response(HorarioTrabalhoProfissionalSerializer(queryset, many=True).data)

    def put(self, request, pk):
        professional, err = self.object_or_404(pk)
        if err:
            return err
        if not isinstance(request.data, list):
            return Response(
                {"error": 'Envie uma lista de horários. Ex.: [{"dia_semana": 0, "hora_entrada": "08:00", "hora_saida": "18:00", "ativo": true}]'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        HorarioTrabalhoProfissional.objects.filter(professional_id=pk).delete()
        created = []
        for item in request.data:
            serializer = HorarioTrabalhoProfissionalSerializer(data=dict(item))
            if serializer.is_valid():
                created.append(HorarioTrabalhoProfissionalSerializer(serializer.save(professional=professional)).data)
            else:
                HorarioTrabalhoProfissional.objects.filter(professional_id=pk).delete()
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        return Response(created, status=status.HTTP_200_OK)


class ProfessionalCommissionView(GetObjectMixin, APIView):
    """GET  /clinica-beleza/professionals/<id>/comissoes/ — lista comissões do profissional.
    POST /clinica-beleza/professionals/<id>/comissoes/ — cria/atualiza comissões (recebe lista).
    """

    permission_classes = CLINICA_ADMIN
    model_class = Professional
    not_found_message = "Profissional não encontrado"

    def get(self, request, pk):
        professional, err = self.object_or_404(pk)
        if err:
            return err
        try:
            qs = ProfessionalCommission.objects.filter(
                professional_id=pk, is_active=True,
            ).select_related("procedure", "convenio", "local_atendimento").order_by(
                "tipo", "procedure__nome", "convenio__nome",
            )
            return Response(ProfessionalCommissionSerializer(qs, many=True).data)
        except Exception:
            logger.exception("Erro ao listar comissões do profissional %s", pk)
            return Response(
                {"error": "Erro ao carregar comissões do profissional."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def post(self, request, pk):
        """Recebe uma lista de comissões. Substitui todas as existentes."""
        from .comissao_config_service import salvar_comissoes_profissional

        professional, err = self.object_or_404(pk)
        if err:
            return err

        try:
            data, error = salvar_comissoes_profissional(professional, request.data)
            if error:
                payload, code = error
                return Response(payload, status=code)
            return Response(data, status=status.HTTP_200_OK)
        except Exception:
            logger.exception("Erro ao salvar comissões do profissional %s", pk)
            return Response(
                {"error": "Erro ao salvar comissões. Verifique os dados e tente novamente."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
