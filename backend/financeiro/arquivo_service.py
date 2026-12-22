"""Arquivos do LWK Financeiro no servidor de mídia, no mesmo padrão dos outros apps."""
from __future__ import annotations

import re

from core.media_storage import media_baixar_arquivo, media_delete_by_url, media_upload
from superadmin.models import Loja
from tenants.middleware import get_current_loja_id


def _nome_seguro(nome: str) -> str:
    texto = re.sub(r"[^A-Za-z0-9._-]+", "-", (nome or "arquivo").strip())[:120]
    return texto or "arquivo"


def guardar(nome: str, conteudo: bytes, pasta: str = "docs") -> str:
    loja = Loja.objects.filter(pk=get_current_loja_id()).first()
    if loja is None or not conteudo:
        return ""
    return media_upload(loja, conteudo, filename=_nome_seguro(nome), folder=pasta) or ""


def ler(url: str, conteudo=None) -> bytes:
    if url:
        baixado = media_baixar_arquivo(url)
        if baixado:
            return baixado
    if conteudo:
        return bytes(conteudo)
    return b""


def excluir(url: str) -> None:
    if url:
        media_delete_by_url(url)
