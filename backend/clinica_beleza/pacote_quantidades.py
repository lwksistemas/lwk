"""Quantidades do pacote. Cancelado e falta não consomem o contratado."""

from __future__ import annotations

STATUS_NAO_CONTA = ("CANCELLED", "NO_SHOW")
STATUS_REALIZADO = "COMPLETED"


def disponivel_por_procedimento(contratado: dict[int, int], reservado: dict[int, int]) -> dict[int, int]:
    """Reservado inclui agendamentos ainda não concluídos. Cancelados ficam de fora."""
    return {
        procedimento_id: max(0, int(qtd) - int(reservado.get(procedimento_id, 0)))
        for procedimento_id, qtd in contratado.items()
    }


def validar_reserva(contratado: dict[int, int], reservado: dict[int, int], pedido: dict[int, int]) -> None:
    """Impede passar da quantidade contratada, inclusive com outro atendimento em aberto."""
    livre = disponivel_por_procedimento(contratado, reservado)
    for procedimento_id, quantidade in pedido.items():
        if int(quantidade) < 1:
            raise ValueError("A quantidade da visita precisa ser maior que zero.")
        if int(quantidade) > int(livre.get(procedimento_id, 0)):
            raise ValueError(
                "A quantidade passa do que ainda está disponível neste pacote."
            )


def limitar_cobranca_ao_saldo(valores: list, saldo) -> list:
    """Não cobra acima do que ainda falta do contrato, já descontado o que foi pago."""
    from decimal import Decimal

    restante = Decimal(str(saldo or 0)).quantize(Decimal("0.01"))
    if restante < 0:
        restante = Decimal("0.00")
    ajustados = []
    for bruto in valores:
        parte = Decimal(str(bruto or 0)).quantize(Decimal("0.01"))
        if parte < 0:
            parte = Decimal("0.00")
        if parte > restante:
            parte = restante
        ajustados.append(parte)
        restante -= parte
    return ajustados


def valor_da_visita(liquido, quantidade_total: int, ja_reservado: int, agora: int):
    """Rateio que fecha no líquido da linha. O resto de centavos fica na última parte."""
    from decimal import ROUND_DOWN, Decimal

    total = Decimal(str(liquido or 0)).quantize(Decimal("0.01"))
    quantidade_total = max(1, int(quantidade_total))
    ja_reservado = max(0, int(ja_reservado))
    agora = max(0, int(agora))
    if agora < 1:
        return Decimal("0.00")
    unitario = (total / Decimal(quantidade_total)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    if ja_reservado + agora >= quantidade_total:
        return (total - (unitario * ja_reservado)).quantize(Decimal("0.01"))
    return (unitario * agora).quantize(Decimal("0.01"))
