"""Serializers de convênios e locais de atendimento."""
from decimal import Decimal

from rest_framework import serializers

from core.serializer_mixins import TextNormalizationMixin

from ..models import Convenio, ConvenioProcedimentoPreco, LocalAtendimento, NomeAgenda
from ..procedimentos_catalogo import is_tipo_agenda_sistema


class ConvenioListSerializer(TextNormalizationMixin, serializers.ModelSerializer):
    uppercase_fields = ["nome"]
    phone_fields = []

    class Meta:
        model = Convenio
        fields = ["id", "nome", "codigo", "is_active"]


class ConvenioPrecoSerializer(serializers.ModelSerializer):
    procedure_name = serializers.CharField(source="procedure.nome", read_only=True)
    preco_particular = serializers.DecimalField(
        source="procedure.preco", max_digits=10, decimal_places=2, read_only=True,
    )
    preco_efetivo = serializers.SerializerMethodField()

    class Meta:
        model = ConvenioProcedimentoPreco
        fields = [
            "id", "procedure", "procedure_name", "preco_particular",
            "modo", "preco", "preco_efetivo",
        ]

    def get_preco_efetivo(self, obj):
        return float(obj.calcular_preco_efetivo())


def gerar_codigo_convenio(convenio):
    """Código único gerado após criar o convênio (ex.: CV00042)."""
    return f"CV{convenio.id:05d}"


class ConvenioSerializer(TextNormalizationMixin, serializers.ModelSerializer):
    precos = serializers.SerializerMethodField()
    uppercase_fields = ["nome"]
    phone_fields = []

    class Meta:
        model = Convenio
        fields = ["id", "nome", "codigo", "is_active", "precos", "created_at", "updated_at"]
        read_only_fields = ["id", "codigo", "created_at", "updated_at"]

    def get_precos(self, obj):
        rows = obj.precos_procedimentos.filter(is_active=True).select_related("procedure")
        return ConvenioPrecoSerializer(rows, many=True).data

    def validate_nome(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("O nome do convênio é obrigatório.")
        return value.strip()

    def create(self, validated_data):
        convenio = super().create(validated_data)
        convenio.codigo = gerar_codigo_convenio(convenio)
        convenio.save(update_fields=["codigo", "updated_at"])
        return convenio


class LocalAtendimentoSerializer(TextNormalizationMixin, serializers.ModelSerializer):
    uppercase_fields = ["nome"]
    phone_fields = []
    class Meta:
        model = LocalAtendimento
        fields = [
            "id", "nome", "valor_consulta", "tempo_consulta_minutos",
            "is_padrao", "is_active", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "is_active", "created_at", "updated_at"]
        extra_kwargs = {"valor_consulta": {"required": False}}

    def validate_nome(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("O nome do local é obrigatório.")
        return value.strip()

    def validate_valor_consulta(self, value):
        if value is None:
            return Decimal("0")
        if value < 0:
            raise serializers.ValidationError("O valor deve ser maior ou igual a zero.")
        return value

    def create(self, validated_data):
        validated_data.setdefault("valor_consulta", Decimal("0"))
        return super().create(validated_data)

    def validate_tempo_consulta_minutos(self, value):
        if value is None:
            return value
        if value < 1 or value > 480:
            raise serializers.ValidationError("O tempo deve ser entre 1 e 480 minutos.")
        return value


class NomeAgendaSerializer(TextNormalizationMixin, serializers.ModelSerializer):
    uppercase_fields = ["nome"]
    phone_fields = []

    class Meta:
        model = NomeAgenda
        fields = [
            "id", "nome", "is_padrao", "cobra_taxa", "valor_taxa",
            "cobra_taxa_com_procedimento", "is_active", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "is_active", "created_at", "updated_at"]

    def validate_nome(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("O tipo de agenda é obrigatório.")
        nome = value.strip()
        if self.instance and is_tipo_agenda_sistema(self.instance.nome) and nome.casefold() != self.instance.nome.casefold():
            raise serializers.ValidationError("O nome deste tipo padrão não pode ser alterado.")
        return nome

    def validate_valor_taxa(self, value):
        if value is None:
            return value
        if value < 0:
            raise serializers.ValidationError("O valor da taxa não pode ser negativo.")
        return value

    def validate(self, attrs):
        from ..taxa_tipo import modo_cobranca_tipo

        nome = attrs.get("nome") or getattr(self.instance, "nome", "")
        if modo_cobranca_tipo(nome) != "taxa":
            attrs.pop("cobra_taxa", None)
            attrs.pop("valor_taxa", None)
            attrs.pop("cobra_taxa_com_procedimento", None)
        return attrs
