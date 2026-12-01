"""Busca e arquiva PDFs de prescrições emitidas na Memed."""
from __future__ import annotations

import ipaddress
import logging
import re
from typing import Any
from urllib.parse import urlparse

import requests

from core.media_storage import folder_media_paciente, is_media_url, media_upload

from .memed_config import memed_config as _memed_config
from .memed_config import memed_credentials as _memed_credentials

logger = logging.getLogger(__name__)

_URL_HTTP = re.compile(r"^https?://", re.IGNORECASE)
_MEMED_HOST = "memed.com.br"
_HOSTS_ARQUIVO = ("amazonaws.com", "cloudfront.net", "googleapis.com")


def nome_arquivo_pdf_prescricao(prescricao_id: str, pk: int | None = None) -> str:
    """Nome estável do PDF original Memed no servidor de mídia."""
    ident = re.sub(r"[^A-Za-z0-9_-]", "", (prescricao_id or "").strip())[:64]
    if not ident:
        ident = str(pk or "prescricao")
    return f"prescricao_{ident}.pdf"


def nome_arquivo_pdf_prescricao_lwk(prescricao_id: str, pk: int | None = None) -> str:
    """Fallback LWK (timbrado local) — NÃO usa o nome estável da Memed.

    Evita travar Visualizar/Baixar num resumo gerado pela LWK e impedir
    a reconsulta do PDF original assinado quando a Memed disponibilizar.
    """
    base = nome_arquivo_pdf_prescricao(prescricao_id, pk)
    if base.lower().endswith(".pdf"):
        return f"{base[:-4]}_lwk.pdf"
    return f"{base}_lwk.pdf"


def pdf_midia_estavel(url: str, filename: str) -> bool:
    """True se a URL já é o arquivo definitivo Memed no Magalu (não o fallback LWK)."""
    from core.media_storage import parse_media_url

    if not filename or not is_media_url(url):
        return False
    # Fallback local nunca conta como original Memed.
    if "_lwk.pdf" in (url or "").lower():
        return False
    parsed = parse_media_url(url)
    return bool(parsed and parsed[2] == filename)


def url_pdf_permitida(url: str) -> bool:
    """True só para HTTPS da Memed (*.memed.com.br) ou do servidor de mídia LWK.

    Impede SSRF: o cliente não pode mandar o backend baixar URL arbitrária.
    """
    raw = (url or "").strip()
    if not raw:
        return False
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    host = parsed.hostname.lower().rstrip(".")
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    if host == _MEMED_HOST or host.endswith(f".{_MEMED_HOST}"):
        return True
    return is_media_url(raw)


