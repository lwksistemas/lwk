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
    _build_consulta_meta_elements,
    _build_documento_elements,
    _build_evolucao_elements,
    _build_identificacao_paciente,
    _build_prescricao_memed_elements,
    _build_produtos_consulta_elements,
    _build_resultado_exame_elements,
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
        self.setFont("Helvetica", 7)
        self.setFillGray(0.35)
        self.drawCentredString(
            A4[0] / 2,
            14 * mm,
            f"Cópia impressa em {impresso}.",
        )
        self.drawCentredString(
            A4[0] / 2,
            10 * mm,
            "Documento confidencial — uso exclusivo da clínica e do paciente.",
        )
        self.drawCentredString(
            A4[0] / 2,
            6 * mm,
            f"Página {page} de {total}",
        )


def make_numbered_canvas(
    patient_label: str = "",
    atendimento_label: str = "",
    top_margin: float | None = None,
):
    """Factory para SimpleDocTemplate (canvasmaker) com identificação do paciente."""

    class _Canvas(_NumberedCanvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.patient_label = (patient_label or "").strip()
            self.atendimento_label = (atendimento_label or "").strip()
            self.top_margin = float(top_margin) if top_margin is not None else float(MARGIN)

    return _Canvas


def _append_documento_prontuario(elements: list, item, styles) -> None:
    """Inclui um item do prontuário no PDF; em falha, registra aviso (não omite em silêncio)."""
    try:
        if isinstance(item, PrescricaoMemed):
            elements.extend(_build_prescricao_memed_elements(item, styles))
        elif isinstance(item, ResultadoExamePaciente):
            elements.extend(_build_resultado_exame_elements(item, styles))
        elif isinstance(item, DocumentoClinico):
            elements.extend(_build_documento_elements(item, styles))
            elements.append(Spacer(1, 4 * mm))
        else:
            raise TypeError(f"tipo não suportado: {type(item).__name__}")
    except Exception as exc:
        logger.exception("Falha ao incluir item no PDF do prontuário: %s", type(item).__name__)
        item_id = getattr(item, "id", None)
        rotulo = f"#{item_id}" if item_id is not None else type(item).__name__
        elements.append(
            Paragraph(
                f"<b>Documento {xml_escape(str(rotulo))} não pôde ser incluído na exportação:</b> "
                f"{xml_escape(str(exc))}",
                styles["DocBody"],
            )
        )
        elements.append(Spacer(1, 4 * mm))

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
        anamnese = PatientAnamnese.objects.filter(patient_id=consulta.patient_id).first()
        if anamnese:
            elements.extend(_build_anamnese_elements(anamnese, styles))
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
        if dados:
            elements.extend(_build_anamnese_elements(dados, styles))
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

    # Título do prontuário
    elements.append(Paragraph(
        f"Prontuário Completo — {patient.nome}",
        styles["SectionTitle"],
    ))
    elements.append(Spacer(1, 2 * mm))
    elements.extend(_build_identificacao_paciente(patient, styles))
    elements.append(Spacer(1, 2 * mm))

    # Obter todos os dados
    prontuario = listar_prontuario_paciente(patient_id)

    secoes_ordem = [
        ("anamnese", "Anamnese"),
        ("receituario", "Receituário"),
        ("pedido_exame", "Exames e resultados"),
        ("atestado", "Atestados"),
        ("documento_personalizado", "Atendimento"),
        ("evolucao", "Evolução"),
    ]

    for secao_key, secao_titulo in secoes_ordem:
        dados = prontuario.get(secao_key)

        # Título da seção
        elements.append(Paragraph(secao_titulo, styles["SectionTitle"]))

        if secao_key == "anamnese":
            if dados:
                elements.extend(_build_anamnese_elements(dados, styles))
            else:
                elements.append(Paragraph("Nenhuma anamnese registrada.", styles["DocBody"]))

        elif secao_key == "evolucao":
            if dados:
                for evolucao in dados:
                    elements.append(KeepTogether(_build_evolucao_elements(evolucao, styles)))
            else:
                elements.append(Paragraph("Nenhuma evolução registrada.", styles["DocBody"]))

        elif secao_key in ("receituario", "pedido_exame", "atestado", "documento_personalizado"):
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

        elements.append(Spacer(1, 6 * mm))

    doc.build(
        elements,
        canvasmaker=make_numbered_canvas(
            getattr(patient, "nome", "") or "",
            top_margin=top,
        ),
    )
    buffer.seek(0)
    return _finalize_pdf_bytes(loja_id, buffer)
