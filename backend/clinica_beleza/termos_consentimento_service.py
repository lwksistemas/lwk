"""Validação e montagem de TCLE Interativo / termo simples."""
from __future__ import annotations

import json
import re
import uuid

from .models.termos_consentimento import (
    PDF_CABECALHO_LOGO,
    PDF_CABECALHO_TIMBRADO,
    SECAO_ASSINATURA,
    SECAO_CONSINTO,
    SECAO_FOTOS,
    SECAO_GRAVIDEZ,
    SECAO_PROFISSIONAL,
    SECAO_SIM_NAO,
    TermoConsentimentoConfig,
    TermoConsentimentoTemplate,
    TermoConsentimentoTemplateVersion,
)

_TIPOS_SECAO = {
    SECAO_SIM_NAO, SECAO_ASSINATURA, SECAO_GRAVIDEZ,
    SECAO_FOTOS, SECAO_CONSINTO, SECAO_PROFISSIONAL,
}
_ANDEM_RE = re.compile(r"anadem", re.IGNORECASE)

# Limite do campo livre "dúvidas" (endpoint público + PDF + conteudo_termo).
DUVIDAS_MAX_LEN = 2000
DUM_MAX_LEN = 40


def nome_sem_anadem(nome: str) -> str:
    limpo = _ANDEM_RE.sub("", nome or "")
    return re.sub(r"\s+", " ", limpo).strip(" -–—") or "TCLE Interativo"


def normalizar_secoes(raw) -> list[dict]:
    if not isinstance(raw, list):
        return []
    out = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        tipo = (item.get("tipo") or SECAO_SIM_NAO).strip()
        if tipo not in _TIPOS_SECAO:
            tipo = SECAO_SIM_NAO
        sid = (item.get("id") or "").strip() or str(uuid.uuid4())
        out.append({
            "id": sid,
            "codigo": (item.get("codigo") or "").strip()[:12],
            "titulo": nome_sem_anadem(item.get("titulo") or "")[:200],
            "texto": (item.get("texto") or "").strip(),
            "tipo": tipo,
            "ordem": i,
        })
    return out


def texto_plano_interativo(template: TermoConsentimentoTemplate) -> str:
    partes = []
    intro = (template.introducao or "").strip()
    if intro:
        partes.append(intro)
    for secao in normalizar_secoes(template.secoes):
        titulo = secao["titulo"]
        codigo = secao["codigo"]
        cab = f"{codigo}. {titulo}" if codigo else titulo
        if cab:
            partes.append(cab)
        if secao["texto"]:
            partes.append(secao["texto"])
    return "\n\n".join(partes)


TAMANHO_LOGO_ASSINATURA_PADRAO = 100
INTENSIDADE_LOGO_ASSINATURA_PADRAO = 55


def normalizar_logo_assinatura_termo(tamanho, intensidade) -> tuple[int, int]:
    """30–100 no quadro e 5–80 de opacidade. Fora da faixa volta ao desenho atual."""
    try:
        tamanho_n = int(tamanho)
    except (TypeError, ValueError):
        tamanho_n = TAMANHO_LOGO_ASSINATURA_PADRAO
    try:
        intensidade_n = int(intensidade)
    except (TypeError, ValueError):
        intensidade_n = INTENSIDADE_LOGO_ASSINATURA_PADRAO
    if tamanho_n < 30 or tamanho_n > 100:
        tamanho_n = TAMANHO_LOGO_ASSINATURA_PADRAO
    if intensidade_n < 5 or intensidade_n > 80:
        intensidade_n = INTENSIDADE_LOGO_ASSINATURA_PADRAO
    return tamanho_n, intensidade_n


def logo_assinatura_do_termo(loja_id: int | None) -> tuple[int, int]:
    cfg = obter_config_termo(loja_id)
    return normalizar_logo_assinatura_termo(
        getattr(cfg, "logo_assinatura_tamanho", TAMANHO_LOGO_ASSINATURA_PADRAO),
        getattr(cfg, "logo_assinatura_intensidade", INTENSIDADE_LOGO_ASSINATURA_PADRAO),
    )


