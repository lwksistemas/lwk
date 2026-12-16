"""Linha do tempo dos alertas: da ocorrência no aparelho até a confirmação do familiar.

    python manage.py lwk_saude_linha_tempo --loja 19 --minutos 60            # detalhe por alerta
    python manage.py lwk_saude_linha_tempo --loja 19 --dias 7 --resumo       # estatísticas (reais x simulados)

Só horários e situação; sem texto do alerta, telefone ou medição.
"""
from __future__ import annotations

import json
import statistics
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.dateparse import parse_datetime

ETAPAS = (
    "evento_no_aparelho", "gerado_no_app", "lido_pelo_app", "enviado_pelo_relogio", "recebido_servidor",
    "alerta_registrado", "inicio_envio", "aceite_provedor", "entrega", "leitura", "confirmacao_familiar",
)


def _iso(v):
    if v is None:
        return None
    return v if not isinstance(v, str) else parse_datetime(v)


def linha_do_alerta(alerta) -> list[dict]:
    from lwk_saude.models import ConfirmacaoAcao

    ctx = alerta.contexto or {}
    ap = ctx.get("tempos_aparelho") or {}
    base = {
        "evento_no_aparelho": alerta.medido_em,
        "gerado_no_app": _iso(ap.get("gerado_em")),
        "lido_pelo_app": _iso(ap.get("lido_em")),
        "enviado_pelo_relogio": _iso(ap.get("enviado_em")) or alerta.enviado_aparelho_em,
        "recebido_servidor": alerta.recebido_em,
        "alerta_registrado": alerta.criado_em,
    }
    linhas = []
    for e in alerta.notificacoes.filter(sequencia=0).order_by("canal", "id"):
        inicio = next((_iso(h["inicio"]) for h in (e.historico or []) if h.get("inicio")), None)
        conf = (
            ConfirmacaoAcao.objects.filter(link__alerta_id=alerta.id, link__contato_id=e.contato_id)
            .order_by("em").values_list("em", flat=True).first()
        )
        linhas.append({
            "alerta": alerta.id, "tipo": alerta.tipo, "simulado": bool(ctx.get("simulado")),
            "canal": e.canal, "estado": e.estado,
            **base, "inicio_envio": inicio, "aceite_provedor": e.enviado_em, "entrega": e.entregue_em,
            "leitura": e.lido_em, "confirmacao_familiar": conf,
        })
    return linhas or [{"alerta": alerta.id, "tipo": alerta.tipo, "simulado": bool(ctx.get("simulado")), "canal": "-", "estado": "sem_envio", **base}]


def _seg(a, b):
    return round((b - a).total_seconds(), 1) if a and b else None


def _estat(v):
    if not v:
        return {"n": 0}
    v = sorted(v)

    def p(q):
        return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]

    return {"n": len(v), "media": round(statistics.mean(v), 1), "mediana": round(statistics.median(v), 1),
            "p95": round(p(0.95), 1), "p99": round(p(0.99), 1), "max": round(v[-1], 1)}


class Command(BaseCommand):
    help = "Linha do tempo dos alertas (reais e simulados)."

    def add_arguments(self, parser):
        parser.add_argument("--loja", type=int, required=True)
        parser.add_argument("--minutos", type=int, default=0)
        parser.add_argument("--dias", type=int, default=0)
        parser.add_argument("--resumo", action="store_true")
        parser.add_argument("--prioritarios", action="store_true", help="Só queda, FC, SpO2 e PA.")

    def handle(self, *args, **o):
        from superadmin.models import Loja

        from lwk_saude.dispositivo_service import contexto_da_loja
        from lwk_saude.entrega_service import CRITICOS
        from lwk_saude.models import AlertaEnviado

        loja = Loja.objects.get(id=o["loja"])
        desde = timezone.now() - timedelta(minutes=o["minutos"] or 0, days=o["dias"] or (0 if o["minutos"] else 1))
        with contexto_da_loja(loja):
            qs = AlertaEnviado.objects.filter(criado_em__gte=desde).exclude(contexto__simulacao__isnull=False).order_by("criado_em")
            if o["prioritarios"]:
                qs = qs.filter(tipo__in=CRITICOS)
            linhas = [linha for a in qs for linha in linha_do_alerta(a)]
        if not o["resumo"]:
            for lin in linhas:
                t0 = lin.get("evento_no_aparelho")
                print(json.dumps({
                    "alerta": lin["alerta"], "tipo": lin["tipo"], "simulado": lin["simulado"], "canal": lin["canal"], "estado": lin["estado"],
                    "evento": timezone.localtime(t0).strftime("%d/%m %H:%M:%S") if t0 else None,
                    **{f"+{k}": _seg(t0, lin.get(k)) for k in ETAPAS[1:]},
                }, ensure_ascii=False))
            return
        saida = {}
        for grupo in ("real", "simulado"):
            g = [lin for lin in linhas if lin["simulado"] == (grupo == "simulado")]
            trechos = {
                "evento_ate_servidor": [_seg(lin["evento_no_aparelho"], lin["recebido_servidor"]) for lin in g],
                "servidor_ate_inicio_envio": [_seg(lin["recebido_servidor"], lin.get("inicio_envio")) for lin in g],
                "inicio_ate_aceite": [_seg(lin.get("inicio_envio"), lin.get("aceite_provedor")) for lin in g],
                "aceite_ate_entrega": [_seg(lin.get("aceite_provedor"), lin.get("entrega")) for lin in g],
                "entrega_ate_leitura": [_seg(lin.get("entrega"), lin.get("leitura")) for lin in g],
                "entrega_ate_confirmacao": [_seg(lin.get("entrega"), lin.get("confirmacao_familiar")) for lin in g],
                "evento_ate_aceite": [_seg(lin["evento_no_aparelho"], lin.get("aceite_provedor")) for lin in g],
            }
            estados = {}
            for lin in g:
                estados[lin["estado"]] = estados.get(lin["estado"], 0) + 1
            whatsapp = [lin for lin in g if lin["canal"] == "whatsapp"]
            saida[grupo] = {
                "alertas": len({lin["alerta"] for lin in g}),
                "envios": len(g),
                "estados": estados,
                "whatsapp_aceitos_sem_recibo": sum(1 for lin in whatsapp if lin["estado"] == "enviado"),
                "trechos_s": {k: _estat([x for x in v if x is not None and x >= 0]) for k, v in trechos.items()},
            }
        print(json.dumps(saida, ensure_ascii=False, indent=1))
