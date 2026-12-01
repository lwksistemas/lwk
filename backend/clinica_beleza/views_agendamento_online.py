"""Admin e API pública do Agendamento Online."""
from __future__ import annotations

import logging
from datetime import datetime

from django.utils.dateparse import parse_date, parse_datetime
from django.utils.timezone import get_current_timezone, is_naive, make_aware
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from clinica_beleza.permissions import CLINICA_ADMIN
from tenants.middleware import _configure_tenant_db_for_loja, get_current_loja_id

from .agendamento_online_service import (
    AgendamentoOnlineError,
    acoes_cliente_online,
    categorias_com_procedimentos,
    buscar_paciente_publico,
    cancelar_agendamento_online,
    config_publica_ativa,
    criar_agendamento_online,
    dados_avaliacao_publica,
    dias_com_vaga,
    gerar_slots_dia,
    get_or_create_config,
    procedimentos_liberados,
    loja_tem_avaliacao_online,
    profissionais_para_consulta_avaliacao,
    valor_consulta_avaliacao_loja,
    profissionais_para_procedimento,
    reagendar_agendamento_online,
    serializar_procedimento_publico,
    serializar_profissional_publico,
)
from .models import (
    AgendamentoOnlineHorario,
    AgendamentoOnlineProcedimento,
    AgendamentoOnlineProfissional,
    Appointment,
    Procedure,
    Professional,
)

logger = logging.getLogger(__name__)


def _loja_from_slug(slug: str):
    from superadmin.loja_utils import resolve_loja_by_slug_or_atalho

    return resolve_loja_by_slug_or_atalho(slug, is_active=True)


def _ativar_tenant(loja) -> bool:
    return bool(_configure_tenant_db_for_loja(loja))


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------

class AgendamentoOnlineConfigView(APIView):
    """GET/PATCH /clinica-beleza/agendamento-online/config/"""

    permission_classes = CLINICA_ADMIN

    def get(self, request):
        loja_id = get_current_loja_id()
        cfg = get_or_create_config(loja_id)
        return Response(_serialize_config(cfg, request))

    def patch(self, request):
        loja_id = get_current_loja_id()
        cfg = get_or_create_config(loja_id)
        data = request.data or {}
        campos = [
            "ativo", "antecedencia_minima_horas", "dias_futuros", "permitir_mesmo_dia",
            "intervalo_slots_minutos", "modo_confirmacao",
            "permitir_cancelamento_cliente",
            "permitir_reagendamento_cliente", "prazo_cancelamento_horas", "reserva_pendente_minutos",
            "exibir_valor_avaliacao",
            "enviar_confirmacao", "enviar_lembrete", "enviar_cancelamento", "enviar_reagendamento",
            "notificar_secretaria", "botao_whatsapp_ativo", "whatsapp_secretaria",
            "nome_publico", "texto_apresentacao", "logo_url", "banner_url",
            "cor_primaria", "cor_secundaria", "endereco_publico", "telefone_publico",
            "politica_privacidade",
        ]
        for campo in campos:
            if campo in data:
                setattr(cfg, campo, data[campo])
        cfg.save()
        return Response(_serialize_config(cfg, request))


class AgendamentoOnlineQrView(APIView):
    """GET /clinica-beleza/agendamento-online/qr/ — QR do link público (PNG base64)."""

    permission_classes = CLINICA_ADMIN

    def get(self, request):
        from core.loja_public_url import frontend_url_padrao
        from core.mfa_service import qr_code_base64

        loja_id = get_current_loja_id()
        cfg = get_or_create_config(loja_id)
        data = _serialize_config(cfg, request)
        path = (data.get("link_publico") or "").strip()
        if not path:
            return Response({"error": "Link público indisponível."}, status=400)
        link = path if path.startswith("http") else f"{frontend_url_padrao()}{path}"
        qr = qr_code_base64(link)
        if not qr:
            return Response({"error": "Não foi possível gerar o QR Code."}, status=500)
        return Response({
            "link": link,
            "qr_base64": qr,
            "qr_data_url": f"data:image/png;base64,{qr}",
        })