def _host_https(url: str) -> str:
    """Host HTTPS sem usuário, senha nem IP literal. Vazio se a URL não serve."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme != "https" or not parsed.hostname:
        return ""
    if parsed.username or parsed.password:
        return ""
    host = parsed.hostname.lower().rstrip(".")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return host
    return ""


def _host_e_memed(host: str) -> bool:
    return host == _MEMED_HOST or host.endswith(f".{_MEMED_HOST}")


def _host_e_arquivo(host: str) -> bool:
    return any(host == sufixo or host.endswith(f".{sufixo}") for sufixo in _HOSTS_ARQUIVO)


def url_arquivo_da_memed(url: str) -> bool:
    """URL que a API da Memed devolve: o domínio dela ou o storage do PDF."""
    host = _host_https(url)
    return bool(host) and (_host_e_memed(host) or _host_e_arquivo(host))


def url_link_temporario_memed(url: str) -> bool:
    """True quando ainda é o link curto da Memed, não o arquivo guardado na clínica."""
    host = _host_https(url)
    return bool(host) and _host_e_memed(host)


def _resolver_redirect_permitido(url_atual: str, location: str) -> str:
    """Monta o próximo hop só se o Location for HTTPS allowlist (anti-SSRF)."""
    loc = (location or "").strip()
    if not loc:
        return ""
    if loc.startswith("/"):
        parsed = urlparse(url_atual)
        loc = f"{parsed.scheme}://{parsed.netloc}{loc}"
    if url_pdf_permitida(loc) or url_arquivo_da_memed(loc):
        return loc
    return ""


def _baixar_pdf_url_permitida(url: str) -> bytes | None:
    """Baixa PDF só se a URL (e cada redirect) passar na allowlist."""
    atual = (url or "").strip()
    if not url_arquivo_da_memed(atual) and not url_pdf_permitida(atual):
        logger.warning("PDF Memed recusado (host não permitido): %s", atual[:120])
        return None
    for _ in range(5):
        try:
            resp = requests.get(
                atual,
                timeout=45,
                allow_redirects=False,
                headers={"User-Agent": "LWK-Sistemas/1.0"},
            )
        except requests.RequestException as exc:
            logger.debug("Download PDF Memed falhou: %s", exc)
            return None
        if resp.status_code in (301, 302, 303, 307, 308):
            nxt = _resolver_redirect_permitido(atual, resp.headers.get("Location") or "")
            if not nxt:
                logger.warning("PDF Memed recusado (redirect fora da allowlist)")
                return None
            atual = nxt
            continue
        if resp.status_code != 200:
            return None
        return _resposta_e_pdf_bruto(resp)
    return None


def resolver_prescritor_id_profissional(professional) -> str | None:
    """CPF ou registro+UF do profissional para a API Memed."""
    if not professional:
        return None
    cpf = "".join(ch for ch in (getattr(professional, "cpf", "") or "") if ch.isdigit())
    if len(cpf) == 11:
        return cpf
    raw = (getattr(professional, "registro_profissional", "") or "").strip().upper()
    if not raw:
        return None
    match_uf = re.search(r"[-\s/]*([A-Z]{2})\s*$", raw)
    uf = match_uf.group(1) if match_uf else (getattr(professional, "conselho_uf", "") or "").strip().upper()
    registro = "".join(ch for ch in raw if ch.isalnum())
    if uf and registro.endswith(uf):
        registro = registro[: -len(uf)]
    if registro:
        return f"{registro}{uf}" if uf else registro
    return None


def _obter_token_prescritor(prescritor_id: str) -> str | None:
    env, endpoints = _memed_config()
    api_key, secret_key = _memed_credentials(env)
    if not api_key or not secret_key:
        return None
    url = f"{endpoints['api']}/sinapse-prescricao/usuarios/{prescritor_id}"
    try:
        resp = requests.get(
            url,
            params={"api-key": api_key, "secret-key": secret_key},
            headers={"Accept": "application/vnd.api+json", "Content-Type": "application/json"},
            timeout=15,
        )
        if not resp.ok:
            logger.warning("Memed token prescritor %s: HTTP %s", prescritor_id, resp.status_code)
            return None
        return ((resp.json() or {}).get("data") or {}).get("attributes", {}).get("token")
    except requests.RequestException as exc:
        logger.warning("Memed token prescritor %s: %s", prescritor_id, exc)
        return None


def _extrair_url_pdf_de_objeto(obj: Any, profundidade: int = 0) -> str:
    if profundidade > 8 or obj is None:
        return ""
    if isinstance(obj, str):
        s = obj.strip()
        if _URL_HTTP.match(s) and (".pdf" in s.lower() or "memed" in s.lower() or "prescri" in s.lower()):
            return s[:500]
        return ""
    if isinstance(obj, dict):
        for chave in (
            "url_pdf", "pdf_url", "link_pdf", "pdf", "url", "link",
            "secure_url", "download_url", "arquivo_url",
            "url-document", "url_document", "documento_url", "receita_url",
        ):
            val = obj.get(chave)
            if isinstance(val, str) and _URL_HTTP.match(val.strip()):
                return val.strip()[:500]
        for val in obj.values():
            encontrado = _extrair_url_pdf_de_objeto(val, profundidade + 1)
            if encontrado:
                return encontrado
    if isinstance(obj, list):
        for item in obj:
            encontrado = _extrair_url_pdf_de_objeto(item, profundidade + 1)
            if encontrado:
                return encontrado
    return ""


def _resposta_e_pdf_bruto(resp: requests.Response) -> bytes | None:
    if not resp.content or len(resp.content) < 200:
        return None
    if resp.content[:4] == b"%PDF":
        return resp.content
    ct = (resp.headers.get("Content-Type") or "").lower()
    if "pdf" in ct or "octet-stream" in ct:
        return resp.content
    return None


def _caminhos_pdf_memed(base: str, prescricao_id: str) -> list[str]:
    """Rotas oficiais da Memed primeiro; prefixo sinapse só como legado."""
    return [
        f"{base}/prescricoes/{prescricao_id}/url-document/full",
        f"{base}/prescricoes/{prescricao_id}/get-digital-prescription-link",
        f"{base}/prescricoes/{prescricao_id}",
        f"{base}/prescricoes/{prescricao_id}/pdf",
        f"{base}/prescricoes/{prescricao_id}/link",
        f"{base}/sinapse-prescricao/prescricoes/{prescricao_id}/url-document/full",
        f"{base}/sinapse-prescricao/prescricoes/{prescricao_id}",
        f"{base}/sinapse-prescricao/prescricoes/{prescricao_id}/pdf",
        f"{base}/sinapse-prescricao/prescricoes/{prescricao_id}/link",
    ]


def _params_memed(api_key: str, secret_key: str, token: str = "") -> dict[str, str]:
    params = {"api-key": api_key, "secret-key": secret_key}
    if token:
        params["token"] = token
    return params


def buscar_pdf_bytes_memed(prescritor_id: str, prescricao_id: str) -> bytes | None:
    """Baixa o PDF bruto da API Memed (url-document/full, /pdf ou link direto)."""
    prescricao_id = (prescricao_id or "").strip()
    prescritor_id = (prescritor_id or "").strip()
    if not prescricao_id or not prescritor_id:
        return None

    token = _obter_token_prescritor(prescritor_id)
    if not token:
        return None

    _env, endpoints = _memed_config()
    api_key, secret_key = _memed_credentials(_env)
    base = endpoints["api"]
    headers_json = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.api+json",
        "Content-Type": "application/json",
    }
    headers_pdf = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/pdf,*/*",
    }
    params = _params_memed(api_key, secret_key, token)

    for path in _caminhos_pdf_memed(base, prescricao_id):
        aceita_pdf = path.endswith("/pdf")
        headers = headers_pdf if aceita_pdf else headers_json
        try:
            resp = requests.get(path, headers=headers, params=params, timeout=30)
            if not resp.ok:
                continue
            pdf = _resposta_e_pdf_bruto(resp)
            if pdf:
                return pdf
            try:
                url = _extrair_url_pdf_de_objeto(resp.json())
            except ValueError:
                url = ""
            if url:
                pdf = _baixar_pdf_url_permitida(url)
                if pdf:
                    return pdf
        except requests.RequestException as exc:
            logger.debug("Memed PDF bytes %s: %s", path, exc)
    return None


def buscar_pdf_url_memed(prescritor_id: str, prescricao_id: str) -> str:
    """Consulta a API Memed para obter URL do PDF da prescrição."""
    prescricao_id = (prescricao_id or "").strip()
    prescritor_id = (prescritor_id or "").strip()
    if not prescricao_id or not prescritor_id:
        return ""

    token = _obter_token_prescritor(prescritor_id)
    if not token:
        return ""

    _env, endpoints = _memed_config()
    api_key, secret_key = _memed_credentials(_env)
    base = endpoints["api"]
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.api+json",
        "Content-Type": "application/json",
    }
    params = _params_memed(api_key, secret_key, token)

    for path in _caminhos_pdf_memed(base, prescricao_id):
        try:
            resp = requests.get(path, headers=headers, params=params, timeout=20)
            if not resp.ok:
                continue
            url = _extrair_url_pdf_de_objeto(resp.json())
            if url and url_arquivo_da_memed(url):
                return url
        except (requests.RequestException, ValueError) as exc:
            logger.debug("Memed PDF %s: %s", path, exc)
    return ""


def arquivar_pdf_bytes_media(loja, conteudo: bytes, patient=None, filename: str = "prescricao.pdf") -> str:
    """Envia bytes de PDF ao servidor de mídia ({paciente}/pdf/). Retorna URL ou vazio."""
    if not conteudo or len(conteudo) < 200 or conteudo[:4] != b"%PDF":
        return ""
    try:
        folder = folder_media_paciente("pdf", patient)
        nome = (filename or "prescricao.pdf").strip() or "prescricao.pdf"
        return (
            media_upload(loja, conteudo, filename=nome, folder=folder) or ""
        ).strip()
    except Exception as exc:
        logger.warning("Falha ao arquivar bytes PDF Memed no servidor de mídia: %s", exc)
        return ""


def arquivar_pdf_media(loja, pdf_url: str, patient=None, filename: str = "prescricao.pdf") -> str:
    """Baixa o PDF da Memed e salva no servidor de mídia ({paciente}/pdf/).

    Só baixa URL da allowlist. O link temporário da Memed não é gravado:
    se o arquivo não baixar, devolve vazio.
    """
    url = (pdf_url or "").strip()
    if is_media_url(url):
        return url
    if not url_pdf_permitida(url) and not url_arquivo_da_memed(url):
        return ""
    try:
        conteudo = _baixar_pdf_url_permitida(url)
        if not conteudo:
            return ""
        folder = folder_media_paciente("pdf", patient)
        nome = (filename or "prescricao.pdf").strip() or "prescricao.pdf"
        return (media_upload(loja, conteudo, filename=nome, folder=folder) or "").strip()
    except Exception as exc:
        logger.warning("Falha ao arquivar PDF Memed no servidor de mídia: %s", exc)
        return ""


def _url_arquivada(url: str) -> str:
    """Só a URL do arquivo no servidor da clínica. O link da Memed não entra."""
    limpa = (url or "").strip()
    return limpa if limpa and is_media_url(limpa) else ""


def resolver_pdf_prescricao(
    loja,
    professional,
    prescricao_id: str,
    pdf_url_frontend: str = "",
    patient=None,
    filename: str = "",
) -> str:
    """Define URL final do PDF no servidor da clínica. Nunca devolve o link da Memed."""
    nome = filename or nome_arquivo_pdf_prescricao(prescricao_id)
    pdf = (pdf_url_frontend or "").strip()[:500]
    if pdf and (url_pdf_permitida(pdf) or url_arquivo_da_memed(pdf)):
        arquivada = _url_arquivada(arquivar_pdf_media(loja, pdf, patient=patient, filename=nome))
        if arquivada:
            return arquivada

    prescritor = resolver_prescritor_id_profissional(professional) if prescricao_id else None
    if prescritor:
        pdf_bytes = buscar_pdf_bytes_memed(prescritor, prescricao_id)
        if pdf_bytes:
            arquivada = _url_arquivada(
                arquivar_pdf_bytes_media(loja, pdf_bytes, patient=patient, filename=nome),
            )
            if arquivada:
                return arquivada

        pdf_url = buscar_pdf_url_memed(prescritor, prescricao_id)
        if pdf_url:
            arquivada = _url_arquivada(
                arquivar_pdf_media(loja, pdf_url, patient=patient, filename=nome),
            )
            if arquivada:
                return arquivada
    return ""
