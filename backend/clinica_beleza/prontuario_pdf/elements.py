"""Construção de elementos (parágrafos, seções) dos PDFs."""
import re
from xml.sax.saxutils import escape as xml_escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, Spacer

from .header import _linha_separadora


def _format_datetime_br(dt, fmt="%d/%m/%Y %H:%M"):
    """Datetime no fuso da clínica (America/Sao_Paulo), não UTC bruto do banco."""
    if not dt:
        return ""
    return timezone.localtime(dt).strftime(fmt)

def _formatar_conteudo_rich_text(conteudo: str) -> list:
    """Converte conteúdo de texto com formatação básica para fragmentos compatíveis
    com ReportLab Paragraph (XML tags).

    Suporta:
      - **texto** → <b>texto</b> (negrito)
      - *texto* → <i>texto</i> (itálico)
      - - item ou • item → bullet list item (prefixo •)
      - Linhas em branco → separador visual
      - Preserva <b>, <i>, <br/> já existentes no conteúdo
    """
    if not conteudo:
        return []

    linhas = conteudo.split("\n")
    fragmentos = []  # lista de tuplas: ('paragrafo'|'bullet'|'spacer', texto)

    for linha in linhas:
        stripped = linha.strip()
        if not stripped:
            fragmentos.append(("spacer", ""))
            continue

        # Verificar se é item de lista (- item, * item no início, ou • item)
        is_bullet = False
        bullet_text = stripped
        if re.match(r"^[-•]\s+", stripped):
            is_bullet = True
            bullet_text = re.sub(r"^[-•]\s+", "", stripped)
        elif re.match(r"^\*\s+", stripped) and not re.match(r"^\*[^*]+\*$", stripped):
            # * no início seguido de espaço é bullet (não confundir com *itálico*)
            is_bullet = True
            bullet_text = re.sub(r"^\*\s+", "", stripped)

        # Converter formatação markdown para XML ReportLab
        texto = bullet_text if is_bullet else stripped
        # **texto** → <b>texto</b> (processar antes de *)
        texto = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", texto)
        # *texto* → <i>texto</i> (só se não faz parte de **)
        texto = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", texto)

        if is_bullet:
            fragmentos.append(("bullet", texto))
        else:
            fragmentos.append(("paragrafo", texto))

    return fragmentos


def _blocos_sugestao_exame(sugestao: str) -> list[str]:
    """Parte sugestão em blocos por indicador (mantém sintomas/recomendações juntos)."""
    linhas = (sugestao or "").splitlines()
    if not linhas:
        return []
    blocos: list[list[str]] = []
    atual: list[str] = []
    for linha in linhas:
        stripped = linha.strip()
        # Novo indicador: "- Nome (status): valor" ou linha que inicia seção de alerta.
        novo = bool(re.match(r"^[-•]\s+\S+", stripped)) and (
            "sintomas possíveis" in stripped.casefold()
            or "recomenda" in stripped.casefold()
            or ":" in stripped
            or "(" in stripped
        )
        # Evita quebrar subtítulos "Sintomas possíveis:" / "Recomendações:" sozinhos.
        if novo and not stripped.casefold().startswith("sintomas") and not stripped.casefold().startswith("recomenda"):
            if atual:
                blocos.append(atual)
            atual = [linha]
        else:
            atual.append(linha)
    if atual:
        blocos.append(atual)
    return ["\n".join(b).strip() for b in blocos if "\n".join(b).strip()]


AVISO_ANALISE_AUTOMATIZADA_EXAME = (
    "Análise automatizada de apoio — não substitui o laudo ou o resultado original "
    "do laboratório, nem a avaliação do profissional."
)


def _build_resultado_exame_elements(resultado, styles):
    """Resumo da análise de exame no PDF do prontuário (seção Exames)."""
    from reportlab.platypus import KeepTogether

    elements = []
    arquivo = xml_escape((getattr(resultado, "nome_arquivo", None) or "").strip())
    titulo = "Análise automatizada de exame"
    if arquivo:
        titulo = f"{titulo} — {arquivo}"
    cabeca = [Paragraph(titulo, styles["DocTitle"])]
    cabeca.append(Paragraph(xml_escape(AVISO_ANALISE_AUTOMATIZADA_EXAME), styles["DocMeta"]))

    quando = _format_datetime_br(getattr(resultado, "created_at", None))
    if quando:
        cabeca.append(Paragraph(f"<b>Importado em:</b> {quando}", styles["DocMeta"]))
        cabeca.append(Spacer(1, 1 * mm))

    sugestao = (getattr(resultado, "sugestao_texto", None) or "").strip()
    if sugestao:
        blocos = _blocos_sugestao_exame(sugestao)
        if not blocos:
            blocos = [sugestao]
        # Prefácio (antes do 1º indicador) cola no título.
        primeiro = blocos[0]
        if not re.match(r"^[-•]\s+", primeiro.strip()):
            texto = xml_escape(primeiro).replace("\n", "<br/>")
            cabeca.append(Paragraph(texto, styles["DocBody"]))
            elements.append(KeepTogether(cabeca))
            resto = blocos[1:]
        else:
            elements.append(KeepTogether(cabeca))
            resto = blocos
        for bloco in resto:
            texto = xml_escape(bloco).replace("\n", "<br/>")
            elements.append(KeepTogether([Paragraph(texto, styles["DocBody"])]))
    else:
        marcadores = list(getattr(resultado, "marcadores", None) or [])
        if marcadores:
            elements.append(KeepTogether(cabeca))
            for item in marcadores[:40]:
                if not isinstance(item, dict):
                    continue
                nome = xml_escape(str(item.get("nome") or item.get("codigo") or "—"))
                valor = item.get("valor")
                unidade = xml_escape(str(item.get("unidade") or "").strip())
                status = xml_escape(str(item.get("status") or "").strip())
                linha = f"• {nome}: {valor} {unidade}".strip()
                if status:
                    linha = f"{linha} ({status})"
                sintomas = (item.get("sintomas") or item.get("sintomas_possiveis") or "").strip()
                recomenda = (item.get("recomendacoes") or item.get("recomendações") or "").strip()
                partes = [linha]
                if sintomas:
                    partes.append(f"Sintomas possíveis: {xml_escape(str(sintomas))}")
                if recomenda:
                    partes.append(f"Recomendações: {xml_escape(str(recomenda))}")
                elements.append(
                    KeepTogether([Paragraph("<br/>".join(partes), styles["DocBody"])])
                )
        else:
            cabeca.append(
                Paragraph(
                    "Arquivo importado — abra a análise completa na consulta. "
                    "Esta análise automatizada não é o laudo laboratorial original.",
                    styles["DocBody"],
                )
            )
            elements.append(KeepTogether(cabeca))

    elements.append(Spacer(1, 3 * mm))
    elements.append(_linha_separadora())
    elements.append(Spacer(1, 1 * mm))
    return elements


