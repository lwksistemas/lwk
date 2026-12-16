"""Níveis de aviso de bateria por pessoa (relógio e celular).

Cada nível: {"nome", "pct", "contatos", "canais", "contato_ids"}.
- pct: a bateria NESTE valor ou abaixo entra na faixa.
- contatos=False: só aviso no próprio aparelho (relógio/celular da pessoa), sem WhatsApp/e-mail.
- canais: ["whatsapp", "email"] (dentro do que cada contato já recebe).
- contato_ids: None = todos os contatos da pessoa; lista = só estes.

Regras (alerta_service._alertas_bateria):
- Um aviso por faixa; novo aviso só ao atingir faixa MAIS grave. Se pulou faixas, sai só a mais grave.
- "Bateria restabelecida" só quando subir MARGEM acima do maior nível com contatos (evita oscilação).
- Carregando não gera aviso novo; conectar o carregador não é "restabelecida" (vale o percentual).
- Leitura antiga (BATERIA_VALIDA) não gera aviso.
"""
from __future__ import annotations

NOMES = ("preventivo", "baixa", "critica", "desligamento")
ROTULO = {
    "preventivo": "Aviso preventivo de bateria",
    "baixa": "Bateria baixa",
    "critica": "Bateria crítica",
    "desligamento": "Risco de desligamento",
}
CANAIS = ("whatsapp", "email")

# Padrão aprovado em 16/12/2026.
PADRAO = (
    {"nome": "preventivo", "pct": 30, "contatos": False, "canais": list(CANAIS), "contato_ids": None},
    {"nome": "baixa", "pct": 20, "contatos": True, "canais": list(CANAIS), "contato_ids": None},
    {"nome": "critica", "pct": 10, "contatos": True, "canais": list(CANAIS), "contato_ids": None},
    {"nome": "desligamento", "pct": 5, "contatos": True, "canais": list(CANAIS), "contato_ids": None},
)


def padrao_para(bateria_minima: int | None) -> list[dict]:
    """Padrão novo preservando a escolha antiga: aviso desligado (0) continua sem avisar os contatos."""
    niveis = [dict(n, canais=list(n["canais"])) for n in PADRAO]
    if not bateria_minima:
        for n in niveis:
            n["contatos"] = False
    return niveis


def niveis(pessoa) -> list[dict]:
    """Níveis válidos da pessoa, do menos grave (maior %) para o mais grave."""
    bruto = getattr(pessoa, "bateria_niveis", None)
    lista = bruto if isinstance(bruto, list) and bruto else padrao_para(getattr(pessoa, "bateria_minima", 10))
    limpos = []
    for n in lista:
        if not isinstance(n, dict) or n.get("nome") not in NOMES:
            continue
        try:
            pct = int(n.get("pct"))
        except (TypeError, ValueError):
            continue
        if not 1 <= pct <= 60:
            continue
        canais = [c for c in (n.get("canais") or []) if c in CANAIS]
        ids = n.get("contato_ids")
        limpos.append({
            "nome": n["nome"], "pct": pct, "contatos": n.get("contatos") is True and bool(canais),
            "canais": canais, "contato_ids": [int(i) for i in ids if str(i).isdigit()] if isinstance(ids, list) else None,
        })
    return sorted(limpos, key=lambda n: -n["pct"])


def validar(dados) -> tuple[list | None, str | None]:
    """Valida o que veio do painel. Devolve (níveis, erro)."""
    if not isinstance(dados, list) or not dados:
        return None, "Informe os níveis de aviso de bateria."
    vistos, saida = set(), []
    for n in dados:
        if not isinstance(n, dict) or n.get("nome") not in NOMES or n["nome"] in vistos:
            return None, "Nível de bateria inválido."
        vistos.add(n["nome"])
        try:
            pct = int(n.get("pct"))
        except (TypeError, ValueError):
            return None, "O percentual de cada nível precisa ser um número inteiro."
        if not 1 <= pct <= 60:
            return None, f"{ROTULO[n['nome']]}: o percentual deve ficar entre 1% e 60%."
        canais = [c for c in (n.get("canais") or []) if c in CANAIS]
        ids = n.get("contato_ids")
        if ids is not None and (not isinstance(ids, list) or not all(str(i).isdigit() for i in ids)):
            return None, "Contatos do nível de bateria inválidos."
        saida.append({
            "nome": n["nome"], "pct": pct, "contatos": n.get("contatos") is True, "canais": canais,
            "contato_ids": [int(i) for i in ids] if isinstance(ids, list) else None,
        })
    saida.sort(key=lambda n: -n["pct"])
    pcts = [n["pct"] for n in saida]
    if len(set(pcts)) != len(pcts):
        return None, "Cada nível de bateria precisa de um percentual diferente."
    ordem = [n["nome"] for n in saida]
    esperado = [nome for nome in NOMES if nome in ordem]
    if ordem != esperado:
        return None, "Os percentuais precisam diminuir do aviso preventivo até o risco de desligamento."
    if any(n["contatos"] and not n["canais"] for n in saida):
        return None, "Escolha WhatsApp ou e-mail nos níveis que avisam os contatos."
    return saida, None


def faixa(niveis_: list[dict], nivel_pct: int, so_contatos: bool = True) -> dict | None:
    """Nível mais grave atingido pelo percentual (None = acima de todos)."""
    atingidos = [n for n in niveis_ if nivel_pct <= n["pct"] and (n["contatos"] or not so_contatos)]
    return atingidos[-1] if atingidos else None


def limite_recuperacao(niveis_: list[dict], margem: int) -> int | None:
    """Acima disto a bateria está recuperada: maior nível que avisa contatos + margem."""
    com_contatos = [n["pct"] for n in niveis_ if n["contatos"]]
    return min(max(com_contatos) + margem, 100) if com_contatos else None


def para_relogio(pessoa) -> list[dict]:
    """O que o relógio precisa para o aviso local imediato (sem dados de contatos)."""
    return [{"nome": n["nome"], "pct": n["pct"]} for n in niveis(pessoa)]


def filtrar_destinos(destinos, nivel: dict):
    """Destinos limitados aos contatos e canais do nível (sem ampliar o que cada contato já recebe)."""
    from types import SimpleNamespace

    ids = set(nivel.get("contato_ids") or [])
    canais = set(nivel.get("canais") or [])
    saida = []
    for d in destinos:
        if ids and d.contato_id not in ids:
            continue
        w = bool(d.por_whatsapp and "whatsapp" in canais)
        e = bool(d.por_email and "email" in canais)
        if w or e:
            saida.append(SimpleNamespace(contato=d.contato, contato_id=d.contato_id, por_whatsapp=w, por_email=e))
    return saida
