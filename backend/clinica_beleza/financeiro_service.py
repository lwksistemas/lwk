"""Regras do financeiro da clínica — listagem, resumo, parcelas e exclusão."""
from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db.models import Case, DecimalField, Exists, F, OuterRef, Prefetch, Q, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce, Greatest
from django.utils.timezone import now

from .dashboard_service import data_hoje_clinica
from .models import CategoriaDespesa, ConsultaEvolucao, Despesa, Payment
from .models.financeiro import CATEGORIAS_DESPESA_PADRAO, PaymentParcela

_DEC = DecimalField(max_digits=14, decimal_places=2)
METODO_DESPESA = "DESPESA"
logger = logging.getLogger(__name__)


def payments_visiveis_financeiro(qs=None):
    """Financeiro só mostra lançamentos de consultas finalizadas.
    Rascunhos (DRAFT) do Receber ficam só na consulta até Finalizar.
    Agendamento cancelado não entra na lista nem em A receber.
    """
    if qs is None:
        qs = Payment.objects.all()
    return (
        qs.exclude(status="DRAFT")
        .exclude(appointment__status="CANCELLED")
        .filter(
            Q(appointment__consulta__status="COMPLETED") | Q(appointment__consulta__isnull=True),
        )
    )


def somar_contas_a_receber(qs=None) -> float:
    """Soma saldo_devedor de PENDING/PARTIAL em 1 query (sem N+1 por parcela)."""
    base = payments_visiveis_financeiro(qs).filter(status__in=("PENDING", "PARTIAL"))
    pago_sub = (
        PaymentParcela.objects.filter(payment_id=OuterRef("pk"), status="PAID")
        .values("payment_id")
        .annotate(s=Sum("valor"))
        .values("s")[:1]
    )
    agregado = (
        base.annotate(
            _pago_parc=Subquery(pago_sub, output_field=_DEC),
            _total=Coalesce(F("valor_total"), F("amount"), Value(0), output_field=_DEC),
        )
        .annotate(
            _pago=Case(
                When(_pago_parc__isnull=False, then=F("_pago_parc")),
                When(
                    status__in=("PARTIAL", "PAID", "DRAFT"),
                    then=Coalesce(F("amount"), Value(0), output_field=_DEC),
                ),
                default=Value(0),
                output_field=_DEC,
            ),
        )
        .annotate(_saldo=Greatest(F("_total") - F("_pago"), Value(0), output_field=_DEC))
        .aggregate(t=Sum("_saldo"))
    )
    return float(agregado["t"] or 0)


def _nome_procedimento_payment(payment) -> str:
    appt = getattr(payment, "appointment", None)
    if not appt:
        return ""
    prefetched = getattr(appt, "_prefetched_objects_cache", {}).get("appointment_procedures")
    if prefetched is not None:
        nomes = [
            ap.procedure.nome
            for ap in prefetched
            if getattr(getattr(ap, "procedure", None), "nome", None)
        ]
        if nomes:
            return " · ".join(nomes)
    procedure = getattr(appt, "procedure", None)
    return getattr(procedure, "nome", "") or ""


def somar_a_receber_periodo(
    first_day: date,
    last_day: date,
    *,
    payment_method: str | None = None,
    excluir_metodo: str | None = None,
) -> float:
    """Soma o saldo em aberto dos atendimentos do mês. Com método, só essa forma."""
    base = payments_visiveis_financeiro().filter(
        status__in=("PENDING", "PARTIAL"),
        appointment__date__date__gte=first_day,
        appointment__date__date__lte=last_day,
    )
    if payment_method:
        base = base.filter(payment_method=payment_method)
    if excluir_metodo:
        base = base.exclude(payment_method=excluir_metodo)
    agregado = _anotar_saldo_em_aberto(base).aggregate(t=Sum("_saldo"))
    return float(agregado["t"] or 0)


def somar_desconto_periodo(first_day: date, last_day: date) -> float:
    """Desconto comercial dos atendimentos do mês."""
    total = payments_visiveis_financeiro(
        Payment.objects.filter(
            appointment__date__date__gte=first_day,
            appointment__date__date__lte=last_day,
            desconto__gt=0,
        ),
    ).exclude(status="CANCELLED").aggregate(t=Sum("desconto"))["t"]
    return float(total or 0)


