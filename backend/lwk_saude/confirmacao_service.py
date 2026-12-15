"""Confirmação pelo familiar: link individual (alerta + contato) para dizer "recebi", "estou tentando contato"
ou "estou prestando assistência".

- Token = HMAC da SECRET_KEY (reproduzível para o mesmo alerta e contato; o banco guarda só o SHA-256).
  A URL leva o id da conta e o token; nenhum dado de saúde.
- Abrir o link (ou a pré-visualização do WhatsApp/e-mail) não registra nada: só o POST com a ação escolhida.
- Vale VALIDADE; deixa de valer se for revogado, se o contato for desativado ou deixar de receber os alertas da pessoa.
- Confirmar não encerra a ocorrência e não prova identidade (o link pode ser encaminhado).
"""
import base64
import hashlib
import hmac
from datetime import timedelta
from html import escape

from django.conf import settings
from django.utils import timezone

from .models import ACOES_CONFIRMACAO, AlertaEnviado, ConfirmacaoAcao, ConfirmacaoLink, DestinoAlerta

VALIDADE = timedelta(hours=72)
TIPOS_COM_CONFIRMACAO = frozenset({"queda", "queda_atrasada", "fc_alta", "fc_baixa", "spo2_baixa", "pa_alta", "pa_baixa"})
NOME_ACAO = dict(ACOES_CONFIRMACAO)


def _hmac(alerta: AlertaEnviado, contato_id: int) -> bytes:
    base = f"lwk-saude-confirmacao:{alerta.loja_id}:{alerta.id}:{contato_id}:{int(alerta.criado_em.timestamp())}"
    return hmac.new(settings.SECRET_KEY.encode(), base.encode(), hashlib.sha256).digest()


def _token(alerta: AlertaEnviado, contato_id: int) -> str:
    """Formato antigo (40 hex, links enviados até 15/12/2026 10:30): continua valendo."""
    return _hmac(alerta, contato_id).hex()[:40]


def _token_curto(alerta: AlertaEnviado, contato_id: int) -> str:
    """16 caracteres (96 bits), sem nada da pessoa: impossível de adivinhar com o limite de acessos."""
    return base64.urlsafe_b64encode(_hmac(alerta, contato_id)[:12]).decode().rstrip("=")


def _b36(n: int) -> str:
    digitos = "0123456789abcdefghijklmnopqrstuvwxyz"
    saida = ""
    while True:
        n, r = divmod(n, 36)
        saida = digitos[r] + saida
        if not n:
            return saida


def separar_codigo(codigo: str) -> tuple[int | None, str]:
    """"<conta em base 36>.<token>" -> (id da conta, token)."""
    conta, _, token = (codigo or "").partition(".")
    try:
        return int(conta, 36), token
    except ValueError:
        return None, ""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def link_confirmacao(alerta: AlertaEnviado, contato) -> str:
    """URL curta do contato para este alerta (cria o registro na primeira vez). Vazio se o link foi revogado."""
    base = getattr(settings, "API_BASE_URL", "").rstrip("/") or "https://api.lwksistemas.com.br"
    antigo = ConfirmacaoLink.objects.filter(alerta=alerta, contato=contato).first()
    if antigo is not None and antigo.token_hash == _hash(_token(alerta, contato.id)):
        # Link criado no formato antigo: mantém o mesmo (já foi enviado).
        return "" if antigo.revogado_em else f"{base}/api/lwk-saude/confirmar/{alerta.loja_id}/{_token(alerta, contato.id)}/"
    token = _token_curto(alerta, contato.id)
    link, _ = ConfirmacaoLink.objects.get_or_create(
        alerta=alerta,
        contato=contato,
        defaults={
            "contato_nome": contato.nome[:120],
            "token_hash": _hash(token),
            "expira_em": alerta.criado_em + VALIDADE,
            "loja_id": alerta.loja_id,
        },
    )
    if link.revogado_em:
        return ""
    return f"{base}/api/c/{_b36(alerta.loja_id)}.{token}/"


