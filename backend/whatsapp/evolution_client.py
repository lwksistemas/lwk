"""Cliente HTTP para Evolution API (WhatsApp Web / Baileys).
Documentação: https://doc.evolution-api.com/

Duas Evolution: lojas LWK (EVOLUTION_API_*) e parceiros PHP (EVOLUTION_PARCEIRO_*).
Use `evolution_target("parceiro")` para não misturar com as lojas.
"""
import logging
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

_evo_target: ContextVar[str] = ContextVar("evolution_target", default="loja")


@contextmanager
def evolution_target(target: str):
    """Direciona as chamadas HTTP: "loja" (roteia por instância), "comercial", "saude" ou "parceiro"."""
    token = _evo_target.set(target if target in ("parceiro", "comercial", "saude") else "loja")
    try:
        yield
    finally:
        _evo_target.reset(token)


class EvolutionAPIError(Exception):
    def __init__(self, message, status_code=None, response=None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response or {}


def evolution_configured():
    url = (getattr(settings, "EVOLUTION_API_URL", None) or "").strip()
    key = (getattr(settings, "EVOLUTION_API_KEY", None) or "").strip()
    return bool(url and key)


def partner_evolution_configured():
    url = (getattr(settings, "EVOLUTION_PARCEIRO_API_URL", None) or "").strip()
    key = (getattr(settings, "EVOLUTION_PARCEIRO_API_KEY", None) or "").strip()
    return bool(url and key)


def evolution_instance_name(loja_id):
    return f"lwk_loja_{int(loja_id)}"


def loja_id_from_evolution_instance(instance_name: str) -> int | None:
    """lwk_loja_4 ou lwk_loja_4_96990 → loja_id 4."""
    m = re.match(r"^lwk_loja_(\d+)(?:_\d+)?$", (instance_name or "").strip(), re.IGNORECASE)
    return int(m.group(1)) if m else None


def customer_id_from_ext_instance(instance_name: str) -> int | None:
    """ext_12 ou ext_12_cliente → customer_id 12."""
    m = re.match(r"^ext_(\d+)(?:_|$)", (instance_name or "").strip(), re.IGNORECASE)
    return int(m.group(1)) if m else None


def rotate_evolution_instance_name(loja_id, current_name=None):
    """Novo nome quando lwk_loja_N fica travado na memória da Evolution."""
    base = evolution_instance_name(loja_id)
    current = (current_name or base).strip() or base
    suffix = int(time.time()) % 100000
    if current == base:
        return f"{base}_{suffix}"
    # Já tinha sufixo — gera outro para não colidir
    return f"{base}_{suffix}"


def evolution_instance_name_stuck(exc: EvolutionAPIError) -> bool:
    combined = f"{exc} {exc.response}".lower()
    return (
        exc.status_code in (400, 403, 409, 500)
        or "already in use" in combined
        or "bad request" in combined
    )


# --- Evolution do LWK Saúde (serviço separado). Liberada por conta via configuração. ---------

def saude_evolution_configured() -> bool:
    url = (getattr(settings, "EVOLUTION_SAUDE_API_URL", None) or "").strip()
    key = (getattr(settings, "EVOLUTION_SAUDE_API_KEY", None) or "").strip()
    return bool(url and key)


def _lojas_saude_liberadas() -> set[str]:
    """EVOLUTION_SAUDE_LOJAS: "todas" ou ids separados por vírgula. Vazio = nenhuma (tudo na comercial)."""
    bruto = (getattr(settings, "EVOLUTION_SAUDE_LOJAS", None) or "").strip().lower()
    return {p.strip() for p in bruto.split(",") if p.strip()}


def servico_da_loja(loja_id) -> str:
    """"saude" se esta conta usa a Evolution do LWK Saúde; senão "comercial"."""
    if not loja_id or not saude_evolution_configured():
        return "comercial"
    liberadas = _lojas_saude_liberadas()
    if not liberadas or ("todas" not in liberadas and str(int(loja_id)) not in liberadas):
        return "comercial"
    from django.core.cache import cache

    chave = f"evolution:servico_loja:{int(loja_id)}"
    em_cache = cache.get(chave)
    if em_cache:
        return em_cache
    try:
        from lwk_saude.permissions import loja_e_saude
        from superadmin.models import Loja

        loja = Loja.objects.using("default").select_related("tipo_loja").filter(id=loja_id).first()
        servico = "saude" if loja and loja_e_saude(loja) else "comercial"
    except Exception:
        return "comercial"
    cache.set(chave, servico, 300)
    return servico


def servico_da_instancia(instance_name) -> str:
    return servico_da_loja(loja_id_from_evolution_instance(instance_name or ""))


def _alvo_efetivo(path: str = "", json_body=None) -> str:
    alvo = _evo_target.get()
    if alvo != "loja":
        return alvo
    nome = ""
    if isinstance(json_body, dict) and json_body.get("instanceName"):
        nome = str(json_body["instanceName"])
    elif path:
        nome = path.rstrip("/").rsplit("/", 1)[-1]
    return servico_da_instancia(nome) if nome else "comercial"


def chave_do_servico(servico: str) -> str:
    if servico == "parceiro":
        return (getattr(settings, "EVOLUTION_PARCEIRO_API_KEY", None) or "").strip()
    if servico == "saude":
        return (getattr(settings, "EVOLUTION_SAUDE_API_KEY", None) or "").strip()
    return (getattr(settings, "EVOLUTION_API_KEY", None) or "").strip()


def _base_url(alvo: str | None = None):
    alvo = alvo or _alvo_efetivo()
    if alvo == "saude":
        url = (getattr(settings, "EVOLUTION_SAUDE_API_URL", None) or "").strip().rstrip("/")
        if not url:
            raise EvolutionAPIError("Evolution do LWK Saúde não configurada (EVOLUTION_SAUDE_API_URL).")
        return url
    if alvo == "parceiro":
        url = (getattr(settings, "EVOLUTION_PARCEIRO_API_URL", None) or "").strip().rstrip("/")
        if not url:
            raise EvolutionAPIError("Evolution de parceiro não configurada (EVOLUTION_PARCEIRO_API_URL).")
        return url
    url = (getattr(settings, "EVOLUTION_API_URL", None) or "").strip().rstrip("/")
    if not url:
        raise EvolutionAPIError("Evolution API não configurada (EVOLUTION_API_URL).")
    return url


def _headers(alvo: str | None = None):
    alvo = alvo or _alvo_efetivo()
    if alvo == "saude":
        key = chave_do_servico("saude")
        if not key:
            raise EvolutionAPIError("Evolution do LWK Saúde sem chave (EVOLUTION_SAUDE_API_KEY).")
        return {"apikey": key, "Content-Type": "application/json"}
    if alvo == "parceiro":
        key = (getattr(settings, "EVOLUTION_PARCEIRO_API_KEY", None) or "").strip()
        if not key:
            raise EvolutionAPIError("Evolution de parceiro sem chave (EVOLUTION_PARCEIRO_API_KEY).")
        return {"apikey": key, "Content-Type": "application/json"}
    key = (getattr(settings, "EVOLUTION_API_KEY", None) or "").strip()
    if not key:
        raise EvolutionAPIError("Evolution API key não configurada (EVOLUTION_API_KEY).")
    return {"apikey": key, "Content-Type": "application/json"}


def _request(method, path, json_body=None, timeout=30):
    alvo = _alvo_efetivo(path, json_body)
    url = f"{_base_url(alvo)}{path}"
    try:
        response = requests.request(method, url, headers=_headers(alvo), json=json_body, timeout=timeout)
    except requests.RequestException as exc:
        logger.exception("Evolution API: erro de rede %s %s", method, path)
        raise EvolutionAPIError(f"Erro de conexão com Evolution API: {exc}") from exc
    data = {}
    if response.headers.get("content-type", "").startswith("application/json"):
        try:
            data = response.json()
        except ValueError:
            data = {}
    if not response.ok:
        msg = _extract_error_message(data) or f"Evolution API respondeu HTTP {response.status_code}"
        raise EvolutionAPIError(msg, status_code=response.status_code, response=data)
    return data


def _extract_from_list(val: list) -> str | None:
    """Extrai mensagem de erro a partir de uma lista de itens (str ou dict)."""
    parts = []
    for item in val:
        if isinstance(item, str) and item.strip():
            parts.append(item.strip())
        elif isinstance(item, dict):
            nested = item.get("message") or item.get("error")
            if isinstance(nested, str) and nested.strip():
                parts.append(nested.strip())
            elif item.get("exists") is False:
                jid = item.get("jid") or item.get("number") or ""
                parts.append(
                    f"Número não encontrado no WhatsApp ({jid}). "
                    "Confira o telefone do paciente (DDD + número com 9 dígitos).",
                )
    return " ".join(parts) if parts else None


def _extract_error_message(data):
    if not isinstance(data, dict):
        return None
    for key in ("message", "error", "response"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, list) and val:
            result = _extract_from_list(val)
            if result:
                return result
        if isinstance(val, dict):
            nested = val.get("message") or val.get("error")
            if isinstance(nested, str) and nested.strip():
                return nested.strip()
            if isinstance(nested, list) and nested:
                return _extract_error_message({"message": nested})
    return None


def _format_evolution_number(number):
    return re.sub(r"\D", "", str(number or ""))


def _candidate_whatsapp_numbers(number):
    """Variações do telefone para consulta na Evolution (BR: +55, 9º dígito).
    Entrada já pode vir normalizada de services._normalize_phone.
    """
    digits = _format_evolution_number(number)
    if not digits:
        return []

    candidates = [digits]

    # BR sem DDI: 10 dígitos (fix) ou 11 (DDD 11–99 + celular 9…).
    # Não usar startswith("1") — DDDs 11–19 também começam com 1.
    if len(digits) == 10:
        candidates.append("55" + digits.lstrip("0"))
    elif len(digits) == 11:
        ddd = int(digits[:2]) if digits[:2].isdigit() else 0
        if 11 <= ddd <= 99 and digits[2] == "9":
            candidates.append("55" + digits)
        elif not digits.startswith("1"):
            candidates.append("55" + digits.lstrip("0"))

    for value in list(candidates):
        if value.startswith("55") and len(value) == 12:
            candidates.append(value[:4] + "9" + value[4:])

    seen = set()
    ordered = []
    for value in candidates:
        if value not in seen and len(value) >= 10:
            seen.add(value)
            ordered.append(value)
    return ordered


def _prefer_br_mobile_digits(queried: str, resolved: str) -> str:
    """Evolution/Baileys às vezes devolve JID sem o 9º dígito do celular BR.
    Ex.: consulta 5562999792267 → retorna 556299792267.
    """
    q = _format_evolution_number(queried)
    r = _format_evolution_number(resolved)
    if (
        len(q) == 13
        and q.startswith("55")
        and q[4] == "9"
        and len(r) == 12
        and r.startswith("55")
        and r == q[:4] + q[5:]
    ):
        return q
    return r or q


def _lookup_whatsapp_number(instance_name, digits):
    data = _request("POST", f"/chat/whatsappNumbers/{instance_name}", json_body={"numbers": [digits]})
    if not isinstance(data, list) or not data:
        return None
    item = data[0]
    if not isinstance(item, dict) or not item.get("exists"):
        return None
    jid = (item.get("jid") or "").strip()
    resolved = _digits_from_jid(jid) if jid else ""
    resolved = resolved or _format_evolution_number(item.get("number") or digits)
    return _prefer_br_mobile_digits(digits, resolved)


def _pick_best_resolved_number(input_digits: str, matches: list[tuple[str, str]]) -> str:
    """Escolhe o melhor número entre candidatos válidos (prioriza entrada e celular BR com 9)."""
    if not matches:
        return ""
    input_digits = _format_evolution_number(input_digits)

    for candidate, resolved in matches:
        if _format_evolution_number(resolved) == input_digits:
            return _prefer_br_mobile_digits(candidate, resolved)
        if _format_evolution_number(candidate) == input_digits:
            return _prefer_br_mobile_digits(candidate, resolved)

    for candidate, resolved in matches:
        preferred = _prefer_br_mobile_digits(candidate, resolved)
        if len(preferred) == 13 and preferred.startswith("55") and preferred[4] == "9":
            return preferred

    candidate, resolved = matches[0]
    return _prefer_br_mobile_digits(candidate, resolved)


def resolve_recipient_number(instance_name, number):
    """Confirma na Evolution se o número existe no WhatsApp e retorna digits normalizados.
    """
    input_digits = _format_evolution_number(number)
    candidates = _candidate_whatsapp_numbers(number)
    if not candidates:
        raise EvolutionAPIError(
            "Telefone inválido para envio via WhatsApp Web. "
            "Use DDD + número (ex: 16999998888 ou 5516999999999).",
        )

    matches: list[tuple[str, str]] = []
    for candidate in candidates:
        try:
            resolved = _lookup_whatsapp_number(instance_name, candidate)
        except EvolutionAPIError:
            continue
        if resolved:
            matches.append((candidate, resolved))

    if matches:
        return _pick_best_resolved_number(input_digits, matches)

    tried = ", ".join(candidates[:3])
    raise EvolutionAPIError(
        f"Número não encontrado no WhatsApp ({tried}). "
        "Confira o telefone — use celular com WhatsApp ativo, DDD e 9 dígitos.",
    )


def evolution_send_error_message(exc: "EvolutionAPIError") -> str:
    """Mensagem amigável para falhas de envio (Evolution/Baileys)."""
    parts = [str(exc)]
    if getattr(exc, "response", None):
        parts.append(str(exc.response))
    combined = " ".join(parts).lower()
    if "connection closed" in combined or "precondition required" in combined:
        return (
            "WhatsApp Web desconectou. Abra Configurações → WhatsApp, "
            "verifique o status e escaneie o QR Code novamente."
        )
    if getattr(exc, "status_code", None) in (400, 428) and (
        "bad request" in combined or not str(exc).strip()
    ):
        return (
            "Não foi possível enviar pelo WhatsApp Web. "
            "Verifique se a conexão está ativa em Configurações → WhatsApp e tente novamente."
        )
    return str(exc)


def _normalize_evolution_state(raw_state):
    state = (raw_state or "").strip().lower()
    if state in ("open", "connected"):
        return "connected"
    if state in ("connecting", "pairing", "qrcode"):
        return "qr_pending"
    if state in ("close", "closed", "disconnected", "logout"):
        return "disconnected"
    return "disconnected"


def _extract_qr_base64(data):
    if not isinstance(data, dict):
        return None
    for key in ("base64", "qrcode", "code"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            raw = val.strip()
            if key == "code" and not raw.startswith("data:image") and len(raw) < 40:
                continue
            return raw
    for container_key in ("qrcode", "instance", "response", "data"):
        container = data.get(container_key)
        if isinstance(container, dict):
            found = _extract_qr_base64(container)
            if found:
                return found
    return None


def _extract_pairing_code(data):
    if not isinstance(data, dict):
        return None
    for key in ("pairingCode", "pairing_code"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    for container_key in ("qrcode", "instance", "response", "data"):
        container = data.get(container_key)
        if isinstance(container, dict):
            found = _extract_pairing_code(container)
            if found:
                return found
    return None


def _extract_phone(data):
    if not isinstance(data, dict):
        return ""
    for key in ("ownerJid", "wuid", "phone", "number"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return _digits_from_jid(val)
    instance = data.get("instance")
    if isinstance(instance, dict):
        for key in ("ownerJid", "wuid", "phone", "number"):
            val = instance.get(key)
            if isinstance(val, str) and val.strip():
                return _digits_from_jid(val)
    return ""


def _digits_from_jid(value):
    digits = re.sub(r"\D", "", value.split("@")[0])
    return digits[:32]


def fetch_instances():
    data = _request("GET", "/instance/fetchInstances")
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        items = data.get("instances") or data.get("data")
        if isinstance(items, list):
            return items
    return []


def instance_exists(instance_name):
    name = (instance_name or "").strip()
    if not name:
        return False
    for item in fetch_instances():
        if not isinstance(item, dict):
            continue
        inst = item.get("instance") if isinstance(item.get("instance"), dict) else item
        if (inst.get("instanceName") or inst.get("name") or "").strip() == name:
            return True
    return False


def create_instance(instance_name):
    body = {
        "instanceName": instance_name,
        "integration": "WHATSAPP-BAILEYS",
        "qrcode": True,
    }
    return _request("POST", "/instance/create", json_body=body)


def _has_qr_payload(data):
    return bool(_extract_qr_base64(data) or _extract_pairing_code(data))


def _is_qr_not_ready(data):
    """Evolution responde {count: N} enquanto Baileys ainda inicia."""
    if not isinstance(data, dict):
        return False
    keys = set(data.keys())
    return keys <= {"count"} or (len(keys) == 1 and "count" in keys)


def connect_instance(instance_name):
    return _request("GET", f"/instance/connect/{instance_name}")


def connect_instance_for_qr(instance_name, *, wait_attempts=12, wait_delay=2.0):
    """Obtém QR em instância existente (sem delete — logout/delete podem falhar na Evolution)."""
    data = connect_instance(instance_name)
    if _has_qr_payload(data):
        return data
    return wait_for_qr(instance_name, attempts=wait_attempts, delay=wait_delay)


def recreate_instance(instance_name):
    """Remove instância travada e cria nova sessão com QR (delete é best-effort)."""
    delete_instance(instance_name)
    time.sleep(1.5)
    try:
        return create_instance(instance_name)
    except EvolutionAPIError as exc:
        if exc.status_code in (400, 403, 409):
            logger.warning(
                "Evolution create após delete %s: %s — tentando connect",
                instance_name,
                exc,
            )
            return connect_instance_for_qr(instance_name)
        raise


def create_evolution_instance_with_qr(instance_name):
    """Garante instância Evolution com QR.
    Não reutiliza sessão já conectada (open) — isso exige recreate/rotate no caller.
    """
    if instance_exists(instance_name):
        try:
            state_info = get_connection_state(instance_name)
            if state_info["state"] == "connected":
                return recreate_instance(instance_name)
        except EvolutionAPIError as exc:
            if exc.status_code != 404:
                logger.warning("Evolution state antes do QR %s: %s", instance_name, exc)
        try:
            data = connect_instance_for_qr(instance_name, wait_attempts=8, wait_delay=2.0)
            if _has_qr_payload(data) or _extract_pairing_code(data):
                return data
        except EvolutionAPIError as exc:
            logger.warning("Evolution connect QR %s: %s", instance_name, exc)
        return recreate_instance(instance_name)
    try:
        return create_instance(instance_name)
    except EvolutionAPIError as exc:
        if exc.status_code in (400, 403, 409):
            return recreate_instance(instance_name)
        raise


def wait_for_qr(instance_name, attempts=6, delay=4.0):
    """Aguarda QR da Evolution. Uma chamada connect por ciclo (evita loop Baileys).
    """
    last_data = {}
    time.sleep(4)
    for attempt in range(attempts):
        last_data = connect_instance(instance_name)
        if _has_qr_payload(last_data):
            return last_data
        if _is_qr_not_ready(last_data):
            logger.info(
                "Evolution %s: aguardando QR (%s/%s)",
                instance_name, attempt + 1, attempts,
            )
            if attempt < attempts - 1:
                time.sleep(delay)
            continue
        break
    return last_data


def get_connection_state(instance_name):
    data = _request("GET", f"/instance/connectionState/{instance_name}")
    instance = data.get("instance") if isinstance(data.get("instance"), dict) else data
    state_raw = instance.get("state") or instance.get("status") or data.get("state")
    return {
        "state": _normalize_evolution_state(state_raw),
        "raw_state": state_raw,
        "phone": _extract_phone(instance) or _extract_phone(data),
        "data": data,
    }


def logout_instance(instance_name):
    try:
        return _request("DELETE", f"/instance/logout/{instance_name}")
    except EvolutionAPIError as exc:
        # Logout costuma fechar a sessão Baileys mesmo com HTTP 500 (bug Prisma Evolution).
        if exc.status_code in (404, 400, 500):
            logger.warning("Evolution logout %s: %s (best-effort)", instance_name, exc)
            return {}
        raise


def delete_instance(instance_name):
    try:
        return _request("DELETE", f"/instance/delete/{instance_name}")
    except EvolutionAPIError as exc:
        # Instância corrompida pode retornar 400 mas ainda bloquear o nome em memória.
        if exc.status_code in (404, 400, 500):
            logger.warning("Evolution delete %s: %s (best-effort)", instance_name, exc)
            return {}
        raise


def send_text(instance_name, number, text):
    resolved = resolve_recipient_number(instance_name, number)
    msg = str(text)[:4096]
    body = {
        "number": resolved,
        "text": msg,
        # Mensagens com link (confirmação, termo, assinatura) falham entrega se o
        # preview tenta scrapear URL e quebra o ack Baileys (Evolution 2.3.x).
        "linkPreview": False,
    }
    try:
        return _request("POST", f"/message/sendText/{instance_name}", json_body=body)
    except EvolutionAPIError as exc:
        # O pedido chegou e a resposta não voltou: a mensagem pode ter saído. Quem chama não deve
        # reenviar às cegas (lwk_saude.entrega_service trata "resultado incerto").
        if isinstance(exc.__cause__, requests.exceptions.ReadTimeout):
            raise EvolutionAPIError(
                "Tempo esgotado aguardando a Evolution: resultado incerto (a mensagem pode ter saído).",
            ) from exc
        raise


def send_document(instance_name, number, document_url, filename, caption=None, mimetype=None):
    resolved = resolve_recipient_number(instance_name, number)
    body = {
        "number": resolved,
        "mediatype": "document",
        "mimetype": mimetype or "application/pdf",
        "media": document_url,
        "fileName": filename or "documento.pdf",
    }
    if caption:
        body["caption"] = str(caption)[:1024]
    return _request("POST", f"/message/sendMedia/{instance_name}", json_body=body)


def send_image(instance_name, number, image_url, filename=None, caption=None, mimetype=None):
    resolved = resolve_recipient_number(instance_name, number)
    body = {
        "number": resolved,
        "mediatype": "image",
        "mimetype": mimetype or "image/jpeg",
        "media": image_url,
        "fileName": filename or "imagem.jpg",
    }
    if caption:
        body["caption"] = str(caption)[:1024]
    return _request("POST", f"/message/sendMedia/{instance_name}", json_body=body)


def send_buttons(instance_name, number, *, title, description, footer, buttons):
    """Botões interativos (reply). buttons: list of {id, displayText}.
    """
    resolved = resolve_recipient_number(instance_name, number)
    body = {
        "number": resolved,
        "title": str(title)[:60],
        "description": str(description)[:1024],
        "footer": str(footer)[:60],
        "buttons": [
            {
                "type": "reply",
                "displayText": str(b.get("displayText", ""))[:25],
                "id": str(b.get("id", ""))[:128],
            }
            for b in (buttons or [])[:3]
        ],
    }
    return _request("POST", f"/message/sendButtons/{instance_name}", json_body=body)


def send_url_button(instance_name, number, *, title, body_text, button_label, url, footer=""):
    """Mensagem com botão de URL (abre link ao tocar).
    Usa sendButtons com tipo 'url' — disponível na Evolution API v2+.
    Fallback automático: se o provider não suportar, lança EvolutionAPIError
    e o chamador deve cair em send_text.

    button_label: texto exibido no botão (ex.: '📝 Ler e Assinar')
    url: URL completa que abre ao tocar o botão
    """
    return send_url_buttons(
        instance_name,
        number,
        title=title,
        body_text=str(body_text)[:1024],
        buttons=[{"displayText": button_label, "url": url}],
        footer=footer,
    )


def send_url_buttons(instance_name, number, *, title, body_text, buttons, footer="", thumbnail_url=""):
    """Até 2 botões de URL. description sem corte curto: o LWK Saúde precisa do texto inteiro do alerta.
    thumbnailUrl: banner institucional (URL HTTPS pública). Tempo esgotado = resultado incerto.
    """
    resolved = resolve_recipient_number(instance_name, number)
    body = {
        "number": resolved,
        "title": str(title)[:60],
        "description": str(body_text)[:4096],
        "footer": str(footer)[:60] if footer else "",
        "buttons": [
            {
                "type": "url",
                "displayText": str(b.get("displayText", ""))[:25],
                "url": str(b.get("url", "")),
            }
            for b in (buttons or [])[:2]
        ],
    }
    if thumbnail_url:
        body["thumbnailUrl"] = str(thumbnail_url)
    try:
        return _request("POST", f"/message/sendButtons/{instance_name}", json_body=body)
    except EvolutionAPIError as exc:
        if isinstance(exc.__cause__, requests.exceptions.ReadTimeout):
            raise EvolutionAPIError(
                "Tempo esgotado aguardando a Evolution: resultado incerto (a mensagem pode ter saído).",
            ) from exc
        raise


def evolution_webhook_url():
    """URL pública do webhook LWK na API (não no frontend Vercel).
    SITE_URL em produção costuma ser https://lwksistemas.com.br — não usar para webhook.
    """
    from django.conf import settings

    explicit = (getattr(settings, "EVOLUTION_WEBHOOK_URL", None) or "").strip()
    if explicit:
        return explicit if explicit.endswith("/") else f"{explicit}/"

    base = (
        getattr(settings, "API_BASE_URL", None)
        or getattr(settings, "BACKEND_URL", None)
        or ""
    ).strip().rstrip("/")

    if not base:
        from core.public_urls import get_public_api_base_url

        base = get_public_api_base_url()

    return f"{base}/api/whatsapp/evolution/webhook/"


def partner_evolution_webhook_url():
    from django.conf import settings

    explicit = (getattr(settings, "EVOLUTION_PARCEIRO_WEBHOOK_URL", None) or "").strip()
    if explicit:
        return explicit if explicit.endswith("/") else f"{explicit}/"
    base = (
        getattr(settings, "API_BASE_URL", None)
        or getattr(settings, "BACKEND_URL", None)
        or ""
    ).strip().rstrip("/")
    if not base:
        from core.public_urls import get_public_api_base_url

        base = get_public_api_base_url()
    return f"{base}/api/whatsapp/v1/webhook/"


def _instancia_lwk_saude(instance_name) -> bool:
    """Conta LWK Saúde: recebe também MESSAGES_UPDATE (confirmação de entrega dos alertas)."""
    loja_id = loja_id_from_evolution_instance(instance_name)
    if not loja_id:
        return False
    try:
        from lwk_saude.permissions import loja_e_saude
        from superadmin.models import Loja

        loja = Loja.objects.select_related("tipo_loja").filter(id=loja_id).first()
        return bool(loja and loja_e_saude(loja))
    except Exception:
        return False


def set_instance_webhook(instance_name):
    from django.conf import settings

    alvo = _alvo_efetivo(f"/webhook/set/{instance_name}")
    # Cada Evolution manda a própria chave: o webhook só aceita eventos de uma conta pela chave do serviço dela.
    key = chave_do_servico(alvo)
    url = partner_evolution_webhook_url() if alvo == "parceiro" else evolution_webhook_url()
    webhook_cfg = {
        "enabled": True,
        "url": url,
        "webhookByEvents": False,
        "webhookBase64": False,
        "events": ["MESSAGES_UPSERT", "CONNECTION_UPDATE"] + (["MESSAGES_UPDATE"] if _instancia_lwk_saude(instance_name) else []),
    }
    if key:
        webhook_cfg["headers"] = {"Apikey": key}
    body = {"webhook": webhook_cfg}
    return _request("POST", f"/webhook/set/{instance_name}", json_body=body)
