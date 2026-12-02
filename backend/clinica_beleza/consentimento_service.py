"""Termo de consentimento esclarecido — Clínica da Beleza.

Monta o texto do termo e verifica se a consulta exige assinatura digital.
"""
from __future__ import annotations

from django.utils import timezone

from .models import (
    ConsultaAssinaturaTermo,
    ConsultaTermoDocumento,
    ConsultaTermoDocumentoProcedimento,
    ConsultaTermoProcedimento,
    Procedure,
)
from .models.termos_consentimento import MOMENTO_BLOQUEIO_REALIZAR_PROCEDIMENTO
from .termo_identificacao import capitalizar_exibicao, normalizar_caixa_termo

# Domínios com erro de digitação frequente — bloqueia envio e orienta correção no cadastro.
_EMAIL_DOMINIO_TYPO: dict[str, str] = {
    "homail.com": "hotmail.com",
    "hotmial.com": "hotmail.com",
    "hotmal.com": "hotmail.com",
    "gmial.com": "gmail.com",
    "gmal.com": "gmail.com",
    "gmai.com": "gmail.com",
    "outlok.com": "outlook.com",
    "outllok.com": "outlook.com",
    "yaho.com": "yahoo.com",
    "yahooo.com": "yahoo.com",
}


def aviso_email_paciente_suspeito(email: str) -> str | None:
    """Retorna mensagem de erro se o domínio do e-mail parece digitado errado."""
    email = (email or "").strip().lower()
    if "@" not in email:
        return None
    dominio = email.rsplit("@", 1)[-1]
    sugestao = _EMAIL_DOMINIO_TYPO.get(dominio)
    if not sugestao:
        return None
    corrigido = f'{email.rsplit("@", 1)[0]}@{sugestao}'
    return (
        f"E-mail do paciente parece incorreto ({email}). "
        f"Corrija no cadastro do paciente (sugestão: {corrigido}) e tente novamente."
    )


def procedimento_exige_termo(proc) -> bool:
    """True quando o procedimento tem termo ativo: template ligado ou texto legado."""
    if proc is None or not getattr(proc, "termo_consentimento_ativo", False):
        return False
    template = getattr(proc, "termo_template", None)
    if getattr(proc, "termo_template_id", None) and template is not None and getattr(template, "is_active", True):
        return True
    return bool((getattr(proc, "termo_consentimento", None) or "").strip())


def _procedimentos_com_termo_ativo(consulta) -> list[Procedure]:
    """Procedimentos da consulta com termo de consentimento ativo.

    Composição da sessão: só vale o que está nesta consulta/agendamento. No protocolo
    personalizado, `agendar_protocolo_personalizado` e o realinhamento de sessões futuras
    gravam em `appointment_procedures` apenas os itens da sessão (distribuição por sessão),
    então os procedimentos de outras sessões do contrato NÃO entram aqui — não é preciso
    consultar ProtocoloContratoSessaoProcedimento.
    """
    vistos: set[int] = set()
    resultado: list[Procedure] = []

    def _add(proc: Procedure | None):
        if not proc or proc.id in vistos:
            return
        if procedimento_exige_termo(proc):
            vistos.add(proc.id)
            resultado.append(proc)

    appointment = getattr(consulta, "appointment", None)
    if appointment:
        for ap in appointment.appointment_procedures.select_related("procedure__termo_template").all():
            _add(ap.procedure)

    for cpu in consulta.produtos_estoque.select_related("produto__procedure__termo_template").all():
        prod = cpu.produto
        if prod and prod.procedure_id:
            _add(prod.procedure)

    if consulta.procedure_id:
        _add(consulta.procedure)

    return resultado


def consulta_exige_termo_consentimento(consulta) -> bool:
    """True se há produto/procedimento com termo ativo na consulta."""
    return bool(_procedimentos_com_termo_ativo(consulta))


def consulta_exige_termo_listagem(consulta) -> bool:
    """Usa o procedimento já carregado na lista. Não consulta produto nem banco de novo."""
    appointment = getattr(consulta, "appointment", None)
    if appointment is not None:
        for item in appointment.appointment_procedures.all():
            if procedimento_exige_termo(getattr(item, "procedure", None)):
                return True
    return procedimento_exige_termo(getattr(consulta, "procedure", None))


