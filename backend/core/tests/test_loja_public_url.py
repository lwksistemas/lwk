from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from core.loja_public_url import (
    host_valido_dominio,
    link_publico_agendamento_config,
    loja_public_base_url,
    normalizar_host,
    url_agendamento_online,
    url_login_loja,
)


class LojaPublicUrlTest(SimpleTestCase):
    def test_normalizar_host_remove_scheme(self):
        self.assertEqual(normalizar_host("https://Agenda.ClinicaHarmonis.com.br/"), "agenda.clinicaharmonis.com.br")

    def test_host_valido(self):
        self.assertTrue(host_valido_dominio("agenda.clinicaharmonis.com.br"))
        self.assertFalse(host_valido_dominio("lwksistemas.com.br"))
        self.assertFalse(host_valido_dominio("https://agenda.x.com"))

    @override_settings(FRONTEND_URL="https://lwksistemas.com.br")
    def test_sem_dominio_usa_path_loja(self):
        loja = SimpleNamespace(
            atalho="clinicaharmonis",
            slug="37302743000126",
            dominio_customizado="",
            plano=SimpleNamespace(tem_dominio_customizado=True),
        )
        self.assertEqual(link_publico_agendamento_config(loja), "/loja/clinicaharmonis/agendamento-online")
        self.assertEqual(
            url_agendamento_online(loja),
            "https://lwksistemas.com.br/loja/clinicaharmonis/agendamento-online",
        )

    @override_settings(FRONTEND_URL="https://lwksistemas.com.br")
    def test_com_dominio_e_plano(self):
        loja = SimpleNamespace(
            atalho="clinicaharmonis",
            slug="37302743000126",
            dominio_customizado="agenda.clinicaharmonis.com.br",
            plano=SimpleNamespace(tem_dominio_customizado=True),
        )
        self.assertEqual(loja_public_base_url(loja), "https://agenda.clinicaharmonis.com.br")
        self.assertEqual(link_publico_agendamento_config(loja), "https://agenda.clinicaharmonis.com.br/agendamento-online")
        self.assertEqual(url_agendamento_online(loja), "https://agenda.clinicaharmonis.com.br/agendamento-online")

    @override_settings(FRONTEND_URL="https://lwksistemas.com.br")
    def test_dominio_sem_plano_ignora(self):
        loja = SimpleNamespace(
            atalho="clinicaharmonis",
            slug="x",
            dominio_customizado="agenda.clinicaharmonis.com.br",
            plano=SimpleNamespace(tem_dominio_customizado=False),
        )
        self.assertEqual(loja_public_base_url(loja), "https://lwksistemas.com.br")

    @override_settings(FRONTEND_URL="https://lwksistemas.com.br")
    def test_comprovante_usa_dominio(self):
        from clinica_beleza.agenda_confirmacao_service import url_comprovante_agendamento_online

        loja = SimpleNamespace(
            atalho="clinicaharmonis",
            slug="x",
            dominio_customizado="agenda.clinicaharmonis.com.br",
            dominio_app="",
            plano=SimpleNamespace(tem_dominio_customizado=True),
        )
        with patch("core.short_link.build_short_url", side_effect=lambda url, **_: url) as mock_short:
            url = url_comprovante_agendamento_online(loja, "tok:a:b")
        self.assertTrue(url.startswith("https://agenda.clinicaharmonis.com.br/agendamento-online?c="))
        self.assertIn("tok%3Aa%3Ab", url)
        self.assertEqual(mock_short.call_args.args[0], url)

    @override_settings(FRONTEND_URL="https://lwksistemas.com.br")
    def test_login_usa_dominio_app(self):
        loja = SimpleNamespace(
            slug="37302743000126",
            dominio_customizado="agenda.clinicaharmonis.com.br",
            dominio_app="app.clinicaharmonis.com.br",
            plano=SimpleNamespace(tem_dominio_customizado=True),
        )
        self.assertEqual(url_login_loja(loja), "https://app.clinicaharmonis.com.br/login")
