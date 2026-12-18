"""Webhook Evolution API — respostas de confirmação de agendamento via WhatsApp.
"""
import json
import logging
import re

from django.http import HttpResponse, JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

logger = logging.getLogger(__name__)


from whatsapp.evolution_client import loja_id_from_evolution_instance


def _loja_id_from_instance(instance_name: str) -> int | None:
    return loja_id_from_evolution_instance(instance_name)


def _loja_usa_app(loja_id, app_label: str) -> bool:
    """A mensagem recebida só entra no app dono daquela conta."""
    if not loja_id:
        return False
    try:
        from superadmin.models import Loja
        from superadmin.services.database_schema_service import tipo_usa_app

        loja = Loja.objects.using("default").select_related("tipo_loja").filter(id=loja_id).first()
        slug = (loja.tipo_loja.slug if loja and loja.tipo_loja else "") or ""
        return tipo_usa_app(slug, app_label)
    except Exception:
        logger.exception("Evolution webhook: tipo da loja %s", loja_id)
        return False


def _extract_phone_from_jid(jid: str) -> str:
    return re.sub(r"\D", "", (jid or "").split("@")[0])


def _normalize_reply_text(texto: str) -> str:
    t = re.sub(r"[^\w\sáàâãéèêíìîóòôõúùûç]", "", (texto or "").strip().lower())
    return re.sub(r"\s+", " ", t).strip()


def _extract_button_id(message: dict) -> str:
    if not isinstance(message, dict):
        return ""
    for key in ("buttonsResponseMessage", "templateButtonReplyMessage"):
        block = message.get(key)
        if isinstance(block, dict):
            for field in ("selectedButtonId", "selectedId", "buttonId"):
                val = block.get(field)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    interactive = message.get("interactiveResponseMessage")
    if isinstance(interactive, dict):
        native = interactive.get("nativeFlowResponseMessage")
        if isinstance(native, dict):
            for field in ("name", "paramsJson"):
                val = native.get(field)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    return ""


def _extract_message_text(message: dict) -> str:
    if not isinstance(message, dict):
        return ""
    if isinstance(message.get("conversation"), str):
        return message["conversation"]
    ext = message.get("extendedTextMessage")
    if isinstance(ext, dict) and isinstance(ext.get("text"), str):
        return ext["text"]
    btn = message.get("buttonsResponseMessage")
    if isinstance(btn, dict):
        for field in ("selectedDisplayText", "selectedButtonId", "selectedId"):
            val = btn.get(field)
            if isinstance(val, str) and val.strip():
                return val.strip()
    tmpl = message.get("templateButtonReplyMessage")
    if isinstance(tmpl, dict):
        for field in ("selectedDisplayText", "selectedId"):
            val = tmpl.get(field)
            if isinstance(val, str) and val.strip():
                return val.strip()
    list_resp = message.get("listResponseMessage")
    if isinstance(list_resp, dict) and isinstance(list_resp.get("singleSelectReply"), dict):
        sel = list_resp["singleSelectReply"]
        for field in ("selectedRowId", "title"):
            val = sel.get(field)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return ""


def _message_dict_from_data(data: dict) -> dict:
    """Extrai o dict message de payloads Evolution (formatos variados)."""
    if not isinstance(data, dict):
        return {}
    msg = data.get("message")
    if isinstance(msg, dict):
        return msg
    # Alguns payloads trazem o tipo no root
    for key in (
        "buttonsResponseMessage",
        "templateButtonReplyMessage",
        "listResponseMessage",
        "conversation",
        "extendedTextMessage",
    ):
        if key in data:
            return data
    return {}


