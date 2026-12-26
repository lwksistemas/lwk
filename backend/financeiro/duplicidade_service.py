"""Procura lançamento parecido. Não exclui, mescla nem cancela nada."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import Q

from .ia_service import hash_arquivo
from .models import Comprovante, Lancamento
from .visao_service import combina


def _valor(texto) -> Decimal | None:
    if texto in (None, ""):
        return None
    bruto = str(texto).strip().replace("R$", "").replace(" ", "")
    if "," in bruto and "." in bruto:
        bruto = bruto.replace(".", "").replace(",", ".")
    elif "," in bruto:
        bruto = bruto.replace(",", ".")
    try:
        return Decimal(bruto)
    except (InvalidOperation, ValueError):
        return None


def _data(texto):
    try:
        return date.fromisoformat(str(texto or "")[:10])
    except ValueError:
        return None


def procurar(dados: dict, visao=None) -> list[dict]:
    valor = _valor((dados or {}).get("valor"))
    vencimento = _data((dados or {}).get("data_vencimento") or (dados or {}).get("data_pagamento"))
    descricao = " ".join(str((dados or {}).get("descricao") or "").split())
    identificador = " ".join(str((dados or {}).get("identificador_transacao") or "").split())[:80]
    conta_id = (dados or {}).get("conta_id")
    hashes = []
    for anexo in (dados or {}).get("comprovantes") or []:
        if anexo.get("hash_arquivo"):
            hashes.append(str(anexo.get("hash_arquivo")))
            continue
        conteudo = anexo.get("conteudo")
        if conteudo:
            import base64
            try:
                hashes.append(hash_arquivo(base64.b64decode(str(conteudo), validate=True)))
            except (ValueError, TypeError):
                continue
    consulta = Lancamento.objects.exclude(status=Lancamento.CANCELADO)
    filtros = Q()
    if identificador:
        filtros |= Q(identificador_transacao=identificador)
    if hashes:
        ids = Comprovante.objects.filter(hash_arquivo__in=hashes).values_list("lancamento_id", flat=True)
        filtros |= Q(id__in=ids)
    if valor is not None and vencimento is not None:
        perto = Q(valor=valor, data_vencimento__gte=vencimento - timedelta(days=2), data_vencimento__lte=vencimento + timedelta(days=2))
        if descricao:
            perto &= Q(descricao__icontains=descricao[:40])
        if conta_id:
            perto &= Q(conta_id=conta_id)
        filtros |= perto
    if not filtros:
        return []
    achados = []
    for item in consulta.filter(filtros).order_by("-id")[:8]:
        if visao is not None and not combina(visao, item.responsavel_usuario_id, item.compartilhado):
            continue
        achados.append({
            "id": item.id,
            "descricao": item.descricao,
            "valor": f"{item.valor:f}",
            "data_vencimento": item.data_vencimento.isoformat(),
            "status": item.status,
            "conta_id": item.conta_id,
            "identificador_transacao": item.identificador_transacao,
        })
    return achados
