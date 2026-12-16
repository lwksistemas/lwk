"""Indicadores técnicos da entrega dos alertas — fonte única para o LWK Saúde e o Superadmin.

Separação dos estados (não confundir):
- aguardando início: tarefa criada, envio ainda não começou (é aqui que se mede o atraso de processamento);
- em nova tentativa: falhou e espera a próxima tentativa;
- aguardando provedor: pedido saiu, resposta ainda não voltou;
- aceito: o provedor recebeu (não é entrega);
- entregue / lido: só com recibo do WhatsApp.

Limites de processamento (técnicos, não clínicos): até 10 s meta, >10 s atenção, >30 s crítico.
Nada aqui expõe nome, telefone, texto do alerta ou medição.
"""
from __future__ import annotations

import os
import socket
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from core.q_cluster_settings import filas_lwk_saude

from .entrega_service import CRITICOS, tentativas_com_falha
from .models import AlertaEnviado, ConfirmacaoAcao, EnvioNotificacao

# Fila sem batimento há mais que isso: processos parados.
BATIMENTO_MAXIMO = timedelta(minutes=3)


def limites_s() -> tuple[int, int]:
    """(atenção, crítico) em segundos para o tempo até o início do envio dos prioritários."""
    return (
        int(getattr(settings, "LWK_SAUDE_ATRASO_ATENCAO_S", 10)),
        int(getattr(settings, "LWK_SAUDE_ATRASO_CRITICO_S", 30)),
    )


def nivel_atraso(segundos: float | None) -> str:
    if segundos is None:
        return "normal"
    atencao, critico = limites_s()
    if segundos > critico:
        return "critico"
    if segundos > atencao:
        return "atencao"
    return "normal"


def servidor_id() -> str:
    """Servidor onde os processos rodam (id do cadastro de capacidade)."""
    return os.getenv("LWK_SERVIDOR_ID") or getattr(settings, "LWK_SERVIDOR_ID", "") or "lwksistemas-nova"


def batimento(fila: str) -> None:
    """Tarefa agendada em cada fila (1 min): prova que os processos daquela fila estão vivos e quantos são."""
    ativos = None
    try:
        from django_q.conf import Conf
        from django_q.status import Stat

        esperados = int(Conf.WORKERS)
        pai = os.getppid()
        host = socket.gethostname()
        for st in Stat.get_all():
            if getattr(st, "host", "") == host and pai in (getattr(st, "sentinel", None), getattr(st, "pid", None)):
                ativos = len(getattr(st, "workers", []) or [])
                break
    except Exception:
        esperados = None
    cache.set(
        f"lwk_saude:batimento:{fila}",
        {"em": timezone.now().isoformat(), "ativos": ativos, "esperados": esperados, "servidor": servidor_id()},
        3600,
    )


def _ler_batimento(fila: str) -> dict:
    from django.utils.dateparse import parse_datetime

    bruto = cache.get(f"lwk_saude:batimento:{fila}")
    if isinstance(bruto, str):  # formato antigo: só o horário
        bruto = {"em": bruto}
    bruto = bruto or {}
    return {**bruto, "em": parse_datetime(bruto.get("em") or "")}


def _percentis(valores: list[float]) -> dict:
    if not valores:
        return {"quantidade": 0, "media_s": None, "p95_s": None, "p99_s": None, "max_s": None}
    v = sorted(valores)

    def p(q):
        return round(v[min(len(v) - 1, int(round(q * (len(v) - 1))))], 1)

    return {"quantidade": len(v), "media_s": round(sum(v) / len(v), 1), "p95_s": p(0.95), "p99_s": p(0.99), "max_s": round(v[-1], 1)}


