"""Relógio com envio direto (Wi-Fi/4G), sem depender do celular da pessoa.

Pareamento sem câmera: o relógio sorteia um código curto (mostrado na tela) e um segredo
(guardado só nele) e registra os dois no cache. O responsável digita o código no painel;
o servidor cria o aparelho e deixa o token no cache até o relógio buscar com o segredo.
Ninguém que só viu o código na tela consegue pegar o token.
"""
import hmac
import logging
import re
import secrets
from datetime import timedelta

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from .dispositivo_service import ErroPareamento, _api_base, _data, _hash, _texto
from .models import Dispositivo, PessoaMonitorada

logger = logging.getLogger(__name__)

VALIDADE = timedelta(minutes=10)
# Sem letras/números parecidos (0/O, 1/I/L).
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
FORMATO_CODIGO = re.compile(rf"^[{ALFABETO}]{{8}}$")


def _chave(codigo: str) -> str:
    return f"lwk_saude:relogio_pareamento:{codigo}"


def normalizar_codigo(codigo) -> str:
    """Aceita "abcd-2345", "ABCD 2345" etc."""
    if not isinstance(codigo, str):
        return ""
    return re.sub(r"[\s\-]", "", codigo).upper()[:16]


def solicitar(codigo, segredo, modelo="", versao_app="") -> None:
    """O relógio pede pareamento. Código repetido (de outro relógio) é recusado."""
    codigo = normalizar_codigo(codigo)
    if not FORMATO_CODIGO.match(codigo) or not isinstance(segredo, str) or not 32 <= len(segredo) <= 128:
        raise ErroPareamento("Código inválido. Abra o app do relógio de novo.")
    dados = {
        "segredo": _hash(segredo),
        "modelo": _texto(modelo, 60),
        "versao_app": _texto(versao_app, 20),
        "status": "pendente",
    }
    if not cache.add(_chave(codigo), dados, int(VALIDADE.total_seconds())):
        raise ErroPareamento("Código já em uso. Abra o app do relógio de novo.")


def vincular(loja, pessoa: PessoaMonitorada, codigo) -> Dispositivo:
    """O responsável digitou o código no painel. Chamar dentro do contexto da loja."""
    codigo = normalizar_codigo(codigo)
    chave = _chave(codigo)
    dados = cache.get(chave) if FORMATO_CODIGO.match(codigo) else None
    if not dados or dados.get("status") != "pendente":
        raise ErroPareamento("Código não encontrado ou vencido. Confira o código na tela do relógio.")
    if not pessoa.ativo:
        raise ErroPareamento("Esta pessoa está desativada.")
    token = secrets.token_urlsafe(32)
    with transaction.atomic(using=loja.database_name):
        # Um relógio direto por pessoa: o anterior para de valer.
        Dispositivo.objects.filter(pessoa=pessoa, tipo="relogio", revogado_em__isnull=True).update(revogado_em=timezone.now())
        dispositivo = Dispositivo(
            pessoa=pessoa,
            tipo="relogio",
            nome=dados.get("modelo") or "Relógio",
            modelo=dados.get("modelo") or "",
            relogio_nome=dados.get("modelo") or "",
            versao_app=dados.get("versao_app") or "",
            token_hash=_hash(token),
            ultimo_contato_em=timezone.now(),
        )
        dispositivo.save()
    # O token fica no cache só até o relógio buscar (ele pergunta a cada poucos segundos).
    cache.set(
        chave,
        {**dados, "status": "pareado", "token": token, "loja": loja.slug, "pessoa": pessoa.nome, "conta": loja.nome},
        int(VALIDADE.total_seconds()),
    )
    logger.info("LWK Saúde: relógio pareado loja=%s pessoa=%s", loja.id, pessoa.id)
    return dispositivo


def consultar(codigo, segredo) -> dict:
    """O relógio pergunta se já foi vinculado. O token sai uma única vez."""
    codigo = normalizar_codigo(codigo)
    dados = cache.get(_chave(codigo)) if FORMATO_CODIGO.match(codigo) else None
    if not dados or not isinstance(segredo, str) or not hmac.compare_digest(dados.get("segredo", ""), _hash(segredo)):
        return {"status": "vencido"}
    if dados.get("status") != "pareado":
        return {"status": "pendente"}
    cache.delete(_chave(codigo))
    return {
        "status": "pareado",
        "api": _api_base(),
        "loja": dados["loja"],
        "token": dados["token"],
        "pessoa": dados.get("pessoa", ""),
        "conta": dados.get("conta", ""),
    }


EVENTOS = {"queda": "queda"}
# Evento de queda mais velho que isso chegou tarde demais para avisar como se fosse agora.
JANELA_EVENTO = timedelta(hours=2)


def registrar_evento(loja, dispositivo: Dispositivo, dados) -> dict:
    """Queda detectada pelo relógio: avisa os contatos na hora (não espera a verificação de 5 min)."""
    from .alerta_service import disparar

    if not isinstance(dados, dict) or dados.get("tipo") not in EVENTOS:
        raise ErroPareamento("Evento inválido.")
    agora = timezone.now()
    em = _data(dados.get("em")) or agora
    if em > agora + timedelta(minutes=10) or agora - em > JANELA_EVENTO:
        return {"alertado": False}
    em = min(em, agora)
    tipo = EVENTOS[dados["tipo"]]
    pessoa = dispositivo.pessoa
    # O relógio pode reenviar o mesmo evento (sem internet na primeira tentativa).
    from .models import AlertaEnviado

    if AlertaEnviado.objects.filter(pessoa=pessoa, tipo=tipo, medido_em__gte=em - timedelta(minutes=2), medido_em__lte=em + timedelta(minutes=2)).exists():
        return {"alertado": False, "repetido": True}
    from .localizacao_service import ultima_posicao_texto

    disparar(loja, pessoa, tipo, ultima_posicao_texto(pessoa), em, recebido_em=agora)
    return {"alertado": True}
