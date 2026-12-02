MSG_CONSULTA_CONCLUIDA_NAO_EXCLUI = "Consultas concluídas não podem ser excluídas."
MSG_CONSULTA_COM_MOVIMENTACAO_FINANCEIRA = (
    "Atendimento com movimentação financeira não pode ser excluído. "
    "Utilize o cancelamento e o tratamento financeiro para preservar o histórico."
)
MSG_PACIENTE_CONSULTA_EM_ANDAMENTO = (
    "Este paciente já possui uma consulta em andamento. Finalize-a antes de iniciar outra."
)
MSG_PROFISSIONAL_OBRIGATORIO = "Selecione o profissional."
MSG_PROFISSIONAL_LOCAL_EM_ANDAMENTO = (
    "Este profissional já está em atendimento neste local. "
    "Finalize essa consulta ou inicie em outro local de atendimento."
)
MSG_AGENDAMENTO_OUTRO_DIA = (
    "Só é possível {acao} no dia do horário agendado ({data}). "
    "Use o horário de hoje na agenda ou remarque para o dia certo."
)


def consulta_esta_concluida(consulta) -> bool:
    """True se a consulta já foi finalizada (status, data_fim ou agenda concluída)."""
    if consulta.status == "COMPLETED":
        return True
    if consulta.data_fim:
        return True
    appointment = getattr(consulta, "appointment", None)
    return bool(appointment and getattr(appointment, "status", None) == "COMPLETED")


def _payment_da_consulta(consulta):
    appointment = getattr(consulta, "appointment", None)
    if not appointment:
        return None
    prefetched = getattr(appointment, "_prefetched_objects_cache", {}).get("payment_set")
    if prefetched is not None:
        return prefetched[0] if prefetched else None
    try:
        return appointment.payment_set.order_by("-id").first()
    except Exception:
        return None


def consulta_tem_movimentacao_financeira(consulta) -> bool:
    """True se há valor recebido, pagamento parcial/quitado ou lançamento a prazo."""
    payment = _payment_da_consulta(consulta)
    if payment is None:
        return False
    status = getattr(payment, "status", None)
    if status in ("PAID", "PARTIAL"):
        return True
    if getattr(payment, "payment_method", None) == "PRAZO" and status not in ("CANCELLED", "DRAFT"):
        return True
    try:
        pago = float(payment.valor_pago_parcelas or 0)
    except Exception:
        pago = float(getattr(payment, "amount", 0) or 0)
    if pago > 0.009:
        return True
    try:
        if payment.parcelas.filter(status="PAID").exists():
            return True
    except Exception:
        pass
    return False


def motivo_bloqueio_exclusao_consulta(consulta) -> str | None:
    if consulta_esta_concluida(consulta):
        return MSG_CONSULTA_CONCLUIDA_NAO_EXCLUI
    if consulta_tem_movimentacao_financeira(consulta):
        return MSG_CONSULTA_COM_MOVIMENTACAO_FINANCEIRA
    return None
