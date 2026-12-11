"""Serializers de consultas, evoluções e prescrições Memed."""
from decimal import Decimal

from rest_framework import serializers

from core.serializer_mixins import TenantQuerysetMixin

from ..models import Consulta, ConsultaEvolucao, Convenio, LocalAtendimento, PrescricaoMemed


class ConsultaEvolucaoSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.nome", read_only=True)
    professional_name = serializers.CharField(source="professional.nome", read_only=True, default=None)
    professional_conselho = serializers.SerializerMethodField()
    procedimentos = serializers.SerializerMethodField()
    satisfacao = serializers.IntegerField(
        min_value=1,
        max_value=5,
        error_messages={
            "invalid": "Informe a satisfação do cliente (1 a 5). É obrigatório.",
            "required": "Informe a satisfação do cliente (1 a 5). É obrigatório.",
            "null": "Informe a satisfação do cliente (1 a 5). É obrigatório.",
            "min_value": "A satisfação deve ser de 1 a 5.",
            "max_value": "A satisfação deve ser de 1 a 5.",
        },
    )

    class Meta:
        model = ConsultaEvolucao
        fields = [
            "id", "consulta", "patient", "patient_name", "professional", "professional_name",
            "professional_conselho", "procedimentos",
            "descricao", "procedimento_realizado", "produtos_utilizados", "orientacoes",
            "protocolo_snapshot", "satisfacao", "created_at", "updated_at", "loja_id",
        ]
        read_only_fields = ["created_at", "updated_at", "loja_id"]

    def get_professional_conselho(self, obj) -> str:
        prof = getattr(obj, "professional", None)
        if prof is None:
            return ""
        formatar = getattr(prof, "formatar_conselho", None)
        if callable(formatar):
            return (formatar() or "").strip()
        return ""

    def get_procedimentos(self, obj) -> list[str]:
        """Mesma regra do PDF: campo da evolução + procedimentos do agendamento."""
        from clinica_beleza.prontuario_pdf.elements import _procedimentos_evolucao

        return _procedimentos_evolucao(obj)


class PrescricaoMemedSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.nome", read_only=True)
    professional_name = serializers.CharField(source="professional.nome", read_only=True, default=None)

    class Meta:
        model = PrescricaoMemed
        fields = [
            "id", "consulta", "patient", "patient_name", "professional", "professional_name",
            "prescricao_id", "resumo", "itens", "pdf_url", "created_at", "loja_id",
        ]
        read_only_fields = ["created_at", "loja_id"]


