"""Preview de PDF de termo com dados fictícios (biblioteca — sem atendimento)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from django.http import HttpResponse
from django.utils import timezone

from .models.termos_consentimento import TIPO_INTERATIVO, TIPO_SIMPLES
from .termo_consentimento_pdf import content_disposition_termo, gerar_pdf_termo_consentimento
from .termos_consentimento_service import normalizar_secoes


class _ProfissionalPreview:
    nome = "Dra. Maria Exemplo"
    cpf = ""
    email = "profissional@exemplo.com"
    conselho = "CRM"
    conselho_uf = "SP"
    registro_profissional = "123456"

    def formatar_conselho(self) -> str:
        return f"{self.conselho}-{self.conselho_uf} {self.registro_profissional}"


def _template_preview(payload: dict) -> SimpleNamespace:
    tipo = (payload.get("tipo") or TIPO_SIMPLES).strip()
    if tipo not in (TIPO_SIMPLES, TIPO_INTERATIVO):
        tipo = TIPO_SIMPLES
    secoes = normalizar_secoes(payload.get("secoes") or []) if tipo == TIPO_INTERATIVO else []
    return SimpleNamespace(
        nome=(payload.get("nome") or "Termo (pré-visualização)").strip() or "Termo (pré-visualização)",
        tipo=tipo,
        introducao=payload.get("introducao") or "",
        conteudo=payload.get("conteudo") or "",
        secoes=secoes,
        is_active=True,
        is_interativo=(tipo == TIPO_INTERATIVO),
    )


def _procedimentos_preview(payload: dict) -> list[SimpleNamespace]:
    nomes = payload.get("procedimento_nomes") or []
    if isinstance(nomes, str):
        nomes = [nomes]
    limpos = [str(n).strip() for n in nomes if str(n).strip()]
    if not limpos:
        limpos = ["Procedimento exemplo A", "Procedimento exemplo B"]
    return [SimpleNamespace(id=i + 1, nome=nome) for i, nome in enumerate(limpos[:20])]


def montar_termo_preview(loja_id: int, payload: dict):
    """Monta objetos leves compatíveis com gerar_pdf_termo_consentimento."""
    tpl = _template_preview(payload)
    procs = _procedimentos_preview(payload)
    lista_nomes = ", ".join(p.nome for p in procs)
    procedure = SimpleNamespace(
        id=procs[0].id,
        nome=lista_nomes if len(procs) > 1 else procs[0].nome,
        termo_template=tpl,
    )
    paciente = SimpleNamespace(
        nome="Paciente Exemplo da Silva",
        cpf="12345678909",
        email="paciente@exemplo.com",
        telefone="(11) 99999-0000",
    )
    consulta = SimpleNamespace(
        id=0,
        loja_id=loja_id,
        patient=paciente,
        professional=_ProfissionalPreview(),
        data_inicio=timezone.now(),
        numero=None,
    )
    termo_proc = SimpleNamespace(
        consulta=consulta,
        procedure=procedure,
        documento=None,
        documento_id=None,
        conteudo_termo=tpl.conteudo or "",
        respostas_interativo={},
        status_assinatura_termo="rascunho",
    )
    return termo_proc, procs


def _loja_preview(loja_id: int):
    """Tenta a loja real; se o banco local/tenant falhar, usa clínica fictícia."""
    try:
        from superadmin.models import Loja

        loja = Loja.objects.using("default").filter(id=loja_id).first()
        if loja is not None:
            return loja
    except Exception:
        pass
    return SimpleNamespace(
        id=loja_id,
        nome="Clínica Exemplo",
        cnpj="00.000.000/0000-00",
        telefone="(11) 3000-0000",
        email="contato@exemplo.com",
        logo_url="",
        logo_login_url="",
        endereco="Rua Exemplo, 100",
        cidade="São Paulo",
        estado="SP",
    )


def gerar_pdf_preview_template(loja_id: int, payload: dict):
    """Gera PDF de rascunho com paciente/profissional/procedimentos fictícios."""
    termo_proc, procs = montar_termo_preview(loja_id, payload)
    loja = _loja_preview(loja_id)

    def _procs(_termo):
        return procs

    # Preview não depende de config/timbrado da loja (evita create no tenant errado).
    with (
        patch("clinica_beleza.consentimento_service.procedimentos_do_termo", _procs),
        patch("clinica_beleza.termos_consentimento_service.pdf_usa_timbrado", return_value=False),
        patch("superadmin.models.Loja.objects") as loja_objects,
    ):
        loja_objects.using.return_value.filter.return_value.first.return_value = loja
        return gerar_pdf_termo_consentimento(termo_proc, incluir_assinaturas=False)


def resposta_pdf_preview(
    loja_id: int,
    payload: dict,
    *,
    disposition: str = "inline",
    filename_prefix: str = "Preview",
) -> HttpResponse:
    buf = gerar_pdf_preview_template(loja_id, payload)
    nome = (payload.get("nome") or "termo").strip() or "termo"
    safe = "".join(ch if ch.isalnum() or ch in (" ", "-", "_") else "" for ch in nome)[:60].strip() or "termo"
    filename = f"{filename_prefix}_{safe.replace(' ', '_')}.pdf"
    response = HttpResponse(buf.getvalue(), content_type="application/pdf")
    response["Cache-Control"] = "no-store"
    response["Content-Disposition"] = content_disposition_termo(
        filename, disposition=disposition if disposition in ("attachment", "inline") else "inline",
    )
    response["Access-Control-Expose-Headers"] = "Content-Disposition"
    return response