def _anotar_saldo_em_aberto(base):
    """Anota _saldo (valor total - pago) nos payments PENDING/PARTIAL da base."""
    pago_sub = (
        PaymentParcela.objects.filter(payment_id=OuterRef("pk"), status="PAID")
        .values("payment_id")
        .annotate(s=Sum("valor"))
        .values("s")[:1]
    )
    return (
        base.annotate(
            _pago_parc=Subquery(pago_sub, output_field=_DEC),
            _total=Coalesce(F("valor_total"), F("amount"), Value(0), output_field=_DEC),
        )
        .annotate(
            _pago=Case(
                When(_pago_parc__isnull=False, then=F("_pago_parc")),
                When(
                    status__in=("PARTIAL", "PAID", "DRAFT"),
                    then=Coalesce(F("amount"), Value(0), output_field=_DEC),
                ),
                default=Value(0),
                output_field=_DEC,
            ),
        )
        .annotate(_saldo=Greatest(F("_total") - F("_pago"), Value(0), output_field=_DEC))
    )


def queryset_inadimplentes(qs=None, *, hoje: date | None = None):
    """Payments a prazo vencidos e com saldo em aberto (inadimplência).

    Vencido = status PENDING/PARTIAL, data_vencimento < hoje e _saldo > 0.
    """
    hoje = hoje or now().date()
    base = payments_visiveis_financeiro(qs).filter(
        status__in=("PENDING", "PARTIAL"),
        data_vencimento__isnull=False,
        data_vencimento__lt=hoje,
    )
    return _anotar_saldo_em_aberto(base).filter(_saldo__gt=Decimal("0.01"))


def somar_inadimplencia(qs=None, *, hoje: date | None = None) -> float:
    """Soma o saldo em aberto de todos os pagamentos vencidos (1 query)."""
    agregado = queryset_inadimplentes(qs, hoje=hoje).aggregate(t=Sum("_saldo"))
    return float(agregado["t"] or 0)


def contar_inadimplentes(qs=None, *, hoje: date | None = None) -> int:
    """Quantidade de pagamentos vencidos em aberto."""
    return queryset_inadimplentes(qs, hoje=hoje).count()


def pagamento_vencido_do_paciente(patient_id: int, *, hoje: date | None = None):
    """Retorna o pagamento vencido mais antigo do paciente, ou None."""
    if not patient_id:
        return None
    return (
        queryset_inadimplentes(hoje=hoje)
        .filter(appointment__patient_id=patient_id)
        .order_by("data_vencimento")
        .first()
    )


def mensagem_bloqueio_inadimplencia(patient_id: int, *, hoje: date | None = None) -> str | None:
    """Mensagem de bloqueio se o paciente está inadimplente; None caso contrário."""
    pgto = pagamento_vencido_do_paciente(patient_id, hoje=hoje)
    if pgto is None:
        return None
    venc = pgto.data_vencimento
    venc_txt = venc.strftime("%d/%m/%Y") if venc else "—"
    return (
        f"Paciente com pagamento em atraso desde {venc_txt}. "
        f"Regularize no Financeiro antes de agendar ou abrir uma nova consulta."
    )


def recusar_paciente_inadimplente(patient, *, request=None, bypass=False) -> str | None:
    """Mensagem se o paciente está em atraso. None quando pode seguir.

    Admin autenticado no request, ou bypass explícito, libera.
    """
    if bypass:
        return None
    if request is not None:
        from .permissions import is_clinica_admin

        if is_clinica_admin(request):
            return None
    patient_id = getattr(patient, "id", None) or patient
    if not patient_id:
        return None
    return mensagem_bloqueio_inadimplencia(patient_id)


def garantir_categorias_despesa_padrao(loja_id: int) -> None:
    if CategoriaDespesa.objects.exists():
        return
    for nome in CATEGORIAS_DESPESA_PADRAO:
        CategoriaDespesa.objects.create(loja_id=loja_id, nome=nome)


def alinhar_pendentes_com_parcela() -> None:
    """PENDING com entrada já registrada vira PARTIAL (status da lista do Financeiro)."""
    tem_pago = Exists(
        PaymentParcela.objects.filter(payment_id=OuterRef("pk"), status="PAID"),
    )
    payments_visiveis_financeiro(Payment.objects.all()).filter(status="PENDING").filter(tem_pago).update(
        status="PARTIAL",
    )


def _texto_filtro(valor) -> str:
    return str(valor or "").strip()


