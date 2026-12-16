"""Eventos simulados pelo relógio (versão de depuração), para medir o caminho completo sem ocorrência real.

- Só vão para os contatos de teste da conta (LWK_SAUDE_TESTE_CONTATOS="<loja>:<contato>,..."). Sem isso,
  o evento fica só no histórico e nada é enviado.
- A mensagem sai marcada como teste ("não existe ocorrência real").
- FC simulada não vira medição: não entra em gráficos, relatórios nem limites.
"""
from __future__ import annotations

import logging
import os

from django.utils import timezone

logger = logging.getLogger(__name__)


def contatos_de_teste(loja_id: int) -> set[int]:
    bruto = os.getenv("LWK_SAUDE_TESTE_CONTATOS") or ""
    ids = set()
    for parte in bruto.split(","):
        loja, _, contato = parte.strip().partition(":")
        if loja.isdigit() and contato.isdigit() and int(loja) == int(loja_id):
            ids.add(int(contato))
    return ids


def destinos_de_teste(pessoa):
    """Destinos da pessoa limitados aos contatos de teste. None = nenhum configurado (não envia)."""
    from .models import DestinoAlerta

    ids = contatos_de_teste(pessoa.loja_id)
    if not ids:
        return None
    destinos = list(DestinoAlerta.objects.filter(pessoa=pessoa, contato_id__in=ids).select_related("contato"))
    return destinos or None


def tempos_do_aparelho(item: dict) -> dict:
    """Horários que o relógio informou (geração, leitura pelo app, envio). Só ISO, nada mais."""
    return {k: str(item[k])[:40] for k in ("gerado_em", "lido_em", "enfileirado_em", "enviado_em") if item.get(k)}


def rede_do_item(item: dict) -> dict:
    """Rede no instante do evento/leitura e rota do envio, como o relógio informou (só valores conhecidos)."""
    from .estado_relogio import ROTAS

    saida = {}
    for chave_item, chave in (("rede_no_evento", "rede_no_evento"), ("rede_na_leitura", "rede_no_evento"), ("rota_envio", "rota_envio")):
        valor = item.get(chave_item)
        if isinstance(valor, str) and valor in ROTAS and chave not in saida:
            saida[chave] = valor
    if item.get("lido_em"):
        saida["lido_app_em"] = str(item["lido_em"])[:40]
    return saida


def fc_simulada(loja, dispositivo, item: dict, enviado_em) -> dict:
    """FC fora do limite simulada: alerta de teste direto (sem gravar medição)."""
    from .alerta_service import _nome_aparelho, disparar
    from .dispositivo_service import _data

    pessoa = dispositivo.pessoa
    try:
        bpm = float(item.get("valor"))
    except (TypeError, ValueError):
        return {"simulado": False, "motivo": "valor_invalido"}
    em = _data(item.get("inicio")) or timezone.now()
    # Mesma FC simulada reenviada (ex.: dois envios do relógio juntos na volta da internet): um alerta só.
    chave = str(item.get("chave") or "")[:80]
    if chave:
        from django.core.cache import cache

        try:
            if not cache.add(f"lwk_saude:fc_simulada:{dispositivo.id}:{chave}", 1, 24 * 3600):
                return {"simulado": True, "repetido": True}
        except Exception:
            pass  # Redis fora: prefere alertar (pode repetir) a perder o teste.
    tipo = "fc_baixa" if pessoa.fc_minima and bpm < pessoa.fc_minima else "fc_alta"
    destinos = destinos_de_teste(pessoa)
    alerta = disparar(
        loja, pessoa, tipo, f"{int(bpm)} bpm", em, recebido_em=timezone.now(),
        destinos=destinos or [], enviado_aparelho_em=enviado_em, enviar=destinos is not None,
        extra={
            "teste": True, "simulado": True, "dispositivo": _nome_aparelho(dispositivo, "relogio"),
            "dispositivo_ids": [dispositivo.id], "tempos_aparelho": {**tempos_do_aparelho(item), "enviado_em": str(enviado_em or "")},
            **rede_do_item(item),
        },
    )
    logger.info("LWK Saúde: FC simulada loja=%s alerta=%s enviado=%s", loja.id, alerta.id, destinos is not None)
    return {"simulado": True, "alerta": alerta.id, "enviado": destinos is not None}


# --- Modo de teste da conta: avisos técnicos só aos contatos de teste, com prazo ---------------

CHAVE_MODO = "lwk_saude:modo_teste:{}:{}"
MODO_MAXIMO_MIN = 240


def ativar_modo_teste(loja_id: int, pessoa_id: int, minutos: int = 120):
    from datetime import timedelta

    from django.core.cache import cache

    minutos = max(1, min(int(minutos), MODO_MAXIMO_MIN))
    ate = timezone.now() + timedelta(minutes=minutos)
    cache.set(CHAVE_MODO.format(loja_id, pessoa_id), ate.isoformat(), minutos * 60)
    logger.warning("LWK Saúde: MODO DE TESTE ligado loja=%s pessoa=%s até %s", loja_id, pessoa_id, ate.isoformat())
    return ate


def desativar_modo_teste(loja_id: int, pessoa_id: int) -> None:
    from django.core.cache import cache

    cache.delete(CHAVE_MODO.format(loja_id, pessoa_id))
    logger.warning("LWK Saúde: modo de teste desligado loja=%s pessoa=%s", loja_id, pessoa_id)


def modo_teste_ate(loja_id: int, pessoa_id: int):
    from django.core.cache import cache
    from django.utils.dateparse import parse_datetime

    try:
        ate = parse_datetime(cache.get(CHAVE_MODO.format(loja_id, pessoa_id)) or "")
    except Exception:
        return None  # sem Redis: modo desligado (falha para o lado seguro: todos recebem)
    return ate if ate and ate > timezone.now() else None


def destinos_em_modo_teste(pessoa):
    """None = modo desligado (envia a todos). Lista (pode ser vazia) = só estes contatos de teste."""
    if modo_teste_ate(pessoa.loja_id, pessoa.id) is None:
        return None
    return destinos_de_teste(pessoa) or []