def filas() -> list[dict]:
    """Tamanho, processos e batimento de cada fila do LWK Saúde (comum a todas as contas)."""
    agora = timezone.now()
    config = filas_lwk_saude()
    saida = []
    for nome, cfg in config.items():
        try:
            from django_q.brokers import get_broker

            tamanho = get_broker(nome).queue_size()
        except Exception:
            tamanho = None
        b = _ler_batimento(nome)
        idade = (agora - b["em"]).total_seconds() if b.get("em") else None
        vivo = idade is not None and idade <= BATIMENTO_MAXIMO.total_seconds()
        saida.append({
            "fila": nome,
            "prioritaria": nome.startswith("saude_alertas"),
            "aguardando": tamanho,
            "processos_esperados": b.get("esperados") or cfg.get("workers"),
            "processos_ativos": b.get("ativos") if vivo else 0,
            "batimento_ha_s": round(idade) if idade is not None else None,
            "situacao": "ativa" if vivo else ("sem_dados" if idade is None else "parada"),
            "servidor": b.get("servidor") or None,
        })
    return saida


def _inicio_envio(envio):
    """Horário em que a 1ª tentativa começou (histórico da tarefa)."""
    from django.utils.dateparse import parse_datetime

    for h in envio.historico or []:
        if h.get("inicio"):
            return parse_datetime(h["inicio"])
    return None


def _coletar(agora, desde) -> dict:
    """Números da conta atual (contexto da loja já aberto). Somáveis entre contas."""
    atencao, critico = limites_s()
    aguardando = EnvioNotificacao.objects.filter(estado="aguardando")
    inicio_pend = aguardando.filter(tentativas=0)
    prioritarios_pend = inicio_pend.filter(prioritario=True)
    mais_antigo = prioritarios_pend.order_by("criado_em").values_list("criado_em", flat=True).first()
    # Reais: testes e eventos simulados ficam de fora (nunca misturar com a confiabilidade real).
    periodo = EnvioNotificacao.objects.filter(criado_em__gte=desde).exclude(alerta__tipo="teste").exclude(alerta__contexto__has_key="simulado")

    ate_inicio, ate_aceite, ate_entrega = [], [], []
    recuperadas_aceitas = recuperadas_entregues = 0
    for e in periodo.filter(prioritario=True, sequencia=0).select_related("alerta").only(
        "historico", "enviado_em", "entregue_em", "estado", "alerta__criado_em", "alerta__recebido_em",
    ):
        base = e.alerta.recebido_em or e.alerta.criado_em
        ini = _inicio_envio(e)
        if ini:
            ate_inicio.append(max(0.0, (ini - base).total_seconds()))
        if e.enviado_em:
            ate_aceite.append(max(0.0, (e.enviado_em - base).total_seconds()))
        if e.entregue_em:
            ate_entrega.append(max(0.0, (e.entregue_em - base).total_seconds()))
    for e in periodo.filter(estado__in=("enviado", "entregue", "lido")).only("historico", "estado"):
        if tentativas_com_falha(e):
            if e.estado in ("entregue", "lido"):
                recuperadas_entregues += 1
            else:
                recuperadas_aceitas += 1
    entrega_a_confirmacao = []
    for acao in ConfirmacaoAcao.objects.filter(em__gte=desde).select_related("link"):
        envio = (
            EnvioNotificacao.objects.filter(alerta_id=acao.link.alerta_id, contato_id=acao.link.contato_id, entregue_em__isnull=False)
            .order_by("entregue_em").first()
        )
        if envio and acao.em >= envio.entregue_em:
            entrega_a_confirmacao.append((acao.em - envio.entregue_em).total_seconds())
    aparelho_ao_servidor = [
        (a.recebido_em - a.medido_em).total_seconds()
        for a in AlertaEnviado.objects.filter(criado_em__gte=desde, tipo__in=CRITICOS, recebido_em__isnull=False, medido_em__isnull=False)
        if a.recebido_em >= a.medido_em
    ]
    return {
        "prioritarios_aguardando_inicio": prioritarios_pend.count(),
        "prioritarios_atencao": prioritarios_pend.filter(criado_em__lt=agora - timedelta(seconds=atencao)).count(),
        "prioritarios_criticos": prioritarios_pend.filter(criado_em__lt=agora - timedelta(seconds=critico)).count(),
        "mais_antigo_em": mais_antigo,
        "aguardando_inicio": inicio_pend.count(),
        "em_nova_tentativa": aguardando.filter(tentativas__gt=0).count(),
        "aguardando_provedor": EnvioNotificacao.objects.filter(estado="enviando").count(),
        "aceitos_sem_recibo": periodo.filter(canal="whatsapp", estado="enviado").count(),
        "entregues": periodo.filter(estado__in=("entregue", "lido")).count(),
        "lidos": periodo.filter(estado="lido").count(),
        "falhas_definitivas": periodo.filter(estado="falhou").count(),
        "incertos": periodo.filter(estado="incerto").count(),
        "expirados": periodo.filter(estado="expirado").count(),
        "recuperadas_aceitas": recuperadas_aceitas,
        "recuperadas_entregues": recuperadas_entregues,
        "_tempos": {
            "aparelho_ao_servidor": aparelho_ao_servidor,
            "recebimento_ao_inicio": ate_inicio,
            "recebimento_ao_aceite": ate_aceite,
            "recebimento_a_entrega": ate_entrega,
            "entrega_a_confirmacao_familiar": entrega_a_confirmacao,
        },
    }


