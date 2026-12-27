"""Histórico de transições técnicas. Só grava mudança efetiva de estado.

Não reconstrói eventos antigos. Comunicação normal atualiza o indicador, sem virar linha nova.
Retenção: 90 dias, só desta tabela.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta

from django.core.cache import cache
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from .models import Dispositivo, TransicaoTecnica

RETENCAO = timedelta(days=90)
SEM_COMUNICACAO = timedelta(hours=1)
RELATO_ATUAL = timedelta(minutes=45)
CHAVE_ESTADO = "lwk_saude:estado_tecnico:{}:{}"
POR_PAGINA = 10
LOTE_LIMPEZA = 200


def _iso(valor):
    if valor is None:
        return None
    if hasattr(valor, "isoformat"):
        return valor.isoformat()
    return str(valor)


def _quando(valor):
    if valor in (None, ""):
        return None
    if isinstance(valor, datetime):
        return valor if timezone.is_aware(valor) else timezone.make_aware(valor)
    parsed = parse_datetime(str(valor).replace("Z", "+00:00"))
    if parsed is None:
        return None
    return parsed if timezone.is_aware(parsed) else timezone.make_aware(parsed)


def _quando_limite(valor, fim=False):
    if valor in (None, ""):
        return None
    texto = str(valor).strip()
    if len(texto) == 10 and texto[4] == "-" and texto[7] == "-":
        dia = parse_date(texto)
        if dia is None:
            return None
        hora = datetime.max.time().replace(microsecond=0) if fim else datetime.min.time()
        return timezone.make_aware(datetime.combine(dia, hora))
    return _quando(valor)


def _loja_id(pessoa):
    try:
        from tenants.middleware import get_current_loja_id

        return get_current_loja_id() or getattr(pessoa, "loja_id", None) or 0
    except Exception:
        return getattr(pessoa, "loja_id", None) or 0


def _relogio(pessoa):
    return (
        Dispositivo.objects.filter(pessoa=pessoa, tipo="relogio", revogado_em__isnull=True)
        .order_by("-ultimo_contato_em")
        .first()
    )


def _snapshot(pessoa, relogio) -> dict:
    from .dispositivo_service import inicio_carregador
    from .estado_relogio import _no_pulso, estado_relogio
    from .frequencia_service import _sincronizacao_limites
    from .resumo_service import _ultima_fc_do_app

    agora = timezone.now()
    diag = (getattr(relogio, "diagnostico_fc", None) or {}) if relogio else {}
    estado = estado_relogio(pessoa) if pessoa else {}
    pulso = _no_pulso(relogio.id) if relogio else None
    contato = getattr(relogio, "ultimo_contato_em", None) if relogio else None
    ultima_fc = _ultima_fc_do_app(pessoa) if pessoa else None
    sync = _sincronizacao_limites(pessoa, relogio, diag) if pessoa else {}
    comunicando = bool(contato and agora - contato <= SEM_COMUNICACAO)
    fc_recente = bool(ultima_fc and agora - ultima_fc <= timedelta(minutes=60))
    ultimo_429 = _quando(diag.get("ultimo_429_em"))
    try:
        retry = int(diag.get("retry_after_s") or 0)
    except (TypeError, ValueError):
        retry = 0
    http429 = bool(ultimo_429 and agora - ultimo_429 <= timedelta(seconds=max(retry, 60)))
    bateria = getattr(relogio, "bateria_relogio", None) if relogio else None
    faixa = None if bateria is None else int(bateria) // 5
    return {
        "estado": estado.get("estado") or "desconhecido",
        "carregando": bool(getattr(relogio, "relogio_carregando", False)) if relogio else False,
        "carga_desde": inicio_carregador(relogio.id) if relogio else None,
        "bateria": bateria,
        "bateria_em": getattr(relogio, "bateria_relogio_em", None) if relogio else None,
        "faixa_bateria": faixa,
        "pulso": None if not pulso else pulso.get("valor"),
        "pulso_em": None if not pulso else pulso.get("em"),
        "pulso_desde": None if not pulso else pulso.get("desde"),
        "comunicando": comunicando,
        "contato": contato,
        "fc_recente": fc_recente,
        "ultima_fc": ultima_fc,
        "sync": sync.get("situacao") or "",
        "sync_em": _quando(sync.get("ultima_sincronizacao")),
        "versao_limites": (sync.get("limites_relogio") or {}).get("versao") or "",
        "http429": http429,
        "ultimo_429": diag.get("ultimo_429_em") or "",
        "fila": diag.get("fila_pendente"),
    }


def _chave(pessoa_id, tipo, efetivo, identificado) -> str:
    bruto = f"{pessoa_id}:{tipo}:{_iso(efetivo) or _iso(identificado) or '-'}"
    return hashlib.sha256(bruto.encode()).hexdigest()


def _gravar(pessoa, relogio, grupo, tipo, titulo, efetivo, identificado, origem) -> bool:
    agora = timezone.now()
    identificado = identificado or agora
    recebido = agora
    chave = _chave(pessoa.id, tipo, efetivo, identificado)
    _, criado = TransicaoTecnica.objects.get_or_create(
        pessoa=pessoa,
        chave=chave,
        defaults={
            "dispositivo": relogio,
            "grupo": grupo,
            "tipo": tipo,
            "titulo": titulo[:120],
            "efetivo_em": efetivo,
            "identificado_em": identificado,
            "recebido_em": recebido,
            "origem": (origem or "")[:80],
        },
    )
    return criado


def observar_pessoa(pessoa) -> int:
    """Compara o estado atual com o último observado. A primeira leitura só memoriza, sem inventar histórico."""
    if pessoa is None:
        return 0
    relogio = _relogio(pessoa)
    atual = _snapshot(pessoa, relogio)
    chave = CHAVE_ESTADO.format(_loja_id(pessoa), pessoa.id)
    try:
        anterior = cache.get(chave)
    except Exception:
        anterior = None
    gravados = 0
    agora = timezone.now()
    if isinstance(anterior, dict):
        if atual["carregando"] != anterior.get("carregando"):
            efetivo = atual.get("carga_desde") or atual.get("bateria_em") or agora
            if atual["carregando"]:
                gravados += _gravar(pessoa, relogio, "carga", "inicio_carregamento", "Início do carregamento", efetivo, agora, "Relato do relógio")
            else:
                gravados += _gravar(pessoa, relogio, "carga", "fim_carregamento", "Fim do carregamento", atual.get("bateria_em") or agora, agora, "Relato do relógio")
        if atual["pulso"] is not None and atual["pulso"] != anterior.get("pulso"):
            efetivo = atual.get("pulso_desde") or atual.get("pulso_em") or agora
            if atual["pulso"] is True:
                gravados += _gravar(pessoa, relogio, "pulso", "retorno_pulso", "Retorno ao pulso", efetivo, agora, "Sensor de uso")
            elif atual["pulso"] is False:
                gravados += _gravar(pessoa, relogio, "pulso", "saida_pulso", "Saída do pulso", efetivo, agora, "Sensor de uso")
        if atual["comunicando"] != anterior.get("comunicando"):
            if atual["comunicando"]:
                gravados += _gravar(pessoa, relogio, "comunicacao", "comunicacao_recuperada", "Comunicação recuperada", atual.get("contato"), agora, "Servidor")
            else:
                efetivo = (atual.get("contato") + SEM_COMUNICACAO) if atual.get("contato") else agora
                gravados += _gravar(pessoa, relogio, "comunicacao", "comunicacao_interrompida", "Comunicação interrompida", efetivo, agora, "Servidor")
        if atual["fc_recente"] and not anterior.get("fc_recente"):
            gravados += _gravar(pessoa, relogio, "fc", "fc_valida_recuperada", "Frequência cardíaca válida recebida", atual.get("ultima_fc"), agora, "Medição do relógio")
        if (not atual["fc_recente"]) and anterior.get("fc_recente"):
            ultima = atual.get("ultima_fc") or anterior.get("ultima_fc")
            efetivo = (ultima + timedelta(minutes=60)) if ultima else agora
            gravados += _gravar(pessoa, relogio, "fc", "fc_desatualizada", "Frequência cardíaca desatualizada", efetivo, agora, "Servidor")
        if atual["faixa_bateria"] is not None and anterior.get("faixa_bateria") is not None and atual["faixa_bateria"] != anterior.get("faixa_bateria"):
            gravados += _gravar(
                pessoa, relogio, "bateria", "bateria_alterada",
                f"Bateria {atual['bateria']}%", atual.get("bateria_em") or agora, agora, "Relato do relógio",
            )
        if atual["sync"] and atual["sync"] != anterior.get("sync"):
            gravados += _gravar(
                pessoa, relogio, "sync", "sync_limites",
                f"Sincronização dos limites: {atual['sync']}", atual.get("sync_em") or agora, agora, "Diagnóstico do relógio",
            )
        if atual["ultimo_429"] and atual["ultimo_429"] != anterior.get("ultimo_429"):
            efetivo = _quando(atual["ultimo_429"])
            gravados += _gravar(pessoa, relogio, "http429", "http_429", "Bloqueio HTTP 429", efetivo, agora, "Relógio")
        if anterior.get("http429") and not atual["http429"]:
            gravados += _gravar(pessoa, relogio, "http429", "http_429_recuperado", "Recuperação após HTTP 429", None, agora, "Servidor")
        if atual["estado"] != anterior.get("estado") and atual["estado"] == "desconhecido":
            gravados += _gravar(pessoa, relogio, "comunicacao", "estado_desconhecido", "Estado desconhecido", None, agora, "Servidor")
    try:
        cache.set(chave, atual, 3 * 24 * 3600)
    except Exception:
        pass
    return gravados


def limpar_vencidas(pessoa=None, lote=LOTE_LIMPEZA) -> int:
    """Exclusão física em lotes. Só transições técnicas vencidas. Não roda na consulta da página."""
    limite = timezone.now() - RETENCAO
    apagados = 0
    while True:
        qs = TransicaoTecnica.objects.filter(recebido_em__lt=limite)
        if pessoa is not None:
            qs = qs.filter(pessoa=pessoa)
        ids = list(qs.order_by("id").values_list("id", flat=True)[:lote])
        if not ids:
            break
        n, detalhe = TransicaoTecnica.objects.filter(id__in=ids).delete()
        apagados += int(detalhe.get("lwk_saude.TransicaoTecnica") or n or 0)
        if len(ids) < lote:
            break
    return apagados


def limpar_todas() -> int:
    """Apaga só transições técnicas vencidas, em cada conta LWK Saúde."""
    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .permissions import loja_e_saude

    total = 0
    for loja in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja"):
        if not loja_e_saude(loja):
            continue
        try:
            with contexto_da_loja(loja):
                total += limpar_vencidas()
        except Exception:
            pass
    return total


def _periodo(params) -> tuple[datetime, datetime]:
    agora = timezone.now()
    recorte = str((params or {}).get("periodo_tecnico") or "hoje")
    inicio_hoje = timezone.localtime(agora).replace(hour=0, minute=0, second=0, microsecond=0)
    if recorte == "ontem":
        fim = inicio_hoje
        inicio = fim - timedelta(days=1)
        return inicio, fim
    if recorte == "personalizado":
        desde = _quando_limite((params or {}).get("desde_tecnico")) or (agora - RETENCAO)
        ate = _quando_limite((params or {}).get("ate_tecnico"), fim=True) or agora
        minimo = agora - RETENCAO
        if desde < minimo:
            desde = minimo
        if ate > agora:
            ate = agora
        if desde > ate:
            desde, ate = ate, desde
        return desde, ate
    horas = {"24": 24, "48": 48}.get(recorte)
    if horas:
        return agora - timedelta(hours=horas), agora
    dias = {"7": 7, "15": 15, "30": 30, "90": 90}.get(recorte)
    if dias:
        return agora - timedelta(days=dias), agora
    return inicio_hoje, agora


def listar(pessoa, params=None) -> dict:
    observar_pessoa(pessoa)
    params = params or {}
    grupo = str(params.get("grupo_tecnico") or "todos")
    try:
        pagina = max(1, int(params.get("pagina_tecnica") or 1))
    except (TypeError, ValueError):
        pagina = 1
    desde, ate = _periodo(params)
    minimo = timezone.now() - RETENCAO
    if desde < minimo:
        desde = minimo
    qs = TransicaoTecnica.objects.filter(pessoa=pessoa, recebido_em__gte=desde, recebido_em__lte=ate)
    if grupo and grupo != "todos":
        qs = qs.filter(grupo=grupo)
    total = qs.count()
    total_paginas = max(1, (total + POR_PAGINA - 1) // POR_PAGINA)
    if pagina > total_paginas:
        pagina = total_paginas
    inicio = (pagina - 1) * POR_PAGINA
    itens = []
    for item in qs[inicio:inicio + POR_PAGINA]:
        itens.append({
            "id": str(item.id),
            "grupo": item.grupo,
            "titulo": item.titulo,
            "efetivo": _iso(item.efetivo_em),
            "identificacao": _iso(item.identificado_em),
            "recebido": _iso(item.recebido_em),
            "origem": item.origem,
        })
    return {
        "itens": itens,
        "pagina": pagina,
        "total_paginas": total_paginas,
        "total": total,
        "retencao_dias": 90,
    }
