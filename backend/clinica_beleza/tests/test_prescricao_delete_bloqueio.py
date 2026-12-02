"""Regra: consulta finalizada não permite excluir a receita (só visualizar)."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from rest_framework import status


class PrescricaoDeleteBloqueioTest(SimpleTestCase):
    def _view(self):
        from clinica_beleza.views_consultas.prescricoes import ConsultaPrescricaoDeleteView

        return ConsultaPrescricaoDeleteView()

    def _presc(self, status):
        consulta = SimpleNamespace(status=status, data_fim=None, appointment=None)
        return MagicMock(consulta=consulta, consulta_id=1)

    @patch("clinica_beleza.views_consultas.prescricoes.remover_pdf_media_prescricao")
    def test_consulta_finalizada_bloqueia_exclusao(self, mock_remover):
        presc = self._presc("COMPLETED")
        view = self._view()
        view.get_object = MagicMock(return_value=presc)

        resp = view.delete(MagicMock(), consulta_id=1, pk=1)

        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        presc.delete.assert_not_called()
        mock_remover.assert_not_called()

    @patch("clinica_beleza.views_consultas.prescricoes.remover_pdf_media_prescricao")
    def test_consulta_em_andamento_permite_exclusao(self, mock_remover):
        presc = self._presc("IN_PROGRESS")
        view = self._view()
        view.get_object = MagicMock(return_value=presc)

        resp = view.delete(MagicMock(), consulta_id=1, pk=1)

        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        presc.delete.assert_called_once()
        mock_remover.assert_called_once_with(presc)


class PrescricaoPdfSubstituiFallbackTest(SimpleTestCase):
    def _view(self):
        from clinica_beleza.views_consultas.prescricoes import PrescricaoMemedPdfView

        return PrescricaoMemedPdfView()

    @staticmethod
    def _req_json():
        req = MagicMock()
        req.data = {"format": "json"}
        req.query_params = {}
        return req

    @patch("core.media_storage.assinar_url_midia", side_effect=lambda u, **_: u)
    @patch("clinica_beleza.memed_prescricao_service.resolver_pdf_prescricao")
    @patch("clinica_beleza.views_consultas.prescricoes.PrescricaoMemed")
    @patch("superadmin.models.Loja")
    def test_pdf_assinado_substitui_url_local(self, mock_loja, mock_model, mock_resolver, _assinar):
        presc = MagicMock()
        presc.loja_id = 6
        presc.prescricao_id = "295237918"
        presc.pdf_url = "https://media.lwksistemas.com.br/files/x/local.pdf"
        presc.professional = MagicMock()
        presc.patient = MagicMock()
        presc.consulta_id = 153
        mock_model.objects.select_related.return_value.get.return_value = presc
        mock_loja.objects.using.return_value.filter.return_value.first.return_value = MagicMock()
        mock_resolver.return_value = "https://media.lwksistemas.com.br/files/x/memed.pdf"

        resp = self._view().post(self._req_json(), pk=16)

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["pdf_url"], "https://media.lwksistemas.com.br/files/x/memed.pdf")
        presc.save.assert_called_once()
        mock_resolver.assert_called_once()

    @patch("core.media_storage.assinar_url_midia", side_effect=lambda u, **_: u)
    @patch("core.media_storage.arquivo_midia_disponivel", return_value=True)
    @patch("clinica_beleza.memed_prescricao_service.resolver_pdf_prescricao")
    @patch("clinica_beleza.views_consultas.prescricoes.PrescricaoMemed")
    @patch("superadmin.models.Loja")
    @patch(
        "clinica_beleza.memed_prescricao_service.pdf_midia_estavel",
        return_value=True,
    )
    def test_pdf_estavel_nao_grava_de_novo(
        self, mock_estavel, mock_loja, mock_model, mock_resolver, _disponivel, _assinar,
    ):
        presc = MagicMock()
        presc.pk = 16
        presc.loja_id = 6
        presc.prescricao_id = "295237918"
        presc.pdf_url = (
            "https://media.lwksistemas.com.br/files/x/paciente/pdf/prescricao_295237918.pdf"
        )
        presc.professional = MagicMock()
        presc.patient = MagicMock()
        presc.consulta_id = 153
        mock_model.objects.select_related.return_value.get.return_value = presc
        mock_loja.objects.using.return_value.filter.return_value.first.return_value = MagicMock()

        resp = self._view().post(self._req_json(), pk=16)

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["pdf_url"], presc.pdf_url)
        mock_resolver.assert_not_called()
        presc.save.assert_not_called()
        mock_estavel.assert_called()

    @patch("core.media_storage.assinar_url_midia", side_effect=lambda u, **_: u)
    @patch("clinica_beleza.prontuario_pdf.gerar_pdf_prescricao_memed")
    @patch("clinica_beleza.memed_prescricao_service.arquivar_pdf_bytes_media")
    @patch("core.media_storage.arquivo_midia_disponivel", return_value=False)
    @patch("clinica_beleza.memed_prescricao_service.resolver_pdf_prescricao", return_value="")
    @patch("clinica_beleza.views_consultas.prescricoes.PrescricaoMemed")
    @patch("superadmin.models.Loja")
    def test_url_de_midia_ausente_gera_pdf_local(
        self, mock_loja, mock_model, _resolver, _ausente, mock_arquivar, mock_gerar, _assinar,
    ):
        from io import BytesIO

        presc = MagicMock()
        presc.pk = 7
        presc.loja_id = 6
        presc.prescricao_id = "289104931"
        presc.pdf_url = (
            "https://media.lwksistemas.com.br/files/37302743000126/"
            "docs/marcia-bataglia_id1825/956f51b7059d4eb08e1793ba274332b0.pdf"
        )
        presc.professional = MagicMock()
        presc.patient = MagicMock()
        presc.consulta_id = 36
        mock_model.objects.select_related.return_value.get.return_value = presc
        mock_loja.objects.using.return_value.filter.return_value.first.return_value = MagicMock()
        mock_gerar.return_value = BytesIO(b"%PDF" + b"x" * 200)
        nova = (
            "https://media.lwksistemas.com.br/files/37302743000126/"
            "marcia-bataglia_id1825/pdf/prescricao_289104931_lwk.pdf"
        )
        mock_arquivar.return_value = nova

        resp = self._view().post(self._req_json(), pk=7)

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["pdf_url"], nova)
        self.assertTrue(resp.data["pdf_url"].endswith("_lwk.pdf"))
        self.assertNotIn("/docs/", resp.data["pdf_url"])
        mock_arquivar.assert_called_once()
        self.assertEqual(
            mock_arquivar.call_args.kwargs.get("filename"),
            "prescricao_289104931_lwk.pdf",
        )
        presc.save.assert_called_once()

    @patch("core.media_storage.media_baixar_arquivo", return_value=b"%PDF-1.4 mock content here")
    @patch("core.media_storage.arquivo_midia_disponivel", return_value=True)
    @patch("clinica_beleza.memed_prescricao_service.resolver_pdf_prescricao")
    @patch("clinica_beleza.views_consultas.prescricoes.PrescricaoMemed")
    @patch("superadmin.models.Loja")
    @patch(
        "clinica_beleza.memed_prescricao_service.pdf_midia_estavel",
        return_value=True,
    )
    def test_pdf_padrao_devolve_bytes(
        self, mock_estavel, mock_loja, mock_model, mock_resolver, _disponivel, mock_baixar,
    ):
        presc = MagicMock()
        presc.pk = 16
        presc.loja_id = 6
        presc.prescricao_id = "295237918"
        presc.pdf_url = (
            "https://media.lwksistemas.com.br/files/x/paciente/pdf/prescricao_295237918.pdf"
        )
        presc.professional = MagicMock()
        presc.patient = MagicMock()
        presc.patient_id = 1
        presc.consulta_id = 153
        mock_model.objects.select_related.return_value.get.return_value = presc
        mock_loja.objects.using.return_value.filter.return_value.first.return_value = MagicMock()

        req = MagicMock()
        req.data = {}
        req.query_params = {}
        resp = self._view().post(req, pk=16)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertIn(b"%PDF", resp.content)
        mock_baixar.assert_called_once()
        mock_resolver.assert_not_called()
        mock_estavel.assert_called()


class FotoDeleteBloqueioTest(SimpleTestCase):
    def test_consulta_finalizada_bloqueia_exclusao_foto(self):
        # _consulta_permite_envio_foto retorna erro (bloqueio) p/ status != IN_PROGRESS/RECEBER
        from clinica_beleza.views_foto_paciente import _consulta_permite_envio_foto

        consulta = SimpleNamespace(status="COMPLETED", loja_id=1)
        with patch("superadmin.plano_features.loja_plano_permite_fotos", return_value=(True, None)):
            resp = _consulta_permite_envio_foto(consulta)
        self.assertIsNotNone(resp)
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_consulta_em_andamento_permite_foto(self):
        from clinica_beleza.views_foto_paciente import _consulta_permite_envio_foto

        consulta = SimpleNamespace(status="IN_PROGRESS", loja_id=1)
        with patch("superadmin.plano_features.loja_plano_permite_fotos", return_value=(True, None)):
            resp = _consulta_permite_envio_foto(consulta)
        self.assertIsNone(resp)