def _fechar(dados: dict, agora, horas: int) -> dict:
    tempos = dados.pop("_tempos")
    mais_antigo = dados.pop("mais_antigo_em")
    idade = (agora - mais_antigo).total_seconds() if mais_antigo else None
    atencao, critico = limites_s()
    return {
        "periodo_horas": horas,
        **dados,
        "prioritario_mais_antigo_s": round(idade) if idade is not None else None,
        "nivel": "critico" if dados["prioritarios_criticos"] else ("atencao" if dados["prioritarios_atencao"] else "normal"),
        "limites_s": {"atencao": atencao, "critico": critico},
        "tempos": {k: _percentis(v) for k, v in tempos.items()},
        "filas": filas(),
        "verificado_em": agora.isoformat(),
        "observacao": "Aceito = o provedor recebeu o pedido; não garante a entrega. Entrega só com recibo.",
    }


def indicadores(loja, horas: int = 24) -> dict:
    """Situação da entrega desta conta (contexto da conta já aberto)."""
    agora = timezone.now()
    dados = _coletar(agora, agora - timedelta(hours=horas))
    saida = _fechar(dados, agora, horas)
    try:
        from whatsapp.models import WhatsAppConfig

        cfg = WhatsAppConfig.objects.filter(loja_id=loja.id).first()
        saida["whatsapp"] = getattr(cfg, "whatsapp_connection_status", None)
    except Exception:
        saida["whatsapp"] = None
    return saida


def resumo_plataforma(horas: int = 24) -> dict:
    """Soma de todas as contas LWK Saúde, só números técnicos (Superadmin). Cache de 5 s."""
    chave = f"lwk_saude:monitor:plataforma:{horas}"
    em_cache = cache.get(chave)
    if em_cache:
        return em_cache
    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .permissions import loja_e_saude

    agora = timezone.now()
    desde = agora - timedelta(hours=horas)
    total: dict | None = None
    contas = erros = 0
    for loja in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja"):
        if not loja_e_saude(loja):
            continue
        try:
            with contexto_da_loja(loja):
                d = _coletar(agora, desde)
        except Exception:
            erros += 1
            continue
        contas += 1
        if total is None:
            total = d
            continue
        for k, v in d.items():
            if k == "_tempos":
                for t, lista in v.items():
                    total["_tempos"][t].extend(lista)
            elif k == "mais_antigo_em":
                if v and (total[k] is None or v < total[k]):
                    total[k] = v
            else:
                total[k] += v
    if total is None:
        total = _coletar_vazio()
    saida = {**_fechar(total, agora, horas), "contas": contas, "contas_com_erro": erros}
    cache.set(chave, saida, 5)
    return saida


def _coletar_vazio() -> dict:
    campos = (
        "prioritarios_aguardando_inicio", "prioritarios_atencao", "prioritarios_criticos", "aguardando_inicio",
        "em_nova_tentativa", "aguardando_provedor", "aceitos_sem_recibo", "entregues", "lidos",
        "falhas_definitivas", "incertos", "expirados", "recuperadas_aceitas", "recuperadas_entregues",
    )
    return {
        **{c: 0 for c in campos},
        "mais_antigo_em": None,
        "_tempos": {k: [] for k in (
            "aparelho_ao_servidor", "recebimento_ao_inicio", "recebimento_ao_aceite",
            "recebimento_a_entrega", "entrega_a_confirmacao_familiar",
        )},
    }