def _build_documento_elements(documento, styles, include_header=True):
    """Constrói elementos de um documento individual (DocumentoClinico)."""
    elements = []

    # Título do documento — PrescricaoMemed não tem .tipo; use o builder Memed.
    if hasattr(documento, "get_tipo_display"):
        tipo_display = documento.get_tipo_display()
    else:
        tipo_display = getattr(documento, "tipo", None) or "Documento"
    titulo = getattr(documento, "titulo", None) or tipo_display
    elements.append(Paragraph(xml_escape(str(titulo)), styles["DocTitle"]))

    # Conteúdo com formatação rich text preservada.
    # Atestados/declarações: limpeza só de exibição (não altera o registro).
    conteudo = documento.conteudo or ""
    tipo_doc = (getattr(documento, "tipo", "") or "").strip().lower()
    titulo_l = str(titulo).casefold()
    if tipo_doc == "atestado" or "declara" in titulo_l or "comparecimento" in titulo_l:
        from clinica_beleza.documento_texto import sanitizar_declaracao_comparecimento_exibicao

        paciente_doc = getattr(documento, "patient", None)
        conteudo = sanitizar_declaracao_comparecimento_exibicao(
            conteudo,
            cpf_paciente=getattr(paciente_doc, "cpf", "") or "",
            professional=getattr(documento, "professional", None),
        )
    fragmentos = _formatar_conteudo_rich_text(conteudo)

    bullet_style = ParagraphStyle(
        "DocBullet",
        parent=styles["DocBody"],
        leftIndent=8 * mm,
        bulletIndent=3 * mm,
        spaceBefore=1 * mm,
        spaceAfter=1 * mm,
    )

    for tipo_frag, texto in fragmentos:
        if tipo_frag == "spacer":
            elements.append(Spacer(1, 2 * mm))
        elif tipo_frag == "bullet":
            elements.append(Paragraph(f"•  {texto}", bullet_style))
        else:
            elements.append(Paragraph(texto, styles["DocBody"]))

    elements.append(Spacer(1, 4 * mm))

    # Rodapé do documento: profissional + data
    elements.append(_linha_separadora())
    elements.append(Spacer(1, 1 * mm))

    if documento.professional:
        rotulo = _rotulo_profissional(documento.professional)
        if rotulo:
            elements.append(Paragraph(f"Profissional: {rotulo}", styles["DocFooter"]))
        elements.append(Paragraph(_linha_assinatura_profissional(), styles["DocFooter"]))

    if documento.created_at:
        data_str = _format_datetime_br(documento.created_at)
        elements.append(Paragraph(f"Data: {data_str}", styles["DocFooter"]))

    return elements


def _build_evolucao_elements(evolucao, styles, *, compact: bool = False):
    """Constrói elementos para uma evolução clínica.

    compact=True reduz espaçamentos (PDF do atendimento individual).
    """
    elements = []
    gap = 1 * mm if compact else 3 * mm

    data_str = _format_datetime_br(evolucao.created_at)
    elements.append(Paragraph(f"Evolução — {data_str}", styles["DocTitle"]))

    consulta = getattr(evolucao, "consulta", None)
    numero = _numero_atendimento(consulta)
    if numero:
        elements.append(Paragraph(f"<b>Atendimento:</b> #{xml_escape(numero)}", styles["DocBody"]))

    if evolucao.descricao:
        elements.append(Paragraph(xml_escape(str(evolucao.descricao)).replace("\n", "<br/>"), styles["DocBody"]))

    procedimentos = _procedimentos_evolucao(evolucao)
    if procedimentos:
        lista = xml_escape(", ".join(procedimentos))
        rotulo = "Procedimentos" if len(procedimentos) > 1 else "Procedimento"
        elements.append(Paragraph(f"<b>{rotulo}:</b> {lista}", styles["DocBody"]))
    if evolucao.produtos_utilizados:
        elements.append(
            Paragraph(
                f"<b>Produtos:</b> {xml_escape(str(evolucao.produtos_utilizados))}",
                styles["DocBody"],
            )
        )
    if evolucao.orientacoes:
        elements.append(
            Paragraph(
                f"<b>Orientações:</b> {xml_escape(str(evolucao.orientacoes)).replace(chr(10), '<br/>')}",
                styles["DocBody"],
            )
        )

    elements.append(Spacer(1, gap))

    if evolucao.professional:
        rotulo = _rotulo_profissional(evolucao.professional)
        if rotulo:
            elements.append(Paragraph(f"Profissional: {rotulo}", styles["DocFooter"]))

    # Evolução não carrega assinatura eletrônica própria — não apresentar como assinado.
    elements.append(
        Paragraph(
            "Situação da assinatura: sem assinatura eletrônica válida neste registro. "
            "Cópia para consulta do histórico clínico.",
            styles["DocFooter"],
        )
    )
    elements.append(Paragraph(_linha_assinatura_profissional(), styles["DocFooter"]))

    elements.append(_linha_separadora())
    elements.append(Spacer(1, gap))

    return elements


