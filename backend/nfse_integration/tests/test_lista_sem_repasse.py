"""A lista de notas não pode depender da tabela de repasse do CRM."""
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from nfse_integration.views import _anotar_repasse_se_houver


def _loja(tipo: str):
    loja = MagicMock()
    loja.tipo_loja.slug = tipo
    return loja


class ListaSemRepasseTest(SimpleTestCase):
    def test_clinica_nao_consulta_repasse(self):
        qs = MagicMock()
        with patch("superadmin.models.Loja") as model:
            model.objects.using.return_value.select_related.return_value.filter.return_value.first.return_value = _loja(
                "clinica-beleza"
            )
            out = _anotar_repasse_se_houver(qs, 6)
        self.assertIs(out, qs)
        qs.annotate.assert_not_called()

    def test_crm_sem_tabela_ainda_lista(self):
        qs = MagicMock()
        cursor = MagicMock()
        cursor.__enter__.return_value.fetchone.return_value = (None,)
        with (
            patch("superadmin.models.Loja") as model,
            patch("tenants.middleware.get_current_tenant_db", return_value="loja_x"),
            patch("django.db.connections") as conns,
        ):
            model.objects.using.return_value.select_related.return_value.filter.return_value.first.return_value = _loja(
                "crm-vendas"
            )
            conns.__getitem__.return_value.cursor.return_value = cursor
            out = _anotar_repasse_se_houver(qs, 4)
        self.assertIs(out, qs)
        qs.annotate.assert_not_called()
