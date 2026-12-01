"""Comprovante de Agendamento (PDF) — não é comprovante de pagamento."""
from __future__ import annotations

import logging
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

logger = logging.getLogger(__name__)


def _texto(valor) -> str:
    return (str(valor or "")).strip()


def gerar_comprovante_agendamento_pdf(
    *,
    clinica_nome: str,
    clinica_endereco: str = "",
    clinica_telefone: str = "",
    clinica_email: str = "",
    cliente_nome: str = "",
    protocolo: int | str = "",
    procedimento: str = "",
    profissional: str = "",
    profissional_especialidade: str = "",
    data_hora: str = "",
    orientacoes: str = "",
) -> bytes:
    """Gera PDF A4 identificado como Comprovante de Agendamento."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Comprovante de Agendamento",
    )
    styles = getSampleStyleSheet()
    titulo = ParagraphStyle(
        "TituloComp",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#111827"),
        spaceAfter=4,
        alignment=1,
    )
    sub = ParagraphStyle(
        "SubComp",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#6b7280"),
        alignment=1,
        spaceAfter=12,
    )
    label = ParagraphStyle(
        "LabelComp",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#9ca3af"),
        spaceAfter=1,
    )
    valor = ParagraphStyle(
        "ValorComp",
        parent=styles["Normal"],
        fontSize=11,
        textColor=colors.HexColor("#111827"),
        spaceAfter=8,
        leading=14,
    )
    corpo = ParagraphStyle(
        "CorpoComp",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#374151"),
        leading=13,
    )

    story = []
    story.append(Paragraph("Comprovante de Agendamento", titulo))
    story.append(
        Paragraph(
            "Este documento confirma o horário reservado. Não é comprovante de pagamento.",
            sub,
        )
    )

    clinica = _texto(clinica_nome) or "Clínica"
    story.append(Paragraph(clinica, ParagraphStyle("ClinicaNome", parent=valor, alignment=1, fontSize=13)))
    contatos = []
    if _texto(clinica_endereco):
        contatos.append(_texto(clinica_endereco))
    if _texto(clinica_telefone):
        contatos.append(f"Tel.: {_texto(clinica_telefone)}")
    if _texto(clinica_email):
        contatos.append(_texto(clinica_email))
    if contatos:
        story.append(Paragraph("<br/>".join(contatos), ParagraphStyle("ClinicaContato", parent=sub, spaceAfter=16)))

    prof = _texto(profissional)
    esp = _texto(profissional_especialidade)
    if esp:
        prof = f"{prof} ({esp})" if prof else esp

    linhas = [
        ("Cliente", _texto(cliente_nome) or "—"),
        ("Protocolo", f"nº {_texto(protocolo)}" if _texto(protocolo) else "—"),
        ("Procedimento", _texto(procedimento) or "—"),
        ("Profissional", prof or "—"),
        ("Data e horário", _texto(data_hora) or "—"),
    ]
    for rotulo, conteudo in linhas:
        story.append(Paragraph(rotulo, label))
        story.append(Paragraph(conteudo.replace("\n", "<br/>"), valor))

    if _texto(orientacoes):
        story.append(Spacer(1, 6))
        story.append(Paragraph("Orientações da clínica", label))
        story.append(Paragraph(_texto(orientacoes).replace("\n", "<br/>"), corpo))

    story.append(Spacer(1, 18))
    rodape = Table(
        [[
            Paragraph(
                "Documento gerado pelo Agendamento Online. Guarde este comprovante.",
                ParagraphStyle("RodapeComp", parent=sub, fontSize=8, spaceAfter=0),
            )
        ]],
        colWidths=[doc.width],
    )
    rodape.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fdf2f8")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#fbcfe8")),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(rodape)

    doc.build(story)
    return buffer.getvalue()


def dados_comprovante_de_appointment(loja, appointment, cfg) -> dict:
    """Monta o dicionário de campos do PDF a partir do agendamento."""
    from django.utils.timezone import localtime

    dt = localtime(appointment.date) if appointment.date else None
    procedure_nome = ""
    if appointment.procedure_id and appointment.procedure:
        procedure_nome = appointment.procedure.nome or ""
    elif not appointment.procedure_id:
        procedure_nome = "Avaliação"

    patient = getattr(appointment, "patient", None)
    return {
        "clinica_nome": (cfg.nome_publico if cfg and cfg.nome_publico else None) or loja.nome,
        "clinica_endereco": (cfg.endereco_publico if cfg else "") or getattr(loja, "recibo_endereco", "") or "",
        "clinica_telefone": (cfg.telefone_publico if cfg else "")
        or getattr(loja, "telefone_contato", "")
        or "",
        "clinica_email": getattr(loja, "email_contato", "") or "",
        "cliente_nome": getattr(patient, "nome", "") if patient else "",
        "protocolo": appointment.id,
        "procedimento": procedure_nome,
        "profissional": getattr(appointment.professional, "nome", "") or "",
        "profissional_especialidade": getattr(appointment.professional, "especialidade", "") or "",
        "data_hora": (
            f"{dt.strftime('%d/%m/%Y')} às {dt.strftime('%H:%M')}" if dt else ""
        ),
        # Campo dedicado de orientações ainda não existe; evita reutilizar textos de marketing.
        "orientacoes": "",
    }
