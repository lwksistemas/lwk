"""Busca o tomador na nota já emitida. O cadastro fica no app da conta."""
import re
from typing import Any

from core.cpf_utils import formatar_cnpj, somente_digitos_documento


def _digitos_equivalentes(stored: str | None, digits: str) -> bool:
    """Compara documentos ignorando máscara; tolera CNPJ com zero à esquerda faltando."""
    a = somente_digitos_documento(stored or "")
    b = somente_digitos_documento(digits or "")
    if not a or not b:
        return False
    if a == b:
        return True
    if len(a) in (11, 14) and len(b) in (11, 14):
        pad = 14 if max(len(a), len(b)) == 14 else 11
        return a.zfill(pad) == b.zfill(pad)
    return False


def _extrair_documento_tomador_xml(xml: str) -> str:
    """Extrai CPF/CNPJ do tomador no XML da NFS-e/RPS (2º CNPJ ou último CPF)."""
    if not xml:
        return ""
    cnps = re.findall(r"<(?:[\w]+:)?Cnpj>(\d+)</(?:[\w]+:)?Cnpj>", xml, flags=re.IGNORECASE)
    cpfs = re.findall(r"<(?:[\w]+:)?Cpf>(\d+)</(?:[\w]+:)?Cpf>", xml, flags=re.IGNORECASE)
    if len(cnps) >= 2:
        return cnps[1]
    if len(cnps) == 1:
        return cnps[0]
    if cpfs:
        return cpfs[-1]
    return ""


def _documentos_tomador_nfse(nf) -> list[str]:
    docs: list[str] = []
    if nf.tomador_cpf_cnpj:
        docs.append(nf.tomador_cpf_cnpj)
    for xml in (nf.xml_nfse, nf.xml_rps):
        xml_doc = _extrair_documento_tomador_xml(xml or "")
        if xml_doc and xml_doc not in docs:
            docs.append(xml_doc)
    return docs


def _nfse_tomador_bate_documento(nf, digits: str) -> bool:
    if any(_digitos_equivalentes(doc, digits) for doc in _documentos_tomador_nfse(nf)):
        return True
    campo = nf.tomador_cpf_cnpj or ""
    return bool(campo) and digits in somente_digitos_documento(campo)


def _tomador_payload(
    *,
    fonte: str,
    cpf_cnpj: str,
    nome: str,
    email: str = "",
    conta_id: int | None = None,
    logradouro: str = "",
    numero: str = "",
    complemento: str = "",
    bairro: str = "",
    cidade: str = "",
    uf: str = "",
    cep: str = "",
    nfse_atividade_padrao: str = "",
) -> dict[str, Any]:
    return {
        "encontrado": True,
        "fonte": fonte,
        "conta_id": conta_id,
        "nfse_atividade_padrao": nfse_atividade_padrao,
        "cpf_cnpj": cpf_cnpj,
        "nome": nome,
        "email": email,
        "logradouro": logradouro,
        "numero": numero,
        "complemento": complemento,
        "bairro": bairro,
        "cidade": cidade,
        "uf": uf,
        "cep": cep,
    }


def _payload_from_nfse(nf, digits: str) -> dict[str, Any]:
    cpf_cnpj = nf.tomador_cpf_cnpj or ""
    if not somente_digitos_documento(cpf_cnpj):
        cpf_cnpj = formatar_cnpj(digits) if len(digits) == 14 else digits
    return _tomador_payload(
        fonte="nfse",
        cpf_cnpj=cpf_cnpj,
        nome=nf.tomador_nome or "",
        email=nf.tomador_email or "",
    )


def _buscar_nfse_por_documento(loja_id: int, digits: str):
    from django.db.models import Q

    from nfse_integration.models import NFSe

    prefix = digits[:8] if len(digits) == 14 else digits[:6]
    base = NFSe.objects.filter(loja_id=loja_id, status="emitida")

    q_busca = (
        Q(tomador_cpf_cnpj__icontains=digits)
        | Q(tomador_cpf_cnpj__icontains=prefix)
        | Q(xml_nfse__icontains=digits)
        | Q(xml_rps__icontains=digits)
    )
    if len(digits) == 14:
        q_busca |= Q(tomador_cpf_cnpj__icontains=formatar_cnpj(digits))

    for nf in base.filter(q_busca).order_by("-data_emissao").distinct().iterator():
        if _nfse_tomador_bate_documento(nf, digits):
            return nf

    for nf in base.order_by("-data_emissao").iterator():
        if _nfse_tomador_bate_documento(nf, digits):
            return nf
    return None


def _loja_emite_nota_da_clinica(loja_id: int) -> bool:
    """Clínica da beleza e salão usam o cadastro de paciente, não o cliente do CRM."""
    try:
        from nfse_integration.config_loja import TIPOS_CONFIG_CLINICA, tipo_codigo_loja
        from superadmin.models import Loja

        loja = (
            Loja.objects.using("default")
            .filter(id=loja_id)
            .select_related("tipo_loja")
            .first()
        )
    except Exception:
        return False
    if loja is None:
        return False
    return tipo_codigo_loja(loja) in TIPOS_CONFIG_CLINICA


def buscar_tomador_nfse_loja(loja_id: int, documento: str) -> dict[str, Any] | None:
    """Localiza o tomador no cadastro do app da loja e, se faltar, numa nota já emitida."""
    digits = somente_digitos_documento(documento)
    if len(digits) not in (11, 14):
        return None

    if _loja_emite_nota_da_clinica(loja_id):
        from clinica_beleza.nfse_tomador import buscar as buscar_paciente

        achado = buscar_paciente(loja_id, digits)
    else:
        from crm_vendas.nfse_tomador import buscar as buscar_cliente

        achado = buscar_cliente(loja_id, digits)
    if achado:
        return achado

    nf = _buscar_nfse_por_documento(loja_id, digits)
    if nf:
        return _payload_from_nfse(nf, digits)

    return None
