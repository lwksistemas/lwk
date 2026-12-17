"""Service layer para documentos clínicos: renderização de templates,
criação de documentos durante consulta e agregação do prontuário.
"""
import re
from types import SimpleNamespace

from django.utils.timezone import localtime, now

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

_PLACEHOLDER_WELL_FORMED = re.compile(r"\{\{[a-z0-9_]+\}\}", re.IGNORECASE)
# Inclui tentativas malformadas comuns em modelos antigos: {nome}}, {{nome}, {nome}
_PLACEHOLDER_ATTEMPT = re.compile(r"\{+[a-z0-9_]+\}+", re.IGNORECASE)


def _loja_do_contexto(ctx):
    loja = ctx.get("loja")
    if loja is not None:
        return loja
    consulta = ctx.get("consulta")
    loja_id = getattr(consulta, "loja_id", None) or getattr(ctx.get("professional"), "loja_id", None)
    if not loja_id:
        return None
    try:
        from superadmin.models import Loja

        return Loja.objects.using("default").filter(pk=loja_id).first()
    except Exception:
        return None


def _endereco_loja(loja) -> str:
    if not loja:
        return ""
    from clinica_beleza.recibo.loja_recibo import _formatar_endereco_loja

    try:
        return _formatar_endereco_loja(loja) or ""
    except Exception:
        partes = [
            getattr(loja, "logradouro", "") or "",
            getattr(loja, "numero", "") or "",
            getattr(loja, "bairro", "") or "",
            getattr(loja, "cidade", "") or "",
            getattr(loja, "uf", "") or "",
        ]
        return ", ".join(p for p in partes if p)


def _telefone_loja(loja) -> str:
    if not loja:
        return ""
    try:
        from superadmin.loja_utils import contato_publico_loja

        tel, _email = contato_publico_loja(loja)
        return tel or ""
    except Exception:
        return getattr(loja, "telefone_contato", "") or ""


def _consulta_data(ctx) -> str:
    consulta = ctx.get("consulta")
    if consulta is None:
        return ""
    for attr in ("data_inicio", "appointment_date", "created_at"):
        valor = getattr(consulta, attr, None)
        if not valor:
            continue
        try:
            if getattr(valor, "tzinfo", None) is not None:
                return localtime(valor).strftime("%d/%m/%Y")
            return valor.strftime("%d/%m/%Y")
        except Exception:
            try:
                return str(valor)[:10]
            except Exception:
                return ""
    return ""


def _consulta_hora(ctx) -> str:
    consulta = ctx.get("consulta")
    if consulta is None:
        return ""
    for attr in ("data_inicio", "appointment_date", "created_at"):
        valor = getattr(consulta, attr, None)
        if not valor or not hasattr(valor, "hour"):
            continue
        try:
            if getattr(valor, "tzinfo", None) is not None:
                valor = localtime(valor)
            return valor.strftime("%H:%M")
        except Exception:
            continue
    return ""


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
    "{{consulta_procedimento}}": lambda ctx: (
        ctx["consulta"].procedure.nome if getattr(ctx.get("consulta"), "procedure", None) else ""
    ),
    "{{clinica_nome}}": lambda ctx: getattr(_loja_do_contexto(ctx), "nome", "") or "",
    "{{clinica_endereco}}": lambda ctx: _endereco_loja(_loja_do_contexto(ctx)),
    "{{clinica_telefone}}": lambda ctx: _telefone_loja(_loja_do_contexto(ctx)),
    "{{consulta_data}}": _consulta_data,
    "{{consulta_hora}}": _consulta_hora,
}


def placeholders_conhecidos() -> set[str]:
    return set(PLACEHOLDERS.keys())


def placeholders_invalidos(conteudo: str) -> list[str]:
    """No cadastro do modelo: tokens desconhecidos ou malformados.

    Placeholders conhecidos (``{{paciente_nome}}`` etc.) são permitidos no modelo.
    Exemplo inválido: ``{profissional_conselho}}``.
    """
    if not conteudo:
        return []
    conhecidos = placeholders_conhecidos()
    return sorted(
        {
            match.group(0)
            for match in _PLACEHOLDER_ATTEMPT.finditer(conteudo)
            if match.group(0) not in conhecidos
        },
    )


def placeholders_residuais(conteudo: str) -> list[str]:
    """No texto final (prévia renderizada / emissão): qualquer placeholder ainda presente."""
    if not conteudo:
        return []
    return sorted({match.group(0) for match in _PLACEHOLDER_ATTEMPT.finditer(conteudo)})


