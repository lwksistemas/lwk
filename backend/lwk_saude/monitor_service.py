"""Indicadores técnicos da entrega dos alertas (por conta) e saúde das filas (infraestrutura).

"Aceito" é a resposta do provedor (Evolution / provedor de e-mail); não é entrega ao destinatário.
"Entregue" e "lido" só vêm do recibo do WhatsApp.
"""
from __future__ import annotations

from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from core.q_cluster_settings import filas_lwk_saude

from .entrega_service import CRITICOS
from .models import AlertaEnviado, ConfirmacaoAcao, EnvioNotificacao

# Prioritário aguardando há mais que isso já é atraso.
ATRASO_PRIORITARIO = timedelta(seconds=60)
# Fila sem batimento há mais que isso: processos parados.
BATIMENTO_MAXIMO = timedelta(minutes=3)


def batimento(fila: str) -> None:
    """Tarefa agendada em cada fila (1 min): prova que os processos daquela fila estão vivos."""
    cache.set(f"lwk_saude:batimento:{fila}", timezone.now().isoformat(), 3600)


def _percentis(valores: list[float]) -> dict:
    if not valores:
        return {"quantidade": 0, "media_s": None, "p95_s": None, "p99_s": None, "max_s": None}
    v = sorted(valores)

    def p(q):
        return round(v[min(len(v) - 1, int(round(q * (len(v) - 1))))], 1)

    return {"quantidade": len(v), "media_s": round(sum(v) / len(v), 1), "p95_s": p(0.95), "p99_s": p(0.99), "max_s": round(v[-1], 1)}


def filas() -> list[dict]:
    """Tamanho e batimento de cada fila do LWK Saúde (comum a todas as contas)."""
    from django.utils.dateparse import parse_datetime

    agora = timezone.now()
    saida = []
    for nome in filas_lwk_saude():
        try:
            from django_q.brokers import get_broker

            tamanho = get_broker(nome).queue_size()
        except Exception:
            tamanho = None
        ultimo = parse_datetime(cache.get(f"lwk_saude:batimento:{nome}") or "")
        idade = (agora - ultimo).total_seconds() if ultimo else None
        saida.append({
            "fila": nome,
            "aguardando": tamanho,
            "batimento_ha_s": round(idade) if idade is not None else None,
            "processos_ativos": idade is not None and idade <= BATIMENTO_MAXIMO.total_seconds(),
        })
    return saida


def indicadores(loja, horas: int = 24) -> dict:
    """Situação da entrega desta conta. Roda dentro do contexto da conta."""
    agora = timezone.now()
    desde = agora - timedelta(hours=horas)
    pendentes = EnvioNotificacao.objects.filter(estado__in=("aguardando", "enviando"))
    mais_antigo = pendentes.order_by("criado_em").values_list("criado_em", flat=True).first()
    atrasados = pendentes.filter(prioritario=True, criado_em__lt=agora - ATRASO_PRIORITARIO).count()
    periodo = EnvioNotificacao.objects.filter(criado_em__gte=desde)

    deteccao_ao_aceite, aceite_a_entrega = [], []
    for e in periodo.filter(prioritario=True, sequencia=0, enviado_em__isnull=False).select_related("alerta"):
        a = e.alerta
        inicio = a.criado_em  # alerta gerado no servidor
        deteccao_ao_aceite.append((e.enviado_em - inicio).total_seconds())
        if e.entregue_em:
            aceite_a_entrega.append((e.entregue_em - e.enviado_em).total_seconds())
    # Medição/evento no aparelho -> chegada ao servidor (queda: horário do relógio).
    aparelho_ao_servidor = [
        (a.recebido_em - a.medido_em).total_seconds()
        for a in AlertaEnviado.objects.filter(criado_em__gte=desde, tipo__in=CRITICOS, recebido_em__isnull=False, medido_em__isnull=False)
        if a.recebido_em >= a.medido_em
    ]
    entrega_a_confirmacao = []
    for acao in ConfirmacaoAcao.objects.filter(em__gte=desde).select_related("link"):
        envio = (
            EnvioNotificacao.objects.filter(alerta_id=acao.link.alerta_id, contato_id=acao.link.contato_id, entregue_em__isnull=False)
            .order_by("entregue_em").first()
        )
        if envio and acao.em >= envio.entregue_em:
            entrega_a_confirmacao.append((acao.em - envio.entregue_em).total_seconds())

    instancia = None
    try:
        from whatsapp.models import WhatsAppConfig

        cfg = WhatsAppConfig.objects.filter(loja_id=loja.id).first()
        instancia = getattr(cfg, "whatsapp_connection_status", None)
    except Exception:
        pass

    return {
        "periodo_horas": horas,
        "pendentes": pendentes.count(),
        "pendente_mais_antigo_s": round((agora - mais_antigo).total_seconds()) if mais_antigo else None,
        "prioritarios_atrasados": atrasados,
        "falhas": periodo.filter(estado="falhou").count(),
        "incertos": periodo.filter(estado="incerto").count(),
        "expirados": periodo.filter(estado="expirado").count(),
        "whatsapp": instancia,
        "tempos": {
            "aparelho_ao_servidor": _percentis(aparelho_ao_servidor),
            "alerta_ao_aceite_prioritario": _percentis(deteccao_ao_aceite),
            "aceite_a_entrega_whatsapp": _percentis(aceite_a_entrega),
            "entrega_a_confirmacao_familiar": _percentis(entrega_a_confirmacao),
        },
        "filas": filas(),
        "observacao": "Aceito = o provedor recebeu o pedido; não garante a entrega ao familiar.",
    }