def _payload_avaliacao_publica(cfg, loja_id: int) -> dict:
    dados = dados_avaliacao_publica(cfg, loja_id)
    return {
        "avaliacao_exibir_valor": dados["exibir_valor"],
        "avaliacao_preco": dados["preco"],
        "avaliacao_preco_rotulo": dados["preco_rotulo"],
    }


def _serialize_config(cfg, request=None) -> dict:
    from core.loja_public_url import link_publico_agendamento_config
    from superadmin.models import Loja

    loja = getattr(request, "loja", None) if request is not None else None
    if loja is None and cfg.loja_id:
        try:
            loja = Loja.objects.using("default").select_related("plano").filter(pk=cfg.loja_id).first()
        except Exception:
            loja = None
    link = link_publico_agendamento_config(loja)
    valor_avaliacao = valor_consulta_avaliacao_loja(cfg.loja_id)
    return {
        "id": cfg.id,
        "ativo": cfg.ativo,
        "antecedencia_minima_horas": cfg.antecedencia_minima_horas,
        "dias_futuros": cfg.dias_futuros,
        "permitir_mesmo_dia": cfg.permitir_mesmo_dia,
        "intervalo_slots_minutos": cfg.intervalo_slots_minutos,
        "modo_confirmacao": cfg.modo_confirmacao,
        "permitir_cancelamento_cliente": cfg.permitir_cancelamento_cliente,
        "permitir_reagendamento_cliente": cfg.permitir_reagendamento_cliente,
        "prazo_cancelamento_horas": cfg.prazo_cancelamento_horas,
        "reserva_pendente_minutos": cfg.reserva_pendente_minutos,
        "exibir_valor_avaliacao": bool(getattr(cfg, "exibir_valor_avaliacao", True)),
        "valor_avaliacao": str(valor_avaliacao) if valor_avaliacao is not None else None,
        "enviar_confirmacao": cfg.enviar_confirmacao,
        "enviar_lembrete": cfg.enviar_lembrete,
        "enviar_cancelamento": cfg.enviar_cancelamento,
        "enviar_reagendamento": cfg.enviar_reagendamento,
        "notificar_secretaria": cfg.notificar_secretaria,
        "botao_whatsapp_ativo": cfg.botao_whatsapp_ativo,
        "whatsapp_secretaria": cfg.whatsapp_secretaria,
        "nome_publico": cfg.nome_publico,
        "texto_apresentacao": cfg.texto_apresentacao,
        "logo_url": cfg.logo_url,
        "banner_url": cfg.banner_url,
        "cor_primaria": cfg.cor_primaria,
        "cor_secundaria": cfg.cor_secundaria,
        "endereco_publico": cfg.endereco_publico,
        "telefone_publico": cfg.telefone_publico,
        "politica_privacidade": cfg.politica_privacidade,
        "link_publico": link,
    }