def _template_do_termo_para_obrigatoriedade(termo):
    """Template que define a obrigatoriedade: do documento, ou do procedimento (legado)."""
    doc = getattr(termo, "documento", None)
    if doc is not None:
        return getattr(doc, "template", None)
    proc = getattr(termo, "procedure", None)
    if proc is not None and getattr(proc, "termo_template_id", None):
        return getattr(proc, "termo_template", None)
    return None


def termo_e_obrigatorio(termo) -> bool:
    """Com template vale a flag `obrigatorio`; texto legado sem template é obrigatório."""
    template = _template_do_termo_para_obrigatoriedade(termo)
    if template is None:
        return True
    return bool(getattr(template, "obrigatorio", False))


def listar_termos_obrigatorios_pendentes(consulta) -> list[dict]:
    """Termos obrigatórios ainda não concluídos.

    Um documento que cobre vários procedimentos aparece uma única vez.
    Não altera registros históricos — só lê status atual.
    """
    if not consulta_exige_termo_consentimento(consulta):
        return []
    termos = garantir_termos_procedimento(consulta)
    pendentes: list[dict] = []
    por_documento: dict[int, dict] = {}
    for termo in termos:
        status = (getattr(termo, "status_assinatura_termo", None) or "rascunho").strip()
        if status == "concluido":
            continue
        if not termo_e_obrigatorio(termo):
            continue
        proc = getattr(termo, "procedure", None)
        nome = (getattr(proc, "nome", None) or "Procedimento").strip()
        documento_id = getattr(termo, "documento_id", None)
        if documento_id and documento_id in por_documento:
            existente = por_documento[documento_id]
            existente["procedure_nome"] = f'{existente["procedure_nome"]}, {nome}'
            continue
        item = {
            "id": termo.id,
            "documento_id": documento_id,
            "procedure_id": getattr(termo, "procedure_id", None),
            "procedure_nome": nome,
            "status": status,
            "status_display": STATUS_TERMO_DISPLAY.get(status, status),
        }
        if documento_id:
            por_documento[documento_id] = item
        pendentes.append(item)
    return pendentes


def procedimentos_bloqueados_por_termo(consulta) -> set[int]:
    """Procedimentos que não podem ser realizados: termo obrigatório não concluído
    em template com momento_bloqueio = realizar_procedimento."""
    atuais = {p.id for p in _procedimentos_com_termo_ativo(consulta)}
    if not atuais:
        return set()
    garantir_termos_procedimento(consulta)
    bloqueados: set[int] = set()
    docs = (
        ConsultaTermoDocumento.objects.filter(consulta=consulta, template__isnull=False)
        .exclude(status_assinatura_termo="concluido")
        .select_related("template")
    )
    for doc in docs:
        tpl = doc.template
        if not tpl.obrigatorio or tpl.momento_bloqueio != MOMENTO_BLOQUEIO_REALIZAR_PROCEDIMENTO:
            continue
        ids = ConsultaTermoDocumentoProcedimento.objects.filter(documento=doc).values_list(
            "procedure_id", flat=True,
        )
        bloqueados.update(set(ids) & atuais)
    return bloqueados


def mensagem_bloqueio_termos_pendentes(pendentes: list[dict]) -> str:
    """Mensagem clara para API/UI quando a finalização é bloqueada."""
    if not pendentes:
        return ""
    nomes = [p.get("procedure_nome") or "Procedimento" for p in pendentes]
    lista = "; ".join(f"{n} ({p.get('status_display') or p.get('status')})" for n, p in zip(nomes, pendentes))
    if len(pendentes) == 1:
        return (
            "Não é possível finalizar: há termo de consentimento obrigatório pendente "
            f"({lista}). Abra a área de Termos de consentimento, envie e conclua as assinaturas."
        )
    return (
        "Não é possível finalizar: há termos de consentimento obrigatórios pendentes "
        f"({lista}). Abra a área de Termos de consentimento, envie e conclua as assinaturas."
    )


