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
        {
            **dados, "status": "pareado", "token": token, "loja": loja.slug,
            "pessoa": pessoa.nome, "pessoa_id": pessoa.id, "conta": loja.nome,
        },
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
        "pessoa_id": dados.get("pessoa_id"),
        "conta": dados.get("conta", ""),
        "limites": _limites_pareamento(dados),
    }


def _limites_pareamento(dados) -> dict:
    """Limites da pessoa no instante do pareamento. Sem pessoa, o relógio não inventa valor clínico."""
    from .dispositivo_service import contexto_da_loja, limites_da_pessoa
    from .dispositivo_service import loja_saude_por_slug

    loja = loja_saude_por_slug(dados.get("loja") or "")
    pessoa_id = dados.get("pessoa_id")
    if loja is None or not pessoa_id:
        return {}
    with contexto_da_loja(loja):
        pessoa = PessoaMonitorada.objects.filter(id=pessoa_id, ativo=True).first()
        return limites_da_pessoa(pessoa) if pessoa is not None else {}


EVENTOS = {"queda": "queda"}
# Relógio com o relógio adiantado manda "em" um pouco no futuro: até isso aceita (usa o horário do servidor).
TOLERANCIA_FUTURO = timedelta(minutes=10)
_ID_VALIDO = re.compile(r"^[A-Za-z0-9_.:-]{6,64}$")


def registrar_evento(loja, dispositivo: Dispositivo, dados) -> dict:
    """Queda detectada pelo relógio: alerta na hora, sem esperar GPS nem endereço (queda_service).

    dados: {"tipo": "queda", "id": "<uuid do relógio>", "em": iso, "enviado_em": iso, "localizacao": {...}}.
    Reenvio com o mesmo id não repete o alerta; se trouxer "localizacao", manda o complemento.
    Queda atrasada não é descartada: alerta "com atraso" até a janela, depois só histórico.
    """
    from .queda_service import registrar_queda

    if not isinstance(dados, dict) or dados.get("tipo") not in EVENTOS:
        raise ErroPareamento("Evento inválido.")
    agora = timezone.now()
    em = _data(dados.get("em")) or agora
    if em > agora + TOLERANCIA_FUTURO:
        raise ErroPareamento("Horário do evento inválido.")
    em = min(em, agora)
    bruto = _texto(dados.get("id"), 64)
    com_id = bool(bruto and _ID_VALIDO.match(bruto))
    # App antigo (sem id): chave pelo horário; registrar_queda junta eventos a até 2 min.
    chave = bruto if com_id else f"t{int(em.timestamp())}"
    from .estado_relogio import registrar_rede

    # Antes do alerta: o período sem conexão relatado explica o atraso na mensagem.
    registrar_rede(dispositivo.id, dados.get("rota_envio"), dados.get("sem_conexao_desde"), agora)
    return registrar_queda(
        loja, dispositivo.pessoa, dispositivo, chave, em, agora,
        localizacao=dados.get("localizacao"), enviado_em=_data(dados.get("enviado_em")), com_id=com_id,
        simulado=dados.get("simulado") is True, tempos_aparelho=dados,
    )
