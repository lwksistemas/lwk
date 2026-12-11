"""Agendamento online não devolve a ficha e só reaproveita CPF ou nome+telefone."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory

from clinica_beleza.agendamento_online_service import _nome_chave, _reaproveita_sem_cpf, _telefone_igual
from clinica_beleza.views_agendamento_online import AgendamentoOnlinePublicoPacienteLookupView


class ComparacaoPacienteOnlineTest(SimpleTestCase):
    def test_nome_ignora_acento_caixa_e_espaco(self):
        self.assertEqual(_nome_chave("Maria da Silva"), _nome_chave("  maria   da  silva "))
        self.assertEqual(_nome_chave("José Álvares"), _nome_chave("jose alvares"))
        self.assertNotEqual(_nome_chave("Maria Silva"), _nome_chave("Maria Souza"))

    def test_telefone_compara_os_nove_ultimos(self):
        self.assertTrue(_telefone_igual("11988887777", "(11) 98888-7777"))
        self.assertTrue(_telefone_igual("5511988887777", "988887777"))
        self.assertFalse(_telefone_igual("11988887777", "11988886666"))
        self.assertFalse(_telefone_igual("123", "11988887777"))

    def test_sem_cpf_exige_nome_e_telefone(self):
        ficha = SimpleNamespace(cpf="", nome="Maria da Silva", telefone="(11) 98888-7777")
        self.assertTrue(_reaproveita_sem_cpf(
            ficha, nome_chave=_nome_chave("maria da silva"), digits="11988887777",
        ))
        outro_nome = SimpleNamespace(cpf="", nome="Maria Souza", telefone="11988887777")
        self.assertFalse(_reaproveita_sem_cpf(
            outro_nome, nome_chave=_nome_chave("Maria da Silva"), digits="11988887777",
        ))
        com_cpf = SimpleNamespace(cpf="390.533.447-05", nome="Maria da Silva", telefone="11988887777")
        self.assertFalse(_reaproveita_sem_cpf(
            com_cpf, nome_chave=_nome_chave("Maria da Silva"), digits="11988887777",
        ))


class LookupPublicoNaoDevolveFichaTest(SimpleTestCase):
    @patch("clinica_beleza.models.Patient.objects")
    @patch("clinica_beleza.views_agendamento_online.config_publica_ativa", return_value=object())
    @patch("clinica_beleza.views_agendamento_online._ativar_tenant", return_value=True)
    @patch("clinica_beleza.views_agendamento_online._loja_from_slug", return_value=SimpleNamespace(id=1))
    def test_telefone_nao_devolve_cadastro(self, _loja, _tenant, _config, pacientes):
        request = APIRequestFactory().post(
            "/lookup/",
            {"telefone": "11988887777", "email": "a@b.com", "cpf": "39053344705"},
            format="json",
        )
        resposta = AgendamentoOnlinePublicoPacienteLookupView.as_view()(request, slug="clinica")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data, {"found": False})
        pacientes.filter.assert_not_called()