def _dados_loja(loja_id: int) -> dict:
    from superadmin.models import Loja

    loja = Loja.objects.using("default").filter(id=loja_id).first()
    if not loja:
        return {"nome": "Clínica", "cnpj": "", "endereco": "", "telefone": "", "email": ""}
    from .termo_identificacao import cnpj_loja, email_loja, endereco_completo_loja, telefone_loja

    return {
        "nome": loja.nome or "Clínica",
        "cnpj": cnpj_loja(loja),
        "endereco": endereco_completo_loja(loja),
        "telefone": telefone_loja(loja),
        "email": email_loja(loja),
    }


def formatar_rotulo_resposta_tcle(valor: str) -> str:
    """Exibe SIM/NÃO/CONSINTO com acentuação — sem alterar o valor gravado."""
    bruto = (valor or "").strip()
    if not bruto:
        return ""
    chave = (
        bruto.upper()
        .replace("Ã", "A")
        .replace("Á", "A")
        .replace("À", "A")
        .replace("_", " ")
    )
    chave = " ".join(chave.split())
    mapa = {
        "NAO": "NÃO",
        "SIM": "SIM",
        "CONSINTO": "CONSINTO",
        "NAO CONSINTO": "NÃO CONSINTO",
        "TENHO DUVIDAS": "TENHO DÚVIDAS",
        "DUVIDAS": "TENHO DÚVIDAS",
        "RECUSO": "RECUSO",
    }
    return mapa.get(chave, bruto.upper())