class ConsultaSerializer(TenantQuerysetMixin, serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.nome", read_only=True)
    patient_foto_url = serializers.CharField(source="patient.foto_url", read_only=True, default="")
    patient_phone = serializers.CharField(source="patient.telefone", read_only=True, default="")
    patient_allow_whatsapp = serializers.BooleanField(
        source="patient.allow_whatsapp", read_only=True, default=True,
    )
    professional_name = serializers.CharField(source="professional.nome", read_only=True, default=None)
    procedure_name = serializers.SerializerMethodField()
    procedures_list = serializers.SerializerMethodField()
    protocol_name = serializers.CharField(source="protocol.nome", read_only=True, default=None)
    appointment_date = serializers.DateTimeField(source="appointment.date", read_only=True)
    appointment_status = serializers.CharField(source="appointment.status", read_only=True)
    duracao_minutos = serializers.ReadOnlyField()
    total_evolucoes = serializers.SerializerMethodField()
    local_atendimento = serializers.PrimaryKeyRelatedField(
        queryset=LocalAtendimento.objects.none(),
        allow_null=True,
        required=False,
    )
    local_atendimento_name = serializers.CharField(
        source="local_atendimento.nome", read_only=True, default=None, allow_null=True,
    )
    local_atendimento_valor_consulta = serializers.SerializerMethodField()
    retorno_dias_prazo = serializers.SerializerMethodField()
    retorno_aviso_recibo = serializers.SerializerMethodField()
    convenio = serializers.PrimaryKeyRelatedField(
        queryset=Convenio.objects.none(),
        allow_null=True,
        required=False,
    )
    convenio_name = serializers.SerializerMethodField()
    nome_agenda_id = serializers.IntegerField(
        source="appointment.nome_agenda.id", read_only=True, allow_null=True, default=None,
    )
    nome_agenda_name = serializers.CharField(
        source="appointment.nome_agenda.nome", read_only=True, allow_null=True, default=None,
    )

    def apply_tenant_querysets(self):
        self.bind_tenant_queryset("local_atendimento", LocalAtendimento.objects.all())
        self.bind_tenant_queryset("convenio", Convenio.objects.filter(is_active=True))
    cobranca_protocolo = serializers.SerializerMethodField()
    valor_procedimentos = serializers.SerializerMethodField()
    valor_pagamento = serializers.SerializerMethodField()
    exige_termo_consentimento = serializers.SerializerMethodField()
    valor_pago = serializers.SerializerMethodField()
    valor_restante = serializers.SerializerMethodField()
    desconto = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    payment_id = serializers.SerializerMethodField()
    payment_date = serializers.SerializerMethodField()
    payment_data_vencimento = serializers.SerializerMethodField()
    cobrar_taxa_com_procedimento = serializers.SerializerMethodField()
    numero = serializers.SerializerMethodField()
    status_assinatura_termo_display = serializers.CharField(
        source="get_status_assinatura_termo_display", read_only=True,
    )

    class Meta:
        model = Consulta
        fields = [
            "id", "numero", "appointment", "patient", "patient_name", "patient_foto_url",
            "patient_phone", "patient_allow_whatsapp",
            "professional", "professional_name",
            "procedure", "procedure_name", "procedures_list", "protocol", "protocol_name", "status",
            "data_inicio", "data_fim", "duracao_minutos", "observacoes_gerais", "protocolo_notas",
            "valor_consulta", "valor_procedimentos", "valor_pagamento", "cobranca_protocolo",
            "valor_pago", "valor_restante", "desconto", "payment_status", "payment_method", "payment_id", "payment_date",
            "payment_data_vencimento",
            "retorno_gratuito", "retorno_tipo", "retorno_dias_prazo", "retorno_aviso_recibo",
            "cobrar_taxa_com_procedimento",
            "local_atendimento", "local_atendimento_name", "local_atendimento_valor_consulta",
            "convenio", "convenio_name",
            "nome_agenda_id", "nome_agenda_name",
            "appointment_date", "appointment_status", "total_evolucoes",
            "status_assinatura_termo", "status_assinatura_termo_display", "exige_termo_consentimento",
            "created_at", "updated_at", "loja_id",
        ]
        read_only_fields = [
            "numero", "created_at", "updated_at", "loja_id", "appointment",
            "status", "data_inicio", "data_fim",
            "retorno_gratuito", "retorno_tipo", "retorno_dias_prazo", "retorno_aviso_recibo",
            "cobrar_taxa_com_procedimento",
            "local_atendimento_valor_consulta",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request is None:
            return data
        from ..permissions import (
            CAMPOS_FINANCEIROS_CONSULTA,
            oculta_notas_clinicas,
            recusar_andamento_alheio,
            request_pode_ver_financeiro,
        )

        if oculta_notas_clinicas(request):
            data["observacoes_gerais"] = ""
            data["protocolo_notas"] = ""
        if recusar_andamento_alheio(request, instance) is not None:
            data["observacoes_gerais"] = ""
            data["protocolo_notas"] = ""
        if not request_pode_ver_financeiro(request):
            for campo in CAMPOS_FINANCEIROS_CONSULTA:
                if campo in data:
                    data[campo] = None
        return data

    def get_numero(self, obj):
        n = getattr(obj, "numero", None)
        if n is None:
            return None
        return str(n).zfill(3)

    def get_local_atendimento_valor_consulta(self, obj):
        info = self._info_retorno_recibo(obj)
        ref = info.get("taxa_consulta_referencia")
        if ref is None:
            return None
        return float(ref or 0)

    def _info_retorno_recibo(self, obj):
        cache = self.context.setdefault("_info_retorno_recibo", {})
        key = getattr(obj, "pk", None) or id(obj)
        if key not in cache:
            from clinica_beleza.recibo.retorno_info import (
                carregar_contexto_retorno,
                montar_info_retorno_recibo,
            )

            # Config e regras de retorno: uma leitura por loja na listagem inteira.
            por_loja = self.context.setdefault("_contexto_retorno_por_loja", {})
            loja_id = getattr(obj, "loja_id", None)
            if loja_id and loja_id not in por_loja:
                por_loja[loja_id] = carregar_contexto_retorno(loja_id)
            cache[key] = montar_info_retorno_recibo(
                obj,
                getattr(obj, "appointment", None),
                contexto_retorno=por_loja.get(loja_id),
            )
        return cache[key]

    def get_retorno_dias_prazo(self, obj):
        return self._info_retorno_recibo(obj).get("retorno_dias")

    def get_retorno_aviso_recibo(self, obj):
        return self._info_retorno_recibo(obj).get("retorno_aviso") or ""

    def get_cobrar_taxa_com_procedimento(self, obj):
        cache = self.context.setdefault("_cobrar_taxa_com_procedimento", {})
        loja_id = getattr(obj, "loja_id", None)
        if loja_id not in cache:
            from clinica_beleza.retorno_service import cobrar_taxa_com_procedimento

            cache[loja_id] = cobrar_taxa_com_procedimento(loja_id)
        return cache[loja_id]

    def get_total_evolucoes(self, obj):
        annotated = getattr(obj, "total_evolucoes_count", None)
        if annotated is not None:
            return annotated
        return obj.evolucoes.count()

    def _appointment_procedures(self, obj):
        appointment = getattr(obj, "appointment", None)
        if not appointment:
            return []
        prefetched = getattr(appointment, "_prefetched_objects_cache", {}).get(
            "appointment_procedures",
        )
        if prefetched is not None:
            return sorted(prefetched, key=lambda ap: (getattr(ap, "ordem", 0) or 0, ap.id or 0))
        return list(
            appointment.appointment_procedures.select_related("procedure__termo_template").order_by("ordem", "id"),
        )

    def get_procedure_name(self, obj):
        procs = self._appointment_procedures(obj)
        if procs:
            return ", ".join(ap.procedure.nome for ap in procs)
        if obj.procedure_id and obj.procedure:
            return obj.procedure.nome
        return ""

    def get_procedures_list(self, obj):
        from ..consentimento_service import procedimento_exige_termo

        procs = self._appointment_procedures(obj)
        if procs:
            return [
                {
                    "id": ap.procedure_id,
                    "appointment_procedure_id": ap.id,
                    "nome": ap.procedure.nome,
                    "valor": float(ap.get_valor()),
                    "exige_termo": procedimento_exige_termo(ap.procedure),
                }
                for ap in procs
            ]
        if obj.procedure_id and obj.procedure:
            return [{
                "id": obj.procedure_id,
                "nome": obj.procedure.nome,
                "valor": float(obj.procedure.preco or 0),
            }]
        return []

    def _appointment_valor_procedimentos(self, obj) -> Decimal:
        appointment = getattr(obj, "appointment", None)
        if not appointment:
            return Decimal(0)
        return Decimal(str(appointment.valor_total or 0))

    def get_cobranca_protocolo(self, obj):
        """Pacote personalizado: parcela = composição da sessão (ou pacote se TOTAL/pendente)."""
        appointment = getattr(obj, "appointment", None)
        contrato = getattr(appointment, "protocolo_contrato", None) if appointment is not None else None
        if contrato is None or getattr(contrato, "protocol_id", None):
            return None
        from ..protocolo_personalizado import (
            _linhas_conta_do_contrato,
            _partes_cobranca_composicao,
            contrato_tem_recebimento,
            protocolo_quitado,
        )

        sessoes = int(contrato.sessoes or 1)
        bruto = Decimal(str(contrato.valor_bruto or 0))
        liquido = Decimal(str(contrato.valor_total or 0))
        forma = (contrato.forma_cobranca or "").strip()
        quitado = protocolo_quitado(contrato)
        if getattr(contrato, "modalidade", "") == "pacote":
            from ..pacote_quantidades import limitar_cobranca_ao_saldo
            from ..protocolo_acompanhamento import montar_acompanhamento_contrato

            recebido = Decimal(str(montar_acompanhamento_contrato(contrato).get("valor_recebido") or 0))
            saldo = (liquido - recebido).quantize(Decimal("0.01"))
            visita = sum(
                (Decimal(str(item.valor or 0)) for item in appointment.appointment_procedures.all()),
                Decimal("0.00"),
            )
            parcela = Decimal("0.00") if quitado else limitar_cobranca_ao_saldo([visita], saldo)[0]
            return {
                "nome": contrato.nome or "Pacote de procedimentos",
                "forma_cobranca": forma,
                "valor_total": float(liquido),
                "desconto": float((bruto - liquido).quantize(Decimal("0.01"))),
                "sessoes": sessoes,
                "sessao": None,
                "valor_parcela": float(parcela),
                "pendente": parcela > 0,
                "quitado": quitado,
            }
        pendente = (not quitado) and (
            forma not in ("POR_CONSULTA", "TOTAL") or not contrato_tem_recebimento(contrato)
        )
        indice = (getattr(appointment, "sessao_numero", None) or 1) - 1
        if quitado:
            parcela = Decimal("0.00")
        elif forma == "POR_CONSULTA" or (
            forma == "" and contrato.distribuicao_sessoes.exists()
        ):
            linhas_db = list(contrato.procedimentos.select_related("procedure").order_by("id"))
            dist_rows = list(contrato.distribuicao_sessoes.all())
            linhas_conta = _linhas_conta_do_contrato(contrato, linhas_db, dist_rows)
            partes = _partes_cobranca_composicao(contrato, linhas_conta, "POR_CONSULTA")
            parcela = partes[indice] if 0 <= indice < len(partes) else Decimal(0)
            if forma == "" and pendente:
                # Ainda sem forma: mostra o valor desta sessão e o total do pacote.
                pass
        elif forma == "TOTAL":
            # TOTAL: cobrança na sessão escolhida; demais 0.
            if contrato_tem_recebimento(contrato):
                parcela = Decimal("0.00")
            else:
                parcela = liquido
        else:
            parcela = liquido
        return {
            "nome": contrato.nome or "Protocolo personalizado",
            "forma_cobranca": forma,
            "valor_total": float(liquido),
            "desconto": float((bruto - liquido).quantize(Decimal("0.01"))),
            "sessoes": sessoes,
            "sessao": getattr(appointment, "sessao_numero", None) or 1,
            "valor_parcela": float(parcela),
            "pendente": pendente,
            "quitado": quitado,
        }

    def get_valor_procedimentos(self, obj):
        return float(self._appointment_valor_procedimentos(obj))

    def get_valor_pagamento(self, obj):
        vc = Decimal(str(obj.valor_consulta or 0))
        return float(vc + self._appointment_valor_procedimentos(obj))

    def _get_payment(self, obj):
        """Payment do appointment; usa prefetch se disponível."""
        appointment = getattr(obj, "appointment", None)
        if not appointment:
            return None
        prefetched = getattr(appointment, "_prefetched_objects_cache", {}).get("payment_set")
        if prefetched is not None:
            return prefetched[0] if prefetched else None
        try:
            from ..models import Payment
            return Payment.objects.filter(appointment=appointment).order_by("-id").first()
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "Falha ao resolver payment da consulta %s", getattr(obj, "id", None),
            )
            return None

    def get_valor_pago(self, obj):
        payment = self._get_payment(obj)
        if payment is None:
            return None
        try:
            return float(payment.valor_pago_parcelas)
        except Exception:
            return float(payment.amount or 0)

    def get_valor_restante(self, obj):
        """Saldo em aberto (alinhado a Payment.saldo_devedor).

        Retorno isenta só a taxa de consulta. Se o pagamento foi gravado em zero
        e o procedimento ainda tem valor, o saldo é esse valor.
        """
        live = float(self.get_valor_pagamento(obj) or 0)
        payment = self._get_payment(obj)
        if payment is None:
            return live
        try:
            saldo = float(payment.saldo_devedor)
        except Exception:
            saldo = max(0.0, live - float(payment.amount or 0))
        try:
            pago = float(payment.valor_pago_parcelas)
        except Exception:
            pago = float(payment.amount or 0)
        # Retorno sem desconto e com o total zerado ainda deve o procedimento.
        # Desconto que já zerou o saldo não reabre o valor, pago ou ainda em rascunho.
        try:
            desconto = float(getattr(payment, "desconto", 0) or 0)
        except (TypeError, ValueError):
            desconto = 0.0
        if (
            getattr(obj, "retorno_gratuito", False)
            and live > 0.009
            and pago <= 0.009
            and saldo <= 0.009
            and getattr(payment, "status", None) != "PAID"
            and desconto <= 0.009
        ):
            return live
        return saldo

    def get_desconto(self, obj):
        payment = self._get_payment(obj)
        if payment is None:
            return 0.0
        from ..recibo.context import desconto_concedido

        return desconto_concedido(payment)

    def get_payment_id(self, obj):
        """ID do Payment vinculado (para acessar parcelas via /payments/<id>/parcelas/)."""
        payment = self._get_payment(obj)
        return payment.id if payment else None

    def get_payment_status(self, obj):
        """Status para UI da consulta.
        DRAFT (rascunho pré-finalização) aparece como PAID/PARTIAL conforme saldo.
        """
        payment = self._get_payment(obj)
        if not payment:
            return None
        if payment.status == "DRAFT":
            try:
                if payment.saldo_devedor <= 0.01:
                    return "PAID"
                return "PARTIAL"
            except Exception:
                return "PARTIAL"
        if payment.status == "PAID":
            try:
                if payment.saldo_devedor > Decimal("0.01"):
                    return "PARTIAL"
            except Exception:
                pass
        return payment.status

    def get_payment_method(self, obj):
        payment = self._get_payment(obj)
        if not payment:
            return None
        return getattr(payment, "payment_method", None) or None

    def get_payment_date(self, obj):
        """Data/hora do pagamento vinculado (ISO 8601) para exibir no recibo."""
        payment = self._get_payment(obj)
        if not payment:
            return None
        dt = getattr(payment, "payment_date", None)
        if dt:
            from django.utils import timezone as dj_tz
            if dj_tz.is_aware(dt):
                dt = dj_tz.localtime(dt)
            return dt.isoformat()
        return None

    def get_payment_data_vencimento(self, obj):
        """Data de vencimento (a prazo), em ISO (YYYY-MM-DD), para exibir no recibo."""
        payment = self._get_payment(obj)
        venc = getattr(payment, "data_vencimento", None) if payment else None
        return venc.isoformat() if venc else None

    def get_convenio_name(self, obj):
        if obj.convenio_id and obj.convenio:
            return obj.convenio.nome
        return "Particular"

    def get_exige_termo_consentimento(self, obj):
        from ..consentimento_service import consulta_exige_termo_consentimento
        return consulta_exige_termo_consentimento(obj)

    def update(self, instance, validated_data):
        convenio_enviado = "convenio" in validated_data
        instance = super().update(instance, validated_data)
        if convenio_enviado:
            from ..convenio_service import sincronizar_convenio_consulta

            sincronizar_convenio_consulta(instance)
            instance.refresh_from_db()
        return instance


class ConsultaListSerializer(ConsultaSerializer):
    """Serializer leve para listagens — evita N+1 em total_evolucoes.
    O termo usa o procedimento já carregado na lista.
    Requer queryset com annotate(total_evolucoes_count=Count('evolucoes')).
    """

    total_evolucoes = serializers.IntegerField(source="total_evolucoes_count", read_only=True)

    def get_exige_termo_consentimento(self, obj):
        from ..consentimento_service import consulta_exige_termo_listagem
        return consulta_exige_termo_listagem(obj)

    class Meta(ConsultaSerializer.Meta):
        fields = ConsultaSerializer.Meta.fields
