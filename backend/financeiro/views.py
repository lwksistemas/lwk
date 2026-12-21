from datetime import datetime

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.tenant_access import user_can_access_loja

from .eu_service import montar_eu
from .models import Conta, Lancamento
from .painel_service import montar_painel
from .permissao import loja_e_financeira, pode
from .sessao_service import encerrar_outras, encerrar_sessao, listar_sessoes


def _exigir_sessao_da_loja(request, loja):
    from core.auth_cookies import get_session_id_from_request

    from .sessao_service import validar_sessao

    resultado = validar_sessao(request.user.id, get_session_id_from_request(request), loja.id)
    if not resultado["valid"]:
        return Response(
            {"detail": resultado.get("message") or "Sessão inválida para esta loja."},
            status=403,
        )
    return None


def _loja_atual():
    from superadmin.models import Loja
    from tenants.middleware import get_current_loja_id

    loja_id = get_current_loja_id()
    if not loja_id:
        return None
    return Loja.objects.using("default").select_related("tipo_loja").filter(pk=loja_id).first()


def _data(valor: str | None):
    if not valor:
        return None
    try:
        return datetime.strptime(valor[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


class EuView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        if not user_can_access_loja(request.user, loja):
            return Response({"detail": "Sem permissão para esta loja."}, status=403)
        return Response(montar_eu(request.user, loja))


class SessoesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        if not user_can_access_loja(request.user, loja):
            return Response({"detail": "Sem permissão para esta loja."}, status=403)
        from core.auth_cookies import get_session_id_from_request

        return Response(listar_sessoes(request.user.id, loja.id, get_session_id_from_request(request) or ""))


class EncerrarSessaoView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id: str):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        if not encerrar_sessao(request.user.id, loja.id, session_id):
            return Response({"detail": "Sessão não encontrada."}, status=404)
        return Response({"ok": True})


class EncerrarOutrasSessoesView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        from core.auth_cookies import get_session_id_from_request

        atual = get_session_id_from_request(request) or ""
        return Response({"encerradas": encerrar_outras(request.user.id, loja.id, atual)})


class PainelView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        if not pode(request.user, loja, "ver_painel"):
            return Response({"detail": "Sem permissão para ver o painel financeiro."}, status=403)
        hoje = _data(request.query_params.get("hoje")) or datetime.now().date()
        lancamentos = [
            {
                "tipo": item.tipo,
                "status": item.status,
                "valor": item.valor,
                "valor_pago": item.valor_pago,
                "pagamento": item.data_pagamento,
                "vencimento": item.data_vencimento,
                "categoria": item.categoria_nome,
                "descricao": item.descricao,
                "conta_id": item.conta_id,
                "conta_destino_id": item.conta_destino_id,
            }
            for item in Lancamento.objects.all()
        ]
        contas = [
            {
                "id": conta.id,
                "nome": conta.nome,
                "instituicao": conta.instituicao,
                "tipo": conta.tipo,
                "saldo_inicial": conta.saldo_inicial,
                "ativa": conta.ativa,
            }
            for conta in Conta.objects.all()
        ]
        return Response(montar_painel(
            hoje,
            (request.query_params.get("periodo") or "mes_atual").strip(),
            lancamentos,
            contas,
            _data(request.query_params.get("inicio")),
            _data(request.query_params.get("fim")),
        ))