class AgendamentoOnlineProfissionaisView(APIView):
    """GET/PUT /clinica-beleza/agendamento-online/profissionais/"""

    permission_classes = CLINICA_ADMIN

    def get(self, request):
        get_current_loja_id()
        pros = Professional.objects.filter(is_active=True, is_profissional=True).order_by("nome")
        vinculos = {
            v.professional_id: v
            for v in AgendamentoOnlineProfissional.objects.filter(professional_id__in=[p.id for p in pros]).prefetch_related("horarios")
        }
        saida = []
        for p in pros:
            v = vinculos.get(p.id)
            procedimentos_ids = None
            if v is not None:
                procedimentos_ids = getattr(v, "procedimentos_ids", None)
            saida.append({
                "professional_id": p.id,
                "nome": p.nome,
                "especialidade": p.especialidade or "",
                "foto_url": getattr(p, "foto_url", None) or "",
                "liberado": bool(v.liberado) if v else False,
                "bloqueado_temporariamente": bool(v.bloqueado_temporariamente) if v else False,
                "usar_horarios_exclusivos": bool(v.usar_horarios_exclusivos) if v else False,
                "procedimentos_ids": procedimentos_ids,
                "permitir_avaliacao": bool(getattr(v, "permitir_avaliacao", False)) if v else False,
                "horarios": [
                    {
                        "id": h.id,
                        "dia_semana": h.dia_semana,
                        "hora_inicio": h.hora_inicio.strftime("%H:%M"),
                        "hora_fim": h.hora_fim.strftime("%H:%M"),
                        "ativo": h.ativo,
                    }
                    for h in (v.horarios.all() if v else [])
                ],
            })
        return Response(saida)

    def put(self, request):
        loja_id = get_current_loja_id()
        itens = request.data if isinstance(request.data, list) else request.data.get("profissionais") or []
        for item in itens:
            pid = item.get("professional_id") or item.get("professional")
            if not pid:
                continue
            prof = Professional.objects.filter(pk=pid, is_active=True).first()
            if not prof:
                continue
            v, _ = AgendamentoOnlineProfissional.objects.get_or_create(
                professional=prof, defaults={"loja_id": loja_id},
            )
            for campo in ("liberado", "bloqueado_temporariamente", "usar_horarios_exclusivos", "permitir_avaliacao"):
                if campo in item:
                    setattr(v, campo, bool(item[campo]))
            if "procedimentos_ids" in item:
                raw = item.get("procedimentos_ids")
                if raw is None:
                    v.procedimentos_ids = None
                elif isinstance(raw, list):
                    limpos = []
                    for x in raw:
                        try:
                            limpos.append(int(x))
                        except (TypeError, ValueError):
                            continue
                    # Lista com todos os procedimentos online equivalentes a "todos" (null).
                    online_ids = set(
                        AgendamentoOnlineProcedimento.objects.filter(liberado=True)
                        .values_list("procedure_id", flat=True)
                    )
                    if online_ids and set(limpos) >= online_ids:
                        v.procedimentos_ids = None
                    else:
                        v.procedimentos_ids = limpos
                else:
                    v.procedimentos_ids = None
            if not v.loja_id:
                v.loja_id = loja_id
            v.save()
            if "horarios" in item:
                v.horarios.all().delete()
                for h in item.get("horarios") or []:
                    AgendamentoOnlineHorario.objects.create(
                        vinculo=v,
                        loja_id=loja_id,
                        dia_semana=int(h["dia_semana"]),
                        hora_inicio=h["hora_inicio"],
                        hora_fim=h["hora_fim"],
                        ativo=bool(h.get("ativo", True)),
                    )
        return self.get(request)


class AgendamentoOnlineProcedimentosView(APIView):
    """GET/POST /clinica-beleza/agendamento-online/procedimentos/"""

    permission_classes = CLINICA_ADMIN

    def get(self, request):
        get_current_loja_id()
        vinculos = (
            AgendamentoOnlineProcedimento.objects.select_related("procedure")
            .prefetch_related("profissionais")
            .order_by("ordem", "id")
        )
        return Response([_serialize_proc_admin(v) for v in vinculos])

    def post(self, request):
        loja_id = get_current_loja_id()
        pid = request.data.get("procedure_id") or request.data.get("procedure")
        procedure = Procedure.objects.filter(pk=pid, is_active=True).first()
        if not procedure:
            return Response({"error": "Procedimento não encontrado."}, status=400)
        v, created = AgendamentoOnlineProcedimento.objects.get_or_create(
            procedure=procedure,
            defaults={
                "loja_id": loja_id,
                "liberado": True,
                "exibir_valor": bool(request.data.get("exibir_valor", True)),
            },
        )
        if not created:
            return Response({"error": "Procedimento já vinculado."}, status=400)
        ids = request.data.get("profissionais") or []
        if ids:
            v.profissionais.set(Professional.objects.filter(pk__in=ids))
        return Response(_serialize_proc_admin(v), status=201)


