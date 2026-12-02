"""PDF do Termo de Consentimento Esclarecido — Clínica da Beleza.
Assinaturas no padrão CRM Vendas (lado a lado + logo como marca d'água).
"""
import logging
from io import BytesIO
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

logger = logging.getLogger(__name__)

COR_PRIMARIA = colors.HexColor("#8B3D52")


def _pdf_text(texto: str) -> str:
    """Escapa texto dinâmico para Paragraph do ReportLab (& < > ")."""
    return escape(texto or "")


def _pdf_marcar_formatacao(escaped: str) -> str:
    """Aplica marcadores leves (**negrito**, *itálico*) após escape — texto legado intacto."""
    import re

    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    out = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", out)
    return out


def _pdf_linha_conteudo(texto: str) -> str:
    """Linha do termo simples: listas/títulos em markdown leve + formatação inline."""
    raw = (texto or "").rstrip()
    if raw.startswith("## "):
        return f"<b>{_pdf_marcar_formatacao(_pdf_text(raw[3:].strip()))}</b>"
    if raw.startswith("# "):
        return f"<b>{_pdf_marcar_formatacao(_pdf_text(raw[2:].strip()))}</b>"
    if raw.startswith("- ") or raw.startswith("* "):
        corpo = _pdf_marcar_formatacao(_pdf_text(raw[2:].strip()))
        return f"• {corpo}"
    return _pdf_marcar_formatacao(_pdf_text(raw))


def _pdf_multiline(texto: str) -> str:
    """Multilinha com formatação leve; termos antigos (sem marcadores) ficam iguais."""
    linhas = (texto or "").split("\n")
    return "<br/>".join(_pdf_linha_conteudo(linha) for linha in linhas)


def _ts_local(dt):
    if not dt:
        return "—"
    from django.utils import timezone

    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    return dt.strftime("%d/%m/%Y %H:%M:%S")


def _logo_url_loja(loja) -> str:
    """Logo principal da clínica (Configurações → Login). Fallback: logo da tela de login."""
    if not loja:
        return ""
    return (getattr(loja, "logo", "") or "").strip() or (getattr(loja, "login_logo", "") or "").strip()


# Marca d'água atrás das assinaturas, abaixo do nome (y_factor > 1 desce o logo).
WM_OPACIDADE = 0.55
WM_MAX_W_CM = 6.6
WM_MAX_H_CM = 3.6
WM_Y_FACTOR = 1.12
WM_DESCER_CM = 0.48  # ~1 linha abaixo do nome (antes: 2 linhas)


def _watermark_bytes(logo_url: str, intensidade: int = round(WM_OPACIDADE * 100)) -> bytes | None:
    """Logo da clínica atrás das assinaturas. 55 é a opacidade usada hoje."""
    from clinica_beleza.pdf_common.watermark import watermark_logo_bytes

    return watermark_logo_bytes(logo_url, opacidade=intensidade / 100)


# Identificação no quadro — mesmo padrão visual do CRM (eletrônica, não ICP-Brasil).
ROTULO_ASSINADO_ELETRONICAMENTE = "Assinado eletronicamente"
ROTULO_ASSINATURA_PENDENTE = "Assinatura pendente"


def _assinaturas_efetivas_do_termo(termo_proc):
    """Última assinatura efetiva de cada parte (paciente / profissional)."""
    from .models import ConsultaAssinaturaTermo

    termo_id = getattr(termo_proc, "pk", None)
    if termo_id is None:
        termo_id = getattr(termo_proc, "id", None)
    if not isinstance(termo_id, int):
        return None, None

    ass_paciente = None
    ass_profissional = None
    qs = (
        ConsultaAssinaturaTermo.objects.filter(
            termo_procedimento_id=termo_id,
            assinado=True,
        ).order_by("assinado_em", "id")
    )
    for ass in qs:
        if ass.tipo == "paciente":
            ass_paciente = ass
        elif ass.tipo == "profissional":
            ass_profissional = ass
    return ass_paciente, ass_profissional


def _cpf_paciente_termo(paciente) -> str:
    bruto = (getattr(paciente, "cpf", "") or "").strip() if paciente else ""
    if not bruto:
        return ""
    try:
        from core.cpf_utils import normalizar_cpf_cnpj

        return normalizar_cpf_cnpj(bruto) or bruto
    except Exception:
        return bruto


