"""Status ACEITO/RECUSADO e mixin das views de orçamento."""
from datetime import datetime
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from clinica_beleza.orcamento.envio import enviar_orcamento
from clinica_beleza.orcamento_service import atualizar_status_orcamento, excluir_orcamento
from clinica_beleza.views_agenda import AgendaUpdateView
from clinica_beleza.views_base import GetObjectMixin
from clinica_beleza.views_consultas.prescricoes import ConsultaPrescricaoDeleteView
from clinica_beleza.views_consultas.procedimentos import ConsultaProcedimentoDetailView
from clinica_beleza.views_consultas.produtos import ConsultaProdutoDetailView
from clinica_beleza.views_orcamento import (
    OrcamentoDetalheView,
    OrcamentoEnviarView,
    OrcamentoPDFView,
)


class TestAtualizarStatusOrcamento(SimpleTestCase):
    def test_rascunho_para_aceito(self):
        orc = MagicMock(status="RASCUNHO", decisao_em=None, decisao_por="", decisao_origem="")
        atualizar_status_orcamento(orc, "ACEITO", decidido_por="Ana", origem="FUNCIONARIO")
        self.assertEqual(orc.status, "ACEITO")
        self.assertEqual(orc.decisao_por, "Ana")
        self.assertEqual(orc.decisao_origem, "FUNCIONARIO")
        orc.save.assert_called_once()
        campos = orc.save.call_args.kwargs.get("update_fields") or orc.save.call_args[1].get("update_fields")
        self.assertIn("status", campos)
        self.assertIn("decisao_em", campos)
        self.assertIn("decisao_por", campos)
        self.assertIn("decisao_origem", campos)

    def test_enviado_para_recusado(self):
        orc = MagicMock(status="ENVIADO", decisao_em=None, decisao_por="", decisao_origem="")
        atualizar_status_orcamento(orc, "recusado")
        self.assertEqual(orc.status, "RECUSADO")

    def test_aceito_protegido_contra_recusa(self):
        orc = MagicMock(status="ACEITO")
        with self.assertRaises(ValueError):
            atualizar_status_orcamento(orc, "RECUSADO")
        orc.save.assert_not_called()

    def test_idempotente(self):
        orc = MagicMock(status="ACEITO")
        atualizar_status_orcamento(orc, "ACEITO")
        orc.save.assert_not_called()

    def test_rejeita_enviado_via_patch(self):
        orc = MagicMock(status="RASCUNHO")
        with self.assertRaises(ValueError):
            atualizar_status_orcamento(orc, "ENVIADO")

    def test_nao_exclui_aceito(self):
        orc = MagicMock(status="ACEITO")
        with self.assertRaises(ValueError):
            excluir_orcamento(orc)
        orc.delete.assert_not_called()

    def test_exclui_rascunho(self):
        orc = MagicMock(status="RASCUNHO")
        excluir_orcamento(orc)
        orc.delete.assert_called_once()


class TestReenvioPreservaDecisao(SimpleTestCase):
    def _orcamento(self, status: str):
        return MagicMock(
            id=50,
            status=status,
            decisao_em=datetime(2026, 12, 3, 0, 30, tzinfo=ZoneInfo("America/Sao_Paulo")),
            decisao_por="Ana Silva",
            decisao_origem="FUNCIONARIO",
            enviado_email=False,
            enviado_whatsapp=False,
            data_envio=None,
        )

    def test_reenvio_whatsapp_mantem_aceito(self):
        orc = self._orcamento("ACEITO")
        with (
            patch(
                "clinica_beleza.orcamento.envio.OrcamentoConsulta.objects.select_related",
                return_value=MagicMock(get=MagicMock(return_value=orc)),
            ),
            patch("clinica_beleza.orcamento.envio.gerar_pdf_orcamento", return_value=b"%PDF"),
            patch(
                "clinica_beleza.media_docs_service.salvar_orcamento_no_servidor_midia",
            ),
            patch(
                "clinica_beleza.orcamento.envio._enviar_whatsapp",
                return_value={"sucesso": True, "erro": ""},
            ),
        ):
            enviar_orcamento(50, ["whatsapp"])
        self.assertEqual(orc.status, "ACEITO")
        self.assertEqual(orc.decisao_por, "Ana Silva")
        self.assertEqual(orc.decisao_origem, "FUNCIONARIO")
        self.assertTrue(orc.enviado_whatsapp)
        campos = orc.save.call_args.kwargs.get("update_fields") or []
        self.assertNotIn("status", campos)
        self.assertNotIn("decisao_por", campos)
        self.assertNotIn("decisao_em", campos)
        self.assertNotIn("decisao_origem", campos)

    def test_reenvio_email_mantem_recusado(self):
        orc = self._orcamento("RECUSADO")
        with (
            patch(
                "clinica_beleza.orcamento.envio.OrcamentoConsulta.objects.select_related",
                return_value=MagicMock(get=MagicMock(return_value=orc)),
            ),
            patch("clinica_beleza.orcamento.envio.gerar_pdf_orcamento", return_value=b"%PDF"),
            patch(
                "clinica_beleza.media_docs_service.salvar_orcamento_no_servidor_midia",
            ),
            patch(
                "clinica_beleza.orcamento.envio._enviar_email",
                return_value={"sucesso": True},
            ),
        ):
            enviar_orcamento(50, ["email"])
        self.assertEqual(orc.status, "RECUSADO")
        self.assertEqual(orc.decisao_por, "Ana Silva")
        self.assertTrue(orc.enviado_email)
        campos = orc.save.call_args.kwargs.get("update_fields") or []
        self.assertNotIn("status", campos)

    def test_primeiro_envio_promove_rascunho(self):
        orc = MagicMock(
            id=51,
            status="RASCUNHO",
            enviado_email=False,
            enviado_whatsapp=False,
            data_envio=None,
        )
        with (
            patch(
                "clinica_beleza.orcamento.envio.OrcamentoConsulta.objects.select_related",
                return_value=MagicMock(get=MagicMock(return_value=orc)),
            ),
            patch("clinica_beleza.orcamento.envio.gerar_pdf_orcamento", return_value=b"%PDF"),
            patch(
                "clinica_beleza.media_docs_service.salvar_orcamento_no_servidor_midia",
            ),
            patch(
                "clinica_beleza.orcamento.envio._enviar_whatsapp",
                return_value={"sucesso": True, "erro": ""},
            ),
        ):
            enviar_orcamento(51, ["whatsapp"])
        self.assertEqual(orc.status, "ENVIADO")
        campos = orc.save.call_args.kwargs.get("update_fields") or []
        self.assertIn("status", campos)


