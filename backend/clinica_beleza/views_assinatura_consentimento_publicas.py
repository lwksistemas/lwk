"""Views públicas — assinatura digital do termo de consentimento."""
from contextlib import suppress

from django.http import HttpResponse, JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from .consentimento_assinatura_adapter import ConsultaTermoAssinaturaAdapter
from .consentimento_assinatura_envio_service import (
    enviar_termo_assinado_whatsapp,
    enviar_whatsapp_profissional,
)
from .consentimento_assinatura_publica_service import (
    STATUS_DISPLAY,
    configurar_tenant_publico_clinica,
    documento_da_assinatura,
    preencher_termo_se_vazio,
    resolver_assinatura_publica,
)
from .consentimento_service import limpar_conteudo_termo_exibicao


def _resposta_ja_assinado(assinatura, rotulo, tipo_documento):
    from core.assinatura_confirmacao import confirmacao_assinatura

    return JsonResponse(
        confirmacao_assinatura(
            rotulo,
            getattr(assinatura, "nome_assinante", "") or "",
            getattr(assinatura, "assinado_em", None),
            tipo_documento=tipo_documento,
        )
    )


def _rate_limit_assinatura_publica(request):
    from .throttles import check_rate_limit

    if not check_rate_limit(request, "public_assinatura", "30/min"):
        return JsonResponse(
            {"error": "Muitas tentativas. Aguarde alguns segundos e tente novamente."},
            status=429,
        )
    return None


def _carregar_assinatura_publica(token):
    from core.assinatura_service import decodificar_token, normalizar_token_url

    token = normalizar_token_url(token)
    payload = decodificar_token(token)
    if not payload or not payload.get("loja_id"):
        return None, JsonResponse({"error": "Link inválido."}, status=400)

    err = configurar_tenant_publico_clinica(payload["loja_id"])
    if err:
        return None, JsonResponse({"error": err}, status=400)

    adapter = ConsultaTermoAssinaturaAdapter()
    _payload, assinatura, ass_err = resolver_assinatura_publica(adapter, token)
    if ass_err or not assinatura:
        return None, JsonResponse({"error": ass_err or "Link inválido."}, status=400)
    if assinatura.assinado:
        return None, _resposta_ja_assinado(assinatura, "Termo", "termo_consentimento")
    if assinatura.is_expirado:
        return None, JsonResponse(
            {"error": "Este link não vale mais: a consulta já foi finalizada."},
            status=400,
        )

    termo_proc = documento_da_assinatura(adapter, assinatura)
    if not termo_proc:
        return None, JsonResponse(
            {"error": "Termo não encontrado. Solicite novo envio à clínica."},
            status=400,
        )

    return (payload, adapter, assinatura, termo_proc), None


