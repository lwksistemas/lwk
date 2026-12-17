"""Funções públicas de geração de PDF do prontuário."""
import logging
from io import BytesIO
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from ..documento_service import listar_prontuario_paciente
from ..models import (
    ConsultaEvolucao,
    ConsultaProdutoUtilizado,
    ConsultaTermoProcedimento,
    DocumentoClinico,
    PacienteFotoAcompanhamento,
    Patient,
    PatientAnamnese,
    PrescricaoMemed,
    ResultadoExamePaciente,
)
from ..pdf_common import finalize_pdf_com_timbrado
from .constants import MARGIN
from .elements import (
    _build_anamnese_elements,
    _build_atendimento_elements,
    _build_atendimento_fotos_elements,
    _build_atendimento_memed_refs_elements,
    _build_atendimento_resumo_chunks,
    _build_consulta_meta_elements,
    _build_documento_elements,
    _build_evolucao_elements,
    _build_identificacao_paciente,
    _build_prescricao_memed_elements,
    _build_produtos_consulta_elements,
    _build_resultado_exame_elements,
    _build_termo_consentimento_resumo_elements,
)
from .header import _build_header_elements, _resolver_cabecalho, get_top_margin
from .styles import _get_styles

logger = logging.getLogger(__name__)


class _NumberedCanvas(canvas.Canvas):
    """Canvas com numeração de páginas no rodapé e identificação nas páginas seguintes."""

    patient_label: str = ""
    atendimento_label: str = ""
    # Distância do topo da página até o início da área útil (igual ao topMargin do doc).
    top_margin: float = MARGIN
    # Base Y da linha "Página X de Y" — subir com timbrado para ficar acima da faixa inferior.
    footer_base_y: float = 6 * mm

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_page_number(total)
            super().showPage()
        super().save()

    def _draw_continuacao(self):
        """Nome do paciente / atendimento — só a partir da 2ª página, abaixo do timbrado."""
        if self._pageNumber <= 1:
            return
        partes: list[str] = []
        nome = (getattr(self, "patient_label", "") or "").strip()
        atendimento = (getattr(self, "atendimento_label", "") or "").strip()
        if nome:
            partes.append(nome)
        if atendimento:
            partes.append(f"Atendimento #{atendimento}")
        if not partes:
            return
        texto = " · ".join(partes)
        if len(texto) > 95:
            texto = texto[:92] + "…"
        # Logo/timbrado ocupa o topo; desenha perto do fim da margem superior (área útil).
        top = float(getattr(self, "top_margin", None) or MARGIN)
        y = A4[1] - top + 3.5 * mm
        self.setFont("Helvetica", 7)
        self.setFillGray(0.45)
        self.drawString(MARGIN, y, texto)

    def _draw_page_number(self, total: int):
        from django.utils import timezone

        self._draw_continuacao()
        page = self._pageNumber
        impresso = timezone.localtime(timezone.now()).strftime("%d/%m/%Y %H:%M")
        base = float(getattr(self, "footer_base_y", None) or (6 * mm))
        emissao = getattr(self, "texto_emissao", None)
        if not emissao:
            emissao = f"Cópia impressa em {impresso}."
        else:
            emissao = str(emissao).format(impresso=impresso)
        rodape = getattr(self, "texto_rodape", None) or (
            "Documento confidencial — uso exclusivo da clínica e do paciente."
        )
        self.setFont("Helvetica", 7)
        self.setFillGray(0.35)
        self.drawCentredString(A4[0] / 2, base + 8 * mm, emissao)
        self.drawCentredString(A4[0] / 2, base + 4 * mm, rodape)
        self.drawCentredString(A4[0] / 2, base, f"Página {page} de {total}")


