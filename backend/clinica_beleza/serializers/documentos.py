"""Serializers de documentos clínicos, templates e prontuário."""
from rest_framework import serializers

from ..codigo_cliente import formatar_codigo_cliente
from ..models import (
    DocumentoClinico,
    DocumentTemplate,
    PrescricaoMemed,
    ResultadoExamePaciente,
)


class DocumentTemplateSerializer(serializers.ModelSerializer):
    """Serializer para CRUD de templates de documentos clínicos.
    - professional é associado automaticamente ao profissional do request na criação.
    - is_active pode ser alterado no update (reativar/inativar).
    """

    TIPOS_PERMITIDOS = ["receituario", "pedido_exame", "atestado", "documento_personalizado"]

    professional = serializers.PrimaryKeyRelatedField(read_only=True)
    em_uso = serializers.SerializerMethodField()

    class Meta:
        model = DocumentTemplate
        fields = [
            "id", "professional", "nome", "tipo", "descricao", "conteudo",
            "is_active", "em_uso", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "professional", "em_uso", "created_at", "updated_at"]

    def get_em_uso(self, obj) -> bool:
        cache = self.context.get("em_uso_ids")
        if cache is not None:
            return obj.id in cache
        return DocumentoClinico.objects.filter(template_id=obj.id).exists()

    def validate_nome(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("O nome do template não pode ser vazio.")
        return value.strip()

    def validate_tipo(self, value):
        if value not in self.TIPOS_PERMITIDOS:
            raise serializers.ValidationError(
                f'Tipo inválido. Valores permitidos: {", ".join(self.TIPOS_PERMITIDOS)}',
            )
        return value

    def validate_descricao(self, value):
        return (value or "").strip()

    def create(self, validated_data):
        request = self.context.get("request")
        if request and hasattr(request, "professional"):
            validated_data["professional"] = request.professional
        validated_data.pop("is_active", None)  # criação sempre ativa
        return super().create(validated_data)


class DocumentoClinicoSerializer(serializers.ModelSerializer):
    """Serializer para documentos clínicos da consulta.
    Para criação (POST): aceita template_id (opcional), tipo e conteudo.
    """

    TIPOS_PERMITIDOS = ["receituario", "pedido_exame", "atestado", "documento_personalizado"]

    consulta = serializers.PrimaryKeyRelatedField(read_only=True)
    patient = serializers.PrimaryKeyRelatedField(read_only=True)
    professional = serializers.PrimaryKeyRelatedField(read_only=True)
    template_id = serializers.PrimaryKeyRelatedField(
        queryset=DocumentTemplate.objects.all(),
        source="template",
        write_only=True,
        required=False,
        allow_null=True,
    )
    professional_name = serializers.CharField(source="professional.nome", read_only=True, default=None)
    template_name = serializers.CharField(source="template.nome", read_only=True, default=None)

    class Meta:
        model = DocumentoClinico
        fields = [
            "id", "consulta", "patient", "professional", "professional_name",
            "template", "template_id", "template_name",
            "tipo", "titulo", "conteudo", "created_at",
        ]
        read_only_fields = ["id", "consulta", "patient", "professional", "created_at", "template"]

    def validate_tipo(self, value):
        if value not in self.TIPOS_PERMITIDOS:
            raise serializers.ValidationError(
                f'Tipo inválido. Valores permitidos: {", ".join(self.TIPOS_PERMITIDOS)}',
            )
        return value

    def validate_template_id(self, value):
        if value is None:
            return value
        if not value.is_active:
            raise serializers.ValidationError("O template selecionado está inativo.")
        request = self.context.get("request")
        if request and hasattr(request, "professional") and value.professional_id != request.professional.id:
            raise serializers.ValidationError(
                "O template selecionado não pertence ao profissional atual.",
            )
        return value


class ProntuarioSectionSerializer(serializers.Serializer):
    """Serializer de resposta para prontuário agrupado por seção.
    Formata o dict retornado por listar_prontuario_paciente().
    """

    receituario = serializers.SerializerMethodField()
    pedido_exame = serializers.SerializerMethodField()
    atestado = serializers.SerializerMethodField()
    documento_personalizado = serializers.SerializerMethodField()
    evolucao = serializers.SerializerMethodField()
    anamnese = serializers.SerializerMethodField()
    anamneses = serializers.SerializerMethodField()

    def _consulta_numero(self, consulta) -> str | None:
        if consulta is None:
            return None
        display = getattr(consulta, "numero_display", None)
        if display:
            return str(display)
        numero = getattr(consulta, "numero", None)
        if numero is None:
            return None
        return str(numero).zfill(3)

    def _serialize_documento(self, doc):
        return {
            "id": doc.id,
            "tipo": doc.tipo,
            "titulo": doc.titulo,
            "conteudo": doc.conteudo,
            "profissional_nome": doc.professional.nome if doc.professional else None,
            "consulta_id": doc.consulta_id,
            "consulta_numero": self._consulta_numero(getattr(doc, "consulta", None)),
            "data": doc.created_at.isoformat() if doc.created_at else None,
            "tipo_fonte": "documento_clinico",
            "origem": "Documento clínico",
        }

    def _serialize_prescricao(self, presc):
        from ..documento_texto import sanitizar_declaracao_comparecimento_exibicao
        from ..memed_classificacao import classificar_secao_prescricao_memed, titulo_prescricao_memed

        secao = classificar_secao_prescricao_memed(presc)
        titulo = titulo_prescricao_memed(presc)
        # Resumo só para consulta na UI — não altera PrescricaoMemed nem o PDF Memed.
        bruto = presc.resumo or ""
        if secao == "atestado" or "declara" in titulo.casefold() or "comparecimento" in titulo.casefold():
            paciente = getattr(presc, "patient", None)
            bruto = sanitizar_declaracao_comparecimento_exibicao(
                bruto,
                cpf_paciente=getattr(paciente, "cpf", "") or "",
                professional=getattr(presc, "professional", None),
            )
        return {
            "id": presc.id,
            "tipo": secao,
            "titulo": titulo,
            "conteudo": bruto,
            "profissional_nome": presc.professional.nome if presc.professional else None,
            "consulta_id": presc.consulta_id,
            "consulta_numero": self._consulta_numero(getattr(presc, "consulta", None)),
            "data": presc.created_at.isoformat() if presc.created_at else None,
            "tipo_fonte": "prescricao_memed",
            "pdf_url": presc.pdf_url,
            "origem": "Memed (resumo de consulta)",
        }

    def _conteudo_resultado_exame(self, resultado):
        texto = (resultado.sugestao_texto or "").strip()
        if texto:
            return texto
        linhas = []
        for item in (resultado.marcadores or [])[:30]:
            if not isinstance(item, dict):
                continue
            nome = (item.get("nome") or item.get("codigo") or "—").strip()
            valor = item.get("valor")
            unidade = (item.get("unidade") or "").strip()
            status = (item.get("status") or "").strip()
            partes = [nome]
            if valor is not None:
                partes.append(f"{valor} {unidade}".strip())
            if status:
                partes.append(f"({status})")
            linhas.append(" · ".join(partes))
        if linhas:
            return "\n".join(linhas)
        return (resultado.nome_arquivo or "Resultado de exame importado").strip()

    def _serialize_resultado_exame(self, resultado):
        profissional = None
        consulta = getattr(resultado, "consulta", None)
        if getattr(resultado, "professional", None):
            profissional = resultado.professional.nome
        elif consulta is not None and getattr(consulta, "professional", None):
            profissional = consulta.professional.nome
        arquivo = (resultado.nome_arquivo or "").strip()
        titulo = "Análise automatizada de exame"
        if arquivo:
            titulo = f"{titulo} — {arquivo}"
        return {
            "id": resultado.id,
            "tipo": "resultado_exame",
            "titulo": titulo,
            "conteudo": self._conteudo_resultado_exame(resultado),
            "profissional_nome": profissional,
            "consulta_id": resultado.consulta_id,
            "consulta_numero": self._consulta_numero(consulta),
            "data": resultado.created_at.isoformat() if resultado.created_at else None,
            "tipo_fonte": "resultado_exame",
            "pdf_url": resultado.pdf_url or "",
            "nome_arquivo": arquivo,
            "origem": "Análise automatizada de apoio",
        }

    def _procedimentos_evolucao(self, evo) -> list[str]:
        nomes: list[str] = []
        vistos: set[str] = set()

        def _add(nome: str | None) -> None:
            texto = (nome or "").strip()
            if not texto:
                return
            chave = texto.casefold()
            if chave in vistos:
                return
            vistos.add(chave)
            nomes.append(texto)

        _add(getattr(evo, "procedimento_realizado", None))
        consulta = getattr(evo, "consulta", None)
        if consulta is None:
            return nomes
        appointment = getattr(consulta, "appointment", None)
        if appointment is not None:
            try:
                for ap in appointment.appointment_procedures.all():
                    proc = getattr(ap, "procedure", None)
                    _add(getattr(proc, "nome", None))
            except Exception:
                pass
        proc = getattr(consulta, "procedure", None)
        _add(getattr(proc, "nome", None))
        return nomes

    def _serialize_evolucao(self, evo):
        consulta = getattr(evo, "consulta", None)
        procedimentos = self._procedimentos_evolucao(evo)
        return {
            "id": evo.id,
            "descricao": evo.descricao,
            "procedimento_realizado": evo.procedimento_realizado,
            "procedimentos": procedimentos,
            "produtos_utilizados": evo.produtos_utilizados,
            "orientacoes": evo.orientacoes,
            "satisfacao": getattr(evo, "satisfacao", None),
            "conteudo": evo.descricao or "",
            "profissional_nome": evo.professional.nome if evo.professional else None,
            "consulta_id": evo.consulta_id,
            "consulta_numero": self._consulta_numero(consulta),
            "data": evo.created_at.isoformat() if evo.created_at else None,
            "tipo_fonte": "evolucao",
        }

    def _situacao_anamnese(self, anamnese) -> str:
        """Em branco | Preenchimento parcial | Completa (inclui peso/altura)."""
        texto_keys = (
            "queixa_principal",
            "historico_medico",
            "medicamentos_uso",
            "alergias",
            "condicoes_clinicas",
            "tipo_pele",
            "pressao_arterial",
            "observacoes",
        )
        preenchidos = 0
        total = len(texto_keys) + 2  # peso + altura
        for key in texto_keys:
            if str(getattr(anamnese, key, "") or "").strip():
                preenchidos += 1
        if getattr(anamnese, "peso", None) is not None:
            preenchidos += 1
        if getattr(anamnese, "altura", None) is not None:
            preenchidos += 1
        if preenchidos == 0:
            return "Em branco"
        if preenchidos >= total:
            return "Completa"
        return "Preenchimento parcial"

    def _serialize_anamnese(self, anamnese):
        if anamnese is None:
            return None
        return {
            "id": anamnese.id,
            "queixa_principal": anamnese.queixa_principal,
            "historico_medico": anamnese.historico_medico,
            "medicamentos_uso": anamnese.medicamentos_uso,
            "alergias": anamnese.alergias,
            "condicoes_clinicas": anamnese.condicoes_clinicas,
            "tipo_pele": anamnese.tipo_pele,
            "pressao_arterial": anamnese.pressao_arterial,
            "peso": str(anamnese.peso) if anamnese.peso is not None else None,
            "altura": str(anamnese.altura) if anamnese.altura is not None else None,
            "observacoes": anamnese.observacoes,
            "conteudo": anamnese.queixa_principal or "",
            "profissional_nome": None,
            "consulta_id": None,
            "data": anamnese.created_at.isoformat() if anamnese.created_at else None,
            "tipo_fonte": "anamnese",
            "tipo_ficha": "Ficha clínica",
            "situacao_preenchimento": self._situacao_anamnese(anamnese),
            "updated_at": anamnese.updated_at.isoformat() if anamnese.updated_at else None,
            "created_at": anamnese.created_at.isoformat() if anamnese.created_at else None,
            "cadastro_origem_id": anamnese.cadastro_origem_id,
            "cadastro_origem_codigo": (
                formatar_codigo_cliente(anamnese.cadastro_origem_id) if anamnese.cadastro_origem_id else ""
            ),
            "codigo_cadastro": formatar_codigo_cliente(anamnese.patient_id),
        }

    def get_receituario(self, obj):
        items = obj.get("receituario", [])
        result = []
        for item in items:
            if isinstance(item, DocumentoClinico):
                result.append(self._serialize_documento(item))
            elif isinstance(item, PrescricaoMemed):
                result.append(self._serialize_prescricao(item))
        return result

    def get_pedido_exame(self, obj):
        result = []
        for item in obj.get("pedido_exame", []):
            if isinstance(item, ResultadoExamePaciente):
                result.append(self._serialize_resultado_exame(item))
            elif isinstance(item, PrescricaoMemed):
                result.append(self._serialize_prescricao(item))
            elif isinstance(item, DocumentoClinico):
                result.append(self._serialize_documento(item))
        return result

    def get_atestado(self, obj):
        result = []
        for item in obj.get("atestado", []):
            if isinstance(item, PrescricaoMemed):
                result.append(self._serialize_prescricao(item))
            elif isinstance(item, DocumentoClinico):
                result.append(self._serialize_documento(item))
        return result

    def get_documento_personalizado(self, obj):
        return [self._serialize_documento(doc) for doc in obj.get("documento_personalizado", [])]

    def get_evolucao(self, obj):
        return [self._serialize_evolucao(evo) for evo in obj.get("evolucao", [])]

    def get_anamnese(self, obj):
        return self._serialize_anamnese(obj.get("anamnese"))

    def get_anamneses(self, obj):
        return [self._serialize_anamnese(item) for item in obj.get("anamneses") or [] if item is not None]