@method_decorator(csrf_exempt, name="dispatch")
class ConsultaAssinaturaPublicaView(View):
    """GET/POST /api/clinica-beleza/assinar-consentimento/{token}/
    """

    def dispatch(self, request, *args, **kwargs):
        limited = _rate_limit_assinatura_publica(request)
        if limited:
            return limited
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, token):
        from core.assinatura_service import normalizar_token_url

        token = normalizar_token_url(token)
        ctx, err = _carregar_assinatura_publica(token)
        if err:
            return err

        payload, _adapter, assinatura, termo_proc = ctx
        preencher_termo_se_vazio(termo_proc)
        consulta = termo_proc.consulta
        loja_nome = ""
        from superadmin.models import Loja

        loja = Loja.objects.using("default").filter(id=consulta.loja_id).first()
        if loja:
            loja_nome = loja.nome

        nome_proc = termo_proc.procedure.nome
        from .termos_consentimento_service import (
            normalizar_secoes,
            template_efetivo_do_termo,
        )
        # Versão congelada do documento (ou template atual, se o termo for legado).
        tpl = template_efetivo_do_termo(termo_proc)
        tipo_termo = "interativo" if tpl and tpl.is_interativo else "simples"
        from .consentimento_service import procedimentos_do_termo, renderizar_texto_termo
        procs_doc = procedimentos_do_termo(termo_proc)
        secoes = []
        introducao = ""
        if tipo_termo == "interativo" and tpl:
            introducao = renderizar_texto_termo(tpl.introducao or "", consulta, termo_proc.procedure, procs_doc)
            for secao in normalizar_secoes(tpl.secoes):
                secao["titulo"] = renderizar_texto_termo(secao["titulo"], consulta, termo_proc.procedure, procs_doc)
                secao["texto"] = renderizar_texto_termo(secao["texto"], consulta, termo_proc.procedure, procs_doc)
                secoes.append(secao)

        return JsonResponse({
            "tipo_documento": "termo_consentimento",
            "tipo_termo": tipo_termo,
            "titulo": nome_proc,
            "procedimentos_nomes": nome_proc,
            "procedure_id": termo_proc.procedure_id,
            "nome_assinante": assinatura.nome_assinante,
            "tipo_assinante": assinatura.tipo,
            "tipo_assinante_display": assinatura.get_tipo_display(),
            "paciente_nome": consulta.patient.nome if consulta.patient else "",
            "profissional_nome": consulta.professional.nome if consulta.professional else "",
            "clinica_nome": loja_nome,
            "conteudo_termo": limpar_conteudo_termo_exibicao(termo_proc.conteudo_termo or ""),
            "introducao": introducao,
            "secoes": secoes,
        })

    def post(self, request, token):
        from clinica_beleza.media_docs_service import _salvar_termo_no_servidor_midia
        from core.assinatura_service import (
            criar_assinatura,
            enviar_email_parte2,
            enviar_pdf_final,
            normalizar_token_url,
            registrar_assinatura,
        )

        token = normalizar_token_url(token)
        ctx, err = _carregar_assinatura_publica(token)
        if err:
            return err

        payload, adapter, assinatura, termo_proc = ctx
        loja_id = payload["loja_id"]

        import json

        from .termos_consentimento_service import (
            ACAO_CONSINTO,
            ACAO_DUVIDAS,
            ACAO_RECUSA,
            acao_das_respostas,
            normalizar_acao_paciente,
            normalizar_secoes,
            sanitizar_respostas_interativo,
            template_efetivo_do_termo,
            texto_da_manifestacao,
            validar_respostas_interativo,
        )
        tpl = template_efetivo_do_termo(termo_proc)
        interativo_paciente = bool(tpl and tpl.is_interativo and assinatura.tipo == "paciente")
        acao = ACAO_CONSINTO
        texto_manifestacao = ""
        respostas = None
        if assinatura.tipo == "paciente":
            # Teto defensivo: respostas interativas cabem em poucos KB.
            corpo = request.body or b"{}"
            if len(corpo) > 65_536:
                return JsonResponse(
                    {"error": "Payload muito grande."},
                    status=413,
                )
            try:
                body = json.loads(corpo)
            except json.JSONDecodeError:
                body = {}
            if not isinstance(body, dict):
                body = {}
            acao_body = normalizar_acao_paciente(body.get("acao"))
            if body.get("acao") and acao_body is None:
                return JsonResponse({"error": "Ação inválida."}, status=400)
            texto_manifestacao = str(body.get("texto") or "").strip()
            if interativo_paciente:
                secoes = normalizar_secoes(tpl.secoes)
                # Sem `existentes`: chaves `_` do body e de um JSON já envenenado
                # não entram. O servidor grava `_texto_assinado` só em congelar_termo_assinado.
                respostas = sanitizar_respostas_interativo(
                    secoes,
                    body.get("respostas_interativo") or {},
                )
                acao = acao_body or acao_das_respostas(secoes, respostas) or ACAO_CONSINTO
                if not texto_manifestacao:
                    texto_manifestacao = texto_da_manifestacao(secoes, respostas)
                erro_resp = validar_respostas_interativo(secoes, respostas, acao=acao)
                if erro_resp:
                    return JsonResponse({"error": erro_resp}, status=400)
            else:
                acao = acao_body or ACAO_CONSINTO

        if acao in (ACAO_DUVIDAS, ACAO_RECUSA):
            # Não é consentimento: não assina, não congela texto, não avança para o profissional.
            try:
                novo_status = adapter.registrar_manifestacao_paciente(
                    termo_proc, acao, texto_manifestacao, loja_id,
                )
            except ValueError as exc:
                return JsonResponse({"error": str(exc)}, status=400)
            return JsonResponse({
                "success": True,
                "acao": acao,
                "proximo_status": novo_status,
                "proximo_status_display": STATUS_DISPLAY.get(novo_status, novo_status),
                "procedimento": termo_proc.procedure.nome,
            })

        if respostas is not None:
            termo_proc.respostas_interativo = respostas
            termo_proc.save(update_fields=["respostas_interativo", "updated_at"])

        from .throttles import _get_client_ip

        ip = _get_client_ip(request)
        ua = request.META.get("HTTP_USER_AGENT", "")

        novo_status = registrar_assinatura(adapter, assinatura, ip, ua)

        if novo_status == "aguardando_profissional":
            assinatura_prof = criar_assinatura(adapter, termo_proc, "profissional", loja_id)
            enviar_email_parte2(adapter, termo_proc, assinatura_prof, loja_id)
            with suppress(Exception):
                enviar_whatsapp_profissional(
                    termo_proc=termo_proc,
                    adapter=adapter,
                    assinatura=assinatura_prof,
                    loja_id=loja_id,
                    user=request.user if request.user.is_authenticated else None,
                )

        if novo_status == "concluido":
            enviar_pdf_final(adapter, termo_proc, loja_id)
            # Salvar PDF do termo assinado no servidor de mídia ({paciente}/pdf/)
            with suppress(Exception):
                _salvar_termo_no_servidor_midia(adapter, termo_proc, loja_id)
            with suppress(Exception):
                enviar_termo_assinado_whatsapp(
                    termo_proc=termo_proc,
                    adapter=adapter,
                    loja_id=loja_id,
                    user=request.user if request.user.is_authenticated else None,
                )

        return JsonResponse({
            "success": True,
            "proximo_status": novo_status,
            "proximo_status_display": STATUS_DISPLAY.get(novo_status, novo_status),
            "procedimento": termo_proc.procedure.nome,
        })


@method_decorator(csrf_exempt, name="dispatch")
class ConsultaAssinaturaPdfPublicaView(View):
    """GET /api/clinica-beleza/assinar-consentimento/{token}/pdf/"""

    def dispatch(self, request, *args, **kwargs):
        limited = _rate_limit_assinatura_publica(request)
        if limited:
            return limited
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, token):
        from core.assinatura_service import normalizar_token_url

        token = normalizar_token_url(token)
        ctx, err = _carregar_assinatura_publica(token)
        if err:
            return err

        _payload, adapter, _assinatura, termo_proc = ctx
        preencher_termo_se_vazio(termo_proc)
        # Leitura pré-assinatura: situação real; auditoria só das partes já assinadas.
        pdf = adapter.gerar_pdf(termo_proc, incluir_assinaturas=True)
        from clinica_beleza.termo_consentimento_pdf import (
            content_disposition_termo,
            nome_arquivo_pdf_termo,
        )
        nome_arquivo = nome_arquivo_pdf_termo(termo_proc)
        response = HttpResponse(pdf.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = content_disposition_termo(
            nome_arquivo, disposition="attachment",
        )
        response["Access-Control-Expose-Headers"] = "Content-Disposition"
        return response
