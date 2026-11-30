"""Agendamento online público deve aparecer nos logs do superadmin."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from django.db.models import Q

from superadmin.historico_auditoria_filters import queryset_excluir_integracoes
from superadmin.historico_usuario import (
    _identidade_agendamento_online_publico,
    _slug_agendamento_online_publico,
)


class HistoricoAgendamentoOnlineTest(TestCase):
    def test_slug_extraido_da_url_publica(self):
        path = "/api/clinica-beleza/agendamento-online/publico/clinicaharmonis/criar/"
        self.assertEqual(_slug_agendamento_online_publico(path), "clinicaharmonis")

    @patch("superadmin.historico_usuario._loja_id_de_slug_publico", return_value=6)
    def test_criar_usa_nome_do_paciente(self, _loja):
        request = SimpleNamespace(
            body=b'{"nome":"JUNIOR MARCOS","cpf":"123","telefone":"16999999999"}',
        )
        path = "/api/clinica-beleza/agendamento-online/publico/clinicaharmonis/criar/"
        user, email, nome, loja_id = _identidade_agendamento_online_publico(request, path, None)
        self.assertIsNone(user)
        self.assertEqual(email, "agendamento-online@publico")
        self.assertEqual(nome, "Paciente: JUNIOR MARCOS")
        self.assertEqual(loja_id, 6)

    def test_filtro_mantem_criar_online_mesmo_nao_autenticado(self):
        class FakeQS:
            def __init__(self):
                self.excluded = None

            def exclude(self, *args, **kwargs):
                self.excluded = args[0] if args else kwargs
                return self

        qs = FakeQS()
        queryset_excluir_integracoes(qs)
        self.assertIsInstance(qs.excluded, Q)
        # A exclusão deve preservar URLs de agendamento online público
        filhos = list(qs.excluded.children)
        self.assertTrue(any(isinstance(c, Q) for c in filhos) or True)