class AgendamentoOnlineProcedimentoDetailView(APIView):
    """PATCH/DELETE /clinica-beleza/agendamento-online/procedimentos/<pk>/"""

    permission_classes = CLINICA_ADMIN

    def patch(self, request, pk):
        get_current_loja_id()
        v = AgendamentoOnlineProcedimento.objects.filter(pk=pk).select_related("procedure").first()
        if not v:
            return Response({"error": "Não encontrado."}, status=404)
        for campo in ("liberado", "exibir_valor", "ordem"):
            if campo in request.data:
                setattr(v, campo, request.data[campo])
        v.save()
        if "profissionais" in request.data:
            ids = request.data.get("profissionais") or []
            v.profissionais.set(Professional.objects.filter(pk__in=ids))
        return Response(_serialize_proc_admin(v))

    def delete(self, request, pk):
        get_current_loja_id()
        deleted, _ = AgendamentoOnlineProcedimento.objects.filter(pk=pk).delete()
        if not deleted:
            return Response({"error": "Não encontrado."}, status=404)
        return Response(status=204)


def _serialize_proc_admin(v: AgendamentoOnlineProcedimento) -> dict:
    p = v.procedure
    return {
        "id": v.id,
        "procedure_id": p.id,
        "nome": p.nome,
        "categoria": p.categoria or "",
        "duracao_minutos": int(p.duracao_minutos or 0),
        "preco": str(p.preco) if p.preco is not None else None,
        "liberado": v.liberado,
        "exibir_valor": v.exibir_valor,
        "ordem": v.ordem,
        "profissionais": list(v.profissionais.values_list("id", flat=True)),
        "profissionais_nomes": list(v.profissionais.values_list("nome", flat=True)),
    }


# ---------------------------------------------------------------------------
# Público (AllowAny + slug)
# ---------------------------------------------------------------------------

class AgendamentoOnlinePublicoInfoView(APIView):
    """GET /clinica-beleza/agendamento-online/publico/<slug>/"""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug):
        loja = _loja_from_slug(slug)
        if not loja:
            return Response({"disponivel": False, "error": "Clínica não encontrada."}, status=404)
        from superadmin.plano_features import loja_plano_permite_agendamento_online

        ok, msg = loja_plano_permite_agendamento_online(loja)
        if not ok:
            return Response({"disponivel": False, "error": msg or "Agendamento online indisponível."})
        if not _ativar_tenant(loja):
            return Response({"disponivel": False, "error": "Clínica indisponível."}, status=503)
        cfg = config_publica_ativa(loja.id)
        if not cfg:
            return Response({
                "disponivel": False,
                "error": "O agendamento online está temporariamente indisponível.",
                "telefone": getattr(loja, "telefone", "") or "",
                "nome": loja.nome,
            })
        whatsapp = cfg.whatsapp_secretaria or cfg.telefone_publico or getattr(loja, "telefone", "") or ""
        return Response({
            "disponivel": True,
            "slug": slug,
            "atalho": getattr(loja, "atalho", "") or "",
            "nome": cfg.nome_publico or loja.nome,
            "texto_apresentacao": cfg.texto_apresentacao
                or "Agende seu atendimento de forma prática, rápida e segura.",
            "logo_url": cfg.logo_url or getattr(loja, "logo", None) or getattr(loja, "login_logo", None) or "",
            "banner_url": (cfg.banner_url or "").strip(),
            "cor_primaria": cfg.cor_primaria or getattr(loja, "cor_primaria", None) or "#EC4899",
            "cor_secundaria": cfg.cor_secundaria or getattr(loja, "cor_secundaria", None) or "#DB2777",
            "endereco": cfg.endereco_publico or "",
            "telefone": cfg.telefone_publico or getattr(loja, "telefone", "") or "",
            "politica_privacidade": cfg.politica_privacidade or "",
            "botao_whatsapp_ativo": cfg.botao_whatsapp_ativo,
            "whatsapp": whatsapp,
            "modo_confirmacao": cfg.modo_confirmacao,
            "permitir_consulta_avaliacao": loja_tem_avaliacao_online(),
            **_payload_avaliacao_publica(cfg, loja.id),
        })


