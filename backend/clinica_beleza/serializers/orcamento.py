"""Serializers de orçamento de consulta."""
from rest_framework import serializers


class OrcamentoItemInputSerializer(serializers.Serializer):
    procedure_id = serializers.IntegerField()
    # Preço negociado (antes do desconto global). Sem coluna nova: grava em valor_original.
    valor_original = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    # Preço após rateio do desconto (base do valor_total).
    valor_customizado = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    quantidade = serializers.IntegerField(min_value=1, default=1)
    observacao_item = serializers.CharField(required=False, allow_blank=True, default="")


class OrcamentoCreateSerializer(serializers.Serializer):
    consulta_id = serializers.IntegerField(required=False, allow_null=True)
    patient_id = serializers.IntegerField(required=False, allow_null=True)
    professional_id = serializers.IntegerField(required=False, allow_null=True)
    itens = OrcamentoItemInputSerializer(many=True)
    observacoes = serializers.CharField(required=False, allow_blank=True, default="")
    validade_dias = serializers.IntegerField(min_value=1, max_value=365, default=30)

    def validate(self, attrs):
        if not attrs.get("consulta_id") and not attrs.get("patient_id"):
            raise serializers.ValidationError("Informe a consulta ou o cliente.")
        return attrs

    def validate_itens(self, value):
        if not value:
            raise serializers.ValidationError("Informe ao menos um item.")
        return value


class OrcamentoStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ACEITO", "RECUSADO"])
