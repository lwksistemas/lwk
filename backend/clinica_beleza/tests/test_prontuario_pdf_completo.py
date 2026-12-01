"""Regressão: PDF completo do prontuário (Imprimir Completo)."""
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from clinica_beleza.models import PrescricaoMemed
from clinica_beleza.prontuario_pdf.generators import (
    gerar_pdf_prontuario_completo,
    gerar_pdf_secao,
)


def _patient_mock():
    patient = MagicMock()
    patient.nome = "MARCIA BATAGLIA"
    patient.loja_id = 6
    patient.cpf = ""
    patient.data_nascimento = None
    patient.sexo = ""
    patient.telefone = ""
    patient.endereco = ""
    patient.cidade = ""
    patient.estado = ""
    return patient


class GerarPdfProntuarioCompletoTests(SimpleTestCase):
    @patch("clinica_beleza.prontuario_pdf.generators.Patient")
    def test_paciente_inexistente_levanta_value_error_nao_import_error(self, mock_patient):
        mock_patient.objects.filter.return_value.first.return_value = None
        with self.assertRaises(ValueError):
            gerar_pdf_prontuario_completo(1825)

    @patch(
        "clinica_beleza.prontuario_pdf.generators._consultas_realizadas_para_prontuario",
        return_value=[],
    )
    @patch("clinica_beleza.prontuario_pdf.generators._finalize_pdf_bytes", side_effect=lambda _loja, buf: buf)
    @patch("clinica_beleza.prontuario_pdf.generators._build_header_elements", return_value=[])
    @patch("clinica_beleza.prontuario_pdf.generators.get_top_margin", return_value=20)
    @patch("clinica_beleza.prontuario_pdf.generators.listar_prontuario_paciente")
    @patch("clinica_beleza.prontuario_pdf.generators.Patient")
    def test_completo_gera_pdf_sem_documentos(self, mock_patient, mock_listar, *_mocks):
        mock_patient.objects.filter.return_value.first.return_value = _patient_mock()
        mock_listar.return_value = {}

        buf = gerar_pdf_prontuario_completo(1825)
        pdf = buf.getvalue()

        self.assertTrue(pdf.startswith(b"%PDF-"))
        mock_listar.assert_called_once_with(1825)

    @patch(
        "clinica_beleza.prontuario_pdf.generators._consultas_realizadas_para_prontuario",
        return_value=[],
    )
    @patch("clinica_beleza.prontuario_pdf.generators._finalize_pdf_bytes", side_effect=lambda _loja, buf: buf)
    @patch("clinica_beleza.prontuario_pdf.generators._build_header_elements", return_value=[])
    @patch("clinica_beleza.prontuario_pdf.generators.get_top_margin", return_value=20)
    @patch("clinica_beleza.prontuario_pdf.generators.listar_prontuario_paciente")
    @patch("clinica_beleza.prontuario_pdf.generators.Patient")
    def test_completo_com_prescricao_memed_em_atestado_nao_quebra(self, mock_patient, mock_listar, *_mocks):
        """Regressão: AttributeError PrescricaoMemed.tipo no PDF completo."""
        mock_patient.objects.filter.return_value.first.return_value = _patient_mock()
        presc = PrescricaoMemed(
            resumo="Declaração de comparecimento",
            itens=[{"tipo": "atestado", "nome": "Comparecimento"}],
            pdf_url="",
        )
        mock_listar.return_value = {"atestado": [presc]}

        buf = gerar_pdf_prontuario_completo(5)
        self.assertTrue(buf.getvalue().startswith(b"%PDF-"))

    @patch(
        "clinica_beleza.prontuario_pdf.generators._consultas_realizadas_para_prontuario",
        return_value=[],
    )
    @patch("clinica_beleza.prontuario_pdf.generators._finalize_pdf_bytes", side_effect=lambda _loja, buf: buf)
    @patch("clinica_beleza.prontuario_pdf.generators._build_header_elements", return_value=[])
    @patch("clinica_beleza.prontuario_pdf.generators.get_top_margin", return_value=20)
    @patch("clinica_beleza.prontuario_pdf.generators.listar_prontuario_paciente")
    @patch("clinica_beleza.prontuario_pdf.generators.Patient")
    def test_completo_anamnese_sem_titulo_duplicado(self, mock_patient, mock_listar, *_mocks):
        from io import BytesIO

        from pypdf import PdfReader

        anamnese = MagicMock()
        anamnese.queixa_principal = ""
        anamnese.historico_medico = ""
        anamnese.medicamentos_uso = ""
        anamnese.alergias = ""
        anamnese.condicoes_clinicas = ""
        anamnese.tipo_pele = ""
        anamnese.pressao_arterial = ""
        anamnese.observacoes = ""
        anamnese.peso = 70
        anamnese.altura = 1.70
        anamnese.updated_at = None

        mock_patient.objects.filter.return_value.first.return_value = _patient_mock()
        mock_listar.return_value = {"anamnese": anamnese}

        buf = gerar_pdf_prontuario_completo(7)
        reader = PdfReader(BytesIO(buf.getvalue()))
        texto = "\n".join((page.extract_text() or "") for page in reader.pages)
        # Um título de seção; não "Anamnese\nAnamnese".
        self.assertEqual(texto.count("Anamnese"), 1)
        self.assertIn("Atendimentos", texto)
        self.assertIn("Evolução", texto)
        # Seção vazia de "Outros documentos" é omitida (evita página final em branco).
        self.assertNotIn("Outros documentos clínicos", texto)

    @patch("clinica_beleza.prontuario_pdf.generators.Patient")
    def test_secao_paciente_inexistente_nao_quebra_import(self, mock_patient):
        mock_patient.objects.filter.return_value.first.return_value = None
        with self.assertRaises(ValueError):
            gerar_pdf_secao(1825, "anamnese")
