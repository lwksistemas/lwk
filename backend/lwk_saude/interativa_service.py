"""WhatsApp interativo do LWK Saúde: botão no lugar do link visível.

O texto gravado e o e-mail continuam com o link. Só o envio pelo WhatsApp troca o link por botão.
Se o envio interativo falhar de forma definitiva, sai o texto tradicional. Tempo esgotado não reenvia.
O botão vale para os alertas e para o teste. somente_teste restringe o botão só ao teste, se a conta pedir.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from types import SimpleNamespace

logger = logging.getLogger(__name__)

BANNER_ARQUIVO = Path(__file__).resolve().parent / "banner_saude.png"
TITULO = "LWK Saúde"
RODAPE = "Acompanhamento e cuidado"
PADRAO = {"mensagens_interativas": True, "banner": True, "somente_teste": False}
URL_RE = re.compile(r"https?://[^\s]+")
ROTULO_LINHA = re.compile(
    r"^(✅\s*)?\*?(Visualizar no mapa|Confirmar recebimento do alerta|Confirmar recebimento|Abrir o PDF):?\*?$",
    re.I,
)
PRIORIDADE = {"Confirmar recebimento": 0, "Ver localização": 1, "Baixar relatório": 2}


def url_banner() -> str:
    from core.public_urls import get_public_api_base_url

    return f"{get_public_api_base_url()}/api/lwk-saude/banner.png"


def ler_config(loja_id) -> SimpleNamespace:
    try:
        from .models import ConfiguracaoMensagem

        obj = ConfiguracaoMensagem.objects.filter(loja_id=loja_id).first()
        if obj is not None:
            return SimpleNamespace(
                mensagens_interativas=bool(obj.mensagens_interativas),
                banner=bool(obj.banner),
                somente_teste=bool(obj.somente_teste),
            )
    except Exception as exc:
        logger.warning("LWK Saúde: configuração de mensagem indisponível (%s); usando o padrão do piloto.", exc)
    return SimpleNamespace(**PADRAO)


def salvar_config(loja_id, dados) -> SimpleNamespace:
    from .models import ConfiguracaoMensagem

    atual = ler_config(loja_id)
    campos = {
        "mensagens_interativas": bool(dados.get("mensagens_interativas", atual.mensagens_interativas)),
        "banner": bool(dados.get("banner", atual.banner)),
        "somente_teste": bool(dados.get("somente_teste", atual.somente_teste)),
    }
    obj, _ = ConfiguracaoMensagem.objects.update_or_create(loja_id=loja_id, defaults=campos)
    return SimpleNamespace(
        mensagens_interativas=obj.mensagens_interativas,
        banner=obj.banner,
        somente_teste=obj.somente_teste,
    )


def _rotulo_url(url: str, linha: str) -> str:
    u = url.lower()
    if "google.com/maps" in u or "maps.google." in u or "maps.app.goo.gl" in u:
        return "Ver localização"
    if "/api/c/" in u or "/api/lwk-saude/confirmar/" in u:
        return "Confirmar recebimento"
    if "/api/lwk-saude/relatorio/" in u or "abrir o pdf" in linha.lower():
        return "Baixar relatório"
    return ""


def preparar(texto: str) -> tuple[str, list[dict]]:
    """Texto sem os links que viraram botão, e até 2 botões. Link extra permanece visível."""
    linhas = (texto or "").splitlines()
    candidatos = []
    for i, linha in enumerate(linhas):
        urls = URL_RE.findall(linha)
        if not urls:
            continue
        url = urls[0].rstrip(").,]")
        rotulo = _rotulo_url(url, linha)
        if rotulo:
            candidatos.append({"displayText": rotulo, "url": url, "linha": i})
    candidatos.sort(key=lambda b: PRIORIDADE.get(b["displayText"], 9))
    escolhidos, vistos = [], set()
    for b in candidatos:
        if b["displayText"] in vistos:
            continue
        escolhidos.append(b)
        vistos.add(b["displayText"])
        if len(escolhidos) == 2:
            break
    remover = set()
    for b in escolhidos:
        i = b["linha"]
        remover.add(i)
        if i > 0 and ROTULO_LINHA.match(linhas[i - 1].strip()):
            remover.add(i - 1)
        elif i > 0 and not linhas[i - 1].strip() and i > 1 and ROTULO_LINHA.match(linhas[i - 2].strip()):
            remover.add(i - 1)
            remover.add(i - 2)
    corpo = []
    for i, linha in enumerate(linhas):
        if i in remover:
            continue
        corpo.append(linha)
    texto_limpo = re.sub(r"\n{3,}", "\n\n", "\n".join(corpo)).strip()
    botoes = [{"displayText": b["displayText"], "url": b["url"]} for b in escolhidos]
    return texto_limpo or texto, botoes


def _eh_teste(texto: str, teste: bool) -> bool:
    return bool(teste) or "[TESTE]" in (texto or "")


def _incerto(erro: str) -> bool:
    return "resultado incerto" in (erro or "").lower()


def enviar_whatsapp_saude(config, telefone: str, mensagem: str, *, teste: bool = False) -> tuple[bool, str]:
    """Envia pelo WhatsApp da conta. Botão só quando a configuração e o tipo da mensagem permitem."""
    from whatsapp.models import WhatsAppConfig
    from whatsapp.services import _get_provider, send_whatsapp

    loja_id = getattr(config, "loja_id", None) if config is not None else None
    cfg = ler_config(loja_id) if loja_id else SimpleNamespace(**PADRAO)
    usar_botao = (
        config is not None
        and cfg.mensagens_interativas
        and _get_provider(config) == WhatsAppConfig.PROVIDER_EVOLUTION
        and (_eh_teste(mensagem, teste) or not cfg.somente_teste)
    )
    if not usar_botao:
        return _texto(config, telefone, mensagem)

    corpo, botoes = preparar(mensagem)
    if not botoes:
        return _texto(config, telefone, mensagem)

    ok, erro = _enviar_botoes(config, telefone, corpo, botoes, banner=cfg.banner)
    if ok:
        return True, ""
    if _incerto(erro):
        return False, erro
    if cfg.banner:
        logger.warning("LWK Saúde: botão com banner falhou (%s); tentando sem banner.", erro)
        ok, erro = _enviar_botoes(config, telefone, corpo, botoes, banner=False)
        if ok:
            return True, ""
        if _incerto(erro):
            return False, erro
    logger.warning("LWK Saúde: envio interativo falhou (%s); enviando texto com o link.", erro)
    return _texto(config, telefone, mensagem)


def _texto(config, telefone, mensagem) -> tuple[bool, str]:
    from whatsapp.services import send_whatsapp
    from whatsapp.sync_context import whatsapp_sync_only

    marca = whatsapp_sync_only.set(True)
    try:
        ok, erro = send_whatsapp(telefone=telefone, mensagem=mensagem, config=config)
    finally:
        whatsapp_sync_only.reset(marca)
    return bool(ok), erro or ""


def _enviar_botoes(config, telefone, corpo, botoes, *, banner: bool) -> tuple[bool, str]:
    from whatsapp.evolution_client import EvolutionAPIError, evolution_send_error_message, send_url_buttons
    from whatsapp.services import (
        _evolution_ready,
        _normalize_phone,
        _validate_whatsapp_send,
        _write_whatsapp_log,
        ultima_resposta_evolution,
    )

    ok_val, err_val = _validate_whatsapp_send(telefone, corpo, config=config)
    if not ok_val:
        return False, err_val or ""
    ok, instance_or_err = _evolution_ready(config)
    if not ok:
        return False, instance_or_err or ""
    phone = _normalize_phone(telefone)
    loja_id = getattr(config, "loja_id", None)
    thumb = url_banner() if banner else ""
    try:
        data = send_url_buttons(
            instance_or_err,
            phone,
            title=TITULO,
            body_text=corpo,
            buttons=botoes,
            footer=RODAPE,
            thumbnail_url=thumb,
        )
        ultima_resposta_evolution.set({"instancia": instance_or_err, "resposta": data})
        _write_whatsapp_log(
            loja_id=loja_id,
            telefone=phone,
            mensagem=corpo,
            status="enviado",
            response=data,
        )
        return True, ""
    except EvolutionAPIError as exc:
        err_msg = evolution_send_error_message(exc)
        _write_whatsapp_log(
            loja_id=loja_id,
            telefone=phone,
            mensagem=corpo,
            status="falhou",
            response={"error": err_msg, "response": exc.response},
        )
        return False, err_msg
    except Exception as exc:
        logger.exception("LWK Saúde: botões WhatsApp falharam: %s", exc)
        return False, "Falha ao enviar pelo WhatsApp."