def data_periodo(valor) -> date | None:
    texto = str(valor or "")[:10]
    if len(texto) != 10:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def filtrar_periodo_pagamento(qs, inicio, fim):
    """Recebimento, vencimento ou atendimento dentro do intervalo."""
    começo = data_periodo(inicio)
    término = data_periodo(fim)
    if começo is None and término is None:
        return qs
    partes = []
    for campo_de, campo_ate in (
        ("payment_date__date__gte", "payment_date__date__lte"),
        ("appointment__date__date__gte", "appointment__date__date__lte"),
        ("data_vencimento__gte", "data_vencimento__lte"),
        ("created_at__date__gte", "created_at__date__lte"),
    ):
        parte = Q()
        if começo is not None:
            parte &= Q(**{campo_de: começo})
        if término is not None:
            parte &= Q(**{campo_ate: término})
        partes.append(parte)
    filtro = partes[0]
    for parte in partes[1:]:
        filtro |= parte
    return qs.filter(filtro)


def filtrar_periodo_despesa(qs, inicio, fim):
    começo = data_periodo(inicio)
    término = data_periodo(fim)
    if começo is None and término is None:
        return qs
    vencimento = Q()
    pagamento = Q()
    if começo is not None:
        vencimento &= Q(data_vencimento__gte=começo)
        pagamento &= Q(data_pagamento__gte=começo)
    if término is not None:
        vencimento &= Q(data_vencimento__lte=término)
        pagamento &= Q(data_pagamento__lte=término)
    return qs.filter(vencimento | pagamento)


def operadores_do_caixa() -> list[str]:
    """Nomes escolhidos ao abrir o caixa, nas vendas e nos recebimentos do PDV."""
    from .models import VendaBalcao

    nomes = {
        _texto_filtro(nome)
        for nome in Payment.objects.exclude(operador_nome="").values_list("operador_nome", flat=True).distinct()
    }
    nomes.update(
        _texto_filtro(nome)
        for nome in VendaBalcao.objects.exclude(operador_nome="").values_list("operador_nome", flat=True).distinct()
    )
    nomes.discard("")
    return sorted(nomes, key=str.casefold)


def _filtrar_receitas(qs, *, operador=None, forma=None, cliente=None, tipo=None, item=None, patient_id=None):
    """Recorta a lista para achar o que ainda falta baixar."""
    operador_nome = _texto_filtro(operador)
    if operador_nome:
        qs = qs.filter(
            Q(operador_nome__iexact=operador_nome) | Q(venda_balcao__operador_nome__iexact=operador_nome),
        )
    forma_nome = _texto_filtro(forma).upper()
    if forma_nome:
        qs = qs.filter(
            Q(payment_method=forma_nome) | Q(parcelas__payment_method=forma_nome, parcelas__status="PAID"),
        )
    cliente_nome = _texto_filtro(cliente)
    if cliente_nome:
        qs = qs.filter(
            Q(appointment__patient__nome__icontains=cliente_nome)
            | Q(venda_balcao__nome_cliente__icontains=cliente_nome)
            | Q(venda_balcao__paciente__nome__icontains=cliente_nome),
        )
    if patient_id not in (None, ""):
        try:
            pid = int(patient_id)
        except (TypeError, ValueError):
            pid = None
        if pid:
            qs = qs.filter(
                Q(appointment__patient_id=pid) | Q(venda_balcao__paciente_id=pid),
            )
    tipo_nome = _texto_filtro(tipo).casefold()
    if tipo_nome == "produto":
        qs = qs.filter(Q(venda_balcao__isnull=False) | Q(valor_produtos__gt=0))
    elif tipo_nome == "procedimento":
        qs = qs.filter(appointment__isnull=False).filter(Q(venda_balcao__isnull=True))
    item_nome = _texto_filtro(item)
    if item_nome:
        qs = qs.filter(
            Q(appointment__procedure__nome__icontains=item_nome)
            | Q(appointment__appointment_procedures__procedure__nome__icontains=item_nome)
            | Q(appointment__retorno_procedure__nome__icontains=item_nome)
            | Q(venda_balcao__itens__produto__nome__icontains=item_nome)
            | Q(appointment__consulta__produtos_estoque__produto__nome__icontains=item_nome),
        )
    if (
        operador_nome
        or forma_nome
        or cliente_nome
        or patient_id not in (None, "")
        or tipo_nome in ("produto", "procedimento")
        or item_nome
    ):
        qs = qs.distinct()
    return qs