def _registrar_diagnostico(event_name: str, instance: str, data) -> None:
    """Últimos 50 eventos (tipo, instância, status e fim do id) no cache por 24 h. Sem conteúdo nem telefone."""
    try:
        from django.core.cache import cache
        from django.utils import timezone

        d = data if isinstance(data, dict) else {}
        chave = d.get("key") if isinstance(d.get("key"), dict) else {}
        item = {
            "em": timezone.now().isoformat(timespec="seconds"),
            "evento": event_name,
            "instancia": instance,
            "status": str(d.get("status") or "")[:20],
            "id": str(d.get("keyId") or chave.get("id") or "")[-6:],
            "fromMe": d.get("fromMe", chave.get("fromMe")),
        }
        lista = (cache.get("evolution:diagnostico") or [])[-49:]
        cache.set("evolution:diagnostico", [*lista, item], 86400)
    except Exception:
        pass


def _parse_webhook_payload(body) -> list[dict]:
    """Normaliza payload Evolution em lista de eventos."""
    if isinstance(body, list):
        return [x for x in body if isinstance(x, dict)]
    if not isinstance(body, dict):
        return []

    data = body.get("data")
    if isinstance(data, dict) and (_message_dict_from_data(data) or data.get("key")):
        return [body]

    if body.get("message") or body.get("key"):
        return [{
            "event": "messages.upsert",
            "instance": body.get("instance"),
            "data": body,
        }]

    event_name = (body.get("event") or "").lower().replace("_", ".")
    if event_name == "connection.update":
        return [body]

    if event_name == "messages.upsert":
        return [body]

    if isinstance(data, list):
        nome = event_name if event_name == "messages.update" else "messages.upsert"
        return [
            {"event": nome, "instance": body.get("instance"), "data": item, "date_time": body.get("date_time")}
            for item in data if isinstance(item, dict)
        ]
    if event_name == "messages.update":
        return [body]

    return []