def make_numbered_canvas(
    patient_label: str = "",
    atendimento_label: str = "",
    top_margin: float | None = None,
    footer_base_y: float | None = None,
    texto_emissao: str | None = None,
    texto_rodape: str | None = None,
):
    """Factory para SimpleDocTemplate (canvasmaker) com identificação do paciente.

    ``texto_emissao`` pode usar ``{impresso}``. Sem esses textos, o rodapé do
    prontuário permanece o atual.
    """

    class _Canvas(_NumberedCanvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.patient_label = (patient_label or "").strip()
            self.atendimento_label = (atendimento_label or "").strip()
            self.top_margin = float(top_margin) if top_margin is not None else float(MARGIN)
            self.footer_base_y = (
                float(footer_base_y) if footer_base_y is not None else float(6 * mm)
            )
            self.texto_emissao = texto_emissao
            self.texto_rodape = texto_rodape

    return _Canvas


def _flowables_documento_prontuario(item, styles) -> list:
    """Flowables de um documento/prescrição/resultado (sem KeepTogether)."""
    if isinstance(item, PrescricaoMemed):
        return _build_prescricao_memed_elements(item, styles)
    if isinstance(item, ResultadoExamePaciente):
        return _build_resultado_exame_elements(item, styles)
    if isinstance(item, DocumentoClinico):
        return list(_build_documento_elements(item, styles)) + [Spacer(1, 4 * mm)]
    raise TypeError(f"tipo não suportado: {type(item).__name__}")


def _append_documento_prontuario(elements: list, item, styles) -> None:
    """Inclui um item mantendo título+corpo+assinatura juntos quando couber."""
    try:
        fluxo = _flowables_documento_prontuario(item, styles)
        # Análises longas já vêm em KeepTogether por indicador — não reembrulhar tudo.
        if isinstance(item, ResultadoExamePaciente):
            for el in fluxo:
                elements.append(el)
        else:
            elements.append(KeepTogether(fluxo))
    except Exception as exc:
        logger.exception("Falha ao incluir item no PDF do prontuário: %s", type(item).__name__)
        item_id = getattr(item, "id", None)
        rotulo = f"#{item_id}" if item_id is not None else type(item).__name__
        elements.append(
            KeepTogether(
                [
                    Paragraph(
                        f"<b>Documento {xml_escape(str(rotulo))} não pôde ser incluído na exportação:</b> "
                        f"{xml_escape(str(exc))}",
                        styles["DocBody"],
                    ),
                    Spacer(1, 4 * mm),
                ]
            )
        )


def _append_secao_com_blocos(
    elements: list,
    titulo: str,
    blocos: list[list],
    styles,
    *,
    vazio: str,
    omitir_se_vazia: bool = False,
    espaco_apos: float | None = None,
) -> None:
    """Título da seção cola no primeiro bloco — evita título isolado no fim da página."""
    titulo_p = Paragraph(titulo, styles["SectionTitle"])
    gap = 2 * mm if espaco_apos is None else espaco_apos
    if not blocos:
        if omitir_se_vazia:
            return
        elements.append(KeepTogether([titulo_p, Paragraph(vazio, styles["DocBody"])]))
        if gap:
            elements.append(Spacer(1, gap))
        return
    def _emitir_bloco(bloco: list, *, com_titulo: bool = False) -> None:
        if not bloco:
            return
        # Análises de exame / fotos já trazem KeepTogether internos.
        if any(isinstance(x, KeepTogether) for x in bloco):
            if com_titulo:
                # Cola só o título ao primeiro KeepTogether interno.
                primeiro_kt = next(x for x in bloco if isinstance(x, KeepTogether))
                idx = bloco.index(primeiro_kt)
                prefixo = bloco[:idx]
                elements.append(KeepTogether([titulo_p, *prefixo, *list(primeiro_kt._content)]))
                for el in bloco[idx + 1:]:
                    elements.append(el)
            else:
                for el in bloco:
                    elements.append(el)
            return
        if com_titulo:
            elements.append(KeepTogether([titulo_p, *bloco]))
        else:
            elements.append(KeepTogether(bloco))

    primeiro, *resto = blocos
    _emitir_bloco(primeiro, com_titulo=True)
    for bloco in resto:
        _emitir_bloco(bloco, com_titulo=False)
    if gap:
        elements.append(Spacer(1, gap))


def _consultas_realizadas_para_prontuario(patient_id: int) -> list:
    """Mesma regra da aba Atendimento: concluídas (status/data_fim/agenda)."""
    from django.db.models import Q

    from clinica_beleza.models import Consulta

    return list(
        Consulta.objects.filter(patient_id=patient_id)
        .exclude(status="CANCELLED")
        .filter(
            Q(status="COMPLETED")
            | Q(data_fim__isnull=False)
            | Q(appointment__status="COMPLETED")
        )
        .select_related(
            "patient",
            "professional",
            "procedure",
            "protocol",
            "appointment",
        )
        .prefetch_related("appointment__appointment_procedures__procedure")
        .order_by("-data_inicio", "-id")
    )

_ROTULOS_ARQUIVO_SECAO = {
    "evolucao": "Evolucao",
    "anamnese": "Anamnese",
    "receituario": "Receituario",
    "pedido_exame": "Exames",
    "atestado": "Atestado",
    "documento_personalizado": "Atendimento",
    "protocolo": "Protocolo",
}


def slug_nome_arquivo_paciente(nome_paciente: str) -> str:
    """LUIZ_HENRIQUE_FELIX — sem CPF/diagnóstico; espaços → underline."""
    from django.utils.text import slugify

    slug = (slugify(nome_paciente or "") or "cliente").replace("-", "_")[:60].strip("_")
    return (slug or "cliente").upper()


def content_disposition_pdf(filename: str) -> str:
    """inline + filename ASCII e filename* UTF-8 para o download usar o nome certo."""
    from urllib.parse import quote

    safe = (filename or "documento.pdf").replace('"', "").replace("\n", "").replace("\r", "")
    ascii_name = safe.encode("ascii", "ignore").decode("ascii") or "documento.pdf"
    return f"inline; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(safe)}"


def nome_arquivo_pdf_prontuario(nome_paciente: str, secao: str | None = None) -> str:
    """Prontuario_NOME.pdf ou Evolucao_NOME.pdf (seção)."""
    from django.utils.text import slugify

    nome = slug_nome_arquivo_paciente(nome_paciente)
    secao_key = (secao or "").strip().lower()
    if secao_key:
        rotulo = _ROTULOS_ARQUIVO_SECAO.get(secao_key) or (
            (slugify(secao_key) or "secao").replace("-", "_").title()
        )
        return f"{rotulo}_{nome}.pdf"
    return f"Prontuario_{nome}.pdf"


def nome_arquivo_pdf_comparacao_fotos(nome_paciente: str) -> str:
    return f"Comparacao_Fotos_{slug_nome_arquivo_paciente(nome_paciente)}.pdf"


def nome_arquivo_pdf_consulta_secao(consulta, secao: str) -> str:
    """Atendimento_056_LUIZ_HENRIQUE_FELIX_2026-08-27.pdf (número + data quando houver)."""
    from clinica_beleza.prontuario_pdf.elements import _numero_atendimento

    secao_key = (secao or "atendimento").strip().lower()
    if secao_key in ("evolucoes",):
        secao_key = "evolucao"
    rotulo = {
        "atendimento": "Atendimento",
        "produtos": "Produtos",
        "anamnese": "Anamnese",
        "evolucao": "Evolucao",
    }.get(secao_key, "Atendimento")

    patient = getattr(consulta, "patient", None)
    nome = slug_nome_arquivo_paciente(getattr(patient, "nome", "") if patient else "")
    numero = (_numero_atendimento(consulta) or "").strip()
    from datetime import date, datetime

    data_ref = getattr(consulta, "data_inicio", None) or getattr(
        getattr(consulta, "appointment", None), "date", None
    )
    data_str = ""
    if data_ref is not None:
        try:
            from django.utils import timezone as dj_tz

            if isinstance(data_ref, datetime):
                if dj_tz.is_aware(data_ref):
                    data_ref = dj_tz.localtime(data_ref)
                data_str = data_ref.strftime("%Y-%m-%d")
            elif isinstance(data_ref, date):
                data_str = data_ref.isoformat()
            else:
                data_str = str(data_ref)[:10]
        except Exception:
            data_str = ""

    partes = [rotulo]
    if numero:
        partes.append(numero)
    partes.append(nome)
    if data_str:
        partes.append(data_str)
    return "_".join(partes) + ".pdf"


SECOES_CONSULTA_PDF = {
    "atendimento": "Atendimento",
    "produtos": "Produtos utilizados",
    "anamnese": "Anamnese",
    "evolucao": "Evolução",
    "evolucoes": "Evolução",
}


def _finalize_pdf_bytes(loja_id: int, buffer: BytesIO) -> BytesIO:
    """Aplica papel timbrado de fundo quando configurado para a loja."""
    tipo_cab, dados_cab = _resolver_cabecalho(loja_id)
    return finalize_pdf_com_timbrado(buffer, tipo_cab, dados_cab)


def _build_pdf(
    loja_id: int,
    elements: list,
    *,
    patient_label: str = "",
    atendimento_label: str = "",
) -> BytesIO:
    """Monta PDF com cabeçalho (logo/texto) e mescla timbrado se houver."""
    buffer = BytesIO()
    styles = _get_styles()
    top = get_top_margin(loja_id)
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=top,
        bottomMargin=MARGIN + 10 * mm,
    )
    all_elements = []
    all_elements.extend(_build_header_elements(loja_id, styles))
    all_elements.extend(elements)
    doc.build(
        all_elements,
        canvasmaker=make_numbered_canvas(
            patient_label, atendimento_label, top_margin=top,
        ),
    )
    buffer.seek(0)
    return _finalize_pdf_bytes(loja_id, buffer)