def queryset_payments_do_paciente(patient_id):
    """Payments do paciente: atendimento ou venda de balcão vinculada."""
    try:
        pid = int(patient_id)
    except (TypeError, ValueError):
        return payments_visiveis_financeiro(Payment.objects.none())
    return payments_visiveis_financeiro(
        Payment.objects.filter(
            Q(appointment__patient_id=pid) | Q(venda_balcao__paciente_id=pid),
        ),
    )


def queryset_payments_listagem(
    *,
    status=None,
    date_filter=None,
    professional_id=None,
    operador=None,
    forma=None,
    cliente=None,
    tipo=None,
    item=None,
    inicio=None,
    fim=None,
    patient_id=None,
):
    qs = payments_visiveis_financeiro(
        Payment.objects.select_related(
            "appointment", "appointment__patient",
            "appointment__professional", "appointment__procedure",
            "appointment__retorno_procedure",
            # consulta usada para exibir "Isento" (retorno gratuito) sem N+1.
            "appointment__consulta",
            "venda_balcao",
            "venda_balcao__paciente",
        ).prefetch_related(
            "appointment__appointment_procedures__procedure",
            "parcelas",
            Prefetch(
                "appointment__consulta__evolucoes",
                queryset=ConsultaEvolucao.objects.order_by("-created_at"),
                to_attr="evolucoes_recentes",
            ),
        ),
    ).order_by("-appointment__date", "-id")
    # Lista só movimento de dinheiro. Pago com valor fica. Retorno ou consulta a R$ 0,00 não entra.
    qs = qs.filter(
        Q(valor_total__gt=0) | Q(valor_total__isnull=True, amount__gt=0),
    )
    if status:
        qs = qs.filter(status=status)
    if date_filter:
        qs = qs.filter(payment_date__date=date_filter)
    qs = filtrar_periodo_pagamento(qs, inicio, fim)
    if professional_id:
        qs = qs.filter(appointment__professional_id=professional_id)
    return _filtrar_receitas(
        qs,
        operador=operador,
        forma=forma,
        cliente=cliente,
        tipo=tipo,
        item=item,
        patient_id=patient_id,
    )


def _somar_recebido_payments(qs) -> float:
    """Soma o valor já pago (parcelas PAID ou amount) dos lançamentos não cancelados."""
    base = qs.exclude(status="CANCELLED")
    pago_sub = (
        PaymentParcela.objects.filter(payment_id=OuterRef("pk"), status="PAID")
        .values("payment_id")
        .annotate(s=Sum("valor"))
        .values("s")[:1]
    )
    agregado = (
        base.annotate(
            _pago_parc=Subquery(pago_sub, output_field=_DEC),
        )
        .annotate(
            _pago=Case(
                When(_pago_parc__isnull=False, then=F("_pago_parc")),
                When(
                    status__in=("PARTIAL", "PAID", "DRAFT"),
                    then=Coalesce(F("amount"), Value(0), output_field=_DEC),
                ),
                default=Value(0),
                output_field=_DEC,
            ),
        )
        .aggregate(t=Sum("_pago"))
    )
    return float(agregado["t"] or 0)


def montar_resumo_financeiro_paciente(patient_id, *, hoje: date | None = None) -> dict:
    """Totais do paciente para a aba Financeiro do prontuário (só leitura)."""
    from .procedimento_anterior_service import somar_recebido_e_saldo_anteriores_paciente

    hoje = hoje or data_hoje_clinica()
    qs = queryset_payments_do_paciente(patient_id)
    total_recebido = _somar_recebido_payments(qs)
    em_aberto = somar_contas_a_receber(qs)
    vencido = somar_inadimplencia(qs, hoje=hoje)
    ant_recebido, ant_aberto = somar_recebido_e_saldo_anteriores_paciente(patient_id)
    total_recebido += ant_recebido
    em_aberto_total = em_aberto + ant_aberto
    pgto = pagamento_vencido_do_paciente(patient_id, hoje=hoje)
    return {
        "total_recebido": round(total_recebido, 2),
        "em_aberto": round(em_aberto_total, 2),
        "vencido": round(vencido, 2),
        "procedimentos_anteriores_aberto": round(ant_aberto, 2),
        "inadimplente": pgto is not None,
        "inadimplencia_mensagem": mensagem_bloqueio_inadimplencia(patient_id, hoje=hoje),
        "contratos": listar_contratos_financeiros_paciente(patient_id),
    }


