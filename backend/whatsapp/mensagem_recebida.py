"""Validações comuns de mensagens recebidas pela Evolution (todos os apps).

A Evolution é só ponte: depois de uma queda ou atualização ela pode entregar
mensagens de dias atrás ou repetir a mesma mensagem. Este módulo extrai o
horário original, o id da mensagem e o id da mensagem citada, e controla
duplicidade. Cada app decide o prazo que faz sentido para a sua ação.

Nada aqui guarda texto de conversa. O controle de duplicidade guarda só
instância + id da mensagem + finalidade no cache, por 72 h.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.utils import timezone

# Horário original: aceita até 5 min no futuro (relógio do celular/servidor).
TOLERANCIA_FUTURO = timedelta(minutes=5)
# Antes disso o messageTimestamp não é confiável (zero, lixo ou milissegundos mal lidos).
HORARIO_MINIMO = datetime(2020, 1, 1, tzinfo=dt_timezone.utc)
DUPLICIDADE_TTL_SEGUNDOS = 72 * 3600


@dataclass(frozen=True)
class MensagemRecebida:
    instancia: str
    msg_id: str
    remote_jid: str
    telefone: str
    original_em: datetime | None
    recebida_em: datetime
    citada_id: str

    @property
    def atraso(self) -> timedelta | None:
        if self.original_em is None:
            return None
        return self.recebida_em - self.original_em

    def atrasada(self, limite: timedelta) -> bool:
        atraso = self.atraso
        return atraso is not None and atraso > limite


def _digitos(valor) -> str:
    return re.sub(r"\D", "", str(valor or "").split("@")[0])


def _epoch(valor) -> int | None:
    """messageTimestamp vem como int, str ou Long {low, high} conforme a versão."""
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, dict):
        low, high = valor.get("low"), valor.get("high") or 0
        if not isinstance(low, int) or not isinstance(high, int):
            return None
        return (high << 32) + (low & 0xFFFFFFFF)
    if isinstance(valor, (int, float)):
        return int(valor)
    if isinstance(valor, str) and valor.strip().isdigit():
        return int(valor.strip())
    return None


def horario_original(data: dict, *, agora: datetime | None = None) -> datetime | None:
    """Horário em que o remetente enviou. None quando ausente ou não confiável."""
    agora = agora or timezone.now()
    segundos = _epoch((data or {}).get("messageTimestamp"))
    if segundos is None or segundos <= 0:
        return None
    if segundos > 10**11:  # veio em milissegundos
        segundos //= 1000
    try:
        quando = datetime.fromtimestamp(segundos, tz=dt_timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    if quando < HORARIO_MINIMO or quando > agora + TOLERANCIA_FUTURO:
        return None
    return quando


def _citada_id(data: dict) -> str:
    """Id da mensagem que o remetente citou ao responder (contextInfo.stanzaId)."""
    ctx = data.get("contextInfo")
    if isinstance(ctx, dict) and isinstance(ctx.get("stanzaId"), str):
        return ctx["stanzaId"].strip()
    msg = data.get("message")
    if isinstance(msg, dict):
        for bloco in msg.values():
            if isinstance(bloco, dict):
                ctx = bloco.get("contextInfo")
                if isinstance(ctx, dict) and isinstance(ctx.get("stanzaId"), str):
                    return ctx["stanzaId"].strip()
    return ""


def telefone_do_remetente(key: dict, data: dict, event: dict | None = None) -> str:
    """Telefone real do remetente.

    Com endereçamento LID o remoteJid é um id interno (…@lid), não o telefone.
    Nesse caso só vale o remoteJidAlt/senderPn; sem eles não dá para identificar.
    """
    remote_jid = str(key.get("remoteJid") or data.get("remoteJid") or "")
    if remote_jid.endswith("@lid"):
        for campo in ("remoteJidAlt", "senderPn"):
            alt = str(key.get(campo) or data.get(campo) or "")
            if alt and not alt.endswith("@lid"):
                return _digitos(alt)
        return ""
    if remote_jid:
        return _digitos(remote_jid)
    sender = str((event or {}).get("sender") or data.get("sender") or "")
    return "" if sender.endswith("@lid") else _digitos(sender)


def extrair(instancia: str, data: dict, event: dict | None = None, *, agora: datetime | None = None) -> MensagemRecebida:
    agora = agora or timezone.now()
    data = data if isinstance(data, dict) else {}
    key = data.get("key") if isinstance(data.get("key"), dict) else {}
    return MensagemRecebida(
        instancia=(instancia or "").strip(),
        msg_id=str(key.get("id") or data.get("id") or "").strip()[:100],
        remote_jid=str(key.get("remoteJid") or data.get("remoteJid") or ""),
        telefone=telefone_do_remetente(key, data, event),
        original_em=horario_original(data, agora=agora),
        recebida_em=agora,
        citada_id=_citada_id(data)[:100],
    )


def primeira_vez(msg: MensagemRecebida, finalidade: str) -> bool:
    """True só na primeira vez que esta mensagem chega para esta finalidade.

    Sem id não há como saber se é repetida: trata como repetida (não age).
    Sem cache disponível também não age (na dúvida, não confirma nada).
    """
    if not msg.msg_id or not msg.instancia:
        return False
    try:
        from django.core.cache import cache

        chave = f"wa:in:{finalidade}:{msg.instancia}:{msg.msg_id}"
        return bool(cache.add(chave, 1, DUPLICIDADE_TTL_SEGUNDOS))
    except Exception:
        return False