def _assinatura_termo_por_tipo(termo, tipo: str) -> tuple[str, str]:
    """Retorna (situação, data/hora) só com base em registros reais de assinatura."""
    situacao = "Não assinada"
    data_hora = ""
    try:
        assinaturas = list(termo.assinaturas.filter(tipo=tipo).order_by("id"))
    except Exception:
        return situacao, data_hora
    if not assinaturas:
        return situacao, data_hora
    # Preferir a última efetivamente assinada; senão, a última pendente.
    firmadas = [a for a in assinaturas if getattr(a, "assinado", False)]
    alvo = firmadas[-1] if firmadas else assinaturas[-1]
    if getattr(alvo, "assinado", False):
        situacao = "Assinada"
        if getattr(alvo, "assinado_em", None):
            data_hora = _format_datetime_br(alvo.assinado_em)
    else:
        situacao = "Pendente"
    return situacao, data_hora


def _build_termo_consentimento_resumo_elements(termo, styles) -> list:
    """Referência textual ao termo — não embute PDF assinado nem altera registros."""
    from clinica_beleza.consentimento_service import STATUS_TERMO_DISPLAY

    elements = []
    consulta = getattr(termo, "consulta", None)
    procedure = getattr(termo, "procedure", None)
    numero = _numero_atendimento(consulta)
    proc_nome = xml_escape((getattr(procedure, "nome", None) or "Procedimento").strip())
    status = (getattr(termo, "status_assinatura_termo", None) or "rascunho").strip()
    status_geral = STATUS_TERMO_DISPLAY.get(status, status)

    titulo = "Termo de consentimento"
    if numero:
        titulo = f"{titulo} — Atendimento #{xml_escape(numero)}"
    elements.append(Paragraph(titulo, styles["DocTitle"]))
    elements.append(Paragraph(f"<b>Procedimento:</b> {proc_nome}", styles["DocBody"]))

    template = getattr(procedure, "termo_template", None) if procedure else None
    nome_termo = (
        (getattr(template, "nome", None) or "").strip()
        or (getattr(procedure, "nome", None) or "").strip()
        or "Termo de consentimento"
    )
    elements.append(
        Paragraph(f"<b>Nome do termo:</b> {xml_escape(nome_termo)}", styles["DocBody"])
    )
    elements.append(
        Paragraph(
            f"<b>Situação geral do termo:</b> {xml_escape(str(status_geral))}",
            styles["DocBody"],
        )
    )

    sit_pac, data_pac = _assinatura_termo_por_tipo(termo, "paciente")
    elements.append(
        Paragraph(
            f"<b>Situação da assinatura do paciente:</b> {xml_escape(sit_pac)}",
            styles["DocBody"],
        )
    )
    if data_pac:
        elements.append(
            Paragraph(
                f"<b>Data e horário da assinatura do paciente:</b> {xml_escape(data_pac)}",
                styles["DocBody"],
            )
        )

    sit_prof, data_prof = _assinatura_termo_por_tipo(termo, "profissional")
    elements.append(
        Paragraph(
            f"<b>Situação da assinatura do profissional:</b> {xml_escape(sit_prof)}",
            styles["DocBody"],
        )
    )
    if data_prof:
        elements.append(
            Paragraph(
                f"<b>Data e horário da assinatura do profissional:</b> {xml_escape(data_prof)}",
                styles["DocBody"],
            )
        )

    elements.append(
        Paragraph(
            "Documento original disponível em Visualizar/Baixar no atendimento "
            "(termo de consentimento). Registros assinados não são alterados nesta exportação.",
            styles["DocMeta"],
        )
    )
    elements.append(_linha_separadora())
    elements.append(Spacer(1, 2 * mm))
    return elements


def _numero_atendimento(consulta) -> str:
    if consulta is None:
        return ""
    display = getattr(consulta, "numero_display", None)
    if display:
        return str(display)
    numero = getattr(consulta, "numero", None)
    if numero is None:
        return str(consulta.id) if getattr(consulta, "id", None) else ""
    return str(numero).zfill(3)


def _procedimentos_evolucao(evolucao) -> list[str]:
    """Nomes de procedimentos vinculados à evolução/consulta, sem inventar dados."""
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

    _add(getattr(evolucao, "procedimento_realizado", None))

    consulta = getattr(evolucao, "consulta", None)
    if consulta is None:
        return nomes

    appointment = getattr(consulta, "appointment", None)
    if appointment is not None:
        try:
            qs = appointment.appointment_procedures.select_related("procedure").order_by("ordem", "id")
            for ap in qs:
                proc = getattr(ap, "procedure", None)
                _add(getattr(proc, "nome", None))
        except Exception:
            pass

    proc_principal = getattr(consulta, "procedure", None)
    _add(getattr(proc_principal, "nome", None))
    return nomes


