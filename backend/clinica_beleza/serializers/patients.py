"""Serializers de pacientes e anamnese."""
from rest_framework import serializers

from core.serializer_mixins import (
    CpfNormalizationMixin,
    TenantQuerysetMixin,
    TextNormalizationMixin,
    UniqueDocumentoPerLojaMixin,
)

from django.db import transaction

from core.cpf_utils import somente_digitos_documento

from ..cpf_paciente import (
    cadastro_exige_cpf,
    cpf_valido,
    localizar_cpf,
    mensagem_cpf_existente,
    travar_cpf_paciente,
    usuario_pode_dispensar_cpf,
)
from ..codigo_cliente import formatar_codigo_cliente
from ..unificacao_service import principal_ativo_id
from ..dados_cadastro import historico_cadastros, montar_dados_cadastro
from ..models import Convenio, Patient, PatientAnamnese


class PatientSerializer(
    TenantQuerysetMixin,
    UniqueDocumentoPerLojaMixin,
    CpfNormalizationMixin,
    TextNormalizationMixin,
    serializers.ModelSerializer,
):
    unique_documento_fields = ["cpf"]
    unique_documento_entidade = "paciente"
    unique_documento_apenas_ativos = False
    """Serializer para Pacientes. Aceita phone opcional e birth_date em YYYY-MM-DD ou DD/MM/YYYY."""
    phone = serializers.CharField(required=False, allow_blank=True, allow_null=True, max_length=20)
    birth_date = serializers.DateField(required=False, allow_null=True, input_formats=["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"])
    convenio = serializers.PrimaryKeyRelatedField(
        queryset=Convenio.objects.none(),
        required=False,
        allow_null=True,
    )
    convenio_name = serializers.SerializerMethodField()
    codigo = serializers.SerializerMethodField()
    dados_cadastro = serializers.SerializerMethodField()
    situacao_cadastro = serializers.SerializerMethodField()
    principal_codigo = serializers.SerializerMethodField()
    principal_id = serializers.SerializerMethodField()
    principal_nome = serializers.SerializerMethodField()
    principal_telefone = serializers.SerializerMethodField()
    principal_allow_whatsapp = serializers.SerializerMethodField()
    unificacao_id = serializers.SerializerMethodField()

    def apply_tenant_querysets(self):
        # Inclui inativos só para reconhecer o vínculo antigo. A validação descarta.
        self.bind_tenant_queryset("convenio", Convenio.objects.all())

    def validate_convenio(self, value):
        if value is not None and not value.is_active:
            return None
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        convenio = getattr(instance, "convenio", None)
        if convenio is not None and not convenio.is_active:
            data["convenio"] = None
            data["convenio_name"] = "Particular"
        return data

    phone_fields = ["phone", "telefone"]
    uppercase_fields = ["name", "nome", "cidade", "estado", "address", "endereco"]

    class Meta:
        model = Patient
        exclude = ["loja_id"]
        # Política de prazo é configurada só pelo admin, via endpoint dedicado
        # (PatientPrazoPagamentoView). Aqui é somente-leitura para exibir no prontuário.
        read_only_fields = [
            "prazo_pagamento_modo",
            "prazo_pagamento_dias",
            "prazo_pagamento_dia_mes",
            "codigo",
            "dados_cadastro",
            "id_sistema_anterior",
            "ids_sistema_anterior",
            "tipo_registro_original",
            "data_cadastro_original",
            "data_importacao",
            "ultima_compra_em",
            "ultima_compra_valor",
            "ticket_medio_importado",
            "cep_importado",
            "bairro_importado",
            "cpf_dispensa_motivo",
            "cpf_dispensa_em",
            "cpf_dispensa_usuario_id",
            "cpf_dispensa_usuario_nome",
            "observacoes_importacao_original",
            "unificado_em",
            "unificado_em_data",
            "unificacao_id",
        ]
        extra_kwargs = {
            "nome": {"required": True},
            "telefone": {"required": False, "allow_blank": True, "default": ""},
            "email": {"required": False, "allow_blank": True, "allow_null": True},
            "cpf": {"required": False, "allow_blank": True, "allow_null": True},
            "data_nascimento": {"required": False, "allow_null": True},
            "sexo": {"required": False, "allow_blank": True, "default": ""},
            "endereco": {"required": False, "allow_blank": True, "default": ""},
            "cidade": {"required": False, "allow_blank": True, "default": ""},
            "estado": {"required": False, "allow_blank": True, "default": ""},
            "observacoes": {"required": False, "allow_blank": True, "default": ""},
            "allow_whatsapp": {"required": False, "default": True},
            "address": {"required": False, "allow_blank": True, "allow_null": True},
            "notes": {"required": False, "allow_blank": True, "allow_null": True},
            "foto_url": {"required": False, "allow_blank": True, "default": ""},
        }

    def get_convenio_name(self, obj):
        convenio = obj.convenio if obj.convenio_id else None
        if convenio is not None and convenio.is_active:
            return convenio.nome
        return "Particular"

    def get_situacao_cadastro(self, obj):
        if getattr(obj, "unificado_em_id", None):
            return "unificado"
        if not obj.is_active:
            return "arquivado"
        return "ativo"

    def get_principal_id(self, obj):
        if not getattr(obj, "pk", None):
            return None
        return principal_ativo_id(obj.pk)

    def get_principal_codigo(self, obj):
        destino = self.get_principal_id(obj)
        if not destino:
            return ""
        return formatar_codigo_cliente(destino)

    def _cadastro_principal(self, obj):
        destino = self.get_principal_id(obj)
        if not destino:
            return None
        cache = getattr(self, "_principais_cache", None)
        if cache is None:
            cache = {}
            self._principais_cache = cache
        if destino not in cache:
            cache[destino] = Patient.objects.filter(pk=destino).only("nome", "telefone", "allow_whatsapp").first()
        return cache[destino]

    def get_principal_nome(self, obj):
        principal = self._cadastro_principal(obj)
        return principal.nome if principal else ""

    def get_principal_telefone(self, obj):
        principal = self._cadastro_principal(obj)
        return principal.telefone if principal else ""

    def get_unificacao_id(self, obj):
        if not getattr(obj, "unificado_em_id", None):
            return None
        from ..models import UnificacaoCadastro

        return (
            UnificacaoCadastro.objects.filter(
                origem_id=obj.pk,
                situacao=UnificacaoCadastro.SITUACAO_CONCLUIDA,
            )
            .order_by("-id")
            .values_list("id", flat=True)
            .first()
        )

    def get_principal_allow_whatsapp(self, obj):
        principal = self._cadastro_principal(obj)
        if principal is None:
            return None
        return bool(principal.allow_whatsapp)

    def get_codigo(self, obj):
        if not getattr(obj, "pk", None):
            return ""
        return formatar_codigo_cliente(obj.pk)

    def get_dados_cadastro(self, obj):
        if not getattr(obj, "pk", None):
            return None
        dados = montar_dados_cadastro(obj)
        historico = historico_cadastros(obj)
        if historico.get("linhas"):
            dados["historico_cadastros"] = historico["linhas"]
        if historico.get("primeiro_cadastro"):
            dados["primeiro_cadastro"] = historico["primeiro_cadastro"]
        return dados

    def validate_cpf(self, value):
        digitos = somente_digitos_documento(value)
        if not digitos:
            return ""
        atual = somente_digitos_documento(getattr(self.instance, "cpf", "")) if self.instance else ""
        if self.instance is not None and digitos == atual:
            return value
        if not cpf_valido(digitos):
            raise serializers.ValidationError("CPF inválido. Verifique os dígitos.")
        return value

    def _validar_documento_unico(self, field_name, value):
        if field_name != "cpf":
            return super()._validar_documento_unico(field_name, value)
        if not cpf_valido(value):
            return value
        info = localizar_cpf(value, exclude_pk=self.instance.pk if self.instance else None)
        if info:
            raise serializers.ValidationError({field_name: mensagem_cpf_existente(info)})
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is not None or not cadastro_exige_cpf():
            return attrs
        if cpf_valido(attrs.get("cpf")):
            return attrs
        motivo = str((self.initial_data or {}).get("cpf_dispensa_motivo") or "").strip()
        if motivo and usuario_pode_dispensar_cpf(self.context.get("request")):
            self._cpf_dispensa_motivo = motivo[:300]
            attrs["cpf"] = ""
            return attrs
        raise serializers.ValidationError(
            {"cpf": "Informe um CPF válido. A clínica exige CPF no cadastro de novos clientes."},
        )

    def create(self, validated_data):
        from tenants.middleware import get_current_loja_id

        with transaction.atomic():
            travar_cpf_paciente(get_current_loja_id(), validated_data.get("cpf"))
            if cpf_valido(validated_data.get("cpf")):
                self._validar_documento_unico("cpf", validated_data.get("cpf"))
            paciente = super().create(validated_data)
            motivo = getattr(self, "_cpf_dispensa_motivo", "")
            if motivo:
                from django.utils import timezone

                request = self.context.get("request")
                usuario = getattr(request, "user", None)
                paciente.cpf_dispensa_motivo = motivo
                paciente.cpf_dispensa_em = timezone.now()
                if usuario is not None and getattr(usuario, "is_authenticated", False):
                    paciente.cpf_dispensa_usuario_id = usuario.id
                    paciente.cpf_dispensa_usuario_nome = (
                        usuario.get_full_name() or usuario.username or ""
                    )[:150]
                paciente.save(update_fields=[
                    "cpf_dispensa_motivo",
                    "cpf_dispensa_em",
                    "cpf_dispensa_usuario_id",
                    "cpf_dispensa_usuario_nome",
                ])
            return paciente

    def update(self, instance, validated_data):
        from tenants.middleware import get_current_loja_id

        with transaction.atomic():
            if "cpf" in validated_data and cpf_valido(validated_data.get("cpf")):
                travar_cpf_paciente(get_current_loja_id(), validated_data.get("cpf"))
                self._validar_documento_unico("cpf", validated_data.get("cpf"))
            return super().update(instance, validated_data)