def validar(token: str) -> tuple[ConfirmacaoLink | None, str]:
    """(link, "") se pode usar; (None, motivo) se não."""
    link = ConfirmacaoLink.objects.select_related("alerta__pessoa", "contato").filter(token_hash=_hash(token or "")).first()
    if link is None:
        return None, "Link inválido."
    if link.revogado_em:
        return None, "Este link foi desativado por quem administra a conta."
    if timezone.now() > link.expira_em:
        return None, "Este link venceu."
    c = link.contato
    if c is None or not c.ativo or not DestinoAlerta.objects.filter(pessoa_id=link.alerta.pessoa_id, contato=c).exists():
        return None, "Este contato não recebe mais os alertas desta pessoa."
    return link, ""


def registrar(link: ConfirmacaoLink, acao: str) -> ConfirmacaoAcao | None:
    if acao not in NOME_ACAO:
        return None
    return ConfirmacaoAcao.objects.create(link=link, acao=acao, loja_id=link.loja_id)


def revogar(link: ConfirmacaoLink, motivo: str = "") -> None:
    if not link.revogado_em:
        link.revogado_em = timezone.now()
        link.revogado_motivo = (motivo or "Revogado por quem administra a conta.")[:200]
        link.save(update_fields=["revogado_em", "revogado_motivo"])


def confirmacoes_do_alerta(alerta: AlertaEnviado) -> list[dict]:
    saida = []
    for link in alerta.confirmacoes.prefetch_related("acoes").order_by("contato_nome"):
        saida.append({
            "id": link.id,
            "contato": link.contato_nome,
            "criado_em": link.criado_em.isoformat(),
            "expira_em": link.expira_em.isoformat(),
            "revogado_em": link.revogado_em.isoformat() if link.revogado_em else None,
            "acoes": [{"acao": a.acao, "nome": NOME_ACAO[a.acao], "em": a.em.isoformat()} for a in link.acoes.all()],
        })
    return saida


# --- Página pública (HTML simples, sem JavaScript) --------------------------------------------

# A API manda "default-src 'none'"; esta página libera só o próprio CSS embutido e o envio do formulário.
CSP_PAGINA = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"

ICONE_ALERTA = {"queda": "🚨", "queda_atrasada": "🚨", "fc_alta": "❤️", "fc_baixa": "❤️", "spo2_baixa": "🫁", "pa_alta": "🩺", "pa_baixa": "🩺"}

CSS = """
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:linear-gradient(180deg,#0F766E 0,#0F766E 190px,#EEF3F5 190px);
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;color:#1F2937}
.c{max-width:480px;margin:0 auto;padding:22px 16px 32px}
.marca{display:flex;align-items:center;gap:10px;color:#fff;margin-bottom:18px}
.marca .logo{width:38px;height:38px;border-radius:50%;background:rgba(255,255,255,.18);display:flex;align-items:center;justify-content:center;font-size:20px}
.marca b{font-size:17px;letter-spacing:.3px} .marca span{display:block;font-size:12px;color:#CCFBF1}
.k{background:#fff;border-radius:18px;box-shadow:0 10px 30px rgba(15,23,42,.12);overflow:hidden}
.topo{padding:22px 22px 6px;text-align:center}
.icone{width:64px;height:64px;margin:0 auto 10px;border-radius:50%;background:#FEF2F2;display:flex;align-items:center;justify-content:center;font-size:32px}
.icone.ok{background:#ECFDF5}
h1{margin:0;font-size:21px;line-height:1.25} .sub{margin:6px 0 0;color:#6B7280;font-size:14px}
.info{margin:16px 22px 4px;border:1px solid #E5EAEE;border-radius:12px;padding:4px 14px}
.linha{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-bottom:1px solid #F1F4F6;font-size:14px}
.linha:last-child{border-bottom:0} .linha span{color:#6B7280} .linha b{text-align:right}
.acoes{padding:14px 22px 6px} .acoes p{margin:4px 0 2px;font-size:14px;color:#374151;text-align:center}
button{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;min-height:54px;margin:10px 0 0;border:0;border-radius:12px;
font-size:16px;font-weight:600;cursor:pointer;font-family:inherit}
.p{background:#0F766E;color:#fff} .s{background:#F0FDFA;color:#0F766E;border:1.5px solid #99F6E4}
.ja{margin:14px 22px 0;background:#ECFDF5;color:#065F46;border-radius:12px;padding:12px 14px;font-size:14px}
.rod{padding:16px 22px 20px;text-align:center;font-size:12.5px;color:#6B7280;line-height:1.5}
.sos{display:inline-block;margin-top:6px;padding:6px 12px;border-radius:999px;background:#FEF2F2;color:#B91C1C;font-weight:600;font-size:13px}
"""