def _build_anamnese_elements(anamnese, styles, *, include_title: bool = True):
    """Constrói elementos para a anamnese do paciente.

    include_title=False evita duplicar o título quando a seção já tem SectionTitle
    (prontuário completo).
    """
    elements = []
    if include_title:
        elements.append(Paragraph("Anamnese", styles["DocTitle"]))

    campos = [
        ("Queixa Principal", anamnese.queixa_principal),
        ("Histórico Médico", anamnese.historico_medico),
        ("Medicamentos em Uso", anamnese.medicamentos_uso),
        ("Alergias", anamnese.alergias),
        ("Condições Clínicas", anamnese.condicoes_clinicas),
        ("Tipo de Pele", anamnese.tipo_pele),
        ("Pressão Arterial", anamnese.pressao_arterial),
        ("Observações", anamnese.observacoes),
    ]

    if anamnese.peso is not None:
        peso_txt = str(anamnese.peso).replace(".", ",")
        campos.append(("Peso", f"{peso_txt} kg"))
    if anamnese.altura is not None:
        altura_txt = str(anamnese.altura).replace(".", ",")
        campos.append(("Altura", f"{altura_txt} m"))

    for label, valor in campos:
        if valor:
            elements.append(Paragraph(f"<b>{label}:</b> {valor}", styles["DocBody"]))

    if anamnese.updated_at:
        elements.append(Spacer(1, 3 * mm))
        elements.append(Paragraph(
            f"Última atualização: {_format_datetime_br(anamnese.updated_at)}",
            styles["DocFooter"],
        ))

    return elements


def _procedimentos_consulta(consulta) -> list[str]:
    """Todos os procedimentos do atendimento (agendamento), sem inventar dados."""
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

    appointment = getattr(consulta, "appointment", None)
    if appointment is not None:
        try:
            qs = appointment.appointment_procedures.select_related("procedure").order_by("ordem", "id")
            for ap in qs:
                proc = getattr(ap, "procedure", None)
                _add(getattr(proc, "nome", None))
        except Exception:
            pass

    proc_principal = getattr(consulta, "procedure", None)
    _add(getattr(proc_principal, "nome", None))
    return nomes


def _build_consulta_meta_elements(consulta, titulo: str, styles):
    """Cabeçalho com dados da consulta (paciente, profissional, procedimentos)."""
    elements = []
    elements.append(Paragraph(titulo, styles["SectionTitle"]))

    linhas = []
    if getattr(consulta, "patient", None):
        linhas.append(f"<b>Paciente:</b> {xml_escape(consulta.patient.nome or '')}")
        linhas.extend(_linhas_identificacao_paciente(consulta.patient))
    prof = getattr(consulta, "professional", None)
    if prof:
        rotulo = _rotulo_profissional(prof)
        if rotulo:
            linhas.append(f"<b>Profissional:</b> {rotulo}")

    procedimentos = _procedimentos_consulta(consulta)
    if procedimentos:
        rotulo = "Procedimentos" if len(procedimentos) > 1 else "Procedimento"
        lista = xml_escape(", ".join(procedimentos))
        linhas.append(f"<b>{rotulo}:</b> {lista}")

    if consulta.data_inicio:
        linhas.append(f"<b>Data:</b> {_format_datetime_br(consulta.data_inicio)}")

    numero = _numero_atendimento(consulta)
    if numero:
        linhas.append(f"<b>Atendimento:</b> #{xml_escape(numero)}")

    status = getattr(consulta, "status", None)
    if status:
        try:
            status_label = consulta.get_status_display()
        except Exception:
            status_label = str(status)
        if status_label:
            linhas.append(f"<b>Situação:</b> {xml_escape(str(status_label))}")

    protocol = getattr(consulta, "protocol", None)
    if protocol and getattr(protocol, "nome", None):
        linhas.append(f"<b>Protocolo:</b> {xml_escape(protocol.nome)}")

    for linha in linhas:
        elements.append(Paragraph(linha, styles["DocBody"]))
    elements.append(Spacer(1, 2 * mm))
    return elements


def _build_atendimento_elements(consulta, styles):
    """Notas do atendimento da consulta."""
    from reportlab.platypus import KeepTogether

    titulo = Paragraph("Notas do atendimento", styles["DocTitle"])
    conteudo = (consulta.observacoes_gerais or consulta.protocolo_notas or "").strip()
    if not conteudo:
        return [
            KeepTogether(
                [
                    titulo,
                    Paragraph("Nenhuma anotação registrada.", styles["DocBody"]),
                ]
            )
        ]

    elements = [titulo]
    for frag_type, texto in _formatar_conteudo_rich_text(conteudo):
        if frag_type == "spacer":
            elements.append(Spacer(1, 2 * mm))
        elif frag_type == "bullet":
            elements.append(Paragraph(f"• {texto}", styles["DocBody"]))
        else:
            elements.append(Paragraph(texto, styles["DocBody"]))
    return elements


