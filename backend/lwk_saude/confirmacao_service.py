"""Confirmação pelo familiar: link individual (alerta + contato) para dizer "recebi", "estou tentando contato"
ou "estou prestando assistência".

- Token = HMAC da SECRET_KEY (reproduzível para o mesmo alerta e contato; o banco guarda só o SHA-256).
  A URL leva o id da conta e o token; nenhum dado de saúde.
- Abrir o link (ou a pré-visualização do WhatsApp/e-mail) não registra nada: só o POST com a ação escolhida.
- Vale VALIDADE; deixa de valer se for revogado, se o contato for desativado ou deixar de receber os alertas da pessoa.
- Confirmar não encerra a ocorrência e não prova identidade (o link pode ser encaminhado).
"""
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


def _token(alerta: AlertaEnviado, contato_id: int) -> str:
    base = f"lwk-saude-confirmacao:{alerta.loja_id}:{alerta.id}:{contato_id}:{int(alerta.criado_em.timestamp())}"
    return hmac.new(settings.SECRET_KEY.encode(), base.encode(), hashlib.sha256).hexdigest()[:40]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def link_confirmacao(alerta: AlertaEnviado, contato) -> str:
    """URL do contato para este alerta (cria o registro na primeira vez). Vazio se o link foi revogado."""
    token = _token(alerta, contato.id)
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
    base = getattr(settings, "API_BASE_URL", "").rstrip("/") or "https://api.lwksistemas.com.br"
    return f"{base}/api/lwk-saude/confirmar/{alerta.loja_id}/{token}/"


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

def _pagina(titulo: str, corpo: str) -> str:
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>LWK Saúde — {escape(titulo)}</title>
<style>
body{{margin:0;background:#F3F6F8;font-family:Arial,Helvetica,sans-serif;color:#1F2937}}
.c{{max-width:520px;margin:0 auto;padding:20px 14px}}
.k{{background:#fff;border:1px solid #E2E8EC;border-radius:14px;overflow:hidden}}
.t{{background:#0F766E;color:#fff;padding:16px 20px}} .t small{{color:#CCFBF1;letter-spacing:.5px}} .t h1{{margin:4px 0 0;font-size:20px}}
.b{{padding:18px 20px}} .b p{{margin:0 0 10px;font-size:15px;line-height:1.4}}
button{{display:block;width:100%;min-height:52px;margin:10px 0 0;border:0;border-radius:10px;font-size:16px;font-weight:bold;cursor:pointer}}
.p{{background:#0F766E;color:#fff}} .s{{background:#fff;color:#0F766E;border:2px solid #0F766E}}
.n{{font-size:12px;color:#6B7280;margin-top:14px}} .ok{{background:#F0FDFA;border-radius:10px;padding:12px}}
</style></head><body><div class="c"><div class="k"><div class="t"><small>LWK SAÚDE</small><h1>{escape(titulo)}</h1></div>
<div class="b">{corpo}</div></div></div></body></html>"""


def pagina_link(link: ConfirmacaoLink) -> str:
    from .mensagem_service import data_hora
    from .models import NOME_ALERTA

    a = link.alerta
    feitas = [NOME_ACAO[x.acao] for x in link.acoes.all()]
    registrado = f'<p class="ok">Já registrado por este link: {escape(", ".join(feitas))}.</p>' if feitas else ""
    botoes = "".join(
        f'<button type="submit" name="acao" value="{v}" class="{"p" if v == "recebido" else "s"}">{escape(nome)}</button>'
        for v, nome in (("recebido", "Confirmar recebimento"), ("contato", "Estou tentando entrar em contato"), ("assistencia", "Estou prestando assistência"))
    )
    corpo = (
        f"<p>Olá, <b>{escape(link.contato_nome)}</b>.</p>"
        f"<p>Alerta: <b>{escape(NOME_ALERTA.get(a.tipo, a.tipo))}</b><br>Pessoa: <b>{escape(a.pessoa.nome)}</b><br>"
        f"Ocorrência: <b>{escape(data_hora(a.medido_em or a.criado_em))}</b></p>"
        f"{registrado}<p>Escolha uma opção para avisar quem administra a conta:</p>"
        f'<form method="post">{botoes}</form>'
        '<p class="n">Esta confirmação não encerra o alerta. Em emergência, ligue 192 (SAMU).</p>'
    )
    return _pagina("Confirmar recebimento do alerta", corpo)


def pagina_obrigado(acao: str) -> str:
    return _pagina(
        "Registrado",
        f'<p class="ok">Obrigado. Registramos: <b>{escape(NOME_ACAO.get(acao, acao))}</b>.</p>'
        '<p>Quem administra a conta LWK Saúde verá essa informação no alerta.</p>'
        '<p class="n">Em emergência, ligue 192 (SAMU).</p>',
    )


def pagina_erro(motivo: str) -> str:
    return _pagina("Link indisponível", f"<p>{escape(motivo)}</p><p class=\"n\">Em emergência, ligue 192 (SAMU).</p>")