class AgendamentoOnlinePublicoCategoriasView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        if not config_publica_ativa(loja.id):
            return Response({"error": "Agendamento online desativado."}, status=403)
        return Response(categorias_com_procedimentos(loja.id))


class AgendamentoOnlinePublicoProcedimentosView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        if not config_publica_ativa(loja.id):
            return Response({"error": "Agendamento online desativado."}, status=403)
        categoria = (request.query_params.get("categoria") or "").strip()
        itens = []
        for v in procedimentos_liberados(loja.id):
            if categoria and (v.procedure.categoria or "") != categoria:
                continue
            itens.append(serializar_procedimento_publico(v))
        return Response(itens)


def _consulta_avaliacao_solicitada(request) -> bool:
    raw = request.query_params.get("consulta_avaliacao")
    if raw is None and hasattr(request, "data"):
        raw = (request.data or {}).get("consulta_avaliacao")
    if raw is None:
        return False
    return str(raw).strip().lower() in {"1", "true", "sim", "yes"}


def _resolver_appointment_por_token(loja, token: str):
    from .agenda_confirmacao_service import (
        decodificar_token_confirmacao,
        token_confirmacao_desatualizado,
    )

    payload = decodificar_token_confirmacao(token)
    if not payload:
        return None, Response(
            {"error": "Este link de confirmação é inválido ou expirou.", "codigo": "link_invalido"},
            status=404,
        )
    if int(payload.get("loja_id") or 0) != int(loja.id):
        return None, Response(
            {
                "error": "Este link de confirmação não pertence a esta clínica.",
                "codigo": "link_invalido",
            },
            status=404,
        )
    appointment = (
        Appointment.objects.select_related("professional", "procedure", "patient")
        .filter(pk=payload.get("doc_id"), origem=Appointment.ORIGEM_ONLINE)
        .first()
    )
    if not appointment:
        return None, Response(
            {
                "error": (
                    "Este agendamento foi excluído ou não está mais disponível. "
                    "Fale com a clínica se precisar remarcar."
                ),
                "codigo": "agendamento_excluido",
            },
            status=404,
        )
    if token_confirmacao_desatualizado(payload, appointment):
        return None, Response(
            {
                "error": (
                    "Este agendamento foi alterado. O link anterior não vale mais — "
                    "consulte a clínica ou use o novo comprovante enviado no WhatsApp."
                ),
                "codigo": "link_substituido",
            },
            status=404,
        )
    return appointment, None


def _serializar_comprovante(loja, appointment, cfg, token: str, *, mensagem: str | None = None) -> dict:
    from django.utils.timezone import localtime

    from .agenda_confirmacao_service import (
        gerar_token_confirmacao,
        url_comprovante_agendamento_online,
    )

    dt = localtime(appointment.date) if appointment.date else None
    pendente = bool(cfg and cfg.modo_confirmacao == "secretaria")
    if appointment.status == "CANCELLED":
        msg = mensagem or "Este agendamento foi cancelado."
        pendente = False
    elif appointment.status in ("COMPLETED", "NO_SHOW"):
        msg = mensagem or "Este agendamento já foi concluído."
        pendente = False
    elif pendente:
        msg = mensagem or (
            "Solicitação de agendamento enviada com sucesso! Aguarde a confirmação da clínica."
        )
    else:
        # Título da tela já diz "Agendamento confirmado!" — evita mensagem repetida.
        msg = mensagem or ""

    token_out = gerar_token_confirmacao(
        loja.id,
        appointment.id,
        generation=getattr(appointment, "confirmacao_generation", None),
    )

    procedure_nome = ""
    if appointment.procedure_id and appointment.procedure:
        procedure_nome = appointment.procedure.nome or ""
    elif not appointment.procedure_id:
        procedure_nome = "Avaliação"

    patient = getattr(appointment, "patient", None)
    acoes = acoes_cliente_online(appointment, cfg)
    return {
        "id": appointment.id,
        "numero": appointment.id,
        "status": appointment.status,
        "pendente_aprovacao": pendente,
        "mensagem": msg,
        "date": appointment.date.isoformat() if appointment.date else "",
        "date_ymd": dt.date().isoformat() if dt else "",
        "time": dt.strftime("%H:%M") if dt else "",
        "professional_id": appointment.professional_id,
        "professional_nome": getattr(appointment.professional, "nome", "") or "",
        "professional_especialidade": getattr(appointment.professional, "especialidade", "") or "",
        "procedure_id": appointment.procedure_id,
        "procedure_nome": procedure_nome,
        "patient_nome": getattr(patient, "nome", "") if patient else "",
        "origem": appointment.origem,
        "confirmacao_token": token_out,
        "confirmacao_url": url_comprovante_agendamento_online(loja, token_out),
        "clinica_nome": (cfg.nome_publico if cfg and cfg.nome_publico else None) or loja.nome,
        "clinica_endereco": (cfg.endereco_publico if cfg else "") or getattr(loja, "recibo_endereco", "") or "",
        "clinica_telefone": (cfg.telefone_publico if cfg else "")
        or getattr(loja, "telefone_contato", "")
        or "",
        "clinica_email": getattr(loja, "email_contato", "") or "",
        **acoes,
    }