def _build_atendimento_resumo_chunks(consulta, styles) -> list[list]:
    """Chunks de um atendimento para o prontuário completo (KeepTogether por bloco).

    Não embute PDF Memed assinado nem repete o texto completo das evoluções
    (ficam na seção Evolução). Inclui notas, produtos de estoque, fotos e
    referências Memed — mesmos vínculos por consulta_id do PDF individual.
    """
    from reportlab.platypus import KeepTogether

    from clinica_beleza.models import (
        ConsultaProdutoUtilizado,
        PacienteFotoAcompanhamento,
        PrescricaoMemed,
        ResultadoExamePaciente,
    )

    chunks: list[list] = []
    cabeca: list = []

    numero = _numero_atendimento(consulta)
    titulo = f"Atendimento #{xml_escape(numero)}" if numero else "Atendimento"
    cabeca.append(Paragraph(titulo, styles["DocTitle"]))

    if getattr(consulta, "data_inicio", None):
        cabeca.append(
            Paragraph(
                f"<b>Data:</b> {_format_datetime_br(consulta.data_inicio)}",
                styles["DocBody"],
            )
        )
    prof = getattr(consulta, "professional", None)
    if prof:
        rotulo = _rotulo_profissional(prof)
        if rotulo:
            cabeca.append(Paragraph(f"<b>Profissional:</b> {rotulo}", styles["DocBody"]))
    procedimentos = _procedimentos_consulta(consulta)
    if procedimentos:
        rotulo = "Procedimentos" if len(procedimentos) > 1 else "Procedimento"
        cabeca.append(
            Paragraph(
                f"<b>{rotulo}:</b> {xml_escape(', '.join(procedimentos))}",
                styles["DocBody"],
            )
        )
    status = getattr(consulta, "status", None)
    if status:
        try:
            status_label = consulta.get_status_display()
        except Exception:
            status_label = str(status)
        if status_label:
            cabeca.append(
                Paragraph(
                    f"<b>Situação:</b> {xml_escape(str(status_label))}",
                    styles["DocBody"],
                )
            )

    notas = (consulta.observacoes_gerais or consulta.protocolo_notas or "").strip()
    if notas:
        cabeca.append(Paragraph("<b>Anotações:</b>", styles["DocBody"]))
        for frag_type, texto in _formatar_conteudo_rich_text(notas):
            if frag_type == "spacer":
                cabeca.append(Spacer(1, 1 * mm))
            elif frag_type == "bullet":
                cabeca.append(Paragraph(f"• {texto}", styles["DocBody"]))
            else:
                cabeca.append(Paragraph(texto, styles["DocBody"]))

    produtos = list(
        ConsultaProdutoUtilizado.objects.filter(consulta_id=consulta.pk)
        .select_related("produto")
        .order_by("created_at")
    )
    if produtos:
        linhas = []
        for p in produtos:
            nome = (
                getattr(getattr(p, "produto", None), "nome", None)
                or getattr(p, "produto_nome", None)
                or "Produto"
            )
            qtd = getattr(p, "quantidade", None)
            lote = (getattr(p, "lote", None) or "").strip()
            parte = xml_escape(str(nome).strip())
            if qtd is not None:
                parte = f"{parte} ({xml_escape(str(qtd))})"
            if lote:
                parte = f"{parte} — lote {xml_escape(lote)}"
            linhas.append(parte)
        cabeca.append(
            Paragraph(
                f"<b>Produtos (estoque):</b> {', '.join(linhas)}",
                styles["DocBody"],
            )
        )

    refs: list[str] = []
    prescricoes = list(
        PrescricaoMemed.objects.filter(consulta_id=consulta.pk).order_by("created_at")
    )
    for presc in prescricoes:
        titulo_item = _titulo_prescricao_memed(presc)
        data_str = _format_datetime_br(getattr(presc, "created_at", None))
        refs.append(
            f"{xml_escape(titulo_item)}"
            + (f" ({xml_escape(data_str)})" if data_str else "")
        )
    resultados = list(
        ResultadoExamePaciente.objects.filter(consulta_id=consulta.pk).order_by("created_at")
    )
    for res in resultados:
        arq = (getattr(res, "nome_arquivo", None) or "Resultado de exame").strip()
        data_str = _format_datetime_br(getattr(res, "created_at", None))
        refs.append(
            f"Análise de resultado — {xml_escape(arq)}"
            + (f" ({xml_escape(data_str)})" if data_str else "")
        )
    if refs:
        cabeca.append(
            Paragraph(
                "<b>Exames e documentos Memed (referência):</b> "
                + "; ".join(refs)
                + ". Documentos originais disponíveis em Visualizar/Baixar, "
                "com a situação de assinatura preservada.",
                styles["DocMeta"],
            )
        )

    cabeca.append(_linha_separadora())
    cabeca.append(Spacer(1, 1 * mm))
    chunks.append(cabeca)

    fotos = list(
        PacienteFotoAcompanhamento.objects.filter(consulta_id=consulta.pk).order_by(
            "-created_at", "-id"
        )
    )
    if fotos:
        rotulo = f"Atendimento #{numero}" if numero else "Atendimento"
        for el in _build_atendimento_fotos_elements(
            fotos,
            styles,
            titulo=f"{rotulo} — Fotografias",
            titulo_continuacao=f"{rotulo} — Fotografias (continuação)",
        ):
            # Mantém KeepTogether intacto: título de continuação cola na linha
            # de fotos e o flowable _TituloSeTopoPagina só aparece no topo da página.
            chunks.append([el])

    return chunks


