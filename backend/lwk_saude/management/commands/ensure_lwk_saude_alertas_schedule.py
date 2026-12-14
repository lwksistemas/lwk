from django.core.management.base import BaseCommand
from django_q.models import Schedule


class Command(BaseCommand):
    help = "Agenda a verificação de alertas do LWK Saúde (a cada minuto: sem sinal, relógio parado e bateria saem na hora)."

    def handle(self, *args, **options):
        _, criado = Schedule.objects.update_or_create(
            name="lwk_saude_alertas",
            defaults={
                "func": "lwk_saude.alerta_service.verificar_todas",
                "schedule_type": Schedule.MINUTES,
                "minutes": 1,
                "repeats": -1,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Schedule lwk_saude_alertas {'criado' if criado else 'atualizado'} (1 min)"))
        # Novas tentativas dos envios e tarefas que ficaram para trás depois de reiniciar o servidor.
        _, criado = Schedule.objects.update_or_create(
            name="lwk_saude_envios",
            defaults={
                "func": "lwk_saude.entrega_service.reprocessar_pendentes",
                "schedule_type": Schedule.MINUTES,
                "minutes": 1,
                "repeats": -1,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Schedule lwk_saude_envios {'criado' if criado else 'atualizado'} (1 min)"))
        _, criado = Schedule.objects.update_or_create(
            name="lwk_saude_relatorios",
            defaults={
                "func": "lwk_saude.relatorio_envio_service.enviar_devidos",
                "schedule_type": Schedule.MINUTES,
                "minutes": 5,
                "repeats": -1,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Schedule lwk_saude_relatorios {'criado' if criado else 'atualizado'} (5 min)"))
