"""Intervalo da página pública usa a config online, não o do profissional."""
from types import SimpleNamespace
from unittest import TestCase

from clinica_beleza.agendamento_online_service import intervalo_slots_online


class IntervaloSlotsOnlineTest(TestCase):
    def test_usa_apenas_config_online(self):
        config = SimpleNamespace(intervalo_slots_minutos=30)
        profissional = SimpleNamespace(intervalo_agenda_minutos=15)
        self.assertEqual(intervalo_slots_online(profissional, config), 30)

    def test_minimo_cinco_minutos(self):
        config = SimpleNamespace(intervalo_slots_minutos=1)
        profissional = SimpleNamespace(intervalo_agenda_minutos=60)
        self.assertEqual(intervalo_slots_online(profissional, config), 5)
