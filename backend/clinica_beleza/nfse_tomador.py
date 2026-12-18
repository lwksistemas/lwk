"""Tomador da nota a partir do paciente da clínica. A NFS-e não lê essa tabela."""
from core.cpf_utils import somente_digitos_documento
from nfse_integration.tomador_busca import _digitos_equivalentes, _tomador_payload


def buscar(loja_id: int, digits: str) -> dict | None:
    try:
        from clinica_beleza.models import Patient
    except Exception:
        return None
    try:
        qs = Patient.objects.filter(loja_id=loja_id, is_active=True)
        for patient in qs.iterator():
            if _digitos_equivalentes(getattr(patient, "cpf", None), digits):
                cpf = patient.cpf or ""
                if not somente_digitos_documento(cpf) and digits:
                    cpf = digits
                endereco = (getattr(patient, "endereco", None) or getattr(patient, "address", None) or "") or ""
                return _tomador_payload(
                    fonte="paciente",
                    cpf_cnpj=cpf,
                    nome=patient.nome or "",
                    email=patient.email or "",
                    logradouro=str(endereco).strip() or "",
                    numero="S/N",
                    cidade=(getattr(patient, "cidade", None) or "") or "",
                    uf=(getattr(patient, "estado", None) or getattr(patient, "uf", None) or "") or "",
                )
    except Exception:
        return None
    return None