def _build_atendimento_memed_refs_elements(prescricoes, styles):
    """Referências textuais às prescrições Memed (não embute o PDF assinado)."""
    from reportlab.platypus import KeepTogether

    titulo = Paragraph("Documentos Memed (referência)", styles["DocTitle"])
    if not prescricoes:
        return [
            KeepTogether(
                [
                    titulo,
                    Paragraph(
                        "Nenhuma receita, pedido de exame ou atestado Memed vinculado a este atendimento.",
                        styles["DocBody"],
                    ),
                ]
            )
        ]

    elements = [
        titulo,
        Paragraph(
            "Documentos originais disponíveis em Visualizar/Baixar, com a situação de assinatura preservada.",
            styles["DocMeta"],
        ),
        Spacer(1, 1 * mm),
    ]
    for presc in prescricoes:
        titulo_item = _titulo_prescricao_memed(presc)
        data_str = _format_datetime_br(getattr(presc, "created_at", None))
        resumo = (getattr(presc, "resumo", "") or "").strip().replace("\n", " ")
        if len(resumo) > 160:
            resumo = f"{resumo[:157]}…"
        linha = f"<b>{xml_escape(titulo_item)}</b>"
        if data_str:
            linha = f"{linha} — {xml_escape(data_str)}"
        bloco = [Paragraph(linha, styles["DocBody"])]
        if resumo:
            bloco.append(Paragraph(xml_escape(resumo), styles["DocMeta"]))
        elements.append(KeepTogether(bloco))
    return elements


def _imagem_foto_atendimento(url: str, max_w, max_h):
    """Carrega foto pelo URL e escala sem crop (mesmo critério da comparação)."""
    from io import BytesIO

    from PIL import Image as PILImage
    from reportlab.platypus import Image as RLImage

    from clinica_beleza.pdf_common.logo import baixar_logo

    conteudo = baixar_logo(url, timeout=20)
    if not conteudo:
        return None
    try:
        with PILImage.open(BytesIO(conteudo)) as pil:
            iw, ih = pil.size
        if iw <= 0 or ih <= 0:
            return None
        aspect = ih / float(iw)
        width = float(max_w)
        height = width * aspect
        if height > max_h:
            height = float(max_h)
            width = height / aspect
        img = RLImage(BytesIO(conteudo), width=width, height=height)
        img.hAlign = "CENTER"
        return img
    except Exception:
        return None


def _celula_foto_atendimento(foto, idx: int, col_w, max_h, styles):
    """Uma coluna: quadro de altura fixa + legenda centralizada (sem KeepTogether)."""
    from reportlab.platypus import Table, TableStyle

    url = (getattr(foto, "url", None) or "").strip()
    pad = 2 * mm
    img = _imagem_foto_atendimento(url, col_w - 2 * pad, max_h - 2 * pad) if url else None
    if img is None:
        corpo = Paragraph("<i>Indisponível</i>", styles["DocFooter"])
    else:
        corpo = img

    # Altura fixa evita LayoutError (Image sem altura finita dentro de Table).
    box = Table([[corpo]], colWidths=[col_w], rowHeights=[max_h])
    box.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    legenda = Paragraph(f"Foto {idx}", styles["FotoLegenda"])
    coluna = Table([[box], [legenda]], colWidths=[col_w])
    coluna.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 1),
                ("RIGHTPADDING", (0, 0), (-1, -1), 1),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (0, 0), 1 * mm),
                ("BOTTOMPADDING", (0, 1), (0, 1), 2 * mm),
            ]
        )
    )
    return coluna


def _tabela_linha_fotos(row, col_w, n_cols):
    from reportlab.platypus import Table, TableStyle

    while len(row) < n_cols:
        row.append("")
    table = Table([row], colWidths=[col_w] * n_cols)
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 1),
                ("RIGHTPADDING", (0, 0), (-1, -1), 1),
            ]
        )
    )
    return table


class _TituloSeTopoPagina(Flowable):
    """Desenha o título só quando a linha inicia no topo da frame (página seguinte)."""

    def __init__(self, texto: str, style):
        super().__init__()
        self._para = Paragraph(xml_escape(texto), style)
        self._show = False
        self._w = 0
        self._h = 0

    def wrap(self, availWidth, availHeight):
        frame = getattr(self, "_frame", None)
        frame_h = float(getattr(frame, "_height", 0) or 0)
        # Quase toda a altura disponível ⇒ estamos no topo da página/frame.
        self._show = bool(frame_h) and availHeight >= (frame_h * 0.90)
        if not self._show:
            return 0, 0
        self._w, self._h = self._para.wrap(availWidth, availHeight)
        return self._w, self._h + 1 * mm

    def draw(self):
        if self._show:
            self._para.drawOn(self.canv, 0, 1 * mm)