def gerar_pdf_prescricao_memed(prescricao) -> BytesIO:
    """Gera PDF de uma prescrição Memed com timbrado da clínica (fallback local)."""
    styles = _get_styles()
    loja_id = prescricao.loja_id
    elements = _build_prescricao_memed_elements(prescricao, styles)
    patient = getattr(prescricao, "patient", None)
    return _build_pdf(
        loja_id,
        elements,
        patient_label=getattr(patient, "nome", "") or "",
    )


def gerar_pdf_documento(documento) -> BytesIO:
    """Gera PDF individual de um DocumentoClinico com timbrado da clínica.
    Retorna BytesIO pronto para resposta HTTP.
    """
    styles = _get_styles()
    loja_id = documento.loja_id
    elements = _build_documento_elements(documento, styles)
    patient = getattr(documento, "patient", None)
    return _build_pdf(
        loja_id,
        elements,
        patient_label=getattr(patient, "nome", "") or "",
    )


def gerar_pdf_consulta_secao(consulta, secao: str) -> BytesIO:
    """Gera PDF de uma seção da consulta (atendimento, produtos, anamnese, evolução).
    Usa logo ou papel timbrado da loja, igual aos documentos clínicos.
    """
    secao = (secao or "atendimento").strip().lower()
    if secao not in SECOES_CONSULTA_PDF:
        raise ValueError(f"Seção inválida: {secao}")

    if not consulta or not getattr(consulta, "pk", None):
        raise ValueError("Consulta não encontrada.")

    loja_id = consulta.loja_id
    styles = _get_styles()
    titulo = SECOES_CONSULTA_PDF[secao]
    elements = _build_consulta_meta_elements(consulta, titulo, styles)
    patient = getattr(consulta, "patient", None)
    patient_label = getattr(patient, "nome", "") or ""
    from clinica_beleza.prontuario_pdf.elements import _numero_atendimento

    atendimento_label = _numero_atendimento(consulta)

    if secao == "atendimento":
        # Snapshot clínico só desta consulta (sem embutir PDF Memed assinado).
        vazios: list[str] = []

        elements.extend(_build_atendimento_elements(consulta, styles))
        elements.append(Spacer(1, 1 * mm))

        evolucoes = list(
            ConsultaEvolucao.objects
            .filter(consulta_id=consulta.pk)
            .select_related("professional", "consulta")
            .order_by("created_at"),
        )
        if evolucoes:
            for ev in evolucoes:
                elements.append(KeepTogether(_build_evolucao_elements(ev, styles, compact=True)))
        else:
            vazios.append("evolução")

        produtos = list(
            ConsultaProdutoUtilizado.objects
            .filter(consulta_id=consulta.pk)
            .select_related("produto")
            .order_by("created_at"),
        )
        if produtos:
            elements.append(KeepTogether(_build_produtos_consulta_elements(produtos, styles)))
            elements.append(Spacer(1, 1 * mm))
        else:
            vazios.append("estoque")

        # Mesma ordem da janela: API lista por -created_at (mais recente primeiro).
        fotos = list(
            PacienteFotoAcompanhamento.objects
            .filter(consulta_id=consulta.pk)
            .order_by("-created_at", "-id"),
        )
        if fotos:
            elements.extend(_build_atendimento_fotos_elements(fotos, styles))
        else:
            vazios.append("fotografias")

        prescricoes = list(
            PrescricaoMemed.objects
            .filter(consulta_id=consulta.pk)
            .order_by("created_at"),
        )
        if prescricoes:
            elements.extend(_build_atendimento_memed_refs_elements(prescricoes, styles))
        else:
            vazios.append("Memed")

        resultados = list(
            ResultadoExamePaciente.objects
            .filter(consulta_id=consulta.pk)
            .order_by("created_at"),
        )
        if resultados:
            for resultado in resultados:
                elements.append(KeepTogether(_build_resultado_exame_elements(resultado, styles)))
        else:
            vazios.append("exames")

        documentos = list(
            DocumentoClinico.objects
            .filter(consulta_id=consulta.pk)
            .select_related("professional")
            .order_by("created_at"),
        )
        if documentos:
            for documento in documentos:
                elements.append(KeepTogether(_build_documento_elements(documento, styles)))
        else:
            vazios.append("documentos clínicos")

        # Termos só deste atendimento (consulta_id) — referência, sem embutir PDF assinado.
        termos = list(
            ConsultaTermoProcedimento.objects
            .filter(consulta_id=consulta.pk)
            .select_related("procedure", "procedure__termo_template", "consulta")
            .prefetch_related("assinaturas")
            .order_by("procedure__nome"),
        )
        if termos:
            _append_secao_com_blocos(
                elements,
                "Termos de consentimento",
                [_build_termo_consentimento_resumo_elements(t, styles) for t in termos],
                styles,
                vazio="Nenhum termo de consentimento vinculado a este atendimento.",
                espaco_apos=1 * mm,
            )
        else:
            vazios.append("termos de consentimento")

        if vazios:
            # Parágrafo curto + KeepTogether: evita página só com a última palavra.
            lista = ", ".join(vazios)
            extra = ""
            if "estoque" in vazios:
                extra = " Itens só na evolução ficam no texto dela."
            elements.append(
                KeepTogether(
                    [
                        Paragraph(
                            f"<i>Sem registro: {xml_escape(lista)}.</i>"
                            f"{xml_escape(extra)}",
                            styles["DocConfidencial"],
                        )
                    ]
                )
            )
    elif secao == "produtos":
        produtos = list(
            ConsultaProdutoUtilizado.objects
            .filter(consulta_id=consulta.pk)
            .select_related("produto")
            .order_by("created_at"),
        )
        elements.extend(_build_produtos_consulta_elements(produtos, styles))
    elif secao == "anamnese":
        anamneses = list(
            PatientAnamnese.objects.filter(patient_id=consulta.patient_id).order_by("created_at", "id")
        )
        if anamneses:
            # Título já vem de _build_consulta_meta_elements(…, "Anamnese", …).
            for anamnese in anamneses:
                elements.extend(_build_anamnese_elements(anamnese, styles, include_title=False))
        else:
            elements.append(Paragraph("Nenhuma anamnese registrada.", styles["DocBody"]))
    elif secao in ("evolucao", "evolucoes"):
        evolucoes = list(
            ConsultaEvolucao.objects
            .filter(consulta_id=consulta.pk)
            .select_related("professional")
            .order_by("created_at"),
        )
        if evolucoes:
            for ev in evolucoes:
                elements.append(KeepTogether(_build_evolucao_elements(ev, styles)))
        else:
            elements.append(Paragraph("Nenhuma evolução registrada nesta consulta.", styles["DocBody"]))

    # Data de impressão e paginação ficam no rodapé do canvas (_NumberedCanvas).
    return _build_pdf(
        loja_id,
        elements,
        patient_label=patient_label,
        atendimento_label=atendimento_label,
    )