def sanitizar_cpf_vazio_no_texto_termo(texto: str) -> str:
    """Remove cláusulas de CPF vazio só na exibição — não inventa CPF nem grava no banco.

    Ex.: "portador(a) do CPF ," → remove o trecho, preservando o restante do parágrafo.
    """
    import re

    out = texto or ""
    if not out.strip():
        return out
    # Só quando o placeholder ficou vazio: "portador(a) do CPF ," (não remove CPF preenchido).
    out = re.sub(
        r",?\s*portador(?:\(a\)|a|es)?\s+do\s+CPF\s*,",
        ",",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\bCPF\s*,", ",", out, flags=re.IGNORECASE)
    out = re.sub(r",\s*,+", ",", out)
    out = re.sub(r"\s+,", ",", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return out.strip()


def _formatar_cpf_ctx(cpf: str) -> str:
    bruto = (cpf or "").strip()
    if not bruto:
        return ""
    try:
        from core.cpf_utils import normalizar_cpf_cnpj

        return normalizar_cpf_cnpj(bruto) or bruto
    except Exception:
        return bruto


def _renderizar_bloco_termo(template: str, ctx: dict) -> str:
    texto = template or ""
    for chave, valor in ctx.items():
        texto = texto.replace(f"{{{chave}}}", str(valor or ""))
    texto = sanitizar_cpf_vazio_no_texto_termo(texto)
    return normalizar_caixa_termo(texto)


def nomes_procedimentos_juntos(procedimentos) -> str:
    """Nomes dos procedimentos do documento: 'A, B e C'."""
    nomes = [capitalizar_exibicao(getattr(p, "nome", "") or "") for p in procedimentos or []]
    nomes = [n for n in nomes if n]
    if len(nomes) <= 1:
        return "".join(nomes)
    return ", ".join(nomes[:-1]) + " e " + nomes[-1]


def renderizar_texto_termo(template: str, consulta, procedure=None, procedimentos=None) -> str:
    """Substitui {paciente_nome}, {data}, {clinica_nome}, etc. no texto do termo."""
    ctx = _ctx_base_termo(consulta)
    if procedure is not None:
        nome = capitalizar_exibicao(getattr(procedure, "nome", "") or "")
        ctx["procedimento"] = nome
        ctx["procedimentos"] = nome
    if procedimentos:
        ctx["procedimentos"] = nomes_procedimentos_juntos(procedimentos)
    return _renderizar_bloco_termo(template or "", ctx)


def _ctx_base_termo(consulta) -> dict:
    loja = _dados_loja(consulta.loja_id)
    paciente = consulta.patient
    prof = consulta.professional
    data_str = timezone.localtime().strftime("%d/%m/%Y")
    if consulta.data_inicio:
        data_str = timezone.localtime(consulta.data_inicio).strftime("%d/%m/%Y")
    return {
        "paciente_nome": capitalizar_exibicao(paciente.nome if paciente else ""),
        "paciente_cpf": _formatar_cpf_ctx(getattr(paciente, "cpf", "") or ""),
        "paciente_email": getattr(paciente, "email", "") or "",
        "paciente_telefone": getattr(paciente, "telefone", "") or "",
        "profissional_nome": capitalizar_exibicao(prof.nome if prof else ""),
        "profissional_conselho": prof.formatar_conselho() if prof else "",
        "profissional_cpf": _formatar_cpf_ctx(getattr(prof, "cpf", "") or ""),
        "clinica_nome": capitalizar_exibicao(loja["nome"]),
        "clinica_cnpj": loja["cnpj"],
        "clinica_endereco": capitalizar_exibicao(loja["endereco"]),
        "clinica_telefone": loja["telefone"],
        "clinica_email": loja["email"],
        "data": data_str,
    }


CHAVE_TEXTO_ASSINADO = "_texto_assinado"


def _respostas_do_termo(termo_proc) -> dict:
    respostas = getattr(termo_proc, "respostas_interativo", None)
    return dict(respostas) if isinstance(respostas, dict) else {}


def procedimentos_do_termo(termo_proc) -> list:
    """Procedimentos cobertos pelo documento do termo (vazio se for termo legado sem documento)."""
    documento_id = getattr(termo_proc, "documento_id", None)
    if not documento_id:
        return []
    vinculos = ConsultaTermoDocumentoProcedimento.objects.filter(
        documento_id=documento_id,
    ).select_related("procedure")
    return sorted((v.procedure for v in vinculos), key=lambda p: (p.nome or "").lower())


def texto_termo_com_respostas(termo_proc) -> str:
    """Texto que as duas partes leram, com as respostas do paciente."""
    from .termos_consentimento_service import (
        DUM_MAX_LEN,
        DUVIDAS_MAX_LEN,
        normalizar_secoes,
        template_efetivo_do_termo,
    )

    consulta = termo_proc.consulta
    procedure = termo_proc.procedure
    tpl = template_efetivo_do_termo(termo_proc)
    respostas = _respostas_do_termo(termo_proc)
    procs_doc = procedimentos_do_termo(termo_proc)
    if tpl and tpl.is_interativo:
        linhas = []
        intro = renderizar_texto_termo((tpl.introducao or "").strip(), consulta, procedure, procs_doc)
        if intro:
            linhas.append(intro)
        for secao in normalizar_secoes(tpl.secoes):
            cab = renderizar_texto_termo(secao["titulo"], consulta, procedure, procs_doc)
            if secao["codigo"]:
                cab = f"{secao['codigo']}. {cab}"
            if cab:
                linhas.append(cab)
            texto_secao = renderizar_texto_termo(secao["texto"], consulta, procedure, procs_doc)
            if texto_secao:
                linhas.append(texto_secao)
            resp = respostas.get(secao["id"]) or {}
            if not isinstance(resp, dict):
                continue
            sim = formatar_rotulo_resposta_tcle(resp.get("sim_nao") or "")
            if sim:
                linhas.append(f"Resposta: {sim}")
            duvida = (resp.get("duvidas") or "").strip()[:DUVIDAS_MAX_LEN]
            if duvida:
                linhas.append(f"Dúvidas: {duvida}")
            if secao["tipo"] == "gravidez":
                if resp.get("nao_me_recordo"):
                    linhas.append("Data da última menstruação: não me recordo")
                elif (resp.get("dum") or "").strip():
                    dum = str(resp.get("dum") or "").strip()[:DUM_MAX_LEN]
                    linhas.append(f"Data da última menstruação: {dum}")
            cons = formatar_rotulo_resposta_tcle(resp.get("consinto") or "")
            if cons:
                linhas.append(f"Manifestação: {cons}")
        return "\n\n".join(linhas).strip()

    return limpar_conteudo_termo_exibicao(
        (termo_proc.conteudo_termo or "")
        or montar_conteudo_termo_procedimento(consulta, procedure, procs_doc, template=tpl)
        or "",
    )


def congelar_termo_assinado(termo_proc) -> str:
    """Guarda o texto no momento em que as duas partes concluem a assinatura."""
    respostas = _respostas_do_termo(termo_proc)
    guardado = (respostas.get(CHAVE_TEXTO_ASSINADO) or "").strip()
    if guardado:
        return guardado
    texto = texto_termo_com_respostas(termo_proc)
    respostas[CHAVE_TEXTO_ASSINADO] = texto
    termo_proc.respostas_interativo = respostas
    termo_proc.conteudo_termo = texto
    termo_proc.save(update_fields=[
        "status_assinatura_termo", "conteudo_termo", "respostas_interativo", "updated_at",
    ])
    return texto


def texto_termo_assinado(termo_proc) -> str:
    """Depois das duas assinaturas, o PDF usa só o texto guardado."""
    if getattr(termo_proc, "status_assinatura_termo", "") != "concluido":
        return ""
    return congelar_termo_assinado(termo_proc)


def _acentuar_respostas_tcle_exibicao(texto: str) -> str:
    """Corrige NAO → NÃO só na exibição de respostas/manifestações congeladas."""
    import re

    out = texto or ""
    out = re.sub(r"(Resposta:\s*)NAO\b", r"\1NÃO", out, flags=re.IGNORECASE)
    out = re.sub(r"(Manifestação:\s*)NAO\b", r"\1NÃO", out, flags=re.IGNORECASE)
    out = re.sub(r"(Manifestacao:\s*)NAO\b", r"\1NÃO", out, flags=re.IGNORECASE)
    return out


def limpar_conteudo_termo_exibicao(conteudo: str) -> str:
    """Remove cabeçalho legado e cláusulas de CPF vazio só na exibição (não grava)."""
    texto = (conteudo or "").strip()
    if not texto:
        return ""
    if "Clínica:" in texto and "Paciente:" in texto and "Procedimento:" in texto:
        sep = "—" * 40
        if sep in texto:
            _, resto = texto.split(sep, 1)
            resto = resto.strip()
            if resto:
                texto = resto
    texto = sanitizar_cpf_vazio_no_texto_termo(texto)
    texto = _acentuar_respostas_tcle_exibicao(texto)
    return normalizar_caixa_termo(texto)


def montar_conteudo_termo_procedimento(
    consulta, procedure: Procedure, procedimentos=None, template=None,
) -> str:
    """Gera o texto jurídico do termo (metadados ficam no layout do PDF).

    `procedimentos`: todos os procedimentos do documento — alimenta {procedimentos}.
    `template`: snapshot (TermoConsentimentoTemplateVersion) ou template; se None usa o atual.
    """
    from .termos_consentimento_service import template_do_procedimento, texto_plano_interativo

    nome_proc = (
        nomes_procedimentos_juntos(procedimentos) if procedimentos else procedure.nome
    )

    tpl = template if template is not None else template_do_procedimento(procedure)
    if tpl:
        if tpl.is_interativo:
            tpl_texto = texto_plano_interativo(tpl)
        else:
            tpl_texto = (tpl.conteudo or "").strip()
        if tpl_texto:
            ctx_base = _ctx_base_termo(consulta)
            ctx = {**ctx_base, "procedimento": procedure.nome, "procedimentos": nome_proc}
            return _renderizar_bloco_termo(tpl_texto, ctx)

    tpl = (procedure.termo_consentimento or "").strip()
    if not tpl:
        return ""

    ctx_base = _ctx_base_termo(consulta)
    ctx = {**ctx_base, "procedimento": procedure.nome, "procedimentos": nome_proc}
    return _renderizar_bloco_termo(tpl, ctx)


def sincronizar_status_consulta(consulta) -> None:
    """Atualiza status agregado da consulta a partir dos termos por procedimento."""
    termos = list(
        ConsultaTermoProcedimento.objects.filter(consulta=consulta).values_list(
            "status_assinatura_termo", flat=True,
        ),
    )
    if not termos:
        return
    if all(s == "concluido" for s in termos):
        novo = "concluido"
    elif any(s == "duvidas" for s in termos):
        novo = "duvidas"
    elif any(s == "aguardando_profissional" for s in termos):
        novo = "aguardando_profissional"
    elif any(s == "esclarecido" for s in termos):
        novo = "esclarecido"
    elif any(s == "aguardando_paciente" for s in termos):
        novo = "aguardando_paciente"
    elif any(s == "recusado" for s in termos):
        novo = "recusado"
    else:
        novo = "rascunho"
    if consulta.status_assinatura_termo != novo:
        consulta.status_assinatura_termo = novo
        consulta.save(update_fields=["status_assinatura_termo", "updated_at"])


_STATUS_RANK = {
    "rascunho": 0,
    "aguardando_paciente": 1,
    # Dúvida/esclarecimento/recusa são desvios da etapa do paciente: mesmo peso dela.
    "duvidas": 1,
    "esclarecido": 1,
    "recusado": 1,
    "aguardando_profissional": 2,
    "concluido": 3,
}


def _rank_status(status: str | None) -> int:
    return _STATUS_RANK.get((status or "rascunho").strip(), 0)


def _template_ativo_do_proc(proc):
    """Template ligado e ativo do procedimento; None quando o termo é texto legado."""
    if getattr(proc, "termo_template_id", None):
        tpl = getattr(proc, "termo_template", None)
        if tpl is not None and getattr(tpl, "is_active", True):
            return tpl
    return None


def agrupar_procedimentos_por_template(procs) -> list[tuple[object | None, list]]:
    """Agrupa procedimentos que compartilham o mesmo template ativo.

    Texto legado (sem template) fica sozinho: um grupo por procedimento.
    Retorna [(template | None, [procedimentos])] na ordem em que aparecem.
    """
    grupos: dict[tuple[str, int], tuple[object | None, list]] = {}
    for proc in procs:
        tpl = _template_ativo_do_proc(proc)
        chave = ("tpl", tpl.id) if tpl is not None else ("proc", proc.id)
        if chave not in grupos:
            grupos[chave] = (tpl, [])
        grupos[chave][1].append(proc)
    return list(grupos.values())


def _vincular_proc_ao_documento(documento, procedure) -> None:
    ConsultaTermoDocumentoProcedimento.objects.get_or_create(
        documento=documento,
        procedure=procedure,
        defaults={"loja_id": documento.loja_id},
    )


def _versao_vigente(template):
    """Última versão do template (cria v1 se o template nunca foi versionado)."""
    if template is None:
        return None
    from .termos_consentimento_service import garantir_versao_template

    return garantir_versao_template(template)


def _criar_documento(consulta, template) -> ConsultaTermoDocumento:
    return ConsultaTermoDocumento.objects.create(
        loja_id=consulta.loja_id,
        consulta=consulta,
        template=template,
        template_version=_versao_vigente(template),
        conteudo_termo="",
        status_assinatura_termo="rascunho",
    )


def fixar_versao_vigente_no_envio(documento) -> None:
    """No envio ao paciente, documento ainda em rascunho passa a usar a versão mais recente.

    Depois do envio a versão fica congelada: editar o template não muda o que o paciente
    recebeu nem o que será assinado. Documento concluído nunca é alterado.
    """
    if documento is None or getattr(documento, "template_id", None) is None:
        return
    if documento.status_assinatura_termo != "rascunho":
        return
    vigente = _versao_vigente(documento.template)
    if vigente is not None and documento.template_version_id != vigente.pk:
        documento.template_version = vigente
        documento.save(update_fields=["template_version", "updated_at"])


def _migrar_termos_legados_sem_documento(consulta) -> None:
    """Ponte: termo por procedimento sem documento (schema ensure sem backfill) ganha um."""
    legados = ConsultaTermoProcedimento.objects.filter(
        consulta=consulta, documento__isnull=True,
    ).select_related("procedure")
    for termo in legados:
        doc = ConsultaTermoDocumento.objects.create(
            loja_id=termo.loja_id,
            consulta=consulta,
            template_id=getattr(termo.procedure, "termo_template_id", None),
            conteudo_termo=termo.conteudo_termo,
            respostas_interativo=termo.respostas_interativo or {},
            status_assinatura_termo=termo.status_assinatura_termo,
        )
        _vincular_proc_ao_documento(doc, termo.procedure)
        termo.documento = doc
        termo.save(update_fields=["documento", "updated_at"])


def _limpar_vinculos_obsoletos(consulta, ids_atuais: set[int]) -> None:
    """Procedimento removido da consulta sai dos documentos ainda não enviados ao profissional."""
    abertos = ConsultaTermoDocumento.objects.filter(
        consulta=consulta,
        status_assinatura_termo__in=("rascunho", "aguardando_paciente"),
    )
    for doc in abertos:
        doc.procedimentos_vinculos.exclude(procedure_id__in=ids_atuais).delete()
        if not doc.procedimentos_vinculos.exists():
            ConsultaTermoProcedimento.objects.filter(documento=doc).update(documento=None)
            doc.delete()


def _documentos_do_grupo(consulta, template, grupo) -> list[ConsultaTermoDocumento]:
    """Documentos que cobrem o grupo; cria/anexa só para procedimentos ainda sem documento."""
    ids = [p.id for p in grupo]
    vinculos = ConsultaTermoDocumentoProcedimento.objects.filter(
        documento__consulta=consulta, procedure_id__in=ids,
    ).select_related("documento")
    if template is not None:
        vinculos = vinculos.filter(documento__template_id=template.id)
    else:
        vinculos = vinculos.filter(documento__template__isnull=True)

    por_proc: dict[int, list[ConsultaTermoDocumento]] = {}
    for v in vinculos:
        por_proc.setdefault(v.procedure_id, []).append(v.documento)

    documentos: list[ConsultaTermoDocumento] = []
    sem_documento = []
    for proc in grupo:
        docs = por_proc.get(proc.id)
        if not docs:
            sem_documento.append(proc)
            continue
        aberto = next((d for d in docs if d.status_assinatura_termo != "concluido"), None)
        documentos.append(aberto or docs[0])

    if sem_documento:
        alvo = None
        if template is not None:
            alvo = (
                ConsultaTermoDocumento.objects.filter(consulta=consulta, template_id=template.id)
                .exclude(status_assinatura_termo="concluido")
                .order_by("id")
                .first()
            )
        if alvo is None:
            alvo = _criar_documento(consulta, template)
        for proc in sem_documento:
            _vincular_proc_ao_documento(alvo, proc)
        documentos.append(alvo)

    unicos: dict[int, ConsultaTermoDocumento] = {}
    for doc in documentos:
        unicos.setdefault(doc.id, doc)
    return list(unicos.values())


def _sincronizar_documento(consulta, doc: ConsultaTermoDocumento) -> list[ConsultaTermoProcedimento]:
    """Mantém as linhas legadas por procedimento alinhadas ao documento."""
    procs_doc = sorted(
        (v.procedure for v in doc.procedimentos_vinculos.select_related("procedure")),
        key=lambda p: (p.nome or "").lower(),
    )
    if not procs_doc:
        return []

    linhas: list[ConsultaTermoProcedimento] = []
    for proc in procs_doc:
        linha, _created = ConsultaTermoProcedimento.objects.get_or_create(
            consulta=consulta,
            procedure=proc,
            defaults={
                "loja_id": consulta.loja_id,
                "documento": doc,
                "conteudo_termo": doc.conteudo_termo,
                "respostas_interativo": doc.respostas_interativo or {},
                "status_assinatura_termo": doc.status_assinatura_termo,
            },
        )
        if linha.documento_id != doc.id:
            linha.documento = doc
            linha.save(update_fields=["documento", "updated_at"])
        linhas.append(linha)

    # O fluxo de assinatura ainda grava na linha por procedimento: o documento acompanha o mais avançado.
    melhor = max(linhas, key=lambda r: _rank_status(r.status_assinatura_termo))
    if _rank_status(melhor.status_assinatura_termo) > _rank_status(doc.status_assinatura_termo):
        doc.status_assinatura_termo = melhor.status_assinatura_termo
        doc.conteudo_termo = melhor.conteudo_termo
        doc.respostas_interativo = melhor.respostas_interativo or {}
        doc.save(update_fields=[
            "status_assinatura_termo", "conteudo_termo", "respostas_interativo", "updated_at",
        ])

    # Rascunho ainda não foi enviado: acompanha a versão mais recente do template.
    fixar_versao_vigente_no_envio(doc)

    status = doc.status_assinatura_termo
    if status == "concluido":
        pass
    elif status == "aguardando_profissional":
        limpo = limpar_conteudo_termo_exibicao(doc.conteudo_termo)
        if limpo and limpo != doc.conteudo_termo:
            doc.conteudo_termo = limpo
            doc.save(update_fields=["conteudo_termo", "updated_at"])
    else:
        conteudo = montar_conteudo_termo_procedimento(
            consulta, procs_doc[0], procs_doc, template=doc.template_version,
        )
        if conteudo and doc.conteudo_termo != conteudo:
            doc.conteudo_termo = conteudo
            doc.save(update_fields=["conteudo_termo", "updated_at"])

    for linha in linhas:
        campos = []
        if linha.status_assinatura_termo != doc.status_assinatura_termo:
            linha.status_assinatura_termo = doc.status_assinatura_termo
            campos.append("status_assinatura_termo")
        if linha.conteudo_termo != doc.conteudo_termo and (
            doc.conteudo_termo or doc.status_assinatura_termo == "concluido"
        ):
            linha.conteudo_termo = doc.conteudo_termo
            campos.append("conteudo_termo")
        if (
            doc.status_assinatura_termo == "concluido"
            and (linha.respostas_interativo or {}) != (doc.respostas_interativo or {})
        ):
            linha.respostas_interativo = doc.respostas_interativo or {}
            campos.append("respostas_interativo")
        if campos:
            linha.save(update_fields=[*campos, "updated_at"])
        ConsultaAssinaturaTermo.objects.filter(
            termo_procedimento=linha, termo_documento__isnull=True,
        ).update(termo_documento=doc)
    return linhas


def garantir_termos_procedimento(consulta) -> list[ConsultaTermoProcedimento]:
    """Cria/atualiza os documentos de termo da consulta.

    Procedimentos com o mesmo template ativo dividem um único documento (uma assinatura).
    Texto legado (sem template) mantém um documento por procedimento. Continua gravando
    uma linha ConsultaTermoProcedimento por procedimento, ligada ao documento.
    """
    procs = _procedimentos_com_termo_ativo(consulta)
    _migrar_termos_legados_sem_documento(consulta)
    _limpar_vinculos_obsoletos(consulta, {p.id for p in procs})
    for template, grupo in agrupar_procedimentos_por_template(procs):
        for doc in _documentos_do_grupo(consulta, template, grupo):
            _sincronizar_documento(consulta, doc)
    sincronizar_status_consulta(consulta)
    return list(
        ConsultaTermoProcedimento.objects.filter(consulta=consulta)
        .select_related(
            "procedure", "procedure__termo_template", "documento", "documento__template",
        )
        .order_by("procedure__nome"),
    )


STATUS_TERMO_DISPLAY = {
    "rascunho": "Não enviado",
    "aguardando_paciente": "Aguardando paciente",
    "aguardando_profissional": "Aguardando profissional",
    "duvidas": "Paciente com dúvidas",
    "esclarecido": "Dúvida esclarecida",
    "recusado": "Recusado pelo paciente",
    "concluido": "Assinado",
}


def _nome_termo_do_procedimento(procedure) -> str:
    template = getattr(procedure, "termo_template", None) if procedure else None
    nome = (getattr(template, "nome", None) or "").strip() if template else ""
    if nome:
        return nome
    return (getattr(procedure, "nome", None) or "").strip() or "Termo de consentimento"


def serializar_termos_procedimento(consulta) -> list[dict]:
    """Lista termos por procedimento para a API (inclui histórico de dúvidas/esclarecimentos)."""
    from .consentimento_interacao_service import listar_interacoes

    termos = garantir_termos_procedimento(consulta)
    return [
        {
            "id": t.id,
            "documento_id": t.documento_id,
            "procedure_id": t.procedure_id,
            "procedure_nome": t.procedure.nome,
            "termo_nome": _nome_termo_do_procedimento(t.procedure),
            "status": t.status_assinatura_termo,
            "status_display": STATUS_TERMO_DISPLAY.get(
                t.status_assinatura_termo, t.status_assinatura_termo,
            ),
            "tem_conteudo": bool((t.conteudo_termo or "").strip()),
            "interacoes": (
                listar_interacoes(t) if t.status_assinatura_termo != "rascunho" else []
            ),
        }
        for t in termos
    ]
