"""Teste de capacidade das filas de alertas com provedores simulados (nada sai para fora).

Cria pessoas e contatos [TESTE] inativos na conta, dispara N quedas ao mesmo tempo, mede o caminho
real (gravação, fila, processos, banco) e apaga tudo no fim.

    python manage.py lwk_saude_teste_capacidade --loja 19 --ocorrencias 10 --contatos 3
    ... --latencia-whatsapp 800 --latencia-email 400 --indisponivel whatsapp --falha-email 0.2
"""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from django.core.management.base import BaseCommand
from django.db import connections
from django.utils import timezone

TERMINAIS = ("enviado", "entregue", "lido", "falhou", "incerto", "cancelado", "expirado")


def _percentis(valores):
    from lwk_saude.monitor_service import _percentis as p

    return p(valores)


class Command(BaseCommand):
    help = "Teste de capacidade dos alertas com provedores simulados."

    def add_arguments(self, parser):
        parser.add_argument("--loja", type=int, required=True)
        parser.add_argument("--ocorrencias", type=int, default=1)
        parser.add_argument("--contatos", type=int, default=3)
        parser.add_argument("--simultaneos", type=int, default=12, help="Requisições ao mesmo tempo (o web tem 12 slots).")
        parser.add_argument("--latencia-whatsapp", type=int, default=800)
        parser.add_argument("--latencia-email", type=int, default=400)
        parser.add_argument("--falha-whatsapp", type=float, default=0.0)
        parser.add_argument("--falha-email", type=float, default=0.0)
        parser.add_argument("--indisponivel", action="append", default=[])
        parser.add_argument("--esperar", type=int, default=180, help="Segundos até encerrar a medição.")

    def handle(self, *args, **o):
        from superadmin.models import Loja

        from lwk_saude.dispositivo_service import contexto_da_loja
        from lwk_saude.models import ContatoAlerta, DestinoAlerta, PessoaMonitorada

        loja = Loja.objects.select_related("tipo_loja").get(id=o["loja"])
        sim = {
            "latencia_ms": {"whatsapp": o["latencia_whatsapp"], "email": o["latencia_email"]},
            "falha": {"whatsapp": o["falha_whatsapp"], "email": o["falha_email"]},
            "indisponivel": o["indisponivel"],
        }
        marca = f"[TESTE] Capacidade {timezone.now():%H%M%S}"
        n_pessoas = max(1, min(o["ocorrencias"], 10))
        with contexto_da_loja(loja):
            # Inativas: a rodada de 1 min não verifica estas pessoas.
            pessoas = [PessoaMonitorada.objects.create(nome=f"{marca} P{i}", ativo=False, loja_id=loja.id) for i in range(n_pessoas)]
            contatos = [
                ContatoAlerta.objects.create(
                    nome=f"{marca} C{i}", whatsapp=f"5500000000{i:03d}", email=f"teste{i}@simulado.invalid", loja_id=loja.id,
                )
                for i in range(o["contatos"])
            ]
            for p in pessoas:
                for i, c in enumerate(contatos):
                    DestinoAlerta.objects.create(pessoa=p, contato=c, ordem=i + 1, loja_id=loja.id)
        ids_pessoas = [p.id for p in pessoas]
        resultado = {"cenario": {**sim, "ocorrencias": o["ocorrencias"], "contatos": o["contatos"], "simultaneos": o["simultaneos"]}}
        try:
            resultado.update(self._executar(loja, pessoas, sim, o))
        finally:
            with contexto_da_loja(loja):
                from lwk_saude.models import AlertaEnviado

                AlertaEnviado.objects.filter(pessoa_id__in=ids_pessoas).delete()
                DestinoAlerta.objects.filter(pessoa_id__in=ids_pessoas).delete()
                ContatoAlerta.objects.filter(id__in=[c.id for c in contatos]).delete()
                PessoaMonitorada.objects.filter(id__in=ids_pessoas).delete()
                resultado["limpeza"] = {
                    "pessoas_restantes": PessoaMonitorada.objects.filter(nome__startswith=marca).count(),
                    "contatos_restantes": ContatoAlerta.objects.filter(nome__startswith=marca).count(),
                }
        self.stdout.write("RESULTADO " + json.dumps(resultado, default=str))

    def _executar(self, loja, pessoas, sim, o):
        from lwk_saude.alerta_service import disparar
        from lwk_saude.dispositivo_service import contexto_da_loja
        from lwk_saude.models import AlertaEnviado, EnvioNotificacao

        tempos_disparo = []
        trava = threading.Lock()

        def uma(i):
            pessoa = pessoas[i % len(pessoas)]
            inicio = time.monotonic()
            try:
                with contexto_da_loja(loja):
                    disparar(
                        loja, pessoa, "queda", "", timezone.now(), recebido_em=timezone.now(),
                        extra={"teste": True, "simulacao": sim},
                    )
            finally:
                with trava:
                    tempos_disparo.append(time.monotonic() - inicio)
                connections.close_all()

        t0 = timezone.now()
        with ThreadPoolExecutor(max_workers=o["simultaneos"]) as pool:
            list(pool.map(uma, range(o["ocorrencias"])))
        fim_disparos = timezone.now()

        ids = [p.id for p in pessoas]
        limite = time.monotonic() + o["esperar"]
        with contexto_da_loja(loja):
            while time.monotonic() < limite:
                qs = EnvioNotificacao.objects.filter(alerta__pessoa_id__in=ids)
                if qs.exists() and not qs.exclude(estado__in=TERMINAIS).exists():
                    break
                time.sleep(0.5)
            envios = list(EnvioNotificacao.objects.filter(alerta__pessoa_id__in=ids).select_related("alerta"))
            alertas = AlertaEnviado.objects.filter(pessoa_id__in=ids).count()

        fila, aceite, por_canal = [], [], {"whatsapp": [], "email": []}
        duplicados = 0
        for e in envios:
            tentativas = [h for h in (e.historico or []) if "inicio" in h]
            if tentativas:
                from django.utils.dateparse import parse_datetime

                fila.append((parse_datetime(tentativas[0]["inicio"]) - e.alerta.criado_em).total_seconds())
            if sum(1 for h in tentativas if h.get("ok")) > 1:
                duplicados += 1
            if e.enviado_em:
                s = (e.enviado_em - e.alerta.criado_em).total_seconds()
                aceite.append(s)
                por_canal.setdefault(e.canal, []).append(s)
        estados = {}
        for e in envios:
            estados[e.estado] = estados.get(e.estado, 0) + 1
        return {
            "alertas": alertas,
            "envios": len(envios),
            "estados": estados,
            "pendentes_no_fim": sum(1 for e in envios if e.estado not in TERMINAIS),
            "duplicados": duplicados,
            "disparo_na_requisicao": _percentis(tempos_disparo),
            "espera_na_fila": _percentis(fila),
            "alerta_ao_aceite": _percentis(aceite),
            "alerta_ao_aceite_whatsapp": _percentis(por_canal.get("whatsapp", [])),
            "alerta_ao_aceite_email": _percentis(por_canal.get("email", [])),
            "duracao_disparos_s": round((fim_disparos - t0).total_seconds(), 2),
        }