@method_decorator(csrf_exempt, name="dispatch")
class EvolutionWebhookView(View):
    """POST /api/whatsapp/evolution/webhook/"""

    def post(self, request):
        # Autenticação: validar API key no header (Evolution envia apikey no POST)
        servico = self._servico_da_chave(request)
        if not servico:
            logger.warning("Evolution webhook: autenticação falhou (IP=%s)", request.META.get("REMOTE_ADDR", "?"))
            return HttpResponse("Unauthorized", status=401)

        try:
            body = json.loads(request.body.decode("utf-8") or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return HttpResponse("OK", status=200)

        events = _parse_webhook_payload(body)
        if not events:
            logger.debug("Evolution webhook: payload sem eventos reconhecidos: %s", list(body.keys()) if isinstance(body, dict) else type(body))

        for event in events:
            if not self._evento_do_servico(event, servico):
                continue
            self._handle_event(event)

        return HttpResponse("OK", status=200)

    def get(self, request):
        return JsonResponse({"status": "ok", "service": "evolution-webhook"})

    def _servico_da_chave(self, request) -> str:
        """"comercial" ou "saude" conforme a chave recebida; "" se nenhuma confere."""
        from core.webhook_security import secrets_match
        from whatsapp.evolution_client import chave_do_servico, saude_evolution_configured

        recebida = self._extract_webhook_apikey(request)
        if secrets_match(recebida, chave_do_servico("comercial")):
            return "comercial"
        if saude_evolution_configured() and secrets_match(recebida, chave_do_servico("saude")):
            return "saude"
        return ""

    def _authenticate_webhook(self, request) -> bool:
        return bool(self._servico_da_chave(request))

    @staticmethod
    def _evento_do_servico(event: dict, servico: str) -> bool:
        """Só processa o evento vindo da Evolution que atende a conta. Durante a migração a instância
        antiga continua vinculada na outra Evolution: os eventos dela são ignorados (sem duplicar)."""
        from whatsapp.evolution_client import servico_da_instancia

        instancia = (event.get("instance") or "").strip()
        if not _loja_id_from_instance(instancia):
            return servico == "comercial"
        esperado = servico_da_instancia(instancia)
        if esperado != servico:
            logger.info("Evolution webhook: evento de %s ignorado (conta atendida pela %s)", servico, esperado)
            return False
        return True

    @staticmethod
    def _extract_webhook_apikey(request) -> str:
        received = (
            request.headers.get("Apikey")
            or request.headers.get("X-Api-Key")
            or request.META.get("HTTP_APIKEY", "")
        ).strip()
        if received:
            return received
        try:
            body = json.loads(request.body.decode("utf-8") or "{}")
            if isinstance(body, dict):
                return (body.get("apikey") or "").strip()
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass
        return ""

    def _processar_mensagem_whatsapp(self, loja_id: int, event: dict, data: dict):
        """Extrai telefone/texto do data e dispara processar_resposta_whatsapp."""
        key = data.get("key") if isinstance(data.get("key"), dict) else {}
        if key.get("fromMe") is True:
            return
        remote_jid = key.get("remoteJid") or data.get("remoteJid") or ""
        if remote_jid.endswith("@g.us") or remote_jid.endswith("@broadcast"):
            return
        from whatsapp.mensagem_recebida import extrair

        recebida = extrair((event.get("instance") or "").strip(), data, event)
        telefone = recebida.telefone
        message = _message_dict_from_data(data)
        button_id = _extract_button_id(message)
        texto = _extract_message_text(message)
        if not button_id and not texto:
            msg_type = (data.get("messageType") or "").lower()
            if "button" in msg_type or "interactive" in msg_type:
                texto = msg_type
        if not button_id and not texto:
            logger.debug("Evolution webhook loja=%s: mensagem sem texto/botão. keys=%s", loja_id, list(message.keys()) if message else list(data.keys()))
            return
        if not _loja_usa_app(loja_id, "clinica_beleza"):
            return
        from clinica_beleza.agenda_confirmacao_service import processar_resposta_whatsapp
        try:
            result = processar_resposta_whatsapp(loja_id, recebida, texto=texto, button_id=button_id)
        except Exception as exc:
            logger.exception("Evolution webhook loja=%s tel=…%s erro ao processar confirmação: %s", loja_id, telefone[-4:], exc)
            return
        if not result:
            logger.debug("Evolution webhook loja=%s tel=…%s: não é confirmação", loja_id, telefone[-4:])
            return
        logger.info(
            "Evolution webhook loja=%s tel=…%s ok=%s status=%s appt=%s codigo=%s",
            loja_id, telefone[-4:], result.ok, result.status, result.appointment_id, result.codigo or "",
        )

    def _handle_event(self, event: dict):
        event_name = (event.get("event") or "messages.upsert").lower().replace("_", ".")
        instance = (event.get("instance") or "").strip()
        loja_id = _loja_id_from_instance(instance)
        _registrar_diagnostico(event_name, instance, event.get("data"))

        if event_name == "connection.update":
            if not loja_id:
                logger.debug("Evolution webhook connection: instance desconhecida %s", instance)
                return
            data = event.get("data")
            if not isinstance(data, dict):
                data = {}
            from whatsapp.connection_service import update_evolution_connection_from_webhook
            try:
                update_evolution_connection_from_webhook(loja_id, data)
            except Exception as exc:
                logger.exception("Evolution webhook connection.update loja=%s: %s", loja_id, exc)
            return

        if event_name == "messages.update":
            if loja_id and isinstance(event.get("data"), dict) and _loja_usa_app(loja_id, "lwk_saude"):
                try:
                    from lwk_saude.entrega_service import status_whatsapp

                    status_whatsapp(loja_id, instance, event["data"], event.get("date_time"))
                except Exception as exc:
                    logger.exception("Evolution webhook messages.update loja=%s: %s", loja_id, exc)
            return
        if event_name not in ("messages.upsert", ""):
            return
        if not loja_id:
            logger.debug("Evolution webhook: instance desconhecida %s", instance)
            return
        data = event.get("data")
        if not isinstance(data, dict):
            return
        self._processar_mensagem_whatsapp(loja_id, event, data)