def gerar_pdf_secao(patient_id: int, secao: str) -> BytesIO:
    """Gera PDF com todos os documentos de uma seção do prontuário.
    Retorna BytesIO pronto para resposta HTTP.
    """
    buffer = BytesIO()
    styles = _get_styles()

    # Obter paciente para resolver loja_id
    patient = Patient.objects.filter(id=patient_id).first()
    if not patient:
        raise ValueError(f"Paciente {patient_id} não encontrado.")

    loja_id = patient.loja_id
    top = get_top_margin(loja_id)

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=top,
        bottomMargin=MARGIN + 10 * mm,
    )

    elements = []

    # Cabeçalho da clínica
    elements.extend(_build_header_elements(loja_id, styles))

    # Título da seção
    secao_titles = {
        "receituario": "Receituário",
        "pedido_exame": "Exames e resultados",
        "atestado": "Atestados",
        "documento_personalizado": "Atendimento",
        "anamnese": "Anamnese",
        "evolucao": "Evolução",
    }
    titulo_secao = secao_titles.get(secao, secao.capitalize())
    elements.append(Paragraph(
        f"Prontuário — {patient.nome}",
        styles["SectionTitle"],
    ))
    elements.append(Paragraph(titulo_secao, styles["DocTitle"]))
    elements.append(Spacer(1, 2 * mm))
    elements.extend(_build_identificacao_paciente(patient, styles))
    elements.append(Spacer(1, 2 * mm))

    # Dados da seção
    prontuario = listar_prontuario_paciente(patient_id, secao=secao)
    dados = prontuario.get(secao)

    if secao == "anamnese":
        fichas = prontuario.get("anamneses")
        if fichas is None:
            fichas = [dados] if dados else []
        if fichas:
            # Título da seção já foi impresso acima — evita "Anamnese" duplicado.
            for ficha in fichas:
                elements.extend(_build_anamnese_elements(ficha, styles, include_title=False))
        else:
            elements.append(Paragraph("Nenhuma anamnese registrada.", styles["DocBody"]))
    elif secao == "evolucao":
        if dados:
            for evolucao in dados:
                bloco = _build_evolucao_elements(evolucao, styles)
                elements.append(KeepTogether(bloco))
        else:
            elements.append(Paragraph("Nenhuma evolução registrada.", styles["DocBody"]))
    elif secao in ("receituario", "pedido_exame", "atestado", "documento_personalizado"):
        if dados:
            for item in dados:
                _append_documento_prontuario(elements, item, styles)
        else:
            elements.append(Paragraph("Nenhum documento registrado nesta seção.", styles["DocBody"]))
    elif dados:
        for item in dados:
            _append_documento_prontuario(elements, item, styles)
    else:
        elements.append(Paragraph("Nenhum documento registrado nesta seção.", styles["DocBody"]))

    doc.build(
        elements,
        canvasmaker=make_numbered_canvas(
            getattr(patient, "nome", "") or "",
            top_margin=top,
        ),
    )
    buffer.seek(0)
    return _finalize_pdf_bytes(loja_id, buffer)


