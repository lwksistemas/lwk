"""Termo de consentimento esclarecido — Clínica da Beleza.

Monta o texto do termo e verifica se a consulta exige assinatura digital.
"""
from __future__ import annotations

from django.utils import timezone

from .models import ConsultaTermoProcedimento, Procedure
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
    """Procedimentos da consulta com termo de consentimento ativo."""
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


def listar_termos_obrigatorios_pendentes(consulta) -> list[dict]:
    """Termos ativos ainda não concluídos (bloqueiam finalização).

    Não altera registros históricos — só lê status atual.
    """
    if not consulta_exige_termo_consentimento(consulta):
        return []
    termos = garantir_termos_procedimento(consulta)
    pendentes: list[dict] = []
    for termo in termos:
        status = (getattr(termo, "status_assinatura_termo", None) or "rascunho").strip()
        if status == "concluido":
            continue
        proc = getattr(termo, "procedure", None)
        nome = (getattr(proc, "nome", None) or "Procedimento").strip()
        pendentes.append(
            {
                "id": termo.id,
                "procedure_id": getattr(termo, "procedure_id", None),
                "procedure_nome": nome,
                "status": status,
                "status_display": STATUS_TERMO_DISPLAY.get(status, status),
            }
        )
    return pendentes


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


def renderizar_texto_termo(template: str, consulta, procedure=None) -> str:
    """Substitui {paciente_nome}, {data}, {clinica_nome}, etc. no texto do termo."""
    ctx = _ctx_base_termo(consulta)
    if procedure is not None:
        nome = capitalizar_exibicao(getattr(procedure, "nome", "") or "")
        ctx["procedimento"] = nome
        ctx["procedimentos"] = nome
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


def texto_termo_com_respostas(termo_proc) -> str:
    """Texto que as duas partes leram, com as respostas do paciente."""
    from .termos_consentimento_service import (
        DUM_MAX_LEN,
        DUVIDAS_MAX_LEN,
        normalizar_secoes,
        template_do_procedimento,
    )

    consulta = termo_proc.consulta
    procedure = termo_proc.procedure
    tpl = template_do_procedimento(procedure) if procedure is not None else None
    respostas = _respostas_do_termo(termo_proc)
    if tpl and tpl.is_interativo:
        linhas = []
        intro = renderizar_texto_termo((tpl.introducao or "").strip(), consulta, procedure)
        if intro:
            linhas.append(intro)
        for secao in normalizar_secoes(tpl.secoes):
            cab = renderizar_texto_termo(secao["titulo"], consulta, procedure)
            if secao["codigo"]:
                cab = f"{secao['codigo']}. {cab}"
            if cab:
                linhas.append(cab)
            texto_secao = renderizar_texto_termo(secao["texto"], consulta, procedure)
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
        or montar_conteudo_termo_procedimento(consulta, procedure)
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


def montar_conteudo_termo_procedimento(consulta, procedure: Procedure) -> str:
    """Gera o texto jurídico do procedimento (metadados ficam no layout do PDF)."""
    from .termos_consentimento_service import template_do_procedimento, texto_plano_interativo

    tpl = template_do_procedimento(procedure)
    if tpl:
        if tpl.is_interativo:
            tpl_texto = texto_plano_interativo(tpl)
        else:
            tpl_texto = (tpl.conteudo or "").strip()
        if tpl_texto:
            ctx_base = _ctx_base_termo(consulta)
            ctx = {**ctx_base, "procedimento": procedure.nome, "procedimentos": procedure.nome}
            return _renderizar_bloco_termo(tpl_texto, ctx)

    tpl = (procedure.termo_consentimento or "").strip()
    if not tpl:
        return ""

    ctx_base = _ctx_base_termo(consulta)
    ctx = {**ctx_base, "procedimento": procedure.nome, "procedimentos": procedure.nome}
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
    elif any(s == "aguardando_profissional" for s in termos):
        novo = "aguardando_profissional"
    elif any(s == "aguardando_paciente" for s in termos):
        novo = "aguardando_paciente"
    else:
        novo = "rascunho"
    if consulta.status_assinatura_termo != novo:
        consulta.status_assinatura_termo = novo
        consulta.save(update_fields=["status_assinatura_termo", "updated_at"])


def garantir_termos_procedimento(consulta) -> list[ConsultaTermoProcedimento]:
    """Cria/atualiza um registro de termo por procedimento com termo ativo."""
    procs = _procedimentos_com_termo_ativo(consulta)
    resultado: list[ConsultaTermoProcedimento] = []
    for proc in procs:
        termo, _created = ConsultaTermoProcedimento.objects.get_or_create(
            consulta=consulta,
            procedure=proc,
            defaults={
                "loja_id": consulta.loja_id,
                "conteudo_termo": "",
                "status_assinatura_termo": "rascunho",
            },
        )
        if termo.status_assinatura_termo == "concluido":
            pass
        elif termo.status_assinatura_termo == "aguardando_profissional":
            limpo = limpar_conteudo_termo_exibicao(termo.conteudo_termo)
            if limpo and limpo != termo.conteudo_termo:
                termo.conteudo_termo = limpo
                termo.save(update_fields=["conteudo_termo", "updated_at"])
        else:
            conteudo = montar_conteudo_termo_procedimento(consulta, proc)
            if conteudo and termo.conteudo_termo != conteudo:
                termo.conteudo_termo = conteudo
                termo.save(update_fields=["conteudo_termo", "updated_at"])
        resultado.append(termo)
    sincronizar_status_consulta(consulta)
    return list(
        ConsultaTermoProcedimento.objects.filter(consulta=consulta)
        .select_related("procedure", "procedure__termo_template")
        .order_by("procedure__nome"),
    )


STATUS_TERMO_DISPLAY = {
    "rascunho": "Não enviado",
    "aguardando_paciente": "Aguardando paciente",
    "aguardando_profissional": "Aguardando profissional",
    "concluido": "Assinado",
}


def _nome_termo_do_procedimento(procedure) -> str:
    template = getattr(procedure, "termo_template", None) if procedure else None
    nome = (getattr(template, "nome", None) or "").strip() if template else ""
    if nome:
        return nome
    return (getattr(procedure, "nome", None) or "").strip() or "Termo de consentimento"


def serializar_termos_procedimento(consulta) -> list[dict]:
    """Lista termos por procedimento para a API."""
    termos = garantir_termos_procedimento(consulta)
    return [
        {
            "id": t.id,
            "procedure_id": t.procedure_id,
            "procedure_nome": t.procedure.nome,
            "termo_nome": _nome_termo_do_procedimento(t.procedure),
            "status": t.status_assinatura_termo,
            "status_display": STATUS_TERMO_DISPLAY.get(
                t.status_assinatura_termo, t.status_assinatura_termo,
            ),
            "tem_conteudo": bool((t.conteudo_termo or "").strip()),
        }
        for t in termos
    ]
