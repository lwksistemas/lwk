"""Unificação manual de cadastros. A secretária confirma; o sistema não unifica sozinho."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from tenants.middleware import get_current_loja_id

from .models import PermissaoUnificacao, UnificacaoCadastro
from .permissions import CLINICA_ADMIN, CLINICA_RECEPCAO
from .unificacao_service import UnificacaoErro, acesso, confirmar, localizar_principal, prever, reverter


def _negar(acesso_info, chave):
    if acesso_info.get(chave):
        return None
    return Response({"detail": "Você não tem permissão para esta operação."}, status=status.HTTP_403_FORBIDDEN)


class UnificacaoPreverView(APIView):
    permission_classes = CLINICA_RECEPCAO

    def post(self, request):
        info = acesso(request.user, get_current_loja_id())
        negado = _negar(info, "pode_unificar")
        if negado:
            return negado
        try:
            origem = int(request.data.get("origem_id"))
            codigo = request.data.get("codigo") or request.data.get("principal_id")
            if request.data.get("principal_id") and not request.data.get("codigo"):
                return Response(prever(origem, int(request.data["principal_id"]), usuario=request.user))
            return Response(localizar_principal(str(codigo or ""), origem_id=origem, usuario=request.user))
        except (TypeError, ValueError):
            return Response({"detail": "Informe os dois cadastros."}, status=status.HTTP_400_BAD_REQUEST)
        except UnificacaoErro as exc:
            return Response({"detail": exc.message}, status=status.HTTP_400_BAD_REQUEST)


class UnificacaoConfirmarView(APIView):
    permission_classes = CLINICA_RECEPCAO

    def post(self, request):
        info = acesso(request.user, get_current_loja_id())
        negado = _negar(info, "pode_unificar")
        if negado:
            return negado
        if not request.data.get("confirmado"):
            return Response(
                {"detail": "Confirme que os dois cadastros pertencem à mesma pessoa."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            resultado = confirmar(
                origem_id=int(request.data.get("origem_id")),
                principal_id=int(request.data.get("principal_id")),
                motivo=request.data.get("motivo") or "",
                escolhas=request.data.get("escolhas") or {},
                usuario=request.user,
                revisao=request.data.get("revisao") or None,
            )
        except (TypeError, ValueError):
            return Response({"detail": "Informe os dois cadastros."}, status=status.HTTP_400_BAD_REQUEST)
        except UnificacaoErro as exc:
            codigo = status.HTTP_403_FORBIDDEN if exc.pausada else status.HTTP_400_BAD_REQUEST
            return Response({"detail": exc.message, "conflitos": exc.conflitos}, status=codigo)
        return Response(resultado, status=status.HTTP_200_OK)


class UnificacaoHistoricoView(APIView):
    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        info = acesso(request.user, get_current_loja_id())
        if not (info.get("pode_unificar") or info.get("pode_reverter")):
            return Response({"detail": "Você não tem permissão para esta operação."}, status=status.HTTP_403_FORBIDDEN)
        registros = UnificacaoCadastro.objects.all().order_by("-criado_em")[:100]
        return Response([
            {
                "id": item.id,
                "origem_id": item.origem_id,
                "principal_id": item.principal_id,
                "origem_codigo": item.origem_codigo,
                "principal_codigo": item.principal_codigo,
                "motivo": item.motivo,
                "usuario_nome": item.usuario_nome,
                "situacao": item.situacao,
                "criado_em": item.criado_em.isoformat() if item.criado_em else "",
                "quantidades": item.quantidades,
                "financeiro_antes": item.financeiro_antes,
                "financeiro_depois": item.financeiro_depois,
                "vinculos": item.vinculos,
                "dados_antes": item.dados_antes,
                "dados_depois": item.dados_depois,
            }
            for item in registros
        ])


class UnificacaoReverterView(APIView):
    permission_classes = CLINICA_RECEPCAO

    def post(self, request, pk):
        info = acesso(request.user, get_current_loja_id())
        negado = _negar(info, "pode_reverter")
        if negado:
            return negado
        try:
            resultado = reverter(unificacao_id=pk, motivo=request.data.get("motivo") or "", usuario=request.user)
        except UnificacaoErro as exc:
            codigo = status.HTTP_403_FORBIDDEN if exc.pausada else status.HTTP_400_BAD_REQUEST
            return Response({"detail": exc.message, "conflitos": exc.conflitos}, status=codigo)
        return Response(resultado)


class UnificacaoPermissoesView(APIView):
    """O administrador da clínica concede unificar e, separadamente, reverter."""

    permission_classes = CLINICA_ADMIN

    def get(self, request):
        loja_id = get_current_loja_id()
        return Response(_equipe(loja_id))

    def put(self, request):
        loja_id = get_current_loja_id()
        if not loja_id:
            return Response({"detail": "Loja não identificada."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            user_id = int(request.data.get("user_id"))
        except (TypeError, ValueError):
            return Response({"detail": "Informe o usuário."}, status=status.HTTP_400_BAD_REQUEST)
        pode_reverter = bool(request.data.get("pode_reverter"))
        if pode_reverter and not _usuario_e_administrador(user_id, loja_id):
            return Response(
                {"detail": "A reversão só pode ser concedida a um administrador da clínica."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        item, _ = PermissaoUnificacao.objects.update_or_create(
            loja_id=loja_id,
            user_id=user_id,
            defaults={
                "pode_unificar": bool(request.data.get("pode_unificar")),
                "pode_reverter": pode_reverter,
            },
        )
        return Response({
            "user_id": item.user_id,
            "pode_unificar": item.pode_unificar,
            "pode_reverter": item.pode_reverter,
        })


def _equipe(loja_id):
    from superadmin.models import Loja, ProfissionalUsuario

    if not loja_id:
        return []
    permissoes = {
        item.user_id: item
        for item in PermissaoUnificacao.objects.filter(loja_id=loja_id)
    }
    loja = Loja.objects.filter(pk=loja_id).only("owner_id").first()
    vistos = set()
    linhas = []

    def acrescentar(user, perfil: str):
        if user is None or user.id in vistos:
            return
        vistos.add(user.id)
        perm = permissoes.get(user.id)
        fixo = bool(loja and loja.owner_id == user.id) or perfil == ProfissionalUsuario.PERFIL_ADMINISTRADOR
        administrador = fixo
        linhas.append({
            "user_id": user.id,
            "nome": (user.get_full_name() or user.username or "").strip(),
            "username": user.username,
            "perfil": perfil,
            "pode_unificar": fixo or bool(perm and perm.pode_unificar),
            "pode_reverter": bool(loja and loja.owner_id == user.id) or bool(perm and perm.pode_reverter),
            "unificar_fixo": fixo,
            "pode_receber_reversao": administrador,
        })

    if loja and loja.owner_id:
        from django.contrib.auth import get_user_model

        acrescentar(get_user_model().objects.filter(pk=loja.owner_id).first(), "proprietario")
    for vinculo in ProfissionalUsuario.objects.filter(loja_id=loja_id).select_related("user"):
        acrescentar(vinculo.user, vinculo.perfil or "")
    return linhas


def _usuario_e_administrador(user_id: int, loja_id: int) -> bool:
    from superadmin.models import Loja, ProfissionalUsuario

    loja = Loja.objects.filter(pk=loja_id).only("owner_id").first()
    if loja and loja.owner_id == user_id:
        return True
    return ProfissionalUsuario.objects.filter(
        user_id=user_id,
        loja_id=loja_id,
        perfil=ProfissionalUsuario.PERFIL_ADMINISTRADOR,
    ).exists()