def _linhas_assinatura_parte(
    *,
    rotulo: str,
    nome: str,
    identificacao: str,
    email: str,
    assinatura,
    incluir_detalhes: bool,
) -> list[str]:
    """Coluna no padrão CRM: nome, e-mail, data/hora, IP e identificação eletrônica."""
    linhas = [f"{rotulo}: {_pdf_text(nome)}"]
    if identificacao:
        linhas.append(f"<font size='8'>{_pdf_text(identificacao)}</font>")
    if email:
        linhas.append(f"<font size='8'>Email: {_pdf_text(email)}</font>")
    if assinatura and incluir_detalhes:
        quando = _ts_local(assinatura.assinado_em)
        linhas.append(f"<font size='8'>Assinado em: {_pdf_text(quando)}</font>")
        ip = str(getattr(assinatura, "ip_address", "") or "").strip()
        if ip and ip != "0.0.0.0":
            linhas.append(f"<font size='8'>IP: {_pdf_text(ip)}</font>")
        linhas.append(f"<font size='8'>{ROTULO_ASSINADO_ELETRONICAMENTE}</font>")
    elif assinatura and not incluir_detalhes:
        linhas.append(f"<font size='8'>{ROTULO_ASSINADO_ELETRONICAMENTE}</font>")
    else:
        linhas.append(f"<font size='8'>{ROTULO_ASSINATURA_PENDENTE}</font>")
    return linhas


def _texto_rodape_assinaturas(ass_paciente, ass_profissional) -> str:
    """Rodapé factual — sem declarar validade jurídica automaticamente."""
    if ass_paciente and ass_profissional:
        return (
            "Ambas as partes assinaram eletronicamente este documento, "
            "com registro de data, horário e endereço IP."
        )
    if ass_paciente or ass_profissional:
        return (
            "Assinaturas incompletas — há parte(s) com assinatura pendente. "
            "Este PDF não declara conclusão bilateral do consentimento."
        )
    return "Nenhuma assinatura eletrônica registrada até o momento."


def _montar_quadro_assinaturas(termo_proc, compact_style, incluir_assinaturas: bool):
    """Retorna (ass_paciente, ass_profissional, tabela) com situação real de cada parte."""
    consulta = termo_proc.consulta
    paciente = consulta.patient
    prof = consulta.professional
    paciente_email = (getattr(paciente, "email", "") or "").strip() if paciente else ""
    prof_email = (getattr(prof, "email", "") or "").strip() if prof else ""

    ass_paciente, ass_profissional = _assinaturas_efetivas_do_termo(termo_proc)

    from .termo_identificacao import capitalizar_exibicao, linhas_profissional_termo

    paciente_nome = capitalizar_exibicao((getattr(paciente, "nome", "") or "").strip()) or "—"
    prof_nome = capitalizar_exibicao((getattr(prof, "nome", "") or "").strip()) or "—"

    cpf = _cpf_paciente_termo(paciente)
    id_paciente = f"CPF: {cpf}" if cpf else ""

    conselho_partes: list[str] = []
    if prof is not None:
        for rotulo, valor in linhas_profissional_termo(prof):
            if rotulo in ("Conselho", "Registro") and valor and valor != "—":
                conselho_partes.append(f"{rotulo}: {valor}")
    id_prof = " · ".join(conselho_partes)

    paciente_info = _linhas_assinatura_parte(
        rotulo="Paciente",
        nome=paciente_nome,
        identificacao=id_paciente,
        email=paciente_email,
        assinatura=ass_paciente,
        incluir_detalhes=bool(incluir_assinaturas),
    )
    prof_info = _linhas_assinatura_parte(
        rotulo="Profissional",
        nome=prof_nome,
        identificacao=id_prof,
        email=prof_email,
        assinatura=ass_profissional,
        incluir_detalhes=bool(incluir_assinaturas),
    )

    assinatura_data = []
    max_rows = max(len(paciente_info), len(prof_info))
    for i in range(max_rows):
        p_text = Paragraph(paciente_info[i], compact_style) if i < len(paciente_info) else ""
        pr_text = Paragraph(prof_info[i], compact_style) if i < len(prof_info) else ""
        assinatura_data.append([p_text, pr_text])

    # Padding inferior reserva espaço da marca d'água sem empurrar o bloco para a página seguinte.
    pad_base = 28 if (ass_paciente or ass_profissional) else 10
    t = Table(assinatura_data, colWidths=[8 * cm, 8 * cm])
    t.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTNAME", (0, 0), (0, 0), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, -1), (-1, -1), pad_base),
        ("BOX", (0, 0), (0, -1), 0.5, colors.HexColor("#e5e7eb")),
        ("BOX", (1, 0), (1, -1), 0.5, colors.HexColor("#e5e7eb")),
    ]))
    return ass_paciente, ass_profissional, t


