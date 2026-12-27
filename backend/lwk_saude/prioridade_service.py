"""Valida se um envio pode usar a capacidade reservada aos eventos prioritários.

Aceita só o que o servidor consegue conferir:
- frequência cardíaca fora dos limites da pessoa (valor, mínima ou máxima);
- bateria do relógio na faixa crítica ou pior;
- evento de localização: nova saída, retorno configurado ou atualização do reforço.

O estado atual area_estado=fora, sozinho, não autoriza prioridade.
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


def _posicoes_do_pedido(itens):
    from types import SimpleNamespace

    from .dispositivo_service import _numero
    from .localizacao_service import _coordenadas

    saida = []
    if not isinstance(itens, list):
        return saida
    for item in itens:
        if not isinstance(item, dict):
            continue
        coord = _coordenadas(item.get("latitude"), item.get("longitude"))
        if coord is None:
            continue
        saida.append(SimpleNamespace(
            latitude=coord[0], longitude=coord[1], precisao_m=_numero(item.get("precisao_m")),
        ))
    return saida


def _evento_localizacao(pessoa, itens) -> bool:
    """Prioridade de localização só com posição no pedido e evento previsto."""
    from .area_service import _fora_com_certeza, reforco_ativo, vigente
    from .localizacao_service import distancia_m
    from .models import AreaSegura

    if not getattr(pessoa, "localizacao_ativa", False):
        return False
    posicoes = _posicoes_do_pedido(itens)
    if not posicoes:
        return False
    areas = [a for a in AreaSegura.objects.filter(pessoa=pessoa) if vigente(a)]
    if not areas:
        return False
    estado = getattr(pessoa, "area_estado", "") or ""
    fora = any(_fora_com_certeza(pos, areas) for pos in posicoes)
    dentro = False
    for pos in posicoes:
        erro = pos.precisao_m or 0
        if any(
            distancia_m(pos.latitude, pos.longitude, a.latitude, a.longitude) <= a.raio_m and erro <= a.raio_m / 2
            for a in areas
        ):
            dentro = True
            break
    if fora and estado != "fora":
        return True
    if dentro and estado == "fora" and any(getattr(a, "avisar_retorno", False) for a in areas):
        return True
    if reforco_ativo(pessoa):
        return True
    return False


def categorias_prioritarias(pessoa, dados) -> list[str]:
    """Categorias efetivamente presentes no lote, conferidas pelo servidor.

    Os limites cardíacos usados são os gravados na pessoa. O relógio não autoriza
    prioridade só por marcar o lote como urgente ou por limites locais desatualizados.
    """
    if not isinstance(dados, dict):
        return []
    cats = []
    medicoes = dados.get("medicoes") if isinstance(dados.get("medicoes"), list) else []
    if any(_bpm_fora(pessoa, item) for item in medicoes):
        cats.append("fc")
    if _bateria_critica(pessoa, dados.get("bateria")):
        cats.append("bateria")
    if _evento_localizacao(pessoa, dados.get("localizacoes")):
        cats.append("area")
    return cats


def _sincronizacao_limites_valida(dispositivo) -> bool:
    """True quando o relógio já confirmou a versão vigente dos limites da pessoa."""
    from .dispositivo_service import limites_da_pessoa

    pessoa = getattr(dispositivo, "pessoa", None)
    diag = getattr(dispositivo, "diagnostico_fc", None)
    if pessoa is None or not isinstance(diag, dict):
        return False
    confirmacao = diag.get("confirmacao_limites") if isinstance(diag.get("confirmacao_limites"), dict) else {}
    versao = str(confirmacao.get("versao") or diag.get("limites_versao") or "")
    if not versao:
        return False
    try:
        return versao == str(limites_da_pessoa(pessoa).get("versao") or "")
    except Exception:
        return False


def limites_ausentes(dispositivo, dados) -> bool:
    """True só com indicação explícita de que o relógio ainda não tem limites.

    O servidor não presume valor clínico. Sem essa indicação, o envio segue o canal normal.
    Depois da sincronização válida, a contingência deixa de valer.
    """
    if _sincronizacao_limites_valida(dispositivo):
        return False
    diag = {}
    if isinstance(dados, dict) and isinstance(dados.get("diagnostico_fc"), dict):
        diag = dados.get("diagnostico_fc") or {}
    elif isinstance(getattr(dispositivo, "diagnostico_fc", None), dict):
        diag = dispositivo.diagnostico_fc
    if isinstance(dados, dict) and dados.get("limites_ausentes") is True:
        return True
    if diag.get("limites_conhecidos") is False:
        return True
    situacao = str(diag.get("situacao_limites") or "")
    return situacao in ("limites_desconhecidos", "limites_ausentes")


def fc_fora_no_lote(pessoa, dados) -> bool:
    medicoes = dados.get("medicoes") if isinstance(dados, dict) and isinstance(dados.get("medicoes"), list) else []
    return any(_bpm_fora(pessoa, item) for item in medicoes)


def pedido_prioritario(pessoa, dados) -> tuple[bool, str]:
    if not isinstance(dados, dict):
        return False, "Pedido inválido."
    cats = categorias_prioritarias(pessoa, dados)
    if "fc" in cats:
        return True, "fc"
    if "bateria" in cats:
        return True, "bateria"
    if "area" in cats:
        return True, "area"
    return False, "Este envio não é um evento prioritário."
