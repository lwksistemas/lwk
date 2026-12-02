"""Helpers de termo pendente (finalizar não bloqueia mais por assinatura)."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from clinica_beleza.consentimento_service import (
    listar_termos_obrigatorios_pendentes,
    mensagem_bloqueio_termos_pendentes,
)
from clinica_beleza.prontuario_pdf.elements import _assinatura_termo_por_tipo


class TermoFinalizacaoBloqueioTests(TestCase):
    def test_mensagem_lista_pendentes(self):
        msg = mensagem_bloqueio_termos_pendentes(
            [
                {
                    "procedure_nome": "TIRZEPATIDA 2,5 MG",
                    "status": "aguardando_profissional",
                    "status_display": "Aguardando profissional",
                }
            ]
        )
        self.assertIn("TIRZEPATIDA", msg)
        self.assertIn("Aguardando profissional", msg)
        self.assertIn("Termos de consentimento", msg)

    @patch("clinica_beleza.consentimento_service.garantir_termos_procedimento")
    @patch("clinica_beleza.consentimento_service.consulta_exige_termo_consentimento", return_value=True)
    def test_lista_somente_nao_concluidos(self, _exige, mock_garantir):
        mock_garantir.return_value = [
            SimpleNamespace(
                id=1,
                procedure_id=10,
                procedure=SimpleNamespace(nome="Proc A"),
                status_assinatura_termo="concluido",
            ),
            SimpleNamespace(
                id=2,
                procedure_id=11,
                procedure=SimpleNamespace(nome="Proc B"),
                status_assinatura_termo="aguardando_paciente",
            ),
        ]
        pend = listar_termos_obrigatorios_pendentes(SimpleNamespace())
        self.assertEqual(len(pend), 1)
        self.assertEqual(pend[0]["procedure_nome"], "Proc B")

    def test_assinatura_paciente_e_profissional_separadas(self):
        from datetime import datetime, timezone as dt_tz

        quando = datetime(2026, 8, 27, 19, 6, tzinfo=dt_tz.utc)

        def _filter(**kw):
            tipo = kw.get("tipo")
            if tipo == "paciente":
                rows = [SimpleNamespace(assinado=True, assinado_em=quando)]
            else:
                rows = [SimpleNamespace(assinado=False, assinado_em=None)]
            return SimpleNamespace(order_by=lambda *_a: rows)

        termo = SimpleNamespace(assinaturas=SimpleNamespace(filter=_filter))
        sit_p, data_p = _assinatura_termo_por_tipo(termo, "paciente")
        sit_f, data_f = _assinatura_termo_por_tipo(termo, "profissional")
        self.assertEqual(sit_p, "Assinada")
        self.assertTrue(data_p)
        self.assertEqual(sit_f, "Pendente")
        self.assertEqual(data_f, "")