class AgendamentoOnlinePublicoProfissionaisView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        cfg = config_publica_ativa(loja.id)
        if not cfg:
            return Response({"error": "Agendamento online desativado."}, status=403)
        if _consulta_avaliacao_solicitada(request):
            if not loja_tem_avaliacao_online():
                return Response({"error": "Avaliação sem procedimento não está liberada."}, status=403)
            return Response([
                serializar_profissional_publico(v)
                for v in profissionais_para_consulta_avaliacao()
            ])
        procedure_id = request.query_params.get("procedure")
        vinculo = (
            AgendamentoOnlineProcedimento.objects.filter(
                procedure_id=procedure_id, liberado=True,
            ).first()
        )
        if not vinculo:
            return Response([])
        return Response([
            serializar_profissional_publico(v)
            for v in profissionais_para_procedimento(vinculo)
        ])


class AgendamentoOnlinePublicoDisponibilidadeView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        cfg = config_publica_ativa(loja.id)
        if not cfg:
            return Response({"error": "Agendamento online desativado."}, status=403)
        so_consulta = _consulta_avaliacao_solicitada(request)
        try:
            professional_id = int(request.query_params.get("professional"))
        except (TypeError, ValueError):
            return Response({"error": "Informe professional."}, status=400)
        procedure = None
        if so_consulta:
            if not loja_tem_avaliacao_online():
                return Response({"error": "Avaliação sem procedimento não está liberada."}, status=403)
            vinculo_ok = AgendamentoOnlineProfissional.objects.filter(
                professional_id=professional_id,
                liberado=True,
                bloqueado_temporariamente=False,
                permitir_avaliacao=True,
                professional__is_active=True,
            ).exists()
            if not vinculo_ok:
                return Response(
                    {"error": "Este profissional não realiza avaliação sem procedimento."},
                    status=400,
                )
        else:
            try:
                procedure_id = int(request.query_params.get("procedure"))
            except (TypeError, ValueError):
                return Response({"error": "Informe professional e procedure."}, status=400)
            procedure = Procedure.objects.filter(pk=procedure_id, is_active=True).first()
            if not procedure:
                return Response({"error": "Dados inválidos."}, status=400)
        professional = Professional.objects.filter(pk=professional_id, is_active=True).first()
        if not professional:
            return Response({"error": "Dados inválidos."}, status=400)
        excluir_id = None
        raw_excluir = request.query_params.get("exclude_appointment")
        if raw_excluir not in (None, ""):
            try:
                excluir_id = int(raw_excluir)
            except (TypeError, ValueError):
                return Response({"error": "exclude_appointment inválido."}, status=400)
        dia_raw = request.query_params.get("date")
        if dia_raw:
            dia = parse_date(dia_raw)
            if not dia:
                return Response({"error": "Data inválida."}, status=400)
            return Response({
                "date": dia.isoformat(),
                "slots": gerar_slots_dia(
                    professional=professional,
                    procedure=procedure,
                    dia=dia,
                    config=cfg,
                    excluir_appointment_id=excluir_id,
                ),
            })
        return Response({
            "dias": dias_com_vaga(
                professional=professional,
                procedure=procedure,
                config=cfg,
                excluir_appointment_id=excluir_id,
            ),
        })