def listar_contratos_financeiros_paciente(patient_id) -> list[dict]:
    """Pacotes/protocolos do paciente com recebido e saldo derivados das sessões."""
    from .models import ProtocoloContrato

    try:
        pid = int(patient_id)
    except (TypeError, ValueError):
        return []
    contratos = (
        ProtocoloContrato.objects.filter(patient_id=pid)
        .select_related("protocol")
        .prefetch_related("agendamentos")
        .order_by("-created_at")
    )
    resultado = []
    for contrato in contratos:
        vivos = [
            item for item in contrato.agendamentos.all()
            if item.status not in ("CANCELLED", "NO_SHOW")
        ]
        appt_ids = [item.id for item in vivos]
        payments = list(
            payments_visiveis_financeiro(
                Payment.objects.filter(appointment_id__in=appt_ids),
            ).prefetch_related("parcelas"),
        ) if appt_ids else []
        recebido = Decimal("0.00")
        saldo = Decimal("0.00")
        for payment in payments:
            try:
                recebido += Decimal(str(payment.valor_pago_parcelas or 0))
            except Exception:
                recebido += Decimal(str(payment.amount or 0))
            try:
                saldo += Decimal(str(payment.saldo_devedor or 0))
            except Exception:
                pass
        nome = (contrato.nome or "").strip()
        if not nome and contrato.protocol_id:
            nome = getattr(contrato.protocol, "nome", "") or "Protocolo"
        if not nome:
            nome = "Protocolo personalizado"
        resultado.append({
            "id": contrato.id,
            "nome": nome,
            "personalizado": contrato.protocol_id is None,
            "forma_cobranca": contrato.forma_cobranca or "",
            "sessoes": contrato.sessoes,
            "sessoes_agenda": len(vivos),
            "valor_total": str(contrato.valor_total),
            "valor_recebido": str(recebido.quantize(Decimal("0.01"))),
            "saldo": str(max(Decimal("0.00"), saldo).quantize(Decimal("0.01"))),
            "data_inicio": contrato.data_inicio.isoformat() if contrato.data_inicio else None,
        })
    return resultado


def decimal_ou_none(raw):
    try:
        return Decimal(str(raw or "0"))
    except (InvalidOperation, TypeError, ValueError):
        return None


def erro_status_para_parcela(payment) -> str | None:
    if payment.status == "CANCELLED":
        return "Pagamento cancelado."
    if payment.status == "PAID":
        return "Pagamento já está quitado."
    if payment.status == "DRAFT":
        saldo = decimal_ou_none(payment.saldo_devedor) or Decimal(0)
        if saldo <= 0:
            return "Pagamento já quitado na consulta. Corrija pelo Receber ou finalize."
    return None


def erro_consulta_para_parcela(payment) -> str | None:
    consulta = getattr(getattr(payment, "appointment", None), "consulta", None)
    if consulta is not None and consulta.status != "COMPLETED":
        return (
            "Pagamento do dia da consulta é pelo Receber. "
            "Complemento em outro dia só no Financeiro após finalizar a consulta."
        )
    if consulta is None:
        return (
            "Não é possível registrar parcela neste pagamento. "
            "Finalize a consulta ou use o Receber."
        )
    return None


def aplicar_desconto_payment(payment, desconto_raw):
    desconto = decimal_ou_none(desconto_raw) or Decimal(0)
    if desconto <= 0:
        return Decimal(0)
    novo_total = max(Decimal(0), payment.valor_total_efetivo - desconto)
    payment.valor_total = novo_total
    atual = Decimal(str(payment.desconto or 0))
    payment.desconto = atual + desconto
    notas_desc = f"Desconto: R$ {desconto:.2f}"
    payment.notes = f"{payment.notes or ''}\n{notas_desc}".strip() if payment.notes else notas_desc
    payment.save(update_fields=["valor_total", "notes", "desconto", "updated_at"])
    return desconto


