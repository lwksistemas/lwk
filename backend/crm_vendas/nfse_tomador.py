"""Tomador da nota a partir do cliente do CRM. A NFS-e não lê essa tabela."""
from nfse_integration.tomador_busca import (
    _digitos_equivalentes,
    _tomador_payload,
)
from core.cpf_utils import formatar_cnpj, somente_digitos_documento


def _payload_from_conta(conta, digits: str = "") -> dict:
    cpf_cnpj = conta.cnpj or ""
    if not somente_digitos_documento(cpf_cnpj) and digits:
        cpf_cnpj = formatar_cnpj(digits) if len(digits) == 14 else digits
    return _tomador_payload(
        fonte="conta",
        conta_id=conta.id,
        cpf_cnpj=cpf_cnpj,
        nome=conta.razao_social or conta.nome,
        email=conta.email or "",
        logradouro=conta.logradouro or "",
        numero=conta.numero or "",
        complemento=conta.complemento or "",
        bairro=conta.bairro or "",
        cidade=conta.cidade or "",
        uf=conta.uf or "",
        cep=conta.cep or "",
        nfse_atividade_padrao=getattr(conta, "nfse_atividade_padrao", "") or "",
    )


def _payload_from_lead(lead, digits: str = "") -> dict:
    if lead.conta_id and lead.conta:
        conta = lead.conta
        if _digitos_equivalentes(conta.cnpj, digits) or not somente_digitos_documento(lead.cpf_cnpj):
            return _payload_from_conta(conta, digits)

    cpf_cnpj = lead.cpf_cnpj or ""
    if not somente_digitos_documento(cpf_cnpj) and digits:
        cpf_cnpj = formatar_cnpj(digits) if len(digits) == 14 else digits
    return _tomador_payload(
        fonte="lead",
        cpf_cnpj=cpf_cnpj,
        nome=lead.empresa or lead.nome,
        email=lead.email or "",
        logradouro=lead.logradouro or "",
        numero=lead.numero or "",
        complemento=lead.complemento or "",
        bairro=lead.bairro or "",
        cidade=lead.cidade or "",
        uf=lead.uf or "",
        cep=lead.cep or "",
    )


def _buscar_conta(loja_id: int, digits: str):
    try:
        from crm_vendas.models import Conta
    except Exception:
        return None
    try:
        qs = Conta.objects.filter(loja_id=loja_id)
        for conta in qs.iterator():
            if _digitos_equivalentes(conta.cnpj, digits):
                return conta
    except Exception:
        return None
    return None


def _buscar_lead(loja_id: int, digits: str):
    try:
        from crm_vendas.models import Lead
    except Exception:
        return None
    try:
        qs = Lead.objects.filter(loja_id=loja_id).select_related("conta")
        for lead in qs.iterator():
            if _digitos_equivalentes(lead.cpf_cnpj, digits):
                return lead
            if lead.conta_id and lead.conta and _digitos_equivalentes(lead.conta.cnpj, digits):
                return lead
    except Exception:
        return None
    return None


def buscar(loja_id: int, digits: str) -> dict | None:
    conta = _buscar_conta(loja_id, digits)
    if conta:
        return _payload_from_conta(conta, digits)
    lead = _buscar_lead(loja_id, digits)
    if lead:
        return _payload_from_lead(lead, digits)
    return None
