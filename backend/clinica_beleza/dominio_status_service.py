"""Checagem DNS / SSL / HTTPS de domínio próprio da clínica.

O servidor só conecta no IP da LWK. O domínio digitado vai no SNI e no Host,
nunca como destino da conexão: um DNS que aponta para outro lugar (ou que muda
entre a checagem e a conexão) não faz o servidor acessar rede interna ou de terceiros.
"""
from __future__ import annotations

import http.client
import ipaddress
import logging
import socket
import ssl
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

IP_DNS_LWK = "201.23.81.50"
TIMEOUT_SSL = 8
TIMEOUT_HTTP = 10


def _ip_normalizado(ip: str) -> str:
    """'::ffff:201.23.81.50' vira '201.23.81.50'; o resto fica como está."""
    try:
        addr = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return ip
    mapeado = getattr(addr, "ipv4_mapped", None)
    return str(mapeado or addr)


def checar_dns(host: str, ip_esperado: str = IP_DNS_LWK) -> dict:
    host = (host or "").strip().lower()
    if not host:
        return {"ok": False, "ips": [], "mensagem": "Informe o domínio."}
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        ips = sorted({_ip_normalizado(i[4][0]) for i in infos if i and i[4]})
    except socket.gaierror:
        return {"ok": False, "ips": [], "mensagem": "DNS não resolve este host."}
    except OSError:
        logger.warning("Falha ao consultar DNS de %s", host, exc_info=True)
        return {"ok": False, "ips": [], "mensagem": "Falha ao consultar o DNS. Tente novamente."}
    # Todos os registros precisam ser da LWK; um IP a mais leva parte dos acessos para outro lugar.
    ok = bool(ips) and all(ip == ip_esperado for ip in ips)
    if ok:
        mensagem = f"Aponta para {ip_esperado}."
    elif ip_esperado in ips:
        outros = ", ".join(ip for ip in ips if ip != ip_esperado)
        mensagem = f"Além de {ip_esperado}, o domínio aponta para {outros}. Deixe só {ip_esperado}."
    else:
        mensagem = f"Não aponta para {ip_esperado}. Encontrado: {', '.join(ips) or 'nenhum'}."
    return {"ok": ok, "ips": ips, "mensagem": mensagem}


def _conectar_tls(host: str, ip: str, timeout: float) -> ssl.SSLSocket:
    """Abre TLS no IP da LWK validando o certificado para o nome do domínio."""
    ctx = ssl.create_default_context()
    sock = socket.create_connection((ip, 443), timeout=timeout)
    try:
        return ctx.wrap_socket(sock, server_hostname=host)
    except Exception:
        sock.close()
        raise


def checar_ssl(host: str, ip: str = IP_DNS_LWK) -> dict:
    host = (host or "").strip().lower()
    if not host:
        return {"ok": False, "mensagem": "Informe o domínio.", "expira_em": None}
    try:
        with _conectar_tls(host, ip, TIMEOUT_SSL) as ssock:
            cert = ssock.getpeercert()
    except ssl.SSLCertVerificationError:
        logger.info("Certificado inválido para %s", host, exc_info=True)
        return {
            "ok": False,
            "mensagem": "Certificado inválido ou ainda não emitido para este domínio.",
            "expira_em": None,
        }
    except OSError:
        logger.info("SSL indisponível para %s", host, exc_info=True)
        return {"ok": False, "mensagem": "Não foi possível validar o SSL.", "expira_em": None}

    sans = [val.lower() for typ, val in (cert.get("subjectAltName", ()) or ()) if typ == "DNS"]
    cobre = host in sans or any(s.startswith("*.") and host.endswith(s[1:]) for s in sans)
    expira = None
    not_after = cert.get("notAfter")
    if not_after:
        try:
            expira = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(
                tzinfo=timezone.utc,
            ).isoformat()
        except ValueError:
            expira = str(not_after)
    return {
        "ok": bool(cobre),
        "mensagem": "Certificado válido para este domínio." if cobre else "Certificado não cobre este domínio.",
        "expira_em": expira,
    }


def checar_http(host: str, path: str, ip: str = IP_DNS_LWK) -> dict:
    host = (host or "").strip().lower()
    path = path if path.startswith("/") else f"/{path}"
    if not host:
        return {"ok": False, "status": None, "mensagem": "Informe o domínio."}
    conn = http.client.HTTPSConnection(host, 443, timeout=TIMEOUT_HTTP)
    try:
        # Socket já conectado no IP da LWK: o http.client não resolve o host de novo.
        conn.sock = _conectar_tls(host, ip, TIMEOUT_HTTP)
        conn.request("GET", path, headers={"Host": host, "User-Agent": "LWK-DominioCheck/1.0"})
        code = int(conn.getresponse().status)
    except Exception:  # noqa: BLE001
        logger.info("HTTPS indisponível para %s%s", host, path, exc_info=True)
        return {"ok": False, "status": None, "mensagem": "O domínio não respondeu por HTTPS."}
    finally:
        conn.close()
    # 3xx conta como no ar; o redirecionamento não é seguido.
    ok = 200 <= code < 400
    return {
        "ok": ok,
        "status": code,
        "mensagem": f"HTTPS respondeu {code}." if ok else f"HTTPS retornou {code}.",
    }


def _bloco_vazio(mensagem: str) -> dict:
    return {"ok": False, "mensagem": mensagem}


def status_host_invalido(host: str, *, tipo: str, mensagem: str) -> dict:
    """Host recusado pela validação: nada é consultado na rede."""
    return {
        "host": host,
        "tipo": tipo,
        "dns": {**_bloco_vazio(mensagem), "ips": []},
        "validacao": _bloco_vazio(mensagem),
        "ssl": {**_bloco_vazio(mensagem), "expira_em": None},
        "http": {**_bloco_vazio(mensagem), "status": None},
        "funcionando": False,
        "url": "",
    }


def status_host(host: str, *, tipo: str, ip_esperado: str = IP_DNS_LWK) -> dict:
    """tipo: 'app' | 'publico'. O host já deve ter passado por _validar_host_campo."""
    host = (host or "").strip().lower()
    path = "/login" if tipo == "app" else "/agendamento-online"
    if not host:
        return {
            "host": "",
            "tipo": tipo,
            "dns": _bloco_vazio("Domínio não configurado."),
            "validacao": _bloco_vazio("Domínio não configurado."),
            "ssl": _bloco_vazio("Domínio não configurado."),
            "http": _bloco_vazio("Domínio não configurado."),
            "funcionando": False,
            "url": "",
        }
    dns = checar_dns(host, ip_esperado)
    ssl_info = checar_ssl(host, ip_esperado) if dns["ok"] else {"ok": False, "mensagem": "Aguardando DNS.", "expira_em": None}
    http_info = checar_http(host, path, ip_esperado) if dns["ok"] else {"ok": False, "status": None, "mensagem": "Aguardando DNS."}
    funcionando = bool(dns["ok"] and ssl_info["ok"] and http_info["ok"])
    return {
        "host": host,
        "tipo": tipo,
        "dns": dns,
        "validacao": {
            "ok": dns["ok"],
            "mensagem": "Domínio validado (DNS aponta para a LWK)." if dns["ok"] else dns["mensagem"],
        },
        "ssl": ssl_info,
        "http": http_info,
        "funcionando": funcionando,
        "url": f"https://{host}{path}",
        "renovacao_ssl": "Automática via Let's Encrypt (Certbot) no servidor LWK.",
    }
