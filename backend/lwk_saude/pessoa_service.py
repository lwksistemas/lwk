"""Cadastro da pessoa monitorada: validação dos dados e dos limites de alerta."""
from datetime import date

from django.utils import timezone

from clinica_beleza.views_base import map_field_names

from .models import PessoaMonitorada

CAMPOS_EN = {"name": "nome", "birth_date": "nascimento", "notes": "observacoes"}
LIMITES = {
    "fc_maxima": (60, 220),
    "fc_minima": (25, 100),
    "spo2_minima": (70, 99),
    "bateria_minima": (0, 50),
    "sem_medicao_horas": (0, 24),
}
ROTULO_LIMITE = {
    "fc_maxima": "FC máxima",
    "fc_minima": "FC mínima",
    "spo2_minima": "SpO2 mínima",
    "bateria_minima": "Bateria mínima",
    "sem_medicao_horas": "Horas sem medir",
}


def _nome(dados) -> tuple[str | None, str | None]:
    nome = str(dados.get("nome") or "").replace("\x00", "").strip()
    if not nome:
        return None, "Informe o nome da pessoa."
    if len(nome) > 120:
        return None, "O nome pode ter até 120 letras."
    return nome, None


def _nascimento(bruto) -> tuple[date | None, str | None]:
    bruto = str(bruto or "").strip()
    if not bruto:
        return None, None
    try:
        nascimento = date.fromisoformat(bruto)
    except ValueError:
        return None, "Data de nascimento inválida."
    if nascimento > timezone.localdate() or nascimento.year < 1900:
        return None, "Data de nascimento inválida."
    return nascimento, None


def aplicar_dados(pessoa: PessoaMonitorada, dados, parcial: bool) -> str | None:
    """Valida e copia os campos para a pessoa (sem salvar). Devolve a mensagem de erro ou None."""
    dados = map_field_names(dados, CAMPOS_EN, null_to_empty_fields=["observacoes"])
    if "nome" in dados or not parcial:
        nome, erro = _nome(dados)
        if erro:
            return erro
        pessoa.nome = nome
    if "nascimento" in dados:
        nascimento, erro = _nascimento(dados.get("nascimento"))
        if erro:
            return erro
        pessoa.nascimento = nascimento
    if "observacoes" in dados:
        pessoa.observacoes = str(dados.get("observacoes") or "").replace("\x00", "")[:2000]
    for campo, (minimo, maximo) in LIMITES.items():
        if campo not in dados:
            continue
        try:
            valor = int(dados.get(campo))
        except (TypeError, ValueError):
            return "Os limites de alerta precisam ser números inteiros."
        if not minimo <= valor <= maximo:
            return f"{ROTULO_LIMITE[campo]} deve ficar entre {minimo} e {maximo}."
        setattr(pessoa, campo, valor)
    if pessoa.fc_minima >= pessoa.fc_maxima:
        return "A FC mínima precisa ser menor que a FC máxima."
    if "ativo" in dados:
        pessoa.ativo = dados.get("ativo") in (True, "true", "1", 1)
    return None
