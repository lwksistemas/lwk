"""Resultados de exame listados só pela consulta de importação."""
from unittest import TestCase
from unittest.mock import MagicMock, patch

from clinica_beleza.resultado_exame_service import listar_resultados_consulta


class ListarResultadosConsultaTests(TestCase):
    @patch("clinica_beleza.resultado_exame_service.perfil_paciente", return_value={})
    @patch("clinica_beleza.resultado_exame_service.listar_pedidos_pendentes", return_value=[])
    @patch("clinica_beleza.resultado_exame_service.reprocessar_resultado_salvo", side_effect=lambda r: r)
    @patch("clinica_beleza.resultado_exame_service.ResultadoExamePaciente.objects")
    def test_filtra_por_consulta_id_nao_por_paciente(self, mock_objects, *_mocks):
        consulta = MagicMock()
        consulta.id = 502
        consulta.patient_id = 5
        consulta.patient = MagicMock()

        qs = MagicMock()
        mock_objects.filter.return_value = qs
        qs.select_related.return_value = qs
        qs.order_by.return_value = qs
        qs.__getitem__.return_value = []

        listar_resultados_consulta(consulta)

        mock_objects.filter.assert_called_once_with(consulta_id=502)
        kwargs = mock_objects.filter.call_args.kwargs
        self.assertNotIn("patient_id", kwargs)
