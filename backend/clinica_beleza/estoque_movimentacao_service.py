"""Service para registrar movimentações de estoque."""
from decimal import Decimal, InvalidOperation

from django.db import transaction

from .models import MovimentacaoEstoque


class EstoqueMovimentacaoError(Exception):
    """Erro de validação na movimentação de estoque."""



def registrar_movimentacao(
    produto,
    tipo: str,
    quantidade_raw,
    motivo: str = "",
    profissional_id=None,
    appointment_id=None,
    destino_saida: str = "",
) -> MovimentacaoEstoque:
    """Registra entrada/saída/ajuste no estoque de um produto.

    Args:
        produto: instância de ProdutoEstoque
        tipo: 'entrada', 'saida' ou 'ajuste'
        quantidade_raw: valor da quantidade (será convertido para Decimal)
        motivo: texto livre (opcional)
        profissional_id: FK opcional
        appointment_id: FK opcional
        destino_saida: procedimento | interno | venda | "" (legado)

    Returns:
        MovimentacaoEstoque criada

    Raises:
        EstoqueMovimentacaoError para validações de negócio

    """
    if tipo not in ("entrada", "saida", "ajuste"):
        raise EstoqueMovimentacaoError("Tipo deve ser: entrada, saida ou ajuste")

    destino = (destino_saida or "").strip()
    if destino and destino not in ("procedimento", "interno", "venda"):
        raise EstoqueMovimentacaoError("Destino da saída inválido.")
    if tipo != "saida":
        destino = ""

    try:
        quantidade = Decimal(str(quantidade_raw))
        if quantidade <= 0:
            raise EstoqueMovimentacaoError("Quantidade deve ser maior que zero")
    except (InvalidOperation, ValueError, TypeError):
        raise EstoqueMovimentacaoError("Quantidade inválida")

    if tipo == "saida" and destino == "interno" and not getattr(produto, "uso_interno", False):
        raise EstoqueMovimentacaoError(
            f"{produto.nome} não está habilitado para uso interno da clínica.",
        )

    if tipo == "entrada":
        produto.quantidade_atual += quantidade
    elif tipo == "saida":
        if produto.quantidade_atual < quantidade:
            raise EstoqueMovimentacaoError(
                f"Estoque insuficiente. Disponível: {produto.quantidade_atual} {produto.unidade_medida}",
            )
        produto.quantidade_atual -= quantidade
    elif tipo == "ajuste":
        produto.quantidade_atual = quantidade

    with transaction.atomic():
        produto.save(update_fields=["quantidade_atual", "updated_at"])

        mov = MovimentacaoEstoque.objects.create(
            produto=produto,
            tipo=tipo,
            quantidade=quantidade,
            motivo=motivo,
            destino_saida=destino,
            profissional_id=profissional_id,
            appointment_id=appointment_id,
        )
        if tipo == "saida":
            from .estoque_lotes import BaixaLoteError, abater_lotes

            try:
                abater_lotes(produto, quantidade)
            except BaixaLoteError as exc:
                raise EstoqueMovimentacaoError(str(exc)) from exc
    return mov
