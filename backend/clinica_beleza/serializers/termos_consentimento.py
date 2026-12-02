"""Serializers — biblioteca de termos de consentimento."""
from rest_framework import serializers

from ..models import Procedure, TermoConsentimentoConfig, TermoConsentimentoTemplate
from ..models.termos_consentimento import TIPO_INTERATIVO, TIPO_SIMPLES
from ..termos_consentimento_service import (
    ProcedimentoJaTemTermo,
    criar_versao_template,
    nome_sem_anadem,
    normalizar_secoes,
    vincular_procedimentos_ao_termo,
)


class TermoConsentimentoTemplateSerializer(serializers.ModelSerializer):
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)
    procedimentos = serializers.SerializerMethodField()
    procedimento_id = serializers.IntegerField(required=False, allow_null=True)
    procedimento_ids = serializers.ListField(
        child=serializers.IntegerField(), required=False, allow_null=True, allow_empty=True,
    )
    procedimentos_count = serializers.SerializerMethodField()
    versao_atual = serializers.SerializerMethodField()
    pode_excluir = serializers.SerializerMethodField()
    documentos_count = serializers.SerializerMethodField()

    class Meta:
        model = TermoConsentimentoTemplate
        exclude = ["loja_id"]

    def get_procedimentos(self, obj):
        return [
            {"id": p.id, "nome": p.nome}
            for p in Procedure.objects.filter(termo_template_id=obj.id, is_active=True).order_by("nome")
        ]

    def get_procedimentos_count(self, obj):
        return Procedure.objects.filter(termo_template_id=obj.id, is_active=True).count()

    def get_versao_atual(self, obj):
        from ..termos_consentimento_service import ultima_versao_template

        versao = ultima_versao_template(obj)
        if not versao:
            return None
        return {
            "id": versao.id,
            "versao": versao.versao,
            "created_at": versao.created_at,
            "created_by_id": versao.created_by_id,
        }

    def get_documentos_count(self, obj):
        from ..termos_consentimento_service import contar_documentos_do_template

        return contar_documentos_do_template(obj)

    def get_pode_excluir(self, obj):
        return self.get_documentos_count(obj) == 0

    def to_representation(self, instance):
        data = super().to_representation(instance)
        procs = data.get("procedimentos") or []
        data["procedimento_id"] = procs[0]["id"] if len(procs) == 1 else None
        data["procedimento_ids"] = [p["id"] for p in procs]
        return data

    def validate_nome(self, value):
        nome = nome_sem_anadem(value)
        if not nome:
            raise serializers.ValidationError("Informe o nome do termo.")
        return nome

    def validate(self, attrs):
        tipo = attrs.get("tipo") or getattr(self.instance, "tipo", TIPO_SIMPLES)
        if tipo == TIPO_INTERATIVO:
            secoes = normalizar_secoes(attrs.get("secoes", getattr(self.instance, "secoes", [])))
            if not secoes:
                raise serializers.ValidationError(
                    {"secoes": "Inclua pelo menos uma seção no TCLE Interativo."},
                )
            attrs["secoes"] = secoes
        ids = self._ids_informados(attrs)
        if not self.instance and not ids:
            raise serializers.ValidationError(
                {"procedimento_ids": "Selecione ao menos um procedimento para este termo."},
            )
        return attrs

    @staticmethod
    def _ids_informados(attrs):
        """Lista de ids a vincular, ou None se o payload não mexe nos vínculos."""
        if "procedimento_ids" in attrs and attrs["procedimento_ids"] is not None:
            return list(attrs["procedimento_ids"])
        if "procedimento_id" in attrs:
            pid = attrs["procedimento_id"]
            return [pid] if pid else []
        if "procedimento_ids" in attrs:
            return []
        return None

    def create(self, validated_data):
        ids = self._ids_informados(validated_data)
        validated_data.pop("procedimento_id", None)
        validated_data.pop("procedimento_ids", None)
        obj = super().create(validated_data)
        self._aplicar_vinculo(obj, ids)
        criar_versao_template(obj, created_by_id=self._usuario_id())
        return obj

    def update(self, instance, validated_data):
        ids = self._ids_informados(validated_data)
        validated_data.pop("procedimento_id", None)
        validated_data.pop("procedimento_ids", None)
        obj = super().update(instance, validated_data)
        if ids is not None:
            self._aplicar_vinculo(obj, ids)
        # Só grava versão nova se conteúdo/regras mudaram (vínculos e is_active não contam).
        criar_versao_template(obj, created_by_id=self._usuario_id())
        return obj

    def _usuario_id(self) -> int | None:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        uid = getattr(user, "id", None) if getattr(user, "is_authenticated", False) else None
        return int(uid) if uid else None

    def _aplicar_vinculo(self, obj, ids):
        try:
            vincular_procedimentos_ao_termo(obj, ids)
        except (ProcedimentoJaTemTermo, ValueError) as exc:
            raise serializers.ValidationError({"procedimento_ids": str(exc)}) from exc


class TermoConsentimentoConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = TermoConsentimentoConfig
        fields = ["pdf_cabecalho", "logo_assinatura_tamanho", "logo_assinatura_intensidade"]

    def validate_logo_assinatura_tamanho(self, value):
        if value < 30 or value > 100:
            raise serializers.ValidationError("Escolha um tamanho entre 30 e 100.")
        return value

    def validate_logo_assinatura_intensidade(self, value):
        if value < 5 or value > 80:
            raise serializers.ValidationError("Escolha uma intensidade entre 5 e 80.")
        return value
