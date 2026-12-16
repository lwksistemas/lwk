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
# Pressão: opcional (vazio = sem alerta), o responsável define com o médico.
LIMITES_PA = {
    "pa_sistolica_max": (80, 250),
    "pa_sistolica_min": (60, 200),
    "pa_diastolica_max": (40, 150),
    "pa_diastolica_min": (30, 120),
}
ROTULO_PA = {
    "pa_sistolica_max": "Sistólica máxima",
    "pa_sistolica_min": "Sistólica mínima",
    "pa_diastolica_max": "Diastólica máxima",
    "pa_diastolica_min": "Diastólica mínima",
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
    for campo, (minimo, maximo) in LIMITES_PA.items():
        if campo not in dados:
            continue
        bruto = dados.get(campo)
        if bruto in (None, ""):
            setattr(pessoa, campo, None)
            continue
        try:
            valor = int(bruto)
        except (TypeError, ValueError):
            return "Os limites de pressão precisam ser números inteiros."
        if not minimo <= valor <= maximo:
            return f"{ROTULO_PA[campo]} deve ficar entre {minimo} e {maximo} mmHg."
        setattr(pessoa, campo, valor)
    for menor, maior, rotulo in (("pa_sistolica_min", "pa_sistolica_max", "sistólica"), ("pa_diastolica_min", "pa_diastolica_max", "diastólica")):
        a, b = getattr(pessoa, menor), getattr(pessoa, maior)
        if a is not None and b is not None and a >= b:
            return f"A {rotulo} mínima precisa ser menor que a máxima."
    if pessoa.fc_minima >= pessoa.fc_maxima:
        return "A FC mínima precisa ser menor que a FC máxima."
    if "bateria_niveis" in dados:
        from .bateria_service import validar

        niveis, erro = validar(dados.get("bateria_niveis"))
        if erro:
            return erro
        pessoa.bateria_niveis = niveis
    elif "bateria_minima" in dados:
        # Tela antiga (campo único): 0 desliga o aviso aos contatos; outro valor liga e ajusta a faixa "baixa".
        from .bateria_service import niveis as niveis_atuais

        lista = niveis_atuais(pessoa)
        for n in lista:
            if n["nome"] != "preventivo":
                n["contatos"] = bool(pessoa.bateria_minima)
            if n["nome"] == "baixa" and pessoa.bateria_minima:
                vizinhos = [m["pct"] for m in lista if m["nome"] in ("preventivo", "critica")]
                if all(pessoa.bateria_minima != v for v in vizinhos) and (not vizinhos or min(vizinhos) < pessoa.bateria_minima < max(vizinhos)):
                    n["pct"] = pessoa.bateria_minima
        pessoa.bateria_niveis = lista
    if "ativo" in dados:
        pessoa.ativo = dados.get("ativo") in (True, "true", "1", 1)
    return None
