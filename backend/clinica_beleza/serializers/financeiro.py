"""Serializers financeiros."""
from rest_framework import serializers

from ..models import CategoriaDespesa, Despesa, Payment
from ..models.financeiro import PaymentParcela, status_pagamento_exibido
from .appointments import AppointmentListSerializer


class CategoriaDespesaSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoriaDespesa
        exclude = ["loja_id"]
        read_only_fields = ["created_at"]


class DespesaSerializer(serializers.ModelSerializer):
    categoria_nome = serializers.CharField(source="categoria.nome", read_only=True, default=None)

    class Meta:
        model = Despesa
        exclude = ["loja_id"]
        read_only_fields = ["created_at", "updated_at"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        from ..estoque_nfe_pagamento import descricao_sem_nota

        resto = descricao_sem_nota(
            data.get("descricao") or "",
            data.get("numero_nota") or "",
            data.get("fornecedor_nome") or "",
        )
        if resto:
            data["descricao"] = resto
            return data
        if not data.get("numero_nota"):
            return data
        from ..models.estoque import CompraFornecedorEstoque

        nomes = []
        compras = CompraFornecedorEstoque.objects.filter(
            numero_nota=data["numero_nota"],
        ).select_related("produto").order_by("id")
        for compra in compras:
            nome = (getattr(getattr(compra, "produto", None), "nome", "") or "").strip()
            if nome and nome not in nomes:
                nomes.append(nome)
        data["descricao"] = " · ".join(nomes)[:200] if nomes else "Compra de estoque"
        return data

    def validate(self, attrs):
        status = attrs.get("status", getattr(self.instance, "status", None))
        data_pag = attrs.get("data_pagamento", getattr(self.instance, "data_pagamento", None))
        if status == "PAID" and not data_pag:
            attrs["data_pagamento"] = attrs.get("data_vencimento") or getattr(
                self.instance, "data_vencimento", None,
            )
        return attrs


def _texto_nome(valor) -> str:
    if not isinstance(valor, str):
        return ""
    return valor.strip()


def _procedimentos_nome_agendamento(appointment) -> str:
    """Lista procedimentos do atendimento, inclusive o do retorno sem cobrança.

    Aproveita o prefetch da listagem do Financeiro. Cai para query direta se não prefetched.
    """
    if not appointment:
        return ""
    prefetched = getattr(appointment, "_prefetched_objects_cache", {}).get(
        "appointment_procedures",
    )
    if prefetched is not None:
        procs = sorted(prefetched, key=lambda ap: (getattr(ap, "ordem", 0) or 0, ap.id or 0))
    else:
        procs = list(
            appointment.appointment_procedures.select_related("procedure").order_by("ordem", "id"),
        )
    nomes = [
        _texto_nome(ap.procedure.nome)
        for ap in procs
        if getattr(ap, "procedure", None) and _texto_nome(getattr(ap.procedure, "nome", ""))
    ]
    if not nomes and getattr(appointment, "procedure_id", None) and getattr(appointment, "procedure", None):
        legado = _texto_nome(getattr(appointment.procedure, "nome", ""))
        if legado and legado.casefold() != "consulta":
            nomes.append(legado)
    retorno = _texto_nome(
        getattr(getattr(appointment, "retorno_procedure", None), "nome", ""),
    )
    if retorno and retorno.casefold() not in {n.casefold() for n in nomes}:
        nomes.append(retorno)
    if not nomes:
        consulta = getattr(appointment, "consulta", None)
        recentes = getattr(consulta, "evolucoes_recentes", None) if consulta is not None else None
        if recentes:
            feito = _texto_nome(getattr(recentes[0], "procedimento_realizado", ""))
            if feito:
                nomes.append(feito)
    return " · ".join(nomes)


class PaymentParcelaSerializer(serializers.ModelSerializer):
    """Serializer para parcelas de pagamento."""

    payment_method_label = serializers.SerializerMethodField()

    def get_payment_method_label(self, obj):
        return dict(Payment.PAYMENT_METHOD_CHOICES).get(obj.payment_method, obj.payment_method)

    class Meta:
        model = PaymentParcela
        exclude = ["loja_id"]
        read_only_fields = ["created_at"]


class PaymentSerializer(serializers.ModelSerializer):
    """Serializer para Pagamentos (financeiro da clínica)."""

    appointment_details = AppointmentListSerializer(source="appointment", read_only=True, allow_null=True)
    paciente_nome = serializers.SerializerMethodField()
    profissional_nome = serializers.SerializerMethodField()
    procedimento_nome = serializers.SerializerMethodField()
    data_atendimento = serializers.SerializerMethodField()
    valor_total_efetivo = serializers.SerializerMethodField()
    saldo_devedor = serializers.SerializerMethodField()
    vencido = serializers.SerializerMethodField()
    dias_atraso = serializers.SerializerMethodField()
    retorno_gratuito = serializers.SerializerMethodField()
    consulta_id = serializers.SerializerMethodField()
    paciente_tem_prazo = serializers.SerializerMethodField()
    patient_id = serializers.SerializerMethodField()
    origem = serializers.SerializerMethodField()

    def get_paciente_nome(self, obj):
        patient = getattr(getattr(obj, "appointment", None), "patient", None)
        if patient is not None:
            return patient.nome
        venda = getattr(obj, "venda_balcao", None)
        if venda is None:
            return ""
        from clinica_beleza.venda_produto_service import nome_exibicao_venda

        return nome_exibicao_venda(venda)

    def get_patient_id(self, obj):
        patient = getattr(getattr(obj, "appointment", None), "patient", None)
        if patient is not None:
            return getattr(patient, "id", None)
        venda = getattr(obj, "venda_balcao", None)
        if venda is None:
            return None
        return getattr(venda, "paciente_id", None)

    def get_origem(self, obj):
        if getattr(obj, "venda_balcao", None) is not None or (
            getattr(obj, "appointment_id", None) is None and getattr(obj, "valor_produtos", 0)
        ):
            return "venda_balcao"
        return "atendimento"

    def get_profissional_nome(self, obj):
        professional = getattr(getattr(obj, "appointment", None), "professional", None)
        return getattr(professional, "nome", "") or ""

    def get_data_atendimento(self, obj):
        appointment = getattr(obj, "appointment", None)
        if appointment is not None and getattr(appointment, "date", None):
            return appointment.date
        return getattr(obj, "payment_date", None)

    def get_paciente_tem_prazo(self, obj):
        patient = getattr(getattr(obj, "appointment", None), "patient", None)
        return bool(getattr(patient, "tem_prazo_pagamento", False))

    def get_consulta_id(self, obj):
        consulta = getattr(getattr(obj, "appointment", None), "consulta", None)
        return getattr(consulta, "id", None)

    def get_procedimento_nome(self, obj):
        nomes = _procedimentos_nome_agendamento(obj.appointment)
        if nomes and getattr(obj, "valor_produtos", 0):
            return f"{nomes} + produtos"
        if nomes:
            return nomes
        if getattr(obj, "valor_produtos", 0):
            return "Venda de produtos"
        return ""

    def get_retorno_gratuito(self, obj):
        """True só quando é retorno gratuito E não há valor a cobrar (isento de fato).

        Retorno isenta a taxa de consulta; se houver procedimento pago, NÃO é isento.
        """
        consulta = getattr(getattr(obj, "appointment", None), "consulta", None)
        if not getattr(consulta, "retorno_gratuito", False):
            return False
        try:
            return float(obj.valor_total_efetivo or 0) <= 0.009
        except Exception:
            return float(obj.amount or 0) <= 0.009

    def get_vencido(self, obj):
        try:
            return bool(obj.esta_vencido)
        except Exception:
            return False

    def get_dias_atraso(self, obj):
        try:
            return int(obj.dias_atraso)
        except Exception:
            return 0

    def get_valor_total_efetivo(self, obj):
        try:
            return float(obj.valor_total_efetivo)
        except Exception:
            return float(obj.amount or 0)

    def get_saldo_devedor(self, obj):
        try:
            return float(obj.saldo_devedor)
        except Exception:
            return float(obj.amount or 0)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["status"] = status_pagamento_exibido(instance)
        from clinica_beleza.venda_produto_service import nome_operador_pagamento

        data["operador_nome"] = nome_operador_pagamento(instance)
        return data

    class Meta:
        model = Payment
        exclude = ["loja_id"]
        read_only_fields = [
            "status",
            "comissao_percentual",
            "comissao_valor",
            "operador_id",
            "operador_nome",
            "created_at",
            "updated_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            for name in ("appointment", "amount", "valor_total", "desconto", "payment_method"):
                fields[name].read_only = True
        return fields