def _watermark_flowable(
    wm_bytes: bytes,
    tamanho: int = 100,
    *,
    coluna_esquerda: bool = True,
    coluna_direita: bool = True,
):
    """Marca-d'água só nas colunas de quem assinou (padrão LWK / CRM)."""
    from clinica_beleza.pdf_common.watermark import MarcaDaguaColunas

    fator = max(30, min(100, int(tamanho))) / 100
    return MarcaDaguaColunas(
        wm_bytes,
        max_w=WM_MAX_W_CM * cm * fator,
        max_h=WM_MAX_H_CM * cm * fator,
        y_factor=WM_Y_FACTOR,
        descer=WM_DESCER_CM * cm,
        coluna_esquerda=coluna_esquerda,
        coluna_direita=coluna_direita,
    )


def _build_bloco_assinaturas_keep(
    termo_proc,
    compact_style,
    body_style,
    incluir_assinaturas: bool,
    *,
    wm_bytes: bytes | None = None,
    wm_tamanho: int = 100,
) -> tuple:
    """Aceite + assinaturas em KeepTogether — não divide o quadro entre páginas."""
    ass_paciente, ass_profissional, tabela = _montar_quadro_assinaturas(
        termo_proc, compact_style, incluir_assinaturas,
    )
    section = ParagraphStyle(
        "SecAssin", parent=compact_style, fontSize=10, spaceBefore=0, spaceAfter=3,
    )
    rodape = ParagraphStyle(
        "RodapeAssin", parent=compact_style, fontSize=7,
        textColor=colors.HexColor("#666666"), alignment=TA_CENTER, spaceBefore=2,
    )
    aceite = Paragraph(
        "Ao assinar eletronicamente, declaro ter lido e compreendido o termo acima, "
        "estando ciente dos riscos, benefícios e alternativas deste procedimento.",
        ParagraphStyle("Aceite", parent=body_style, fontSize=9, leading=11,
                       textColor=colors.HexColor("#555"), spaceAfter=4),
    )
    bloco: list = [
        Spacer(1, 0.15 * cm),
        aceite,
        Spacer(1, 0.1 * cm),
        Paragraph("<b>Assinaturas</b>", section),
    ]
    if wm_bytes and (ass_paciente or ass_profissional):
        bloco.append(_watermark_flowable(
            wm_bytes,
            wm_tamanho,
            coluna_esquerda=bool(ass_paciente),
            coluna_direita=bool(ass_profissional),
        ))
    bloco.append(tabela)
    bloco.append(Spacer(1, 0.08 * cm))
    bloco.append(
        Paragraph(_pdf_text(_texto_rodape_assinaturas(ass_paciente, ass_profissional)), rodape),
    )
    return ass_paciente, ass_profissional, KeepTogether(bloco)


def _criar_styles_termo(styles) -> tuple:
    """Retorna (title_style, section_style, body_style, compact) para o termo."""
    title_style = ParagraphStyle(
        "Title", parent=styles["Heading1"], fontSize=14,
        textColor=COR_PRIMARIA, alignment=TA_CENTER, spaceAfter=4, leading=17,
    )
    section_style = ParagraphStyle(
        "Section", parent=styles["Heading2"], fontSize=11,
        textColor=COR_PRIMARIA, spaceBefore=4, spaceAfter=3, leading=13,
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["Normal"], fontSize=10, leading=12, spaceAfter=2,
    )
    compact = ParagraphStyle(
        "Compact", parent=styles["Normal"], fontSize=8, spaceBefore=0, spaceAfter=0, leading=10,
    )
    return title_style, section_style, body_style, compact