class PatientPrazoPagamentoSerializer(serializers.ModelSerializer):
    """Política de prazo de pagamento do paciente (configurada só pelo admin).

    Valida a coerência entre o modo escolhido e o campo correspondente:
    - DIAS_APOS exige prazo_pagamento_dias.
    - DIA_FIXO exige prazo_pagamento_dia_mes.
    - SEMANAL não pede número: vence 7 dias depois.
    - '' (sem prazo) limpa os dois campos.
    """

    tem_prazo_pagamento = serializers.BooleanField(read_only=True)
    prazo_opcao_id = serializers.IntegerField(allow_null=True, read_only=True)
    prazo_opcao_nome = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = [
            "id",
            "prazo_pagamento_modo",
            "prazo_pagamento_dias",
            "prazo_pagamento_dia_mes",
            "prazo_opcao_id",
            "prazo_opcao_nome",
            "tem_prazo_pagamento",
        ]
        read_only_fields = ["id", "tem_prazo_pagamento", "prazo_opcao_id", "prazo_opcao_nome"]

    def get_prazo_opcao_nome(self, obj) -> str:
        opcao = getattr(obj, "prazo_opcao", None)
        if opcao is None:
            return ""
        return opcao.nome or ""

    def validate(self, attrs):
        modo = attrs.get("prazo_pagamento_modo", getattr(self.instance, "prazo_pagamento_modo", ""))
        dias = attrs.get("prazo_pagamento_dias", getattr(self.instance, "prazo_pagamento_dias", None))
        dia_mes = attrs.get("prazo_pagamento_dia_mes", getattr(self.instance, "prazo_pagamento_dia_mes", None))

        if modo == Patient.PRAZO_MODO_DIAS_APOS:
            if not dias or int(dias) < 1:
                raise serializers.ValidationError(
                    {"prazo_pagamento_dias": "Informe a quantidade de dias após finalizar (mínimo 1)."},
                )
            attrs["prazo_pagamento_dia_mes"] = None
        elif modo == Patient.PRAZO_MODO_DIA_FIXO:
            if not dia_mes or not (1 <= int(dia_mes) <= 28):
                raise serializers.ValidationError(
                    {"prazo_pagamento_dia_mes": "Informe o dia fixo do mês (1 a 28)."},
                )
            attrs["prazo_pagamento_dias"] = None
        elif modo == Patient.PRAZO_MODO_SEMANAL:
            attrs["prazo_pagamento_dias"] = None
            attrs["prazo_pagamento_dia_mes"] = None
        elif modo in ("", Patient.PRAZO_MODO_SEM):
            attrs["prazo_pagamento_modo"] = Patient.PRAZO_MODO_SEM
            attrs["prazo_pagamento_dias"] = None
            attrs["prazo_pagamento_dia_mes"] = None
        else:
            raise serializers.ValidationError({"prazo_pagamento_modo": "Modo de prazo inválido."})
        return attrs


class PatientAnamneseSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.nome", read_only=True)

    class Meta:
        model = PatientAnamnese
        fields = [
            "id", "patient", "patient_name",
            "queixa_principal", "historico_medico", "medicamentos_uso", "alergias",
            "condicoes_clinicas", "tipo_pele", "pressao_arterial", "peso", "altura",
            "observacoes", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at", "patient", "patient_name"]

    @staticmethod
    def _empty_decimal_to_none(value):
        if value in ("", None):
            return None
        return value

    def validate_peso(self, value):
        return self._empty_decimal_to_none(value)

    def validate_altura(self, value):
        return self._empty_decimal_to_none(value)
