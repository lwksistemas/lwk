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
    tipo = "fc_baixa" if pessoa.fc_minima and bpm < pessoa.fc_minima else "fc_alta"
    destinos = destinos_de_teste(pessoa)
    alerta = disparar(
        loja, pessoa, tipo, f"{int(bpm)} bpm", em, recebido_em=timezone.now(),
        destinos=destinos or [], enviado_aparelho_em=enviado_em, enviar=destinos is not None,
        extra={
            "teste": True, "simulado": True, "dispositivo": _nome_aparelho(dispositivo, "relogio"),
            "dispositivo_ids": [dispositivo.id], "tempos_aparelho": {**tempos_do_aparelho(item), "enviado_em": str(enviado_em or "")},
        },
    )
    logger.info("LWK Saúde: FC simulada loja=%s alerta=%s enviado=%s", loja.id, alerta.id, destinos is not None)
    return {"simulado": True, "alerta": alerta.id, "enviado": destinos is not None}