def _pagina(titulo: str, corpo: str) -> str:
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<meta name="theme-color" content="#0F766E"><title>LWK Saúde — {escape(titulo)}</title><style>{CSS}</style></head>
<body><div class="c"><div class="marca"><div class="logo">💚</div><div><b>LWK Saúde</b><span>Acompanhamento e cuidado</span></div></div>
<div class="k">{corpo}</div></div></body></html>"""


def _rodape() -> str:
    return '<div class="rod">Esta confirmação não encerra o alerta.<br><span class="sos">Emergência: ligue 192 (SAMU)</span></div>'


def pagina_link(link: ConfirmacaoLink) -> str:
    from .mensagem_service import data_hora
    from .models import NOME_ALERTA

    a = link.alerta
    feitas = [NOME_ACAO[x.acao] for x in link.acoes.all()]
    ja = f'<div class="ja">✓ Já registrado: {escape(", ".join(feitas))}. Você pode registrar outra opção.</div>' if feitas else ""
    botoes = (
        '<button type="submit" name="acao" value="recebido" class="p">✓ Confirmar recebimento</button>'
        '<button type="submit" name="acao" value="contato" class="s">📞 Estou tentando entrar em contato</button>'
        '<button type="submit" name="acao" value="assistencia" class="s">🤝 Estou prestando assistência</button>'
    )
    corpo = (
        f'<div class="topo"><div class="icone">{ICONE_ALERTA.get(a.tipo, "⚠️")}</div>'
        f"<h1>{escape(NOME_ALERTA.get(a.tipo, a.tipo))}</h1>"
        f'<p class="sub">Olá, {escape(link.contato_nome.split()[0] if link.contato_nome else "")}! Confirme que recebeu este alerta.</p></div>'
        '<div class="info">'
        f'<div class="linha"><span>Pessoa</span><b>{escape(a.pessoa.nome)}</b></div>'
        f'<div class="linha"><span>Ocorrência</span><b>{escape(data_hora(a.medido_em or a.criado_em))}</b></div>'
        "</div>"
        f"{ja}"
        f'<form method="post" class="acoes"><p>O que você está fazendo?</p>{botoes}</form>'
        f"{_rodape()}"
    )
    return _pagina("Confirmar recebimento do alerta", corpo)


def pagina_obrigado(acao: str) -> str:
    corpo = (
        '<div class="topo"><div class="icone ok">✅</div><h1>Obrigado!</h1>'
        f'<p class="sub">Registramos: <b>{escape(NOME_ACAO.get(acao, acao))}</b>.</p></div>'
        '<div class="rod" style="padding-top:6px">Quem administra a conta LWK Saúde verá essa informação no alerta.</div>'
        f"{_rodape()}"
    )
    return _pagina("Registrado", corpo)


def pagina_erro(motivo: str) -> str:
    corpo = (
        '<div class="topo"><div class="icone">🔒</div><h1>Link indisponível</h1>'
        f'<p class="sub">{escape(motivo)}</p></div>'
        f"{_rodape()}"
    )
    return _pagina("Link indisponível", corpo)
