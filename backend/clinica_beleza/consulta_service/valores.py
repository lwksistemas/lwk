from decimal import Decimal, InvalidOperation

from core.decimal_utils import to_decimal


def _decimal_ou_none(valor) -> Decimal | None:
    """Decimal finito, ou None quando o valor não é numérico (ex.: mock)."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float, Decimal, str)):
        return None
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not numero.is_finite():
        return None
    return numero


def _fmt_reais(valor: Decimal) -> str:
    quantizado = Decimal(valor).quantize(Decimal("0.01"))
    texto = f"{quantizado:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def mensagem_pagamento_acima_do_teto(valor_proc, taxa, ja_pago, soma) -> str | None:
    """Recusa pagamento maior que o procedimento (mais a taxa, quando houver)."""
    proc = _decimal_ou_none(valor_proc)
    if proc is None or proc <= 0:
        return None
    taxa_dec = _decimal_ou_none(taxa) or Decimal(0)
    if taxa_dec < 0:
        taxa_dec = Decimal(0)
    ja = _decimal_ou_none(ja_pago) or Decimal(0)
    pago = _decimal_ou_none(soma) or Decimal(0)
    teto = proc + taxa_dec
    acumulado = ja + pago
    if acumulado <= teto + Decimal("0.01"):
        return None
    if taxa_dec > Decimal("0.01"):
        return (
            f"O pagamento ({_fmt_reais(acumulado)}) não pode ser maior que o valor do atendimento ({_fmt_reais(teto)})."
        )
    return (
        f"O pagamento ({_fmt_reais(acumulado)}) não pode ser maior que o valor do procedimento ({_fmt_reais(proc)})."
    )


def _rejeitar_valor_acima_do_cadastro(linhas, appointment, valor: Decimal) -> None:
    """O atendimento pode baixar o preço; não pode passar do cadastro."""
    precos: list[Decimal] = []
    if linhas:
        for ap in linhas:
            preco = _decimal_ou_none(getattr(getattr(ap, "procedure", None), "preco", None))
            if preco is None:
                return
            precos.append(preco)
    else:
        preco = _decimal_ou_none(getattr(getattr(appointment, "procedure", None), "preco", None))
        if preco is None:
            return
        precos.append(preco)
    catalogo = sum(precos, Decimal(0))
    if catalogo <= 0 or valor <= catalogo + Decimal("0.01"):
        return
    raise ValueError(
        f"O valor do procedimento não pode ser maior que o cadastrado ({_fmt_reais(catalogo)}).",
    )


def aplicar_valor_procedimentos_atendimento(appointment, novo_valor) -> Decimal:
    """Atualiza o valor dos procedimentos do atendimento (override em AppointmentProcedure)."""
    valor = to_decimal(novo_valor, "valor_procedimentos")
    if valor is None:
        raise ValueError("Valor do procedimento inválido.")
    if valor < 0:
        raise ValueError("Valor do procedimento não pode ser negativo.")

    linhas = list(
        appointment.appointment_procedures.select_related("procedure").order_by("ordem", "id"),
    )
    _rejeitar_valor_acima_do_cadastro(linhas, appointment, valor)
    if not linhas:
        if not getattr(appointment, "procedure_id", None):
            raise ValueError("Não há procedimento neste atendimento para alterar o valor.")
        from clinica_beleza.models import AppointmentProcedure

        AppointmentProcedure.objects.create(
            appointment=appointment,
            procedure_id=appointment.procedure_id,
            valor=valor,
            ordem=0,
            loja_id=appointment.loja_id,
        )
    elif len(linhas) == 1:
        linhas[0].valor = valor
        linhas[0].save(update_fields=["valor"])
    else:
        atuais = [Decimal(str(ap.get_valor() or 0)) for ap in linhas]
        soma = sum(atuais)
        restante = valor
        total_linhas = len(linhas)
        for i, ap in enumerate(linhas):
            if i == total_linhas - 1:
                ap.valor = restante
            elif soma <= 0:
                ap.valor = valor if i == 0 else Decimal("0")
                if i == 0:
                    restante = Decimal("0")
            else:
                parte = (atuais[i] / soma * valor).quantize(Decimal("0.01"))
                ap.valor = parte
                restante -= parte
            ap.save(update_fields=["valor"])

    appointment._valor_total_cache = None
    return valor


def _consulta_defaults_from_appointment(appointment, **extra):
    """Campos comuns ao criar Consulta a partir de um Appointment."""
    from clinica_beleza import consulta_service

    from ..retorno_service import valor_consulta_com_retorno

    if getattr(appointment, "protocolo_contrato_id", None):
        valor_ajustado = Decimal(0)
        retorno_gratuito = False
        retorno_tipo = ""
        protocol_id = appointment.protocolo_contrato.protocol_id
    else:
        valor_base = consulta_service._valor_consulta(appointment)
        valor_ajustado, retorno = valor_consulta_com_retorno(appointment, valor_base)
        retorno_gratuito = retorno.elegivel
        retorno_tipo = retorno.tipo or ""
        protocol_id = None
        if not retorno_gratuito and not _cobrar_taxa_com_procedimento_no_atendimento(appointment):
            valor_ajustado = Decimal(0)
    defaults = {
        "patient_id": appointment.patient_id,
        "professional_id": appointment.professional_id,
        "procedure_id": appointment.procedure_id,
        "valor_consulta": valor_ajustado,
        "retorno_gratuito": retorno_gratuito,
        "retorno_tipo": retorno_tipo,
        "protocol_id": protocol_id,
        "convenio_id": appointment.convenio_id,
        "loja_id": appointment.loja_id,
    }
    if getattr(appointment, "local_atendimento_id", None):
        defaults["local_atendimento_id"] = appointment.local_atendimento_id
    defaults.update(extra)
    return defaults


def _taxa_configurada_da_loja(loja_id):
    from ..retorno_service import taxa_avaliacao_configurada

    return taxa_avaliacao_configurada(loja_id)


def _taxa_do_atendimento(local, nome_agenda, loja_id):
    from ..retorno_service import resolver_taxa_atendimento

    return resolver_taxa_atendimento(local, nome_agenda, _taxa_configurada_da_loja(loja_id))


def _valor_consulta(appointment, consulta=None):
    """Valor padrão da taxa de consulta ao criar registro (procedimentos têm valores à parte)."""
    local = None
    if consulta is not None:
        local = getattr(consulta, "local_atendimento", None)
    if local is None:
        local = getattr(appointment, "local_atendimento", None)
    nome = getattr(appointment, "nome_agenda", None)
    loja_id = getattr(consulta, "loja_id", None) if consulta is not None else None
    loja_id = loja_id or getattr(appointment, "loja_id", None)
    taxa = _taxa_do_atendimento(local, nome, loja_id)
    from ..retorno_service import nome_agenda_eh_avaliacao

    nome_txt = getattr(nome, "nome", "") if nome is not None else ""
    if taxa > 0 or (nome_agenda_eh_avaliacao(nome_txt) and _taxa_configurada_da_loja(loja_id) is not None):
        return taxa
    if local is not None:
        return Decimal(str(local.valor_consulta or 0))
    if appointment.appointment_procedures.exists():
        return Decimal(0)
    try:
        return appointment.procedure.preco or Decimal(0)
    except Exception:
        return Decimal(0)


def _consulta_de_protocolo(consulta) -> bool:
    appointment = getattr(consulta, "appointment", None)
    return bool(appointment and getattr(appointment, "protocolo_contrato_id", None))


_NOMES_SO_CONSULTA = frozenset({"consulta", "taxa de consulta"})


def _tem_procedimento_alem_da_consulta(appointment) -> bool:
    """Procedimento real no atendimento. Linha só de consulta não conta."""
    if appointment is None:
        return False
    try:
        linhas = appointment.appointment_procedures.all()
    except Exception:
        return False
    for linha in linhas:
        proc = getattr(linha, "procedure", None)
        nome = (getattr(proc, "nome", None) or "").strip().casefold()
        if not nome:
            valor = getattr(linha, "valor", None)
            if valor is not None and Decimal(str(valor or 0)) > 0:
                return True
            continue
        if nome not in _NOMES_SO_CONSULTA:
            return True
    return False


def _cobrar_taxa_com_procedimento_no_atendimento(appointment) -> bool:
    """False só quando a clínica desligou a taxa e há procedimento no atendimento."""
    from ..retorno_service import cobrar_taxa_com_procedimento

    if appointment is None:
        return True
    if cobrar_taxa_com_procedimento(getattr(appointment, "loja_id", None)):
        return True
    return not _tem_procedimento_alem_da_consulta(appointment)


def _garantir_valor_consulta_consulta(consulta) -> None:
    """Persiste taxa de consulta a partir do local quando ainda está zerada."""
    if _consulta_de_protocolo(consulta) or getattr(consulta, "retorno_gratuito", False):
        return
    if not _cobrar_taxa_com_procedimento_no_atendimento(getattr(consulta, "appointment", None)):
        return
    if Decimal(str(consulta.valor_consulta or 0)) > 0:
        return
    appointment = getattr(consulta, "appointment", None)
    local = getattr(consulta, "local_atendimento", None) or getattr(appointment, "local_atendimento", None)
    taxa = _taxa_do_atendimento(
        local,
        getattr(appointment, "nome_agenda", None),
        getattr(consulta, "loja_id", None) or getattr(appointment, "loja_id", None),
    )
    if taxa <= 0:
        return
    consulta.valor_consulta = taxa
    consulta.save(update_fields=["valor_consulta", "updated_at"])


def _aplicar_local_na_consulta(consulta, local_atendimento_id=None) -> None:
    """Associa local de atendimento à consulta antes do lançamento financeiro."""
    if not local_atendimento_id or consulta.local_atendimento_id:
        return
    from ..models import LocalAtendimento

    try:
        local = LocalAtendimento.objects.get(pk=local_atendimento_id, is_active=True)
    except LocalAtendimento.DoesNotExist:
        raise ValueError("Local de atendimento inválido.")

    consulta.local_atendimento = local
    campos = ["local_atendimento", "updated_at"]
    sem_taxa = Decimal(str(consulta.valor_consulta or 0)) <= 0
    if (
        sem_taxa
        and not _consulta_de_protocolo(consulta)
        and _cobrar_taxa_com_procedimento_no_atendimento(getattr(consulta, "appointment", None))
    ):
        consulta.valor_consulta = _taxa_do_atendimento(
            local,
            getattr(getattr(consulta, "appointment", None), "nome_agenda", None),
            getattr(consulta, "loja_id", None),
        )
        campos.append("valor_consulta")
    consulta.save(update_fields=campos)


def _valor_pagamento_padrao(appointment, consulta):
    """Total do pagamento = taxa de consulta + soma dos procedimentos vinculados."""
    vc = Decimal(str(consulta.valor_consulta or 0))
    return vc + appointment.valor_total