def _build_tabela_dados_termo(consulta, procedure, loja, col1, col2) -> Table:
    """Monta e retorna a tabela de dados do paciente/procedimento (compacta)."""
    from django.utils import timezone as dj_tz
    paciente = consulta.patient
    prof = consulta.professional
    data_str = dj_tz.localtime().strftime("%d/%m/%Y")
    if consulta.data_inicio:
        data_str = dj_tz.localtime(consulta.data_inicio).strftime("%d/%m/%Y")
    from .termo_identificacao import (
        capitalizar_exibicao,
        linhas_clinica_termo,
        linhas_profissional_termo,
    )

    rotulo = ParagraphStyle(
        "RotuloTermo", fontName="Helvetica-Bold", fontSize=8, leading=10,
    )
    valor = ParagraphStyle(
        "ValorTermo", fontName="Helvetica", fontSize=8, leading=10,
    )

    def celula(texto: str, style) -> Paragraph:
        return Paragraph(escape(texto or "—"), style)

    from clinica_beleza.prontuario_pdf.elements import _numero_atendimento

    cpf = _cpf_paciente_termo(paciente)
    numero = _numero_atendimento(consulta)
    linhas = list(linhas_clinica_termo(loja))
    linhas.append(
        ("Paciente", capitalizar_exibicao(paciente.nome) if paciente and paciente.nome else "—"),
    )
    # Sem CPF cadastrado: omite a linha (não exibe "—" nem inventa).
    if cpf:
        linhas.append(("CPF", cpf))
    linhas.append(
        ("Procedimento", capitalizar_exibicao(procedure.nome) if procedure and procedure.nome else "—"),
    )
    if numero:
        linhas.append(("Atendimento", f"#{numero}"))
    linhas.extend(linhas_profissional_termo(prof))
    linhas.append(("Data", data_str))
    dados = [[celula(rotulo_linha, rotulo), celula(valor_linha, valor)] for rotulo_linha, valor_linha in linhas]
    t = Table(dados, colWidths=[col1, col2])
    t.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fafafa")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e5e7eb")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def nome_arquivo_pdf_termo(termo_proc) -> str:
    """Termo_560_BOTOX_FULL_FACE_NOME_DO_PACIENTE.pdf — sem UUID."""
    from django.utils.text import slugify

    from clinica_beleza.prontuario_pdf.elements import _numero_atendimento
    from clinica_beleza.prontuario_pdf.generators import slug_nome_arquivo_paciente

    consulta = getattr(termo_proc, "consulta", None)
    procedure = getattr(termo_proc, "procedure", None)
    paciente = getattr(consulta, "patient", None) if consulta else None
    numero = _numero_atendimento(consulta) if consulta else ""
    if not numero:
        numero = str(getattr(consulta, "id", "") or "0")
    proc = (
        (slugify(getattr(procedure, "nome", "") or "procedimento") or "procedimento")
        .replace("-", "_")
        .upper()[:50]
        .strip("_")
        or "PROCEDIMENTO"
    )
    nome = slug_nome_arquivo_paciente(getattr(paciente, "nome", "") or "")
    return f"Termo_{numero}_{proc}_{nome}.pdf"


def content_disposition_termo(filename: str, *, disposition: str = "attachment") -> str:
    """filename ASCII + filename* UTF-8 para Chrome/Edge/PWA usarem o mesmo nome."""
    from urllib.parse import quote

    safe = (filename or "Termo.pdf").replace('"', "").replace("\n", "").replace("\r", "")
    ascii_name = safe.encode("ascii", "ignore").decode("ascii") or "Termo.pdf"
    disp = disposition if disposition in ("attachment", "inline") else "attachment"
    return f'{disp}; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(safe)}'


def _build_cabecalho_logo_termo(elements: list, loja, styles, nome_clinica: str) -> str:
    """Adiciona logo (se disponível) e nome da clínica aos elements. Retorna logo_url para uso posterior."""
    logo_url = _logo_url_loja(loja)
    if logo_url:
        try:
            from clinica_beleza.pdf_common.logo import baixar_logo

            conteudo = baixar_logo(logo_url, timeout=5)
            if conteudo:
                img_buf = BytesIO(conteudo)
                pil = PILImage.open(img_buf)
                iw, ih = pil.size
                w = min(5 * cm, iw)
                h = w * (ih / float(iw))
                if h > 2.5 * cm:
                    h = 2.5 * cm
                    w = h * (iw / float(ih))
                img_buf.seek(0)
                logo = Image(img_buf, width=w, height=h)
                logo.hAlign = "CENTER"
                elements.append(logo)
                elements.append(Spacer(1, 0.12 * cm))
        except Exception as e:
            logger.warning("Logo termo consentimento: %s", e)
    elements.append(Paragraph(_pdf_text(nome_clinica), ParagraphStyle(
        "Clinica", parent=styles["Normal"], fontSize=9,
        textColor=colors.grey, alignment=TA_CENTER, spaceAfter=2,
    )))
    elements.append(Spacer(1, 0.08 * cm))
    return logo_url


