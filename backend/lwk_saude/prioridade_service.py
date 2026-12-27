"""Valida se um envio pode usar a capacidade reservada aos eventos prioritários.

Aceita só o que o servidor consegue conferir:
- frequência cardíaca fora dos limites da pessoa (valor, mínima ou máxima);
- bateria do relógio na faixa crítica ou pior;
- posição fora da área segura, quando a localização está autorizada.

Pedido marcado como urgente sem esses sinais é recusado. Queda continua em /celular/evento/.
"""
from __future__ import annotations


def _bpm_fora(pessoa, item) -> bool:
    from .dispositivo_service import _gravidade_campos_fc, _numero

    if not isinstance(item, dict) or item.get("tipo") != "frequencia_cardiaca":
        return False
    campos = {
        "valor": _numero(item.get("valor")),
        "valor_min": _numero(item.get("valor_min")) if item.get("valor_min") is not None else None,
        "valor_max": _numero(item.get("valor_max")) if item.get("valor_max") is not None else None,
    }
    if campos["valor"] is None or campos["valor"] <= 0:
        return False
    return _gravidade_campos_fc(campos, pessoa) > 0


def _bateria_critica(pessoa, bateria) -> bool:
    from .bateria_service import niveis

    if not isinstance(bateria, dict):
        return False
    relogio = bateria.get("relogio") if isinstance(bateria.get("relogio"), dict) else bateria
    try:
        nivel = int(relogio.get("nivel"))
    except (TypeError, ValueError, AttributeError):
        return False
    critica = next((n["pct"] for n in niveis(pessoa) if n.get("nome") == "critica"), 10)
    return nivel <= int(critica)


def _fora_da_area(pessoa, itens) -> bool:
    from types import SimpleNamespace

    from .area_service import _fora_com_certeza, vigente
    from .dispositivo_service import _numero
    from .localizacao_service import _coordenadas
    from .models import AreaSegura

    if not getattr(pessoa, "localizacao_ativa", False):
        return False
    if getattr(pessoa, "area_estado", "") == "fora":
        return True
    if not isinstance(itens, list):
        return False
    areas = [a for a in AreaSegura.objects.filter(pessoa=pessoa) if vigente(a)]
    for item in itens:
        if not isinstance(item, dict):
            continue
        coord = _coordenadas(item.get("latitude"), item.get("longitude"))
        if coord is None:
            continue
        pos = SimpleNamespace(latitude=coord[0], longitude=coord[1], precisao_m=_numero(item.get("precisao_m")))
        if _fora_com_certeza(pos, areas):
            return True
    return False


def pedido_prioritario(pessoa, dados) -> tuple[bool, str]:
    if not isinstance(dados, dict):
        return False, "Pedido inválido."
    medicoes = dados.get("medicoes") if isinstance(dados.get("medicoes"), list) else []
    if any(_bpm_fora(pessoa, item) for item in medicoes):
        return True, "fc"
    if _bateria_critica(pessoa, dados.get("bateria")):
        return True, "bateria"
    if _fora_da_area(pessoa, dados.get("localizacoes")):
        return True, "area"
    return False, "Este envio não é um evento prioritário."
