"""Service layer para documentos clínicos: renderização de templates,
criação de documentos durante consulta e agregação do prontuário.
"""
from django.utils.timezone import now

from .documento_texto import (
    MODELO_DECLARACAO_COMPARECIMENTO,
    NOME_TEMPLATE_DECLARACAO_COMPARECIMENTO,
    categoria_atendimento_profissional,
    formatar_cpf_exibicao,
)
from .models import (
    Consulta,
    ConsultaEvolucao,
    DocumentoClinico,
    DocumentTemplate,
    PatientAnamnese,
    PrescricaoMemed,
    ResultadoExamePaciente,
)

# ---------------------------------------------------------------------------
# Placeholders suportados nos templates de documentos clínicos
# ---------------------------------------------------------------------------

PLACEHOLDERS = {
    "{{paciente_nome}}": lambda ctx: ctx["patient"].nome,
    "{{paciente_cpf}}": lambda ctx: formatar_cpf_exibicao(ctx["patient"].cpf or ""),
    "{{paciente_data_nascimento}}": lambda ctx: str(ctx["patient"].data_nascimento or ""),
    "{{profissional_nome}}": lambda ctx: ctx["professional"].nome,
    "{{profissional_registro}}": lambda ctx: ctx["professional"].registro_profissional or "",
    "{{profissional_conselho}}": lambda ctx: (
        ctx["professional"].formatar_conselho()
        if hasattr(ctx["professional"], "formatar_conselho")
        else (ctx["professional"].conselho or "")
    ),
    "{{categoria_atendimento}}": lambda ctx: categoria_atendimento_profissional(ctx["professional"]),
    "{{data_atual}}": lambda ctx: ctx["now"].strftime("%d/%m/%Y"),
    "{{consulta_procedimento}}": lambda ctx: ctx["consulta"].procedure.nome if ctx["consulta"].procedure else "",
}


def garantir_template_declaracao_comparecimento(professional, *, loja_id=None) -> DocumentTemplate | None:
    """Cria (se faltar) o modelo LWK de declaração — não altera templates existentes.

    Usado para novos documentos; não reescreve conteúdo já personalizado pelo profissional.
    """
    if professional is None:
        return None
    loja = loja_id if loja_id is not None else getattr(professional, "loja_id", None)
    qs = DocumentTemplate.objects.filter(
        professional=professional,
        tipo="atestado",
        nome=NOME_TEMPLATE_DECLARACAO_COMPARECIMENTO,
        is_active=True,
    )
    if loja is not None:
        qs = qs.filter(loja_id=loja)
    existente = qs.first()
    if existente:
        return existente

    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    manager = DocumentTemplate.objects
    if tenant_db and tenant_db != "default":
        manager = manager.using(tenant_db)
    return manager.create(
        professional=professional,
        nome=NOME_TEMPLATE_DECLARACAO_COMPARECIMENTO,
        tipo="atestado",
        conteudo=MODELO_DECLARACAO_COMPARECIMENTO,
        is_active=True,
        loja_id=loja,
    )


def render_template(template_content: str, context: dict) -> str:
    """Substitui placeholders no conteúdo do template pelos valores reais do contexto.

    O `context` deve conter as chaves:
        - patient: instância de Patient
        - professional: instância de Professional
        - consulta: instância de Consulta
        - now: datetime (opcional, usa now() se ausente)
    """
    if "now" not in context:
        context["now"] = now()

    result = template_content
    for placeholder, resolver in PLACEHOLDERS.items():
        if placeholder in result:
            try:
                value = resolver(context)
            except (AttributeError, KeyError, TypeError):
                value = ""
            result = result.replace(placeholder, str(value))
    return result


def criar_documento(
    *,
    consulta: Consulta,
    professional,
    tipo: str,
    conteudo: str,
    template=None,
    titulo: str = "",
) -> DocumentoClinico:
    """Cria um DocumentoClinico vinculado à consulta.

    Regras:
        - A consulta deve estar com status IN_PROGRESS.
        - Lança ValueError se a consulta não estiver em atendimento.
    """
    if consulta.status != "IN_PROGRESS":
        raise ValueError(
            "Documentos clínicos só podem ser criados durante uma consulta em atendimento (IN_PROGRESS).",
        )

    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    manager = DocumentoClinico.objects
    if tenant_db and tenant_db != "default":
        manager = manager.using(tenant_db)
    documento = manager.create(
        consulta=consulta,
        patient=consulta.patient,
        professional=professional,
        template=template,
        tipo=tipo,
        titulo=titulo,
        conteudo=conteudo,
        loja_id=consulta.loja_id,
    )
    return documento