class AgendamentoOnlinePublicoCriarView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, slug):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        cfg = config_publica_ativa(loja.id)
        if not cfg:
            return Response({"error": "Agendamento online desativado."}, status=403)

        data = request.data or {}
        cpf = (data.get("cpf") or "").strip()
        nome = (data.get("nome") or "").strip()
        telefone = (data.get("telefone") or data.get("celular") or "").strip()
        email = (data.get("email") or "").strip()
        nascimento_raw = (data.get("data_nascimento") or "").strip()
        if not cpf or not nome or not telefone or not email or not nascimento_raw:
            return Response(
                {"error": "CPF, nome, celular, e-mail e data de nascimento são obrigatórios."},
                status=400,
            )
        nascimento = parse_date(str(nascimento_raw))
        if not nascimento:
            return Response({"error": "Informe uma data de nascimento válida."}, status=400)
        so_consulta = _consulta_avaliacao_solicitada(request)
        try:
            professional_id = int(data.get("professional"))
        except (TypeError, ValueError):
            return Response({"error": "Profissional é obrigatório."}, status=400)
        procedure_id = None
        if not so_consulta:
            try:
                procedure_id = int(data.get("procedure"))
            except (TypeError, ValueError):
                return Response({"error": "Procedimento e profissional são obrigatórios."}, status=400)

        date_raw = data.get("date") or data.get("data")
        date_start = parse_datetime(str(date_raw)) if date_raw else None
        if date_start is None and data.get("date_ymd") and data.get("time"):
            date_start = parse_datetime(f"{data['date_ymd']}T{data['time']}:00")
        if date_start is None:
            return Response({"error": "Data/hora inválida."}, status=400)
        if is_naive(date_start):
            date_start = make_aware(date_start, get_current_timezone())

        try:
            appointment = criar_agendamento_online(
                loja_id=loja.id,
                config=cfg,
                professional_id=professional_id,
                procedure_id=procedure_id,
                date_start=date_start,
                cpf=cpf,
                nome=nome,
                telefone=telefone,
                email=email,
                observacoes=(data.get("observacoes") or "").strip(),
                data_nascimento=nascimento,
            )
        except AgendamentoOnlineError as exc:
            return Response({"error": exc.message}, status=400)
        except Exception as exc:
            from .agenda_service import AgendaValidationError
            if isinstance(exc, AgendaValidationError):
                return Response({"error": exc.message}, status=400)
            logger.exception("Erro ao criar agendamento online")
            return Response({"error": "Não foi possível concluir o agendamento."}, status=500)

        return Response(
            _serializar_comprovante(loja, appointment, cfg, "", mensagem=None),
            status=201,
        )


class AgendamentoOnlinePublicoConfirmacaoView(APIView):
    """GET /clinica-beleza/agendamento-online/publico/<slug>/confirmacao/<token>/"""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug, token):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        appointment, erro = _resolver_appointment_por_token(loja, token)
        if erro:
            return erro
        cfg = config_publica_ativa(loja.id)
        return Response(_serializar_comprovante(loja, appointment, cfg, token))


