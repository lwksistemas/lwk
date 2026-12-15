"""Vigia independente do django-q (cron do servidor a cada minuto).

Se o Redis/fila ou os processos dos alertas prioritários estiverem parados, envia aqui mesmo as
tarefas vencidas, em paralelo, e espera terminar. Se tudo estiver normal, só registra e sai.

    python manage.py lwk_saude_vigia_envios
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

logger = logging.getLogger(__name__)

PARADO = timedelta(minutes=3)


def _fila_ok() -> tuple[bool, str]:
    """(ok, motivo). ok=False: Redis fora ou processos dos prioritários sem batimento."""
    from lwk_saude.filas import FILA_SAUDE_ALERTAS, FILA_SAUDE_ALERTAS_EMAIL
    from lwk_saude.monitor_service import _ler_batimento

    try:
        from django_q.brokers import get_broker

        if not get_broker(FILA_SAUDE_ALERTAS).ping():
            return False, "redis_sem_resposta"
        for fila in (FILA_SAUDE_ALERTAS, FILA_SAUDE_ALERTAS_EMAIL):
            ultimo = _ler_batimento(fila).get("em")
            if ultimo is None or timezone.now() - ultimo > PARADO:
                return False, f"processos_parados:{fila}"
    except Exception as exc:
        return False, f"redis_indisponivel:{type(exc).__name__}"
    return True, ""


class Command(BaseCommand):
    help = "Envia tarefas vencidas do LWK Saúde quando a fila ou os processos prioritários estão parados."

    def add_arguments(self, parser):
        parser.add_argument("--forcar", action="store_true", help="Processa mesmo com a fila normal (teste).")
        parser.add_argument("--sem-vigia", action="store_true", help="Só a contingência, sem o laço de verificação.")
        parser.add_argument("--duracao", type=int, default=45, help="Segundos do laço de verificação.")

    def handle(self, *args, **o):
        from superadmin.models import Loja

        from lwk_saude.dispositivo_service import contexto_da_loja
        from lwk_saude.entrega_service import enviar_tarefa
        from lwk_saude.filas import marcar_falha_redis
        from lwk_saude.models import EnvioNotificacao
        from lwk_saude.permissions import loja_e_saude

        ok, motivo = _fila_ok()
        if ok and not o["forcar"]:
            self._vigiar(o)
            return
        if motivo.startswith("processos_parados"):
            # Redis responde, só os processos pararam: a rodada de verificação também roda aqui.
            from lwk_saude.alerta_service import verificar_todas

            try:
                verificar_todas()
            except Exception:
                logger.exception("LWK Saúde vigia: verificação de alertas falhou")
        else:
            marcar_falha_redis()  # neste processo: não tenta Redis de novo (reserva no banco)
        tarefas = []
        agora = timezone.now()
        for loja in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja"):
            if not loja_e_saude(loja):
                continue
            with contexto_da_loja(loja):
                ids = list(
                    EnvioNotificacao.objects.filter(estado="aguardando", proxima_tentativa_em__lte=agora)
                    .order_by("-prioritario", "id").values_list("id", flat=True)[:300]
                )
            tarefas += [(loja.id, i) for i in ids]
        if tarefas:
            with ThreadPoolExecutor(max_workers=12) as pool:
                estados = list(pool.map(lambda t: enviar_tarefa(*t), tarefas))
        else:
            estados = []
        logger.warning("LWK Saúde vigia: contingência (%s) — %d tarefa(s) processadas", motivo or "forcado", len(tarefas))
        self.stdout.write(f"contingencia motivo={motivo or 'forcado'} tarefas={len(tarefas)} estados={estados[:20]}")
        self._vigiar(o)

    def _vigiar(self, o):
        """Resto do minuto: verificações a cada 5 s e avisos (lwk_saude.vigia_service)."""
        if o.get("sem_vigia"):
            return
        from lwk_saude.vigia_service import rodar

        r = rodar(o.get("duracao") or 45)
        if r["problemas"]:
            self.stdout.write("problemas: " + "; ".join(r["problemas"]))