def _build_atendimento_fotos_elements(
    fotos,
    styles,
    *,
    titulo: str = "Fotografias",
    titulo_continuacao: str | None = None,
):
    """Fotografias em até 3 colunas.

    Título cola na 1ª linha. Nas páginas seguintes, exibe
    \"Atendimento #N — Fotografias (continuação)\" só no topo da página.
    """
    from reportlab.platypus import KeepTogether

    titulo_p = Paragraph(xml_escape(titulo), styles["DocTitle"])
    cont_txt = (titulo_continuacao or "").strip() or None
    if not fotos:
        return [
            KeepTogether(
                [
                    titulo_p,
                    Paragraph(
                        "Nenhuma fotografia vinculada a este atendimento.",
                        styles["DocBody"],
                    ),
                ]
            )
        ]

    # Largura útil ≈ A4 − 2×MARGIN (2cm) ≈ 170mm → 3 colunas.
    col_w = 54 * mm
    max_h = 58 * mm
    n_cols = 3
    elements: list = []
    row: list = []
    primeira_linha = True

    def _flush(current_row: list) -> None:
        nonlocal primeira_linha
        table = _tabela_linha_fotos(current_row, col_w, n_cols)
        if primeira_linha:
            elements.append(KeepTogether([titulo_p, Spacer(1, 1 * mm), table]))
            primeira_linha = False
        elif cont_txt:
            # Título + linha juntos: se a linha for para a página seguinte,
            # o título "… (continuação)" acompanha (só desenha no topo).
            elements.append(
                KeepTogether(
                    [
                        _TituloSeTopoPagina(cont_txt, styles["DocTitle"]),
                        table,
                    ]
                )
            )
        else:
            elements.append(table)

    for idx, foto in enumerate(fotos, start=1):
        row.append(_celula_foto_atendimento(foto, idx, col_w, max_h, styles))
        if len(row) == n_cols:
            _flush(row)
            row = []

    if row:
        _flush(row)

    return elements


def _build_atendimento_fotos_ref_elements(fotos_count: int, styles):
    """Compat: contagem textual (preferir _build_atendimento_fotos_elements)."""
    elements = []
    elements.append(Paragraph("Fotografias", styles["DocTitle"]))
    if fotos_count <= 0:
        elements.append(
            Paragraph("Nenhuma fotografia vinculada a este atendimento.", styles["DocBody"])
        )
    else:
        elements.append(
            Paragraph(
                f"{fotos_count} fotografia{'s' if fotos_count != 1 else ''} "
                "vinculada(s) a este atendimento.",
                styles["DocBody"],
            )
        )
    elements.append(Spacer(1, 2 * mm))
    return elements


def _build_produtos_consulta_elements(produtos, styles):
    """Lista de produtos lançados no estoque da consulta (não o texto da evolução)."""
    from reportlab.platypus import KeepTogether

    titulo = Paragraph("Produtos utilizados (estoque)", styles["DocTitle"])
    if not produtos:
        return [
            KeepTogether(
                [
                    titulo,
                    Paragraph(
                        "Nenhum produto lançado no estoque deste atendimento. "
                        "Itens citados só na evolução clínica permanecem no texto da evolução.",
                        styles["DocBody"],
                    ),
                ]
            )
        ]

    elements = [titulo]

    from reportlab.platypus import Table, TableStyle

    rows = [["Produto", "Quantidade", "Lote", "Validade"]]
    for item in produtos:
        nome = item.produto.nome if getattr(item, "produto", None) else "—"
        unidade = getattr(item.produto, "unidade_medida", "") or ""
        qtd = f"{item.quantidade} {unidade}".strip()
        lote = item.lote or "—"
        validade = "—"
        if item.validade:
            validade = item.validade.strftime("%d/%m/%Y")
        rows.append([nome, qtd, lote, validade])

    table = Table(rows, colWidths=[200, 80, 80, 80])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(table)
    return elements


def _build_prescricao_memed_elements(prescricao, styles):
    """Constrói elementos para uma prescrição Memed (resumo textual LWK).

    Não altera o PDF/resumo gravados na Memed. Declarações passam por limpeza
    só de exibição (CPF, categoria, CID vazio). Aviso de assinatura reflete se
    há PDF original Memed ou apenas fallback local.
    """
    from clinica_beleza.documento_texto import (
        pdf_memed_parece_original,
        sanitizar_declaracao_comparecimento_exibicao,
    )
    from clinica_beleza.memed_classificacao import classificar_secao_prescricao_memed

    elements = []

    data_str = _format_datetime_br(prescricao.created_at)
    titulo = _titulo_prescricao_memed(prescricao)
    elements.append(Paragraph(f"{titulo} — {data_str}", styles["DocTitle"]))

    paciente = getattr(prescricao, "patient", None)
    if paciente:
        nome_pac = xml_escape((getattr(paciente, "nome", "") or "").strip())
        if nome_pac:
            elements.append(Paragraph(f"<b>Paciente:</b> {nome_pac}", styles["DocMeta"]))
        cpf_pac = _formatar_cpf(getattr(paciente, "cpf", "") or "")
        if cpf_pac:
            elements.append(Paragraph(f"<b>CPF:</b> {cpf_pac}", styles["DocMeta"]))
        elements.append(Spacer(1, 2 * mm))

    prof = getattr(prescricao, "professional", None) if getattr(prescricao, "professional_id", None) else None
    if prof is None:
        prof = getattr(prescricao, "professional", None)

    if prescricao.resumo:
        bruto = str(prescricao.resumo)
        secao = classificar_secao_prescricao_memed(prescricao)
        if secao == "atestado" or "declara" in titulo.casefold() or "comparecimento" in titulo.casefold():
            bruto = sanitizar_declaracao_comparecimento_exibicao(
                bruto,
                cpf_paciente=getattr(paciente, "cpf", "") or "",
                professional=prof,
            )
        texto = xml_escape(bruto).replace("\n", "<br/>")
        elements.append(Paragraph(texto, styles["DocBody"]))
    elif prescricao.itens:
        linhas = []
        for item in prescricao.itens:
            if not isinstance(item, dict):
                continue
            nome = xml_escape((item.get("nome") or "").strip())
            posologia = xml_escape((item.get("posologia") or "").strip())
            if nome and posologia:
                linhas.append(f"• {nome} — {posologia}")
            elif nome:
                linhas.append(f"• {nome}")
        if linhas:
            elements.append(Paragraph("<br/>".join(linhas), styles["DocBody"]))

    elements.append(Spacer(1, 4 * mm))
    if prof:
        rotulo = _rotulo_profissional(prof)
        if rotulo:
            elements.append(Paragraph(f"<b>Profissional:</b> {rotulo}", styles["DocMeta"]))
        elements.append(Paragraph(_linha_assinatura_profissional(), styles["DocFooter"]))

    if pdf_memed_parece_original(getattr(prescricao, "pdf_url", None)):
        elements.append(
            Paragraph(
                "Resumo textual para consulta no prontuário. O documento original Memed "
                "permanece disponível em Visualizar/Baixar, com a situação de assinatura "
                "preservada.",
                styles["DocMeta"],
            )
        )
    else:
        elements.append(
            Paragraph(
                "Este documento não foi assinado eletronicamente. Para ser considerado "
                "válido, deve conter assinatura eletrônica ou impressão, carimbo e "
                "assinatura física.",
                styles["DocAviso"],
            )
        )

    elements.append(_linha_separadora())
    elements.append(Spacer(1, 2 * mm))

    return elements