def gerar_pdf_prontuario_completo(patient_id: int) -> BytesIO:
    """Gera PDF com prontuário completo (todas as seções).

    Integra o histórico de atendimentos (consultas realizadas) com as mesmas
    fontes/vínculos dos PDFs individuais. Não embute PDF Memed assinado.
    """
    buffer = BytesIO()
    styles = _get_styles()

    patient = Patient.objects.filter(id=patient_id).first()
    if not patient:
        raise ValueError(f"Paciente {patient_id} não encontrado.")

    loja_id = patient.loja_id
    top = get_top_margin(loja_id)

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=top,
        bottomMargin=MARGIN + 10 * mm,
    )

    elements = []
    elements.extend(_build_header_elements(loja_id, styles))
    elements.append(
        Paragraph(
            f"Prontuário Completo — {patient.nome}",
            styles["SectionTitle"],
        )
    )
    elements.append(Spacer(1, 1 * mm))
    elements.extend(_build_identificacao_paciente(patient, styles))
    elements.append(Spacer(1, 1 * mm))

    prontuario = listar_prontuario_paciente(patient_id)

    # 1) Anamnese — sem título duplicado
    anamneses = prontuario.get("anamneses")
    if anamneses is None:
        unica = prontuario.get("anamnese")
        anamneses = [unica] if unica else []
    if anamneses:
        _append_secao_com_blocos(
            elements,
            "Anamnese",
            [_build_anamnese_elements(item, styles, include_title=False) for item in anamneses],
            styles,
            vazio="Nenhuma anamnese registrada.",
        )
    else:
        _append_secao_com_blocos(
            elements, "Anamnese", [], styles, vazio="Nenhuma anamnese registrada.",
        )

    # 2) Histórico de atendimentos (consultas realizadas)
    consultas = _consultas_realizadas_para_prontuario(patient_id)
    blocos_atend: list[list] = []
    for consulta in consultas:
        chunks = _build_atendimento_resumo_chunks(consulta, styles)
        if not chunks:
            continue
        # Primeiro chunk do atendimento cola no título da seção só no 1º atendimento.
        blocos_atend.extend(chunks)
    _append_secao_com_blocos(
        elements,
        "Atendimentos",
        blocos_atend,
        styles,
        vazio="Nenhum atendimento realizado neste prontuário.",
    )

    # 3) Evoluções clínicas
    evolucoes = prontuario.get("evolucao") or []
    _append_secao_com_blocos(
        elements,
        "Evolução",
        [_build_evolucao_elements(ev, styles) for ev in evolucoes],
        styles,
        vazio="Nenhuma evolução registrada.",
    )

    # 3b) Termos de consentimento (referência — não embute PDF assinado)
    from clinica_beleza.models import ConsultaTermoProcedimento

    termos = list(
        ConsultaTermoProcedimento.objects.filter(consulta__patient_id=patient_id)
        .exclude(consulta__status="CANCELLED")
        .select_related(
            "consulta",
            "procedure",
            "procedure__termo_template",
        )
        .prefetch_related("assinaturas")
        .order_by("-consulta__data_inicio", "-id")
    )
    _append_secao_com_blocos(
        elements,
        "Termos de consentimento",
        [_build_termo_consentimento_resumo_elements(t, styles) for t in termos],
        styles,
        vazio="Nenhum termo de consentimento vinculado a este prontuário.",
        omitir_se_vazia=True,
    )

    # 4–6) Documentos por tipo (Memed = resumo textual; original permanece na Memed)
    secoes_docs = (
        ("receituario", "Receituário", "Nenhum receituário registrado nesta seção.", False),
        ("pedido_exame", "Exames e resultados", "Nenhum exame ou resultado nesta seção.", False),
        ("atestado", "Atestados", "Nenhum atestado ou declaração nesta seção.", False),
        (
            "documento_personalizado",
            "Outros documentos clínicos",
            "Nenhum outro documento clínico nesta seção.",
            True,  # omitir seção vazia evita página final sem conteúdo clínico
        ),
    )
    for secao_key, secao_titulo, vazio, omitir_vazia in secoes_docs:
        itens = prontuario.get(secao_key) or []
        blocos_docs: list[list] = []
        for item in itens:
            try:
                blocos_docs.append(_flowables_documento_prontuario(item, styles))
            except Exception as exc:
                logger.exception("Falha ao montar item do prontuário completo")
                item_id = getattr(item, "id", None)
                blocos_docs.append(
                    [
                        Paragraph(
                            f"<b>Documento #{item_id}</b> não pôde ser incluído: "
                            f"{xml_escape(str(exc))}",
                            styles["DocBody"],
                        )
                    ]
                )
        _append_secao_com_blocos(
            elements,
            secao_titulo,
            blocos_docs,
            styles,
            vazio=vazio,
            omitir_se_vazia=omitir_vazia,
            espaco_apos=2 * mm,
        )

    # Remove spacer final residual (evita página em branco no fim).
    while elements and isinstance(elements[-1], Spacer):
        elements.pop()

    doc.build(
        elements,
        canvasmaker=make_numbered_canvas(
            getattr(patient, "nome", "") or "",
            top_margin=top,
        ),
    )
    buffer.seek(0)
    return _finalize_pdf_bytes(loja_id, buffer)
