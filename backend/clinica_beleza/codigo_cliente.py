"""Código visível do cliente. Usa o ID do paciente, sem nova sequência."""


def formatar_codigo_cliente(patient_id: int | None) -> str:
    """Cliente 000220. Seis dígitos no mínimo; acima disso o número cresce inteiro."""
    if patient_id is None or int(patient_id) <= 0:
        return ""
    return f"Cliente {int(patient_id):06d}"


def id_da_busca_por_codigo(termo: str) -> int | None:
    """220 e 000220 apontam para o mesmo ID. Texto com letra não é código."""
    texto = (termo or "").strip()
    if not texto or not texto.isdigit():
        return None
    numero = int(texto)
    if numero < 1:
        return None
    return numero