def listar_prontuario_paciente(patient_id: int, secao: str = None) -> dict:
    """Agrega o prontuário do paciente por seções.

    Retorna dict com keys:
        - receituario: DocumentoClinico (tipo=receituario) + PrescricaoMemed
        - pedido_exame: DocumentoClinico (tipo=pedido_exame) + ResultadoExamePaciente
        - atestado: DocumentoClinico (tipo=atestado)
        - documento_personalizado: DocumentoClinico (tipo=documento_personalizado)
        - evolucao: ConsultaEvolucao
        - anamnese: PatientAnamnese

    Apenas documentos de consultas com status COMPLETED ou IN_PROGRESS são incluídos
    (Requisito 3.2). Documentos são ordenados cronologicamente do mais recente
    para o mais antigo (Requisito 3.3).

    Se `secao` for informada, retorna apenas a seção solicitada (Requisito 3.4).
    """
    from django.db.models import Q

    # Status de consulta válidos para exibição no prontuário
    STATUS_PRONTUARIO = ["COMPLETED", "IN_PROGRESS"]

    prontuario = {}

    from .memed_classificacao import classificar_secao_prescricao_memed

    # Prescrições Memed: classificadas por sinais do payload (exame/atestado/receita).
    prescricoes_memed = list(
        PrescricaoMemed.objects.filter(
            Q(consulta__status__in=STATUS_PRONTUARIO) | Q(consulta__isnull=True),
            patient_id=patient_id,
        ).select_related("professional", "consulta", "patient").order_by("-created_at"),
    )
    memed_por_secao = {"receituario": [], "pedido_exame": [], "atestado": []}
    for presc in prescricoes_memed:
        destino = classificar_secao_prescricao_memed(presc)
        memed_por_secao.setdefault(destino, memed_por_secao["receituario"]).append(presc)

    # --- Receituário: DocumentoClinico + Memed classificada como receita ---
    if secao is None or secao == "receituario":
        docs_receituario = list(
            DocumentoClinico.objects.filter(
                patient_id=patient_id,
                tipo="receituario",
                consulta__status__in=STATUS_PRONTUARIO,
            ).select_related("professional", "consulta").order_by("-created_at"),
        )
        prontuario["receituario"] = docs_receituario + memed_por_secao["receituario"]

    # --- Pedido de Exame + análises + Memed de exames ---
    if secao is None or secao == "pedido_exame":
        docs_exame = list(
            DocumentoClinico.objects.filter(
                patient_id=patient_id,
                tipo="pedido_exame",
                consulta__status__in=STATUS_PRONTUARIO,
            ).select_related("professional", "consulta").order_by("-created_at"),
        )
        resultados_exame = list(
            ResultadoExamePaciente.objects.filter(
                patient_id=patient_id,
                consulta__status__in=STATUS_PRONTUARIO,
            )
            .select_related("consulta", "consulta__professional")
            .order_by("-created_at"),
        )
        misturados = docs_exame + resultados_exame + memed_por_secao["pedido_exame"]
        misturados.sort(
            key=lambda item: getattr(item, "created_at", None) or now(),
            reverse=True,
        )
        prontuario["pedido_exame"] = misturados

    # --- Atestado + declarações + Memed classificada como atestado ---
    if secao is None or secao == "atestado":
        docs_atestado = list(
            DocumentoClinico.objects.filter(
                patient_id=patient_id,
                tipo="atestado",
                consulta__status__in=STATUS_PRONTUARIO,
            ).select_related("professional", "consulta").order_by("-created_at"),
        )
        misturados_atestado = docs_atestado + memed_por_secao["atestado"]
        misturados_atestado.sort(
            key=lambda item: getattr(item, "created_at", None) or now(),
            reverse=True,
        )
        prontuario["atestado"] = misturados_atestado

    # --- Documento Personalizado (Atendimento) ---
    if secao is None or secao == "documento_personalizado":
        prontuario["documento_personalizado"] = list(
            DocumentoClinico.objects.filter(
                patient_id=patient_id,
                tipo="documento_personalizado",
                consulta__status__in=STATUS_PRONTUARIO,
            ).select_related("professional", "consulta").order_by("-created_at"),
        )

    # --- Evolução ---
    if secao is None or secao == "evolucao":
        prontuario["evolucao"] = list(
            ConsultaEvolucao.objects.filter(
                patient_id=patient_id,
                consulta__status__in=STATUS_PRONTUARIO,
            )
            .select_related(
                "professional",
                "consulta",
                "consulta__procedure",
                "consulta__appointment",
            )
            .prefetch_related("consulta__appointment__appointment_procedures__procedure")
            .order_by("-created_at"),
        )

    # --- Anamnese (não depende de consulta, é registro por paciente) ---
    if secao is None or secao == "anamnese":
        anamnese = PatientAnamnese.objects.filter(patient_id=patient_id).first()
        prontuario["anamnese"] = anamnese

    return prontuario