def criar_parcela_e_atualizar_payment(payment, valor, dados):
    parcela = None
    if valor > 0:
        from clinica_beleza.consulta_service.valores import mensagem_pagamento_acima_do_teto

        acima = mensagem_pagamento_acima_do_teto(
            payment.valor_total_efetivo,
            0,
            payment.valor_pago_parcelas,
            valor,
        )
        if acima:
            raise ValueError(acima)
        parcela = PaymentParcela.objects.create(
            payment=payment,
            valor=valor,
            payment_method=dados["payment_method"],
            payment_date=dados["payment_date"],
            observacoes=dados["observacoes"],
            loja_id=payment.loja_id,
        )
    total_pago = payment.valor_pago_parcelas
    total_devedor = payment.valor_total_efetivo
    payment.status = "PAID" if total_pago >= total_devedor else "PARTIAL"
    payment.amount = total_pago
    metodo = (dados.get("payment_method") or "").strip()
    if metodo:
        payment.payment_method = metodo
    if payment.status in ("PAID", "PARTIAL"):
        payment.payment_date = _datetime_do_lancamento(dados.get("payment_date"))
    update_fields = ["status", "amount", "updated_at"]
    if metodo:
        update_fields.append("payment_method")
    if payment.status in ("PAID", "PARTIAL"):
        update_fields.append("payment_date")
    if payment.status == "PAID":
        # Quitado deixa de ser conta a receber a prazo.
        if payment.data_vencimento:
            payment.data_vencimento = None
            update_fields.append("data_vencimento")
    elif metodo == "PRAZO":
        # Baixa "a prazo" no Financeiro: carimba o vencimento a partir de hoje.
        venc = _calcular_vencimento_baixa_prazo(payment)
        if venc != payment.data_vencimento:
            payment.data_vencimento = venc
            update_fields.append("data_vencimento")
    payment.save(update_fields=update_fields)
    return parcela


def cancelar_parcela_pagamento(payment, parcela_id):
    """Tira um lançamento do histórico e recalcula o saldo.

    A linha não é apagada: fica CANCELLED, como no estorno da consulta.
    """
    from clinica_beleza.estoque_service import tenant_atomic

    with tenant_atomic():
        parcela = (
            PaymentParcela.objects.select_for_update()
            .filter(pk=parcela_id, payment_id=payment.pk)
            .first()
        )
        if parcela is None:
            raise LookupError("Lançamento não encontrado neste pagamento.")
        if parcela.status != "PAID":
            raise ValueError("Este lançamento já foi removido do histórico.")
        parcela.status = "CANCELLED"
        parcela.save(update_fields=["status"])
        _recalcular_payment_pelas_parcelas_pagas(payment)
        return parcela


def _recalcular_payment_pelas_parcelas_pagas(payment):
    """Status, valor recebido e forma passam a refletir só as parcelas PAID."""
    cache = getattr(payment, "_prefetched_objects_cache", None)
    if isinstance(cache, dict):
        cache.pop("parcelas", None)
    pagas = list(payment.parcelas.filter(status="PAID").order_by("-payment_date", "-id"))
    total_pago = sum((p.valor or Decimal(0) for p in pagas), Decimal(0))
    total_devedor = payment.valor_total_efetivo or Decimal(0)
    update_fields = ["status", "amount", "payment_method", "payment_date", "updated_at"]
    if total_pago <= Decimal("0"):
        payment.status = "PENDING"
        payment.amount = Decimal(0)
        payment.payment_date = None
        if payment.data_vencimento:
            payment.payment_method = "PRAZO"
    elif total_pago + Decimal("0.009") >= total_devedor:
        payment.status = "PAID"
        payment.amount = total_pago
        payment.payment_method = pagas[0].payment_method
        payment.payment_date = _datetime_do_lancamento(pagas[0].payment_date)
        if payment.data_vencimento:
            payment.data_vencimento = None
            update_fields.append("data_vencimento")
    else:
        payment.status = "PARTIAL"
        payment.amount = total_pago
        payment.payment_method = pagas[0].payment_method
        payment.payment_date = _datetime_do_lancamento(pagas[0].payment_date)
    payment.save(update_fields=update_fields)


def _datetime_do_lancamento(raw):
    """Data escolhida no Registrar Pagamento, no fuso da clínica."""
    from datetime import datetime

    from django.utils.timezone import get_current_timezone, make_aware

    if isinstance(raw, datetime):
        return raw if raw.tzinfo else make_aware(raw, get_current_timezone())
    text = str(raw or "").strip()[:10]
    try:
        dia = datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return now()
    return make_aware(dia, get_current_timezone())


def _calcular_vencimento_baixa_prazo(payment):
    """Vencimento para baixa a prazo pelo Financeiro (base = hoje). Retorna date ou None."""
    appointment = getattr(payment, "appointment", None)
    patient = getattr(appointment, "patient", None)
    if patient is None:
        return None
    from .prazo_service import PrazoNaoConfiguradoError, calcular_vencimento

    try:
        return calcular_vencimento(patient, now().date())
    except PrazoNaoConfiguradoError:
        return None