class TestOrcamentoViewsMixin(SimpleTestCase):
    def test_detalhe_pdf_enviar_usam_mixin(self):
        for view in (OrcamentoDetalheView, OrcamentoPDFView, OrcamentoEnviarView):
            self.assertTrue(issubclass(view, GetObjectMixin))
            self.assertEqual(view.not_found_message, "Orçamento não encontrado")

    def test_higiene_mixin_nas_demais_views(self):
        self.assertTrue(issubclass(AgendaUpdateView, GetObjectMixin))
        self.assertTrue(issubclass(ConsultaProdutoDetailView, GetObjectMixin))
        self.assertTrue(issubclass(ConsultaProcedimentoDetailView, GetObjectMixin))
        self.assertTrue(issubclass(ConsultaPrescricaoDeleteView, GetObjectMixin))

    def test_patch_aceita_status(self):
        orc = MagicMock(id=9, status="ENVIADO", decisao_em=None, decisao_por="", decisao_origem="")
        view = OrcamentoDetalheView()
        view.object_or_404 = MagicMock(return_value=(orc, None))
        request = MagicMock()
        request.data = {"status": "ACEITO"}
        request.user = MagicMock()
        with patch(
            "clinica_beleza.me_service.resolve_user_display_name",
            return_value="Ana Silva",
        ):
            resp = view.patch(request, orcamento_id=9)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["status"], "ACEITO")

    def test_patch_enviado_retorna_400_do_serializer(self):
        orc = MagicMock(id=9, status="RASCUNHO")
        view = OrcamentoDetalheView()
        view.object_or_404 = MagicMock(return_value=(orc, None))
        request = MagicMock()
        request.data = {"status": "ENVIADO"}
        request.user = MagicMock()
        resp = view.patch(request, orcamento_id=9)
        self.assertEqual(resp.status_code, 400)
        orc.save.assert_not_called()


class TestOrcamentoNaoVazaException(SimpleTestCase):
    def test_get_500_sem_detalhe_interno(self):
        from clinica_beleza.views_base import MSG_ERRO_INTERNO
        from clinica_beleza.views_orcamento import OrcamentoConsultaView

        view = OrcamentoConsultaView()
        request = MagicMock()
        request.query_params = {"consulta_id": "1"}
        with patch(
            "clinica_beleza.views_orcamento.listar_orcamentos_consulta",
            side_effect=RuntimeError("segredo interno xyz"),
        ):
            resp = view.get(request)
        self.assertEqual(resp.status_code, 500)
        self.assertEqual(resp.data["error"], MSG_ERRO_INTERNO)
        self.assertNotIn("segredo", str(resp.data).lower())

    def test_post_valueerror_continua_400(self):
        from clinica_beleza.views_orcamento import OrcamentoConsultaView

        view = OrcamentoConsultaView()
        request = MagicMock()
        request.data = {
            "consulta_id": 1,
            "itens": [{"procedure_id": 2, "quantidade": 1}],
        }
        with patch(
            "clinica_beleza.views_orcamento.criar_orcamento",
            side_effect=ValueError("Consulta não encontrada."),
        ):
            resp = view.post(request)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["error"], "Consulta não encontrada.")

    def test_post_500_sem_detalhe_interno(self):
        from clinica_beleza.views_base import MSG_ERRO_INTERNO
        from clinica_beleza.views_orcamento import OrcamentoConsultaView

        view = OrcamentoConsultaView()
        request = MagicMock()
        request.data = {
            "consulta_id": 1,
            "itens": [{"procedure_id": 2, "quantidade": 1}],
        }
        with patch(
            "clinica_beleza.views_orcamento.criar_orcamento",
            side_effect=RuntimeError("traceback secreto"),
        ):
            resp = view.post(request)
        self.assertEqual(resp.status_code, 500)
        self.assertEqual(resp.data["error"], MSG_ERRO_INTERNO)
        self.assertNotIn("traceback", str(resp.data).lower())

    def test_delete_produto_consulta_id_diferente_404(self):
        item = MagicMock(consulta_id=2)
        view = ConsultaProdutoDetailView()
        view.get_object = MagicMock(return_value=item)
        resp = view.delete(MagicMock(), consulta_id=1, pk=9)
        self.assertEqual(resp.status_code, 404)
        item.delete.assert_not_called()
