"""Checagem DNS / SSL / HTTPS de domínio próprio da clínica."""
from __future__ import annotations

import socket
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone

IP_DNS_LWK = "201.23.81.50"


def checar_dns(host: str, ip_esperado: str = IP_DNS_LWK) -> dict:
    host = (host or "").strip().lower()
    if not host:
        return {"ok": False, "ips": [], "mensagem": "Informe o domínio."}
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        ips = sorted({i[4][0] for i in infos if i and i[4]})
    except socket.gaierror:
        return {"ok": False, "ips": [], "mensagem": "DNS não resolve este host."}
    except OSError as exc:
        return {"ok": False, "ips": [], "mensagem": f"Falha ao consultar DNS: {exc}"}
    ok = ip_esperado in ips
    return {
        "ok": ok,
        "ips": ips,
        "mensagem": (
            f"Aponta para {ip_esperado}."
            if ok
            else f"Não aponta para {ip_esperado}. Encontrado: {', '.join(ips) or 'nenhum'}."
        ),
    }


def checar_ssl(host: str) -> dict:
    host = (host or "").strip().lower()
    if not host:
        return {"ok": False, "mensagem": "Informe o domínio.", "expira_em": None}
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=8) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert()
        sans = []
        for typ, val in cert.get("subjectAltName", ()) or ():
            if typ == "DNS":
                sans.append(val.lower())
        cobre = host in sans or any(
            s.startswith("*.") and host.endswith(s[1:]) for s in sans
        )
        not_after = cert.get("notAfter")
        expira = None
        if not_after:
            try:
                expira = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(
                    tzinfo=timezone.utc
                ).isoformat()
            except ValueError:
                expira = str(not_after)
        ok = bool(cobre)
        return {
            "ok": ok,
            "mensagem": (
                "Certificado válido para este domínio."
                if ok
                else f"Certificado não cobre {host} (SAN: {', '.join(sans) or 'vazio'})."
            ),
            "expira_em": expira,
        }
    except ssl.SSLCertVerificationError as exc:
        return {"ok": False, "mensagem": f"Certificado inválido: {exc}", "expira_em": None}
    except OSError as exc:
        return {"ok": False, "mensagem": f"Não foi possível validar SSL: {exc}", "expira_em": None}


def checar_http(host: str, path: str) -> dict:
    host = (host or "").strip().lower()
    path = path if path.startswith("/") else f"/{path}"
    if not host:
        return {"ok": False, "status": None, "mensagem": "Informe o domínio."}
    url = f"https://{host}{path}"
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "LWK-DominioCheck/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            code = getattr(resp, "status", None) or resp.getcode()
        ok = 200 <= int(code) < 400
        return {
            "ok": ok,
            "status": int(code),
            "mensagem": f"HTTPS respondeu {code}." if ok else f"HTTPS retornou {code}.",
        }
    except urllib.error.HTTPError as exc:
        code = int(exc.code)
        ok = 200 <= code < 400
        return {
            "ok": ok,
            "status": code,
            "mensagem": f"HTTPS respondeu {code}." if ok else f"HTTPS retornou {code}.",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": None, "mensagem": f"Falha HTTPS: {exc}"}


def status_host(host: str, *, tipo: str, ip_esperado: str = IP_DNS_LWK) -> dict:
    """tipo: 'app' | 'publico'."""
    host = (host or "").strip().lower()
    path = "/login" if tipo == "app" else "/agendamento-online"
    if not host:
        return {
            "host": "",
            "tipo": tipo,
            "dns": {"ok": False, "mensagem": "Domínio não configurado."},
            "validacao": {"ok": False, "mensagem": "Domínio não configurado."},
            "ssl": {"ok": False, "mensagem": "Domínio não configurado."},
            "http": {"ok": False, "mensagem": "Domínio não configurado."},
            "funcionando": False,
            "url": "",
        }
    dns = checar_dns(host, ip_esperado)
    ssl_info = checar_ssl(host) if dns["ok"] else {"ok": False, "mensagem": "Aguardando DNS.", "expira_em": None}
    http = checar_http(host, path) if dns["ok"] else {"ok": False, "status": None, "mensagem": "Aguardando DNS."}
    funcionando = bool(dns["ok"] and ssl_info["ok"] and http["ok"])
    return {
        "host": host,
        "tipo": tipo,
        "dns": dns,
        "validacao": {
            "ok": dns["ok"],
            "mensagem": "Domínio validado (DNS aponta para a LWK)." if dns["ok"] else dns["mensagem"],
        },
        "ssl": ssl_info,
        "http": http,
        "funcionando": funcionando,
        "url": f"https://{host}{path}",
        "renovacao_ssl": "Automática via Let's Encrypt (Certbot) no servidor LWK.",
    }
