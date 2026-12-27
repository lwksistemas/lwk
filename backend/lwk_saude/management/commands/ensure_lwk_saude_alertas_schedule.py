from django.core.management.base import BaseCommand
from django_q.models import Schedule

from lwk_saude.filas import FILA_SAUDE_ALERTAS, FILA_SAUDE_RELATORIOS, FILA_SAUDE_TECNICO


class Command(BaseCommand):
    help = "Agenda a verificação de alertas do LWK Saúde (a cada minuto: sem sinal, relógio parado e bateria saem na hora)."

    def handle(self, *args, **options):
        _, criado = Schedule.objects.update_or_create(
            name="lwk_saude_alertas",
            defaults={
                "func": "lwk_saude.alerta_service.verificar_todas",
                "cluster": FILA_SAUDE_ALERTAS,
                "schedule_type": Schedule.MINUTES,
                "minutes": 1,
                "repeats": -1,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Schedule lwk_saude_alertas {'criado' if criado else 'atualizado'} (1 min)"))
        self._webhook_status()
        # Novas tentativas dos envios e tarefas que ficaram para trás depois de reiniciar o servidor.
        _, criado = Schedule.objects.update_or_create(
            name="lwk_saude_envios",
            defaults={
                "func": "lwk_saude.entrega_service.reprocessar_pendentes",
                "cluster": FILA_SAUDE_TECNICO,
                "schedule_type": Schedule.MINUTES,
                "minutes": 1,
                "repeats": -1,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Schedule lwk_saude_envios {'criado' if criado else 'atualizado'} (1 min)"))
        # Rede de segurança rápida dos prioritários (olha a cada 5 s durante o minuto), na fila de alertas.
        _, criado = Schedule.objects.update_or_create(
            name="lwk_saude_recuperacao_prioritaria",
            defaults={
                "func": "lwk_saude.entrega_service.recuperar_prioritarios",
                "cluster": FILA_SAUDE_ALERTAS,
                "schedule_type": Schedule.MINUTES,
                "minutes": 1,
                "repeats": -1,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Schedule lwk_saude_recuperacao_prioritaria {'criado' if criado else 'atualizado'} (1 min)"))
        # Batimento de cada fila: mostra no monitoramento se os processos daquela fila estão vivos.
        from core.q_cluster_settings import filas_lwk_saude

        for fila in filas_lwk_saude():
            Schedule.objects.update_or_create(
                name=f"lwk_saude_batimento_{fila}",
                defaults={
                    "func": "lwk_saude.monitor_service.batimento",
                    "args": repr(fila),
                    "cluster": fila,
                    "schedule_type": Schedule.MINUTES,
                    "minutes": 1,
                    "repeats": -1,
                },
            )
        self.stdout.write(self.style.SUCCESS("Schedules de batimento das filas do LWK Saúde atualizados"))
        _, criado = Schedule.objects.update_or_create(
            name="lwk_saude_relatorios",
            defaults={
                "func": "lwk_saude.relatorio_envio_service.enviar_devidos",
                "cluster": FILA_SAUDE_RELATORIOS,
                "schedule_type": Schedule.MINUTES,
                "minutes": 5,
                "repeats": -1,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Schedule lwk_saude_relatorios {'criado' if criado else 'atualizado'} (5 min)"))
        # Novas tentativas dos relatórios: rodada própria, separada da fila de alertas.
        _, criado = Schedule.objects.update_or_create(
            name="lwk_saude_relatorios_reenvio",
            defaults={
                "func": "lwk_saude.relatorio_envio_service.reprocessar_relatorios",
                "cluster": FILA_SAUDE_RELATORIOS,
                "schedule_type": Schedule.MINUTES,
                "minutes": 5,
                "repeats": -1,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Schedule lwk_saude_relatorios_reenvio {'criado' if criado else 'atualizado'} (5 min)"))
        _, criado = Schedule.objects.update_or_create(
            name="lwk_saude_historico_tecnico",
            defaults={
                "func": "lwk_saude.historico_tecnico_service.limpar_todas",
                "cluster": FILA_SAUDE_TECNICO,
                "schedule_type": Schedule.MINUTES,
                "minutes": 60,
                "repeats": -1,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Schedule lwk_saude_historico_tecnico {'criado' if criado else 'atualizado'} (60 min)"))

    def _webhook_status(self):
        """Contas LWK Saúde com WhatsApp: registra de novo o webhook para receber entregue/lido (MESSAGES_UPDATE)."""
        try:
            from lwk_saude.permissions import loja_e_saude
            from superadmin.models import Loja
            from whatsapp.evolution_client import evolution_instance_name, set_instance_webhook
            from whatsapp.models import WhatsAppConfig
        except Exception as exc:
            self.stdout.write(f"Webhook de status: ignorado ({exc})")
            return
        for loja in Loja.objects.filter(is_active=True).select_related("tipo_loja"):
            if not loja_e_saude(loja):
                continue
            from lwk_saude.dispositivo_service import contexto_da_loja

            # Mesmo caminho dos alertas (alerta_service._config_whatsapp): dentro da conta.
            try:
                with contexto_da_loja(loja):
                    config = WhatsAppConfig.objects.filter(loja_id=loja.id).first()
            except Exception:
                config = None
            if config is None or getattr(config, "whatsapp_provider", "") != WhatsAppConfig.PROVIDER_EVOLUTION:
                continue
            instancia = (getattr(config, "evolution_instance_name", "") or "").strip() or evolution_instance_name(loja.id)
            try:
                set_instance_webhook(instancia)
                self.stdout.write(self.style.SUCCESS(f"Webhook de status registrado: {instancia}"))
            except Exception as exc:
                self.stdout.write(f"Webhook de status {instancia}: {exc}")
