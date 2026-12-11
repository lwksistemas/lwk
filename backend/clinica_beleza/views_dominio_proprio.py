"""Configuração de domínio próprio (plano Completo) — páginas públicas + login/ERP."""
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from tenants.middleware import get_current_loja_id

from .dominio_status_service import IP_DNS_LWK, checar_dns, status_host, status_host_invalido
from .permissions import CLINICA_ADMIN

MSG_UPGRADE = (
    "Seu plano não inclui domínio próprio. "
    "Faça upgrade para o Completo para usar app.sua-clinica.com.br e agenda.sua-clinica.com.br."
)


def _serialize(loja) -> dict:
    from core.loja_public_url import (
        loja_usa_dominio_app,
        loja_usa_dominio_customizado,
        url_agendamento_online,
        url_login_loja,
    )
    from superadmin.plano_features import loja_plano_permite_dominio_customizado

    ok, err = loja_plano_permite_dominio_customizado(loja)
    dominio_app = (getattr(loja, "dominio_app", None) or "").strip()
    dominio_publico = (getattr(loja, "dominio_customizado", None) or "").strip()
    return {
        "disponivel": ok,
        "mensagem": None if ok else (err or MSG_UPGRADE),
        "dominio_app": dominio_app,
        "dominio_publico": dominio_publico,
        "url_login": url_login_loja(loja) if loja_usa_dominio_app(loja) else "",
        "url_agendamento": url_agendamento_online(loja) if loja_usa_dominio_customizado(loja) else "",
        "ip_dns": IP_DNS_LWK,
        "ativo_app": loja_usa_dominio_app(loja),
        "ativo_publico": loja_usa_dominio_customizado(loja),
    }


class DominioProprioConfigView(APIView):
    """GET/PATCH /clinica-beleza/dominio-proprio/"""

    permission_classes = CLINICA_ADMIN

    def get(self, request):
        loja = _loja_atual()
        if loja is None:
            return Response({"error": "Contexto de loja não encontrado"}, status=status.HTTP_404_NOT_FOUND)
        return Response(_serialize(loja))

    def patch(self, request):
        from core.loja_context import LojaContextHelper
        from core.loja_public_url import invalidar_cache_dominios_customizados, normalizar_host
        from superadmin.models import Loja
        from superadmin.plano_features import loja_plano_permite_dominio_customizado

        loja = _loja_atual()
        if loja is None:
            return Response({"error": "Contexto de loja não encontrado"}, status=status.HTTP_404_NOT_FOUND)

        ok, err = loja_plano_permite_dominio_customizado(loja)
        if not ok:
            return Response({"error": err or MSG_UPGRADE}, status=status.HTTP_403_FORBIDDEN)

        data = request.data or {}
        update_fields = []

        if "dominio_app" in data:
            host, err_host = _validar_host_campo(data.get("dominio_app"), loja=loja, campo="dominio_app")
            if err_host:
                return Response({"error": err_host}, status=status.HTTP_400_BAD_REQUEST)
            loja.dominio_app = host or ""
            update_fields.append("dominio_app")

        if "dominio_publico" in data or "dominio_customizado" in data:
            raw = data.get("dominio_publico", data.get("dominio_customizado"))
            host, err_host = _validar_host_campo(raw, loja=loja, campo="dominio_customizado")
            if err_host:
                return Response({"error": err_host}, status=status.HTTP_400_BAD_REQUEST)
            loja.dominio_customizado = host or ""
            update_fields.append("dominio_customizado")

        if not update_fields:
            return Response({"error": "Nenhum campo para atualizar."}, status=status.HTTP_400_BAD_REQUEST)

        # Mesma loja: app e público não podem ser iguais
        app_h = normalizar_host(loja.dominio_app)
        pub_h = normalizar_host(loja.dominio_customizado)
        if app_h and pub_h and app_h == pub_h:
            return Response(
                {"error": "O domínio do app (login) e o da agenda (público) devem ser diferentes."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Gate DNS: só ativa host novo se o A apontar para a LWK
        for campo, host in (("dominio_app", app_h), ("dominio_customizado", pub_h)):
            if campo not in update_fields or not host:
                continue
            dns = checar_dns(host, IP_DNS_LWK)
            if not dns["ok"]:
                return Response(
                    {
                        "error": (
                            f"Não foi possível ativar {host}: {dns['mensagem']} "
                            f"Crie o registro A apontando para {IP_DNS_LWK} e tente de novo."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        loja.save(update_fields=update_fields)
        invalidar_cache_dominios_customizados()
        LojaContextHelper.invalidate_cache(loja.id)
        loja = Loja.objects.using("default").select_related("plano").get(pk=loja.id)
        return Response(_serialize(loja))


class DominioProprioStatusView(APIView):
    """POST /clinica-beleza/dominio-proprio/verificar/ — status DNS/SSL/HTTPS."""

    permission_classes = CLINICA_ADMIN

    def post(self, request):
        loja = _loja_atual()
        if loja is None:
            return Response({"error": "Contexto de loja não encontrado"}, status=status.HTTP_404_NOT_FOUND)

        data = request.data or {}
        raw_app = data.get("dominio_app") or getattr(loja, "dominio_app", "") or ""
        raw_pub = (
            data.get("dominio_publico")
            or data.get("dominio_customizado")
            or getattr(loja, "dominio_customizado", "")
            or ""
        )
        return Response(
            {
                "ip_dns": IP_DNS_LWK,
                "app": _status_validado(raw_app, loja=loja, campo="dominio_app", tipo="app"),
                "publico": _status_validado(raw_pub, loja=loja, campo="dominio_customizado", tipo="publico"),
            }
        )


def _status_validado(raw, *, loja, campo: str, tipo: str) -> dict:
    """Mesma validação do salvamento antes de qualquer consulta de rede."""
    from core.loja_public_url import normalizar_host

    host, err = _validar_host_campo(raw, loja=loja, campo=campo)
    if err:
        return status_host_invalido(normalizar_host(str(raw)), tipo=tipo, mensagem=err)
    return status_host(host or "", tipo=tipo, ip_esperado=IP_DNS_LWK)


def _loja_atual():
    from superadmin.models import Loja

    loja_id = get_current_loja_id()
    if not loja_id:
        return None
    return Loja.objects.using("default").select_related("plano").filter(pk=loja_id).first()


def _validar_host_campo(raw, *, loja, campo: str) -> tuple[str | None, str | None]:
    from core.loja_public_url import host_valido_dominio, normalizar_host
    from superadmin.models import Loja

    texto = ("" if raw is None else str(raw)).strip()
    if not texto:
        return None, None
    host = normalizar_host(texto)
    exemplo = "app.sua-clinica.com.br" if campo == "dominio_app" else "agenda.sua-clinica.com.br"
    if not host_valido_dominio(host):
        return None, f"Informe só o host, sem https:// (ex.: {exemplo})."

    qs_pub = Loja.objects.using("default").filter(dominio_customizado__iexact=host).exclude(pk=loja.pk)
    qs_app = Loja.objects.using("default").filter(dominio_app__iexact=host).exclude(pk=loja.pk)
    if qs_pub.exists() or qs_app.exists():
        return None, "Este domínio já está em uso por outra loja."
    return host, None