def erro_excluir_payment(payment) -> str | None:
    """Impede apagar lançamento que já recebeu valor. PENDING sem parcela pode sair."""
    if payment.status in ("PAID", "PARTIAL"):
        return "Pagamento com valor recebido não pode ser excluído."
    if payment.parcelas.filter(status="PAID").exists():
        return "Pagamento com parcelas não pode ser excluído."
    return None


def corrigir_forma_pagamento_recebido(payment, nova_forma, *, parcela_id=None, usuario=None):
    """Troca a forma de um recebimento já pago.

    Entre dinheiro, PIX e cartão, valor e status ficam.
    A prazo desfaz o recebimento e grava o vencimento do paciente.
    """
    from .estoque_service import tenant_atomic
    from .forma_pagamento_correcao import plano_correcao_forma_pagamento
    from .models.financeiro import status_pagamento_exibido

    with tenant_atomic():
        bloqueado = Payment.objects.select_for_update().get(pk=payment.pk)
        pagas = list(
            PaymentParcela.objects.select_for_update()
            .filter(payment_id=bloqueado.pk, status="PAID")
            .order_by("payment_date", "id"),
        )
        plano = plano_correcao_forma_pagamento(
            status=status_pagamento_exibido(bloqueado),
            payment_method=bloqueado.payment_method,
            amount=bloqueado.amount,
            parcelas=[
                {
                    "id": parcela.id,
                    "payment_method": parcela.payment_method,
                    "payment_date": parcela.payment_date,
                    "valor": parcela.valor,
                }
                for parcela in pagas
            ],
            nova_forma=nova_forma,
            parcela_id=parcela_id,
        )
        if not plano["alterado"]:
            return bloqueado
        forma_anterior = bloqueado.payment_method
        if plano.get("virar_prazo"):
            _aplicar_correcao_para_prazo(bloqueado, pagas, plano["parcelas_cancelar"])
            _log_correcao_forma(bloqueado, forma_anterior, usuario)
            return bloqueado
        por_id = {parcela.id: parcela for parcela in pagas}
        for parcela_pk, metodo in plano["parcelas"].items():
            parcela = por_id[parcela_pk]
            parcela.payment_method = metodo
            parcela.save(update_fields=["payment_method"])
        if bloqueado.payment_method != plano["payment_method"]:
            bloqueado.payment_method = plano["payment_method"]
            bloqueado.save(update_fields=["payment_method", "updated_at"])
        _log_correcao_forma(bloqueado, forma_anterior, usuario)
        return bloqueado


def _log_correcao_forma(payment, forma_anterior, usuario):
    usuario_id = None
    if usuario is not None and getattr(usuario, "is_authenticated", False):
        usuario_id = getattr(usuario, "pk", None)
    logger.info(
        "Forma de pagamento corrigida payment=%s de=%s para=%s status=%s usuario_id=%s",
        payment.pk,
        forma_anterior,
        payment.payment_method,
        payment.status,
        usuario_id,
    )


def _data_base_correcao_prazo(payment):
    """Data em que o recebimento foi lançado, para calcular o vencimento."""
    from datetime import datetime

    from django.utils.timezone import localtime

    bruto = payment.payment_date or getattr(getattr(payment, "appointment", None), "date", None)
    if isinstance(bruto, datetime):
        return localtime(bruto).date() if bruto.tzinfo else bruto.date()
    if isinstance(bruto, date):
        return bruto
    return now().date()


def _aplicar_correcao_para_prazo(payment, pagas, parcelas_cancelar):
    """Desfaz o recebimento errado e deixa a conta a prazo, com vencimento."""
    from .prazo_service import MSG_PRAZO_NAO_CONFIGURADO, PrazoNaoConfiguradoError, calcular_vencimento

    patient = getattr(getattr(payment, "appointment", None), "patient", None)
    if patient is None:
        raise ValueError(MSG_PRAZO_NAO_CONFIGURADO)
    try:
        vencimento = calcular_vencimento(patient, _data_base_correcao_prazo(payment))
    except PrazoNaoConfiguradoError as exc:
        raise ValueError(str(exc)) from exc

    cancelar = set(parcelas_cancelar)
    for parcela in pagas:
        if parcela.id in cancelar and parcela.status == "PAID":
            parcela.status = "CANCELLED"
            parcela.save(update_fields=["status"])

    total = payment.valor_total
    if total is None or total <= Decimal("0.01"):
        total = payment.amount or Decimal(0)
    payment.valor_total = total
    payment.payment_method = "PRAZO"
    payment.status = "PENDING"
    payment.amount = Decimal(0)
    payment.payment_date = None
    payment.data_vencimento = vencimento
    notes = (payment.notes or "").strip()
    if "A prazo" not in notes:
        payment.notes = f"{notes} | A prazo — cliente paga depois".strip(" |")
    payment.save(update_fields=[
        "valor_total",
        "payment_method",
        "status",
        "amount",
        "payment_date",
        "data_vencimento",
        "notes",
        "updated_at",
    ])


