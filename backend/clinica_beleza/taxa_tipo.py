"""Taxa do tipo de agenda. O local não define mais o valor dos agendamentos novos."""
from __future__ import annotations

import unicodedata
from decimal import Decimal

from .procedimentos_catalogo import normalizar_tipo_agenda


def _sem_acento(nome: str) -> str:
    base = "".join(
        char for char in unicodedata.normalize("NFD", nome or "")
        if unicodedata.category(char) != "Mn"
    )
    return normalizar_tipo_agenda(base)


def modo_cobranca_tipo(nome: str) -> str:
    """retorno, contrato ou taxa. Pacote e protocolo seguem o contrato."""
    chave = _sem_acento(nome)
    if chave == "retorno":
        return "retorno"
    if chave in {"pacote", "protocolo"}:
        return "contrato"
    return "taxa"


def nome_eh_avaliacao(nome: str) -> bool:
    return _sem_acento(nome) == "avaliacao"


def valor_unico_dos_locais(valores) -> Decimal | None:
    """Um único preço positivo entre os locais ativos. Preços diferentes não escolhem sozinhos."""
    distintos = set()
    for valor in valores:
        if valor is None:
            continue
        distintos.add(Decimal(str(valor)))
    if len(distintos) != 1:
        return None
    valor = next(iter(distintos))
    if valor <= 0:
        return None
    return valor


def decidir_copia_taxa(nome: str, valor_local, taxa_avaliacao, cobra_junto: bool):
    """O que gravar no tipo quando a migração encontra um preço único. None não altera o tipo."""
    if modo_cobranca_tipo(nome) != "taxa":
        return None
    if valor_local is None:
        return None
    valor = Decimal(str(valor_local))
    if nome_eh_avaliacao(nome) and taxa_avaliacao is not None:
        valor = Decimal(str(taxa_avaliacao))
    return {
        "cobra_taxa": True,
        "valor_taxa": valor,
        "cobra_taxa_com_procedimento": bool(cobra_junto),
    }


def _tipo_consulta(loja_id):
    from .models import NomeAgenda

    if not loja_id:
        return None
    for item in NomeAgenda.objects.filter(loja_id=loja_id, is_active=True):
        if _sem_acento(item.nome) == "consulta":
            return item
    return None


def _snapshot_de_tipo(tipo) -> dict | None:
    if tipo is None or tipo.cobra_taxa is None:
        return None
    if not tipo.cobra_taxa:
        return {"valor": Decimal("0"), "cobra_junto": False}
    junto = tipo.cobra_taxa_com_procedimento
    return {
        "valor": Decimal(str(tipo.valor_taxa or 0)),
        "cobra_junto": True if junto is None else bool(junto),
    }


def resolver_snapshot_agendamento(appointment) -> dict | None:
    """None mantém a regra antiga do local. Pacote e protocolo não geram taxa."""
    if getattr(appointment, "protocolo_contrato_id", None):
        return {"valor": Decimal("0"), "cobra_junto": False}
    nome = getattr(appointment, "nome_agenda", None)
    if nome is None:
        return None
    modo = modo_cobranca_tipo(getattr(nome, "nome", "") or "")
    if modo == "contrato":
        return {"valor": Decimal("0"), "cobra_junto": False}
    if modo == "retorno":
        return _snapshot_de_tipo(_tipo_consulta(getattr(appointment, "loja_id", None)))
    return _snapshot_de_tipo(nome)


def aplicar_snapshot_taxa_no_agendamento(appointment) -> None:
    """Grava a taxa do tipo na criação. Agendamento antigo, sem a marca, não entra aqui."""
    if getattr(appointment, "taxa_tipo_aplicada", False):
        return
    snap = resolver_snapshot_agendamento(appointment)
    if snap is None:
        return
    appointment.taxa_tipo_aplicada = True
    appointment.valor_taxa_tipo = snap["valor"]
    appointment.cobra_taxa_junto = snap["cobra_junto"]
    appointment.save(update_fields=["taxa_tipo_aplicada", "valor_taxa_tipo", "cobra_taxa_junto", "updated_at"])


def taxa_snapshot_efetiva(appointment) -> Decimal:
    """Taxa já marcada no agendamento. Procedimento e retorno gratuito podem zerá-la."""
    if not getattr(appointment, "taxa_tipo_aplicada", False):
        return Decimal("0")
    valor = Decimal(str(getattr(appointment, "valor_taxa_tipo", 0) or 0))
    if valor <= 0:
        return Decimal("0")
    if getattr(appointment, "cobra_taxa_junto", None) is False:
        from .consulta_service.valores import _tem_procedimento_alem_da_consulta

        if _tem_procedimento_alem_da_consulta(appointment):
            return Decimal("0")
    return valor