def obter_config_termo(loja_id: int | None) -> TermoConsentimentoConfig:
    qs = TermoConsentimentoConfig.objects.all()
    if loja_id:
        qs = qs.filter(loja_id=loja_id)
    cfg = qs.first()
    if cfg:
        return cfg
    return TermoConsentimentoConfig.objects.create(
        loja_id=loja_id or 0,
        pdf_cabecalho=PDF_CABECALHO_LOGO,
    )


def pdf_usa_timbrado(loja_id: int | None) -> bool:
    cfg = obter_config_termo(loja_id)
    return cfg.pdf_cabecalho == PDF_CABECALHO_TIMBRADO


class ProcedimentoJaTemTermo(ValueError):
    """O procedimento já está vinculado a outro template."""


def vincular_procedimentos_ao_termo(
    template: TermoConsentimentoTemplate, procedure_ids: list[int] | None,
) -> None:
    """Vincula N procedimentos ao template. None ou [] desvincula todos.

    Procedimentos que já estavam no template e não vieram na lista são desvinculados.
    Levanta ProcedimentoJaTemTermo se algum procedimento já usa *outro* template.
    """
    from .models import Procedure

    atuais = list(Procedure.objects.filter(termo_template_id=template.id))
    ids: list[int] = []
    for raw in procedure_ids or []:
        if raw in (None, ""):
            continue
        try:
            pid = int(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("Procedimento inválido.") from exc
        if pid not in ids:
            ids.append(pid)

    if not ids:
        for proc in atuais:
            _desvincular_termo_procedimento(proc)
        return

    procs = {p.id: p for p in Procedure.objects.filter(pk__in=ids, is_active=True)}
    faltando = [pid for pid in ids if pid not in procs]
    if faltando:
        raise ValueError("Procedimento não encontrado.")
    for proc in procs.values():
        if proc.termo_template_id and proc.termo_template_id != template.id:
            raise ProcedimentoJaTemTermo(
                f"O procedimento “{proc.nome}” já tem outro termo. Cada procedimento usa um único termo.",
            )

    manter = set(procs)
    for outro in atuais:
        if outro.id not in manter:
            _desvincular_termo_procedimento(outro)
    for proc in procs.values():
        if proc.termo_template_id != template.id or not proc.termo_consentimento_ativo:
            proc.termo_template = template
            proc.termo_consentimento_ativo = True
            proc.save(update_fields=["termo_template", "termo_consentimento_ativo", "updated_at"])


def vincular_procedimento_ao_termo(template: TermoConsentimentoTemplate, procedure_id: int | None) -> None:
    """Compatibilidade: um único procedimento. procedure_id None desvincula todos."""
    vincular_procedimentos_ao_termo(template, [procedure_id] if procedure_id else None)


class TermoComDocumentosError(ValueError):
    """Modelo possui documentos de atendimento — exclusão definitiva bloqueada."""


class TermoComVinculosPendentesError(ValueError):
    """Arquivar exige revisão dos procedimentos ainda vinculados."""

    def __init__(self, message: str, procedimentos: list[dict]):
        super().__init__(message)
        self.procedimentos = procedimentos


def procedimentos_vinculados_do_template(template) -> list:
    from .models import Procedure

    return list(Procedure.objects.filter(termo_template_id=template.id).order_by("nome"))


def contar_documentos_do_template(template) -> int:
    from .models import ConsultaTermoDocumento

    return ConsultaTermoDocumento.objects.filter(template_id=template.id).count()


def template_tem_documentos_atendimento(template) -> bool:
    """True se já houve documento de atendimento ligado a este modelo (histórico a preservar)."""
    return contar_documentos_do_template(template) > 0


def resumo_biblioteca_termos() -> dict:
    """Indicadores da biblioteca (dados reais da loja)."""
    from .models import Procedure

    qs = TermoConsentimentoTemplate.objects.all()
    ativos = qs.filter(is_active=True)
    ids_com_vinculo = set(
        Procedure.objects.filter(
            termo_template_id__isnull=False,
            termo_template__is_active=True,
            is_active=True,
        ).values_list("termo_template_id", flat=True)
    )
    return {
        "total": ativos.count(),
        "obrigatorios": ativos.filter(obrigatorio=True).count(),
        "informativos": ativos.filter(obrigatorio=False).count(),
        "sem_procedimentos": sum(1 for t in ativos if t.id not in ids_com_vinculo),
        "arquivados": qs.filter(is_active=False).count(),
    }

def arquivar_termo_template(
    template,
    *,
    confirmar_revisao_vinculos: bool = False,
    desvincular: bool = False,
) -> TermoConsentimentoTemplate:
    """Arquiva (is_active=False) sem apagar histórico.

    Se ainda houver procedimentos vinculados, exige revisão explícita e desvinculação
    consciente — arquivar sem desvincular faria o requisito sumir em silêncio (template inativo).
    """
    procs = procedimentos_vinculados_do_template(template)
    if procs and not (confirmar_revisao_vinculos and desvincular):
        raise TermoComVinculosPendentesError(
            "Revise os procedimentos vinculados antes de arquivar. "
            "O arquivamento não remove automaticamente as exigências de consentimento — "
            "é preciso desvinculá-los ou transferi-los a outro termo.",
            [
                {"id": p.id, "nome": p.nome, "is_active": bool(getattr(p, "is_active", True))}
                for p in procs
            ],
        )
    if procs and desvincular:
        vincular_procedimentos_ao_termo(template, [])
    template.is_active = False
    template.save(update_fields=["is_active", "updated_at"])
    return template


def reativar_termo_template(template) -> TermoConsentimentoTemplate:
    template.is_active = True
    template.save(update_fields=["is_active", "updated_at"])
    return template


def excluir_termo_template_definitivo(template) -> None:
    """Exclusão definitiva só quando não há documentos de atendimento."""
    if template_tem_documentos_atendimento(template):
        raise TermoComDocumentosError(
            "Este modelo possui documentos enviados ou vinculados a atendimentos. "
            "Não é possível excluir — arquive para preservar o histórico.",
        )
    procs = procedimentos_vinculados_do_template(template)
    if procs:
        raise TermoComVinculosPendentesError(
            "Desvincule ou transfira os procedimentos antes de excluir o modelo.",
            [{"id": p.id, "nome": p.nome, "is_active": bool(getattr(p, "is_active", True))} for p in procs],
        )
    template.delete()


def duplicar_termo_template(template, *, created_by_id: int | None = None) -> TermoConsentimentoTemplate:
    """Copia conteúdo e configurações; não copia vínculos, docs, assinaturas nem versões antigas."""
    from .estoque_service import tenant_atomic

    nome_base = (template.nome or "Termo").strip()
    novo_nome = f"{nome_base} (cópia)"
    if len(novo_nome) > 200:
        novo_nome = novo_nome[:197] + "…"
    with tenant_atomic():
        novo = TermoConsentimentoTemplate.objects.create(
            loja_id=template.loja_id,
            nome=novo_nome,
            tipo=template.tipo,
            introducao=template.introducao or "",
            conteudo=template.conteudo or "",
            secoes=json.loads(json.dumps(template.secoes or [])),
            is_active=True,
            obrigatorio=bool(template.obrigatorio),
            exige_assinatura_paciente=bool(template.exige_assinatura_paciente),
            exige_assinatura_profissional=bool(template.exige_assinatura_profissional),
            momento_bloqueio=template.momento_bloqueio,
        )
        criar_versao_template(novo, created_by_id=created_by_id, forcar=True)
    return novo


def _desvincular_termo_procedimento(proc) -> None:
    proc.termo_template = None
    if not (proc.termo_consentimento or "").strip():
        proc.termo_consentimento_ativo = False
        proc.save(update_fields=["termo_template", "termo_consentimento_ativo", "updated_at"])
    else:
        proc.save(update_fields=["termo_template", "updated_at"])


def sanitizar_respostas_interativo(
    secoes: list[dict],
    respostas,
    *,
    existentes=None,
) -> dict:
    """Corta campos livres e descarta chaves que não são da seção (evita JSON enorme).

    Chaves com prefixo `_` nunca vêm do corpo do cliente (evita forjar `_texto_assinado`).
    Se `existentes` tiver chaves `_` já gravadas pelo servidor, elas são reaplicadas.
    """
    respostas = respostas if isinstance(respostas, dict) else {}
    ids_ok = {s["id"] for s in (secoes or []) if isinstance(s, dict) and s.get("id")}
    out: dict = {}
    for sid, resp in respostas.items():
        if not isinstance(sid, str) or sid.startswith("_"):
            continue
        if sid not in ids_ok or not isinstance(resp, dict):
            continue
        limpo = {
            k: v
            for k, v in resp.items()
            if k in ("sim_nao", "duvidas", "dum", "nao_me_recordo", "consinto")
        }
        if "duvidas" in limpo:
            limpo["duvidas"] = str(limpo.get("duvidas") or "")[:DUVIDAS_MAX_LEN]
        if "dum" in limpo:
            limpo["dum"] = str(limpo.get("dum") or "")[:DUM_MAX_LEN]
        if "sim_nao" in limpo and limpo["sim_nao"] is not None:
            limpo["sim_nao"] = str(limpo["sim_nao"])[:10]
        if "consinto" in limpo and limpo["consinto"] is not None:
            limpo["consinto"] = str(limpo["consinto"])[:20]
        out[sid] = limpo

    existentes = existentes if isinstance(existentes, dict) else {}
    for sid, resp in existentes.items():
        if not isinstance(sid, str) or not sid.startswith("_"):
            continue
        # Só strings internas do servidor (ex.: texto congelado); dict/_big não voltam.
        if isinstance(resp, str):
            out[sid] = resp[:50_000]
    return out


ACAO_CONSINTO = "consinto"
ACAO_DUVIDAS = "duvidas"
ACAO_RECUSA = "recusa"
ACOES_VALIDAS = (ACAO_CONSINTO, ACAO_DUVIDAS, ACAO_RECUSA)

_ALIAS_ACAO = {
    "consinto": ACAO_CONSINTO,
    "duvidas": ACAO_DUVIDAS,
    "dúvidas": ACAO_DUVIDAS,
    "tenho_duvidas": ACAO_DUVIDAS,
    "recusa": ACAO_RECUSA,
    "recuso": ACAO_RECUSA,  # valor legado do formulário
    "nao_consinto": ACAO_RECUSA,
    "não_consinto": ACAO_RECUSA,
}


def normalizar_acao_paciente(valor) -> str | None:
    """Mapeia o valor enviado pelo paciente para consinto | duvidas | recusa (None se inválido)."""
    chave = str(valor or "").strip().lower().replace(" ", "_")
    return _ALIAS_ACAO.get(chave)


def acao_das_respostas(secoes: list[dict], respostas: dict) -> str | None:
    """Ação escolhida na seção "consinto" do TCLE (None se a seção não existe ou está vazia)."""
    respostas = respostas if isinstance(respostas, dict) else {}
    for secao in secoes or []:
        if secao.get("tipo") != SECAO_CONSINTO:
            continue
        resp = respostas.get(secao["id"]) or {}
        if isinstance(resp, dict):
            acao = normalizar_acao_paciente(resp.get("consinto"))
            if acao:
                return acao
    return None


def texto_da_manifestacao(secoes: list[dict], respostas: dict) -> str:
    """Texto livre (dúvida/motivo) da seção "consinto" — reaproveita o campo `duvidas`."""
    respostas = respostas if isinstance(respostas, dict) else {}
    for secao in secoes or []:
        if secao.get("tipo") != SECAO_CONSINTO:
            continue
        resp = respostas.get(secao["id"]) or {}
        if isinstance(resp, dict):
            texto = str(resp.get("duvidas") or "").strip()
            if texto:
                return texto[:DUVIDAS_MAX_LEN]
    return ""


def validar_respostas_interativo(
    secoes: list[dict], respostas: dict, *, acao: str | None = None,
) -> str | None:
    """Retorna erro ou None se o paciente pode registrar a manifestação.

    `acao` = "duvidas" ou "recusa": o paciente não está consentindo, então não exige
    SIM/CONSINTO (o termo continua pendente). Sem `acao` (ou "consinto") vale a regra completa.
    """
    if acao in (ACAO_DUVIDAS, ACAO_RECUSA):
        return None
    respostas = respostas if isinstance(respostas, dict) else {}
    for secao in secoes:
        sid = secao["id"]
        tipo = secao["tipo"]
        resp = respostas.get(sid) or {}
        if not isinstance(resp, dict):
            resp = {}
        if tipo in (SECAO_SIM_NAO, SECAO_FOTOS):
            valor = (resp.get("sim_nao") or "").strip().lower()
            if valor not in ("sim", "nao", "não"):
                return f"Responda SIM ou NÃO na seção {secao.get('titulo') or sid}."
            if tipo == SECAO_SIM_NAO and valor != "sim":
                return (
                    f"Marque SIM em “{secao.get('titulo') or 'esta seção'}” "
                    "para confirmar que entendeu. Se restar dúvida, escolha TENHO DÚVIDAS no final."
                )
        if tipo == SECAO_GRAVIDEZ:
            valor = (resp.get("sim_nao") or "").strip().lower()
            if valor not in ("sim", "nao", "não"):
                return "Informe se há risco de gravidez."
        if tipo == SECAO_CONSINTO:
            valor = (resp.get("consinto") or "").strip().lower()
            if valor != "consinto":
                return "Para assinar, escolha CONSINTO na última seção."
    return None


def template_do_procedimento(procedure) -> TermoConsentimentoTemplate | None:
    tpl = getattr(procedure, "termo_template", None)
    if tpl and getattr(tpl, "is_active", True):
        return tpl
    return None


# ---------------------------------------------------------------------------
# Versionamento do template (Fase D)
# ---------------------------------------------------------------------------

CAMPOS_VERSIONADOS = (
    "nome",
    "tipo",
    "introducao",
    "conteudo",
    "secoes",
    "obrigatorio",
    "exige_assinatura_paciente",
    "exige_assinatura_profissional",
    "momento_bloqueio",
)


_ROTULOS_CAMPO_VERSAO = {
    "nome": "nome",
    "tipo": "tipo",
    "introducao": "introdução",
    "conteudo": "conteúdo",
    "secoes": "seções",
    "obrigatorio": "obrigatoriedade",
    "exige_assinatura_paciente": "assinatura do paciente",
    "exige_assinatura_profissional": "assinatura do profissional",
    "momento_bloqueio": "momento do bloqueio",
}


def snapshot_template(template) -> dict:
    """Valores do template que entram numa versão (cópia, não referência)."""
    snap = {campo: getattr(template, campo, None) for campo in CAMPOS_VERSIONADOS}
    snap["secoes"] = json.loads(json.dumps(snap.get("secoes") or []))
    for campo in ("introducao", "conteudo"):
        snap[campo] = snap.get(campo) or ""
    return snap


def ultima_versao_template(template) -> TermoConsentimentoTemplateVersion | None:
    return (
        TermoConsentimentoTemplateVersion.objects.filter(template_id=template.pk)
        .order_by("-versao")
        .first()
    )


def _snapshot_da_versao(versao) -> dict:
    snap = {campo: getattr(versao, campo, None) for campo in CAMPOS_VERSIONADOS}
    snap["secoes"] = snap.get("secoes") or []
    for campo in ("introducao", "conteudo"):
        snap[campo] = snap.get(campo) or ""
    return snap


def descrever_alteracao_versao(anterior, atual) -> str:
    """Resumo legível da diferença entre duas versões (ou 'Versão inicial')."""
    if anterior is None:
        return "Versão inicial"
    antes = _snapshot_da_versao(anterior)
    depois = _snapshot_da_versao(atual)
    mudancas = [
        _ROTULOS_CAMPO_VERSAO[campo]
        for campo in CAMPOS_VERSIONADOS
        if antes.get(campo) != depois.get(campo)
    ]
    if not mudancas:
        return ""
    if len(mudancas) == 1:
        return f"Alteração em {mudancas[0]}"
    if len(mudancas) == 2:
        return f"Alteração em {mudancas[0]} e {mudancas[1]}"
    return "Alteração em " + ", ".join(mudancas[:-1]) + f" e {mudancas[-1]}"


def nomes_usuarios_por_ids(ids: list[int]) -> dict[int, str]:
    """Resolve ids de usuário (auth) para nome de exibição; ignora ids inválidos."""
    limpos = sorted({int(i) for i in ids if i})
    if not limpos:
        return {}
    try:
        from django.contrib.auth import get_user_model

        User = get_user_model()
        mapa: dict[int, str] = {}
        for user in User.objects.using("default").filter(id__in=limpos).only(
            "id", "first_name", "last_name", "username", "email",
        ):
            nome = (user.get_full_name() or "").strip()
            if not nome:
                nome = (getattr(user, "username", "") or "").strip()
            if not nome:
                nome = (getattr(user, "email", "") or "").strip()
            if nome:
                mapa[int(user.id)] = nome
        return mapa
    except Exception:
        return {}


def serializar_versao_template(
    versao,
    *,
    is_atual: bool = False,
    descricao: str = "",
    created_by_nome: str | None = None,
    incluir_conteudo: bool = True,
) -> dict:
    """Payload de leitura de uma versão (lista ou detalhe)."""
    data = {
        "id": versao.id,
        "versao": versao.versao,
        "nome": versao.nome,
        "tipo": versao.tipo,
        "obrigatorio": bool(versao.obrigatorio),
        "exige_assinatura_paciente": bool(versao.exige_assinatura_paciente),
        "exige_assinatura_profissional": bool(versao.exige_assinatura_profissional),
        "momento_bloqueio": versao.momento_bloqueio,
        "created_at": versao.created_at,
        "created_by_id": versao.created_by_id,
        "created_by_nome": created_by_nome,
        "descricao_alteracao": descricao or None,
        "is_atual": is_atual,
    }
    if incluir_conteudo:
        data["introducao"] = versao.introducao or ""
        data["conteudo"] = versao.conteudo or ""
        data["secoes"] = versao.secoes or []
    return data


def obter_versao_template(template_id: int, numero: int):
    return (
        TermoConsentimentoTemplateVersion.objects.filter(
            template_id=template_id, versao=numero,
        ).first()
    )


def criar_versao_template(
    template, created_by_id: int | None = None, *, forcar: bool = False,
) -> TermoConsentimentoTemplateVersion:
    """Grava uma nova versão (vN+1) do template.

    Sem `forcar`, não cria versão nova se nada mudou desde a última (idempotente):
    editar só vínculos de procedimento ou `is_active` não gera versão.
    """
    from django.db import IntegrityError

    from .estoque_service import tenant_atomic

    snap = snapshot_template(template)
    for _tentativa in range(3):
        ultima = ultima_versao_template(template)
        if ultima is not None and not forcar and _snapshot_da_versao(ultima) == snap:
            return ultima
        proxima = (ultima.versao if ultima else 0) + 1
        try:
            with tenant_atomic():
                return TermoConsentimentoTemplateVersion.objects.create(
                    loja_id=template.loja_id,
                    template=template,
                    versao=proxima,
                    created_by_id=created_by_id,
                    **snap,
                )
        except IntegrityError:
            # Outro worker gravou a mesma versão; recalcula.
            continue
    raise RuntimeError("Não foi possível gravar a versão do termo.")


def garantir_versao_template(template) -> TermoConsentimentoTemplateVersion:
    """Última versão do template; cria a v1 (ou a nova, se o template mudou) quando preciso."""
    return criar_versao_template(template)


def template_efetivo_do_termo(termo_proc, procedure=None):
    """Template que vale para o termo: snapshot do documento, ou template atual do procedimento.

    Documento com `template_version` renderiza sempre a versão congelada — editar o template
    depois não altera termos já criados/enviados. Termo legado sem versão cai no template atual.
    """
    documento = getattr(termo_proc, "documento", None)
    versao = getattr(documento, "template_version", None) if documento is not None else None
    if versao is not None:
        return versao
    if procedure is None:
        procedure = getattr(termo_proc, "procedure", None)
    return template_do_procedimento(procedure) if procedure is not None else None