def _comissao_atendimentos_finalizados(inicio: date, fim: date) -> float:
    """Comissão do mês pelo serviço finalizado, mesmo a prazo.

    O valor gravado em Payment.comissao_valor fica 0 quando ninguém pagou.
    A profissional recebe assim mesmo. O prejuízo entra no lucro da clínica.
    """
    from clinica_beleza.comissao_relatorio.relatorio import calcular_comissoes

    totais = calcular_comissoes(data_inicio=inicio, data_fim=fim)["totais"]
    return float(totais.get("comissao_total") or 0)


def montar_resumo_financeiro(*, ano: int, mes: int, today: date | None = None) -> dict:
    import calendar

    today = today or data_hoje_clinica()
    first_day = date(ano, mes, 1)
    last_day = date(ano, mes, calendar.monthrange(ano, mes)[1])
    period_end = today if (ano == today.year and mes == today.month) else last_day

    def _sum(qs):
        return float(qs.aggregate(total=Sum("amount"))["total"] or 0)

    pagos_mes = payments_visiveis_financeiro(Payment.objects.filter(
        status="PAID",
        appointment__date__date__gte=first_day,
        appointment__date__date__lte=period_end,
    ))
    pagos_caixa = pagos_mes.exclude(payment_method=METODO_DESPESA)
    parciais_mes = payments_visiveis_financeiro(Payment.objects.filter(
        status="PARTIAL",
        appointment__date__date__gte=first_day,
        appointment__date__date__lte=period_end,
    )).exclude(payment_method=METODO_DESPESA)
    faturamento = _sum(pagos_caixa) + _sum(parciais_mes)
    from .procedimento_anterior_service import somar_saldo_procedimentos_anteriores

    contas_a_receber = somar_contas_a_receber() + somar_saldo_procedimentos_anteriores()
    a_receber_mes = somar_a_receber_periodo(first_day, last_day, excluir_metodo="PRAZO")
    a_prazo_mes = somar_a_receber_periodo(first_day, last_day, payment_method="PRAZO")
    desconto_mes = somar_desconto_periodo(first_day, last_day)
    comissao_mes = _comissao_atendimentos_finalizados(first_day, period_end)
    despesas_atendimento = _sum(pagos_mes.filter(payment_method=METODO_DESPESA))

    def _sum_despesa(qs):
        return float(qs.aggregate(total=Sum("valor"))["total"] or 0)

    despesas_operacionais = _sum_despesa(Despesa.objects.filter(
        status="PAID",
        data_pagamento__gte=first_day,
        data_pagamento__lte=period_end,
    ))
    despesas_pendentes = _sum_despesa(Despesa.objects.filter(status="PENDING"))
    despesas_total = comissao_mes + despesas_operacionais + despesas_atendimento

    return {
        "caixa_diario": _sum(payments_visiveis_financeiro(
            Payment.objects.filter(status="PAID", payment_date__date=today),
        ).exclude(payment_method=METODO_DESPESA)) + _sum(payments_visiveis_financeiro(
            Payment.objects.filter(status="PARTIAL", payment_date__date=today),
        ).exclude(payment_method=METODO_DESPESA)),
        "total_mes": faturamento,
        "contas_a_receber": contas_a_receber,
        "comissao_mes": comissao_mes,
        "despesas_operacionais": despesas_operacionais,
        "despesas_pendentes": despesas_pendentes,
        "despesas_atendimento": despesas_atendimento,
        "faturamento": faturamento,
        "despesas": despesas_total,
        "lucro": faturamento - despesas_total,
        "a_receber": a_receber_mes,
        "desconto": desconto_mes,
        "a_prazo": a_prazo_mes,
        "filter": {"mes": mes, "ano": ano},
    }