def contexto_preview_ficticio() -> dict:
    """Dados de exemplo claramente identificados para prévia fora do atendimento."""
    return {
        "patient": SimpleNamespace(
            nome="[Exemplo] Nome do Paciente",
            cpf="000.000.000-00",
            data_nascimento="01/01/1990",
        ),
        "professional": SimpleNamespace(
            nome="[Exemplo] Nome do Profissional",
            registro_profissional="00000",
            conselho="CRM",
            formatar_conselho=lambda: "CRM-SP 00000",
        ),
        "consulta": SimpleNamespace(
            procedure=SimpleNamespace(nome="[Exemplo] Procedimento"),
            data_inicio=now(),
            appointment_date=now(),
            created_at=now(),
            loja_id=None,
        ),
        "loja": SimpleNamespace(
            nome="[Exemplo] Nome da Clínica",
            logradouro="Rua Exemplo",
            numero="100",
            bairro="Centro",
            cidade="Cidade",
            uf="UF",
            telefone_contato="(00) 00000-0000",
            email_contato="",
            owner_telefone="",
            owner=None,
        ),
        "now": now(),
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
        - loja: opcional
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


def duplicar_template(template: DocumentTemplate) -> DocumentTemplate:
    """Cria cópia ativa do modelo com sufixo no nome."""
    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    manager = DocumentTemplate.objects
    if tenant_db and tenant_db != "default":
        manager = manager.using(tenant_db)
    base = (template.nome or "Modelo").strip()
    novo_nome = f"{base} (cópia)"
    if len(novo_nome) > 200:
        novo_nome = novo_nome[:200]
    return manager.create(
        professional_id=template.professional_id,
        nome=novo_nome,
        tipo=template.tipo,
        descricao=getattr(template, "descricao", "") or "",
        conteudo=template.conteudo,
        is_active=True,
        loja_id=template.loja_id,
    )


def template_em_uso(template: DocumentTemplate) -> bool:
    return DocumentoClinico.objects.filter(template_id=template.id).exists()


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

    residuais = placeholders_residuais(conteudo)
    if residuais:
        raise ValueError(
            "O documento ainda contém campos não preenchidos ou inválidos: "
            + ", ".join(residuais),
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


def criar_documento_paciente(
    *,
    patient,
    professional,
    tipo: str,
    conteudo: str,
    template=None,
    titulo: str = "",
) -> DocumentoClinico:
    """Emite receita ou pedido de exame no prontuário, sem consulta nem cobrança."""
    if tipo not in ("receituario", "pedido_exame"):
        raise ValueError("No prontuário, só receita e pedido de exame podem ser emitidos por aqui.")
    if professional is None:
        raise ValueError("Profissional não encontrado para o usuário logado.")
    if not (conteudo or "").strip():
        raise ValueError("Informe o conteúdo do documento.")

    residuais = placeholders_residuais(conteudo)
    if residuais:
        raise ValueError(
            "O documento ainda contém campos não preenchidos ou inválidos: "
            + ", ".join(residuais),
        )

    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    manager = DocumentoClinico.objects
    if tenant_db and tenant_db != "default":
        manager = manager.using(tenant_db)
    return manager.create(
        consulta=None,
        patient=patient,
        professional=professional,
        template=template,
        tipo=tipo,
        titulo=titulo,
        conteudo=conteudo,
        loja_id=getattr(patient, "loja_id", None) or getattr(professional, "loja_id", None),
    )


def listar_prontuario_paciente(patient_id: int, secao: str = None) -> dict:
    """Agrega o prontuário do paciente por seções.

    Retorna dict com keys:
        - receituario: DocumentoClinico (tipo=receituario) + PrescricaoMemed
        - pedido_exame: DocumentoClinico (tipo=pedido_exame) + ResultadoExamePaciente
        - atestado: DocumentoClinico (tipo=atestado)
        - documento_personalizado: DocumentoClinico (tipo=documento_personalizado)
        - evolucao: ConsultaEvolucao
        - anamnese: PatientAnamnese

    Entram documentos de consultas concluídas ou em atendimento e os emitidos
    no prontuário, sem consulta. Documentos são ordenados do mais recente
    para o mais antigo (Requisito 3.3).

    Se `secao` for informada, retorna apenas a seção solicitada (Requisito 3.4).
    """
    from django.db.models import Q

    # Status de consulta válidos para exibição no prontuário
    STATUS_PRONTUARIO = ["COMPLETED", "IN_PROGRESS"]
    visivel = Q(consulta__status__in=STATUS_PRONTUARIO) | Q(consulta__isnull=True)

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
                visivel,
                patient_id=patient_id,
                tipo="receituario",
            ).select_related("professional", "consulta").order_by("-created_at"),
        )
        prontuario["receituario"] = docs_receituario + memed_por_secao["receituario"]

    # --- Pedido de Exame + análises + Memed de exames ---
    if secao is None or secao == "pedido_exame":
        docs_exame = list(
            DocumentoClinico.objects.filter(
                visivel,
                patient_id=patient_id,
                tipo="pedido_exame",
            ).select_related("professional", "consulta").order_by("-created_at"),
        )
        resultados_exame = list(
            ResultadoExamePaciente.objects.filter(visivel, patient_id=patient_id)
            .select_related("consulta", "consulta__professional", "professional")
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
                visivel,
                patient_id=patient_id,
                tipo="atestado",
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
                visivel,
                patient_id=patient_id,
                tipo="documento_personalizado",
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

    # --- Anamnese: a ficha atual e as preservadas na unificação ---
    if secao is None or secao == "anamnese":
        anamneses = list(
            PatientAnamnese.objects.filter(patient_id=patient_id).order_by("created_at", "id")
        )
        atual = next((item for item in anamneses if not item.cadastro_origem_id), None)
        prontuario["anamneses"] = anamneses
        prontuario["anamnese"] = atual or (anamneses[0] if anamneses else None)

    return prontuario
