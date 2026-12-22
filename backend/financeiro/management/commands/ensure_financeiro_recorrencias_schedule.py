"""Agenda a janela móvel das recorrências no worker geral do Django-Q."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone
from django_q.models import Schedule


class Command(BaseCommand):
    help = "Agenda a geração diária das recorrências do LWK Financeiro, no worker já existente."

    def handle(self, *args, **options):
        agora = timezone.localtime()
        proxima = agora.replace(hour=3, minute=20, second=0, microsecond=0)
        if proxima <= agora:
            proxima += timedelta(days=1)
        agenda, criada = Schedule.objects.get_or_create(
            name="financeiro_recorrencias",
            defaults={
                "func": "financeiro.recorrencia_service.gerar_recorrencias",
                "schedule_type": Schedule.DAILY,
                "repeats": -1,
                "next_run": proxima,
            },
        )
        if not criada:
            agenda.func = "financeiro.recorrencia_service.gerar_recorrencias"
            agenda.schedule_type = Schedule.DAILY
            agenda.repeats = -1
            agenda.save(update_fields=["func", "schedule_type", "repeats"])
        acao = "criada" if criada else "atualizada"
        self.stdout.write(self.style.SUCCESS(f"Agenda financeiro_recorrencias {acao}. Próxima execução às 03:20."))
        fecha = agora.replace(hour=3, minute=25, second=0, microsecond=0)
        if fecha <= agora:
            fecha += timedelta(days=1)
        agenda_fatura, criada_fatura = Schedule.objects.get_or_create(
            name="financeiro_faturas",
            defaults={
                "func": "financeiro.fatura_service.fechar_faturas",
                "schedule_type": Schedule.DAILY,
                "repeats": -1,
                "next_run": fecha,
            },
        )
        if not criada_fatura:
            agenda_fatura.func = "financeiro.fatura_service.fechar_faturas"
            agenda_fatura.schedule_type = Schedule.DAILY
            agenda_fatura.repeats = -1
            agenda_fatura.save(update_fields=["func", "schedule_type", "repeats"])
        acao_fatura = "criada" if criada_fatura else "atualizada"
        self.stdout.write(self.style.SUCCESS(f"Agenda financeiro_faturas {acao_fatura}. Próxima execução às 03:25."))