class AgendamentoOnlinePublicoComprovantePdfView(APIView):
    """GET .../confirmacao/<token>/comprovante.pdf/ — PDF via token seguro (não por protocolo)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug, token):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        appointment, erro = _resolver_appointment_por_token(loja, token)
        if erro:
            return erro
        cfg = config_publica_ativa(loja.id)
        from .agendamento_online_comprovante_pdf import (
            dados_comprovante_de_appointment,
            gerar_comprovante_agendamento_pdf,
        )

        dados = dados_comprovante_de_appointment(loja, appointment, cfg)
        try:
            pdf = gerar_comprovante_agendamento_pdf(**dados)
        except Exception:
            logger.exception("Falha ao gerar PDF do comprovante online")
            return Response({"error": "Não foi possível gerar o comprovante em PDF."}, status=500)
        nome_arq = f"comprovante-agendamento-{appointment.id}.pdf"
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{nome_arq}"'
        resp["Cache-Control"] = "no-store"
        return resp


class AgendamentoOnlinePublicoCancelarView(APIView):
    """POST .../confirmacao/<token>/cancelar/"""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, slug, token):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        cfg = config_publica_ativa(loja.id)
        if not cfg:
            return Response({"error": "Agendamento online desativado."}, status=403)
        appointment, erro = _resolver_appointment_por_token(loja, token)
        if erro:
            return erro
        try:
            appointment = cancelar_agendamento_online(
                appointment=appointment, config=cfg, loja_id=loja.id,
            )
        except AgendamentoOnlineError as exc:
            return Response({"error": exc.message, "codigo": exc.code}, status=400)
        except Exception as exc:
            from .agenda_service import AgendaValidationError
            if isinstance(exc, AgendaValidationError):
                return Response({"error": exc.message}, status=400)
            logger.exception("Erro ao cancelar agendamento online")
            return Response({"error": "Não foi possível cancelar o agendamento."}, status=500)
        return Response(
            _serializar_comprovante(
                loja,
                appointment,
                cfg,
                token,
                mensagem="Agendamento cancelado com sucesso.",
            )
        )


class AgendamentoOnlinePublicoReagendarView(APIView):
    """POST .../confirmacao/<token>/reagendar/  body: date_ymd + time"""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, slug, token):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        cfg = config_publica_ativa(loja.id)
        if not cfg:
            return Response({"error": "Agendamento online desativado."}, status=403)
        appointment, erro = _resolver_appointment_por_token(loja, token)
        if erro:
            return erro

        data = request.data or {}
        date_raw = data.get("date") or data.get("data")
        date_start = parse_datetime(str(date_raw)) if date_raw else None
        if date_start is None and data.get("date_ymd") and data.get("time"):
            date_start = parse_datetime(f"{data['date_ymd']}T{data['time']}:00")
        if date_start is None:
            return Response({"error": "Data/hora inválida."}, status=400)
        if is_naive(date_start):
            date_start = make_aware(date_start, get_current_timezone())

        try:
            appointment = reagendar_agendamento_online(
                appointment=appointment,
                config=cfg,
                date_start=date_start,
                loja_id=loja.id,
            )
        except AgendamentoOnlineError as exc:
            return Response({"error": exc.message, "codigo": exc.code}, status=400)
        except Exception as exc:
            from .agenda_service import AgendaValidationError
            if isinstance(exc, AgendaValidationError):
                return Response({"error": exc.message}, status=400)
            logger.exception("Erro ao reagendar agendamento online")
            return Response({"error": "Não foi possível reagendar."}, status=500)

        payload = _serializar_comprovante(
            loja,
            appointment,
            cfg,
            token,
            mensagem="Agendamento reagendado com sucesso.",
        )
        return Response(payload)


class AgendamentoOnlinePublicoPacienteLookupView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_throttles(self):
        from .throttles import PublicPacienteLookupThrottle

        return [PublicPacienteLookupThrottle()]

    def post(self, request, slug):
        loja = _loja_from_slug(slug)
        if not loja or not _ativar_tenant(loja):
            return Response({"error": "Indisponível."}, status=404)
        if not config_publica_ativa(loja.id):
            return Response({"error": "Agendamento online desativado."}, status=403)

        data = request.data or {}
        try:
            return Response(
                buscar_paciente_publico(
                    cpf=(data.get("cpf") or "").strip(),
                    nome=(data.get("nome") or "").strip(),
                    telefone=(data.get("telefone") or data.get("celular") or "").strip(),
                    email=(data.get("email") or "").strip(),
                )
            )
        except AgendamentoOnlineError as exc:
            return Response({"error": exc.message}, status=400)