def _build_conteudo_texto_termo(elements: list, termo_proc, consulta, procedure, body_style) -> None:
    """Adiciona o conteúdo textual do termo (parágrafos) aos elements."""
    from .consentimento_service import (
        formatar_rotulo_resposta_tcle,
        limpar_conteudo_termo_exibicao,
        montar_conteudo_termo_procedimento,
        procedimentos_do_termo,
        renderizar_texto_termo,
        texto_termo_assinado,
    )
    from .termos_consentimento_service import (
        DUM_MAX_LEN,
        DUVIDAS_MAX_LEN,
        normalizar_secoes,
        template_efetivo_do_termo,
    )

    if termo_proc.status_assinatura_termo == "concluido":
        conteudo = limpar_conteudo_termo_exibicao(texto_termo_assinado(termo_proc))
        for line in conteudo.split("\n"):
            stripped = line.strip()
            if not stripped:
                elements.append(Spacer(1, 0.06 * cm))
            else:
                elements.append(Paragraph(_pdf_text(stripped), body_style))
        return

    procs_doc = procedimentos_do_termo(termo_proc)
    # Documento aberto: snapshot da versão do template; concluído usa o texto congelado acima.
    tpl = template_efetivo_do_termo(termo_proc, procedure)
    if tpl and tpl.is_interativo:
        from .models.termos_consentimento import SECAO_PROFISSIONAL

        intro = renderizar_texto_termo((tpl.introducao or "").strip(), consulta, procedure, procs_doc)
        if intro:
            elements.append(Paragraph(_pdf_multiline(intro), body_style))
        respostas = termo_proc.respostas_interativo if isinstance(
            getattr(termo_proc, "respostas_interativo", None), dict,
        ) else {}
        _, ass_profissional = _assinaturas_efetivas_do_termo(termo_proc)
        compact = ParagraphStyle(
            "Resp", parent=body_style, fontSize=9, leading=11,
            textColor=colors.HexColor("#333"), spaceAfter=1,
        )
        for secao in normalizar_secoes(tpl.secoes):
            # Título + resposta curta juntos evitam fragmento órfão no topo da página.
            pedacos: list = []
            cab = renderizar_texto_termo(secao["titulo"], consulta, procedure, procs_doc)
            if secao["codigo"]:
                cab = f"{secao['codigo']}. {cab}"
            pedacos.append(Paragraph(f"<b>{_pdf_text(cab)}</b>", body_style))
            texto_secao = renderizar_texto_termo(secao["texto"], consulta, procedure, procs_doc)
            if texto_secao:
                pedacos.append(Paragraph(_pdf_multiline(texto_secao), body_style))
            if secao["tipo"] == SECAO_PROFISSIONAL:
                if ass_profissional:
                    pedacos.append(
                        Paragraph(
                            f"<i>{ROTULO_ASSINADO_ELETRONICAMENTE} pelo profissional.</i>",
                            compact,
                        ),
                    )
                else:
                    pedacos.append(
                        Paragraph(
                            "<i>Aguardando assinatura eletrônica do profissional.</i>",
                            compact,
                        ),
                    )
            resp = respostas.get(secao["id"]) or {}
            sim = formatar_rotulo_resposta_tcle(resp.get("sim_nao") or "")
            if sim:
                pedacos.append(Paragraph(f"Resposta: <b>{_pdf_text(sim)}</b>", compact))
            duvida = (resp.get("duvidas") or "").strip()[:DUVIDAS_MAX_LEN]
            if duvida:
                pedacos.append(Paragraph(f"Dúvidas: {_pdf_text(duvida)}", compact))
            if secao["tipo"] == "gravidez":
                dum = (resp.get("dum") or "").strip()[:DUM_MAX_LEN]
                if resp.get("nao_me_recordo"):
                    pedacos.append(Paragraph("Data da última menstruação: não me recordo", compact))
                elif dum:
                    pedacos.append(
                        Paragraph(f"Data da última menstruação: {_pdf_text(dum)}", compact),
                    )
            cons = formatar_rotulo_resposta_tcle(resp.get("consinto") or "")
            if cons:
                pedacos.append(Paragraph(f"Manifestação: <b>{_pdf_text(cons)}</b>", compact))
            # Seções longas não entram em KeepTogether (quebrariam com página em branco).
            if len(pedacos) <= 4 and sum(len(getattr(p, "text", "") or "") for p in pedacos) < 900:
                elements.append(KeepTogether(pedacos))
            else:
                elements.extend(pedacos)
            elements.append(Spacer(1, 0.06 * cm))
        return

    conteudo = limpar_conteudo_termo_exibicao(
        montar_conteudo_termo_procedimento(consulta, procedure, procs_doc, template=tpl)
        or termo_proc.conteudo_termo
        or "",
    )
    for line in conteudo.split("\n"):
        if not line.strip():
            elements.append(Spacer(1, 0.06 * cm))
        else:
            elements.append(Paragraph(_pdf_linha_conteudo(line), body_style))


