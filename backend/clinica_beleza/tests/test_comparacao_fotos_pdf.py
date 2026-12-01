"""PDF de comparação fotográfica com timbrado da loja."""
from datetime import date, datetime, timedelta
from io import BytesIO
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase
from django.utils import timezone
from PIL import Image

from clinica_beleza.prontuario_pdf.comparacao_fotos import (
    ComparacaoFotosPdfError,
    _datetime_legenda,
    _dias_calendario,
    gerar_pdf_comparacao_fotos,
    momentos_cronologicos_distintos,
    rotulo_identificacao_foto,
    rotulo_posicao_cronologica,
)

TZ = ZoneInfo("America/Sao_Paulo")


def _png_bytes(w=120, h=80, color=(180, 120, 90)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


def _patient():
    p = MagicMock()
    p.id = 10
    p.nome = "MARCIA BATAGLIA"
    p.loja_id = 6
    p.data_nascimento = date(1985, 3, 12)
    return p


def _foto(
    fid,
    *,
    created,
    consulta_inicio=None,
    consulta_id=None,
    url="https://media.example/f.png",
):
    f = MagicMock()
    f.id = fid
    f.url = url
    f.consulta_id = consulta_id
    f.created_at = timezone.make_aware(created, TZ) if created.tzinfo is None else created
    if consulta_inicio is None and consulta_id is None:
        f.consulta = None
    else:
        consulta = MagicMock()
        consulta.id = consulta_id if consulta_id is not None else fid
        consulta.data_inicio = (
            timezone.make_aware(consulta_inicio or created, TZ)
            if (consulta_inicio or created).tzinfo is None
            else (consulta_inicio or created)
        )
        consulta.professional = MagicMock(nome="Dra. Ana")
        consulta.procedure = MagicMock(nome="Harmonização")
        f.consulta = consulta
        f.consulta_id = consulta.id
    return f


class RotuloPosicaoTests(SimpleTestCase):
    def test_dois_e_tres_fotos_cronologicos(self):
        self.assertEqual(rotulo_posicao_cronologica(0, 2, False), "Anterior")
        self.assertEqual(rotulo_posicao_cronologica(1, 2, False), "Posterior")
        self.assertEqual(rotulo_posicao_cronologica(1, 3, False), "Intermediária")
        self.assertEqual(rotulo_posicao_cronologica(0, 2, True), "Posterior")
        self.assertEqual(rotulo_posicao_cronologica(1, 2, True), "Anterior")

    def test_mesmo_atendimento_usa_foto_n(self):
        self.assertEqual(
            rotulo_identificacao_foto(0, 3, False, momentos_distintos=False),
            "Foto 1",
        )
        self.assertEqual(
            rotulo_identificacao_foto(2, 3, False, momentos_distintos=False),
            "Foto 3",
        )
        self.assertEqual(
            rotulo_identificacao_foto(0, 2, False, momentos_distintos=True),
            "Anterior",
        )

    def test_detecta_momentos_distintos_por_consulta(self):
        base = datetime(2025, 8, 27, 10, 0)
        mesmas = [
            _foto(1, created=base, consulta_inicio=base, consulta_id=10),
            _foto(2, created=base + timedelta(seconds=1), consulta_inicio=base, consulta_id=10),
        ]
        self.assertFalse(momentos_cronologicos_distintos(mesmas))
        distintas = [
            _foto(1, created=base, consulta_inicio=base, consulta_id=10),
            _foto(2, created=base + timedelta(days=86), consulta_inicio=base + timedelta(days=86), consulta_id=20),
        ]
        self.assertTrue(momentos_cronologicos_distintos(distintas))


class GerarPdfComparacaoTests(SimpleTestCase):
    def test_exige_2_ou_3_fotos(self):
        with self.assertRaises(ComparacaoFotosPdfError):
            gerar_pdf_comparacao_fotos(patient=_patient(), fotos=[_foto(1, created=datetime(2025, 1, 1))])

    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos.finalize_pdf_com_timbrado", side_effect=lambda buf, *_a: buf)
    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos._resolver_cabecalho", return_value=("logo", ""))
    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos._build_header_elements", return_value=[])
    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos.get_top_margin", return_value=20)
    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos.baixar_logo", return_value=_png_bytes())
    def test_gera_pdf_duas_fotos(self, *_mocks):
        f1 = _foto(1, created=datetime(2025, 8, 27, 10, 0), consulta_inicio=datetime(2025, 8, 27, 9, 0), consulta_id=1)
        f2 = _foto(2, created=datetime(2025, 11, 21, 15, 0), consulta_inicio=datetime(2025, 11, 21, 14, 0), consulta_id=2)
        buf = gerar_pdf_comparacao_fotos(patient=_patient(), fotos=[f2, f1])
        self.assertTrue(buf.getvalue().startswith(b"%PDF-"))

    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos.finalize_pdf_com_timbrado", side_effect=lambda buf, *_a: buf)
    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos._resolver_cabecalho", return_value=("texto", None))
    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos._build_header_elements", return_value=[])
    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos.get_top_margin", return_value=20)
    @patch("clinica_beleza.prontuario_pdf.comparacao_fotos.baixar_logo", return_value=_png_bytes(200, 300))
    def test_tres_fotos_mesmo_e_outro_atendimento(self, *_mocks):
        """Duas do mesmo atendimento + uma posterior → Foto 1/2/3 (sem Intermediária falsa)."""
        base = datetime(2025, 8, 27, 10, 0)
        fotos = [
            _foto(1, created=base, consulta_inicio=base, consulta_id=10),
            _foto(2, created=base + timedelta(seconds=2), consulta_inicio=base, consulta_id=10),
            _foto(3, created=base + timedelta(days=86), consulta_inicio=datetime(2025, 11, 21, 10, 0), consulta_id=20),
        ]
        buf = gerar_pdf_comparacao_fotos(patient=_patient(), fotos=fotos, invertido=False)
        self.assertTrue(buf.getvalue().startswith(b"%PDF-"))
        self.assertFalse(momentos_cronologicos_distintos(fotos))

    def test_intervalo_prioriza_dia_da_consulta(self):
        antiga = _foto(
            1,
            created=datetime(2025, 8, 27, 23, 50),
            consulta_inicio=datetime(2025, 8, 27, 9, 0),
            consulta_id=1,
        )
        recente = _foto(
            2,
            created=datetime(2025, 11, 21, 0, 10),
            consulta_inicio=datetime(2025, 11, 21, 14, 0),
            consulta_id=2,
        )
        self.assertEqual(_dias_calendario(antiga, recente), 86)

    def test_legenda_usa_horario_do_atendimento(self):
        foto = _foto(
            1,
            created=datetime(2026, 8, 28, 9, 49),
            consulta_inicio=datetime(2026, 8, 27, 16, 3),
            consulta_id=10,
        )
        self.assertEqual(_datetime_legenda(foto), "27/08/2026 16:03")