def _titulo_prescricao_memed(prescricao) -> str:
    """Detecta receita, pedido de exame ou atestado/declaração (sinais do payload Memed)."""
    from clinica_beleza.memed_classificacao import titulo_prescricao_memed

    return titulo_prescricao_memed(prescricao)


def _formatar_cpf(cpf: str) -> str:
    d = re.sub(r"\D", "", cpf or "")
    if len(d) != 11:
        return xml_escape((cpf or "").strip())
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"


def _formatar_registro_profissional(prof) -> str:
    """Ex.: 'COREN 356480 / SP'. Vazio se não houver dados."""
    conselho = (getattr(prof, "conselho", "") or "").strip().upper()
    registro = (getattr(prof, "registro_profissional", "") or "").strip()
    uf = (getattr(prof, "conselho_uf", "") or "").strip().upper()
    partes = [p for p in [conselho, registro] if p]
    texto = " ".join(partes)
    if uf:
        texto = f"{texto} / {uf}" if texto else uf
    return xml_escape(texto)


def _rotulo_profissional(prof) -> str:
    """Nome, especialidade e conselho com número e UF. Sem CPF da profissional."""
    if prof is None:
        return ""
    nome = xml_escape((getattr(prof, "nome", "") or "").strip())
    especialidade = xml_escape((getattr(prof, "especialidade", "") or "").strip())
    registro = _formatar_registro_profissional(prof)
    cabeca = nome
    if especialidade:
        cabeca = f"{cabeca} — {especialidade}" if cabeca else especialidade
    if registro:
        return f"{cabeca} · {registro}" if cabeca else registro
    return cabeca


def _linha_assinatura_profissional() -> str:
    return "Assinatura do profissional: ________________________________"


def _linhas_identificacao_paciente(patient) -> list[str]:
    """CPF, nascimento, sexo, telefone e endereço quando existem. O nome vai no título."""
    if patient is None:
        return []
    linhas = []
    cpf = _formatar_cpf(getattr(patient, "cpf", "") or "")
    if cpf:
        linhas.append(f"<b>CPF:</b> {cpf}")
    nasc = getattr(patient, "data_nascimento", None)
    if nasc:
        linhas.append(f"<b>Nascimento:</b> {nasc.strftime('%d/%m/%Y')}")
    sexo = (getattr(patient, "sexo", "") or "").strip().upper()
    if sexo == "F":
        linhas.append("<b>Sexo:</b> Feminino")
    elif sexo == "M":
        linhas.append("<b>Sexo:</b> Masculino")
    telefone = _telefone_exibicao_paciente(getattr(patient, "telefone", "") or "")
    if telefone:
        linhas.append(f"<b>Telefone:</b> {xml_escape(telefone)}")
    endereco = _formatar_endereco_paciente(patient)
    if endereco:
        linhas.append(f"<b>Endereço:</b> {endereco}")
    return linhas


def _telefone_exibicao_paciente(telefone: str) -> str:
    """(16) 99705-6366, mesmo quando o cadastro guardou 5516997056366."""
    from core.phone_utils import telefone_exibicao_brasileiro

    return (telefone_exibicao_brasileiro(telefone) or "").strip()


def _formatar_endereco_paciente(patient) -> str:
    logradouro = (getattr(patient, "endereco", "") or "").strip()
    cidade = (getattr(patient, "cidade", "") or "").strip()
    estado = (getattr(patient, "estado", "") or "").strip()
    local = ""
    if cidade and estado:
        local = f"{cidade}/{estado}"
    else:
        local = cidade or estado
    texto = " — ".join(parte for parte in (logradouro, local) if parte)
    return xml_escape(texto)


def _build_identificacao_paciente(patient, styles) -> list:
    linhas = _linhas_identificacao_paciente(patient)
    if not linhas:
        return []
    elements = [Paragraph(linha, styles["DocBody"]) for linha in linhas]
    elements.append(Spacer(1, 2 * mm))
    return elements


def _build_rodape_impressao(styles) -> list:
    agora = _format_datetime_br(timezone.now())
    return [
        Spacer(1, 2 * mm),
        Paragraph(f"Cópia impressa em {agora}.", styles["DocFooter"]),
    ]