def gerar_pdf_termo_consentimento(termo_proc, incluir_assinaturas: bool = False) -> BytesIO:
    """PDF de um único procedimento — conteúdo e assinaturas isolados."""
    consulta = termo_proc.consulta
    procedure = termo_proc.procedure
    from clinica_beleza.prontuario_pdf.header import get_top_margin
    from .termos_consentimento_service import pdf_usa_timbrado
    usa_timbrado = pdf_usa_timbrado(consulta.loja_id)
    buf = BytesIO()
    # Mesma reserva do prontuário (3.2 cm) — evita faixa em branco excessiva sob o timbrado.
    top_m = get_top_margin(consulta.loja_id) if usa_timbrado else 1.4 * cm
    # Rodapé numerado acima da faixa inferior do timbrado.
    bottom_m = 3.0 * cm if usa_timbrado else 1.8 * cm
    footer_base = 12 * mm if usa_timbrado else 6 * mm
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        topMargin=top_m,
        bottomMargin=bottom_m,
        leftMargin=1.8 * cm, rightMargin=1.8 * cm,
    )
    elements = []
    styles = getSampleStyleSheet()
    col1, col2 = 4.2 * cm, 12.2 * cm
    title_style, section_style, body_style, compact = _criar_styles_termo(styles)
    from superadmin.models import Loja
    from clinica_beleza.prontuario_pdf.elements import _numero_atendimento
    from clinica_beleza.prontuario_pdf.generators import make_numbered_canvas
    from .termo_identificacao import capitalizar_exibicao

    loja = Loja.objects.using("default").filter(id=consulta.loja_id).first()
    nome_clinica = capitalizar_exibicao(loja.nome) if loja and loja.nome else "Clínica"
    logo_url = _logo_url_loja(loja)
    if not usa_timbrado:
        _build_cabecalho_logo_termo(elements, loja, styles, nome_clinica)
    elements.append(Paragraph("Termo de Consentimento Esclarecido", title_style))
    elements.append(Spacer(1, 0.12 * cm))
    elements.append(_build_tabela_dados_termo(consulta, procedure, loja, col1, col2))

    elements.append(Spacer(1, 0.15 * cm))
    elements.append(Paragraph("Conteúdo do Termo", section_style))
    _build_conteudo_texto_termo(elements, termo_proc, consulta, procedure, body_style)

    wm_bytes = None
    wm_tamanho = 100
    ass_preview_p, ass_preview_pr = _assinaturas_efetivas_do_termo(termo_proc)
    if (ass_preview_p or ass_preview_pr) and logo_url:
        from .termos_consentimento_service import logo_assinatura_do_termo

        wm_tamanho, intensidade = logo_assinatura_do_termo(consulta.loja_id)
        wm_bytes = _watermark_bytes(logo_url, intensidade)

    _, _, bloco_assin = _build_bloco_assinaturas_keep(
        termo_proc,
        compact,
        body_style,
        incluir_assinaturas,
        wm_bytes=wm_bytes,
        wm_tamanho=wm_tamanho,
    )
    elements.append(bloco_assin)

    paciente = getattr(consulta, "patient", None)
    patient_label = capitalizar_exibicao(getattr(paciente, "nome", "") or "") if paciente else ""
    atendimento_label = _numero_atendimento(consulta)
    doc.build(
        elements,
        canvasmaker=make_numbered_canvas(
            patient_label=patient_label,
            atendimento_label=atendimento_label,
            top_margin=top_m,
            footer_base_y=footer_base,
        ),
    )
    buf.seek(0)
    if usa_timbrado:
        from .models import MemedTimbrado
        from .pdf_common.timbrado import merge_timbrado_fundo
        timbrado = MemedTimbrado.objects.filter(loja_id=consulta.loja_id).first()
        if timbrado and timbrado.pdf:
            mesclado = merge_timbrado_fundo(buf.getvalue(), bytes(timbrado.pdf))
            out = BytesIO(mesclado)
            out.seek(0)
            return out
    return buf
