"""Snapshot do PDF de atendimento: notas + refs Memed sem embutir PDF assinado."""
from types import SimpleNamespace
from unittest import TestCase

from clinica_beleza.prontuario_pdf.elements import (
    _build_atendimento_elements,
    _build_atendimento_fotos_elements,
    _build_atendimento_fotos_ref_elements,
    _build_atendimento_memed_refs_elements,
    _build_consulta_meta_elements,
    _procedimentos_consulta,
)
from clinica_beleza.prontuario_pdf.styles import _get_styles


def _textos_flowables(els) -> str:
    partes: list[str] = []

    def _walk(items):
        for e in items or []:
            if hasattr(e, "text"):
                partes.append(str(e.text))
            inner = getattr(e, "_content", None)
            if inner:
                _walk(inner)

    _walk(els)
    return " ".join(partes)


class AtendimentoPdfSnapshotTests(TestCase):
    def setUp(self):
        self.styles = _get_styles()

    def test_notas_vazias_ainda_tem_titulo(self):
        consulta = SimpleNamespace(observacoes_gerais="", protocolo_notas="")
        els = _build_atendimento_elements(consulta, self.styles)
        textos = _textos_flowables(els)
        self.assertIn("Notas do atendimento", textos)
        self.assertIn("Nenhuma anotação", textos)

    def test_memed_refs_nao_incluem_aviso_de_assinatura_local(self):
        presc = SimpleNamespace(
            itens=[{"tipo": "medicamento", "nome": "Dipirona"}],
            resumo="- Dipirona 500mg",
            created_at=None,
        )
        els = _build_atendimento_memed_refs_elements([presc], self.styles)
        textos = _textos_flowables(els)
        self.assertIn("Documentos Memed", textos)
        self.assertIn("Receituário", textos)
        self.assertIn("Visualizar/Baixar", textos)
        self.assertNotIn("não foi assinado eletronicamente", textos.lower())

    def test_fotos_contagem(self):
        els = _build_atendimento_fotos_ref_elements(2, self.styles)
        textos = _textos_flowables(els)
        self.assertIn("2 fotografias", textos)

    def test_fotos_vazias_na_consulta(self):
        els = _build_atendimento_fotos_elements([], self.styles)
        textos = _textos_flowables(els)
        self.assertIn("Nenhuma fotografia vinculada", textos)

    def test_produtos_estoque_vazio_explica_evolucao(self):
        from clinica_beleza.prontuario_pdf.elements import _build_produtos_consulta_elements

        els = _build_produtos_consulta_elements([], self.styles)
        joined = _textos_flowables(els)
        self.assertIn("estoque", joined.lower())
        self.assertIn("evolução", joined.lower())

    def test_fotos_grid_tres_colunas_sem_keeptogether_infinito(self):
        """Três fotos → KeepTogether(título + Table 1×3); altura fixa (sem LayoutError)."""
        from reportlab.platypus import KeepTogether, Table

        fotos = [
            SimpleNamespace(url="", id=1),
            SimpleNamespace(url="", id=2),
            SimpleNamespace(url="", id=3),
        ]
        els = _build_atendimento_fotos_elements(fotos, self.styles)
        self.assertEqual(len(els), 1)
        self.assertIsInstance(els[0], KeepTogether)
        tabelas = [e for e in els[0]._content if isinstance(e, Table)]
        self.assertEqual(len(tabelas), 1)
        self.assertEqual(len(tabelas[0]._argW), 3)

    def test_fotos_grid_pagina_em_linhas(self):
        from reportlab.platypus import KeepTogether, Table

        from clinica_beleza.prontuario_pdf.elements import _TituloSeTopoPagina

        fotos = [SimpleNamespace(url="", id=i) for i in range(1, 5)]
        els = _build_atendimento_fotos_elements(
            fotos,
            self.styles,
            titulo="Atendimento #056 — Fotografias",
            titulo_continuacao="Atendimento #056 — Fotografias (continuação)",
        )
        # 1ª linha: KeepTogether(título + tabela); 2ª: KeepTogether(continuação + tabela)
        self.assertEqual(len(els), 2)
        self.assertTrue(all(isinstance(e, KeepTogether) for e in els))
        cont = [e for e in els[1]._content if isinstance(e, _TituloSeTopoPagina)]
        self.assertEqual(len(cont), 1)
        self.assertIn("continuação", cont[0]._para.text)
        tabelas = [e for e in els[1]._content if isinstance(e, Table)]
        self.assertEqual(len(tabelas), 1)

    def test_anamnese_consulta_sem_titulo_duplicado(self):
        """PDF da aba Anamnese do atendimento: meta já traz 'Anamnese'."""
        from io import BytesIO
        from unittest.mock import MagicMock, patch

        from clinica_beleza.prontuario_pdf.generators import gerar_pdf_consulta_secao

        anamnese = MagicMock()
        anamnese.queixa_principal = "Teste"
        anamnese.historico_medico = ""
        anamnese.medicamentos_uso = ""
        anamnese.alergias = ""
        anamnese.condicoes_clinicas = ""
        anamnese.tipo_pele = ""
        anamnese.pressao_arterial = ""
        anamnese.observacoes = ""
        anamnese.peso = None
        anamnese.altura = None
        anamnese.updated_at = None

        consulta = SimpleNamespace(
            pk=550,
            loja_id=6,
            patient_id=2242,
            patient=SimpleNamespace(
                nome="BIANCA DE SOUZA PINA",
                cpf="",
                data_nascimento=None,
                sexo="",
                telefone="",
                endereco="",
                cidade="",
                estado="",
            ),
            professional=None,
            procedure=None,
            appointment=None,
            data_inicio=None,
            numero=550,
            numero_display="550",
            status="COMPLETED",
            get_status_display=lambda: "Concluída",
            protocol=None,
        )

        with (
            patch(
                "clinica_beleza.prontuario_pdf.generators.PatientAnamnese.objects.filter",
            ) as mock_filter,
            patch(
                "clinica_beleza.prontuario_pdf.generators._build_pdf",
                return_value=BytesIO(b"%PDF-test"),
            ),
            patch(
                "clinica_beleza.prontuario_pdf.generators._build_anamnese_elements",
            ) as mock_anamnese,
        ):
            mock_filter.return_value.order_by.return_value = [anamnese]
            mock_anamnese.return_value = []
            gerar_pdf_consulta_secao(consulta, "anamnese")
            mock_anamnese.assert_called_once()
            self.assertFalse(mock_anamnese.call_args.kwargs.get("include_title", True))

    def test_nome_arquivo_atendimento_e_comparacao(self):
        from datetime import datetime

        from clinica_beleza.prontuario_pdf.generators import (
            nome_arquivo_pdf_comparacao_fotos,
            nome_arquivo_pdf_consulta_secao,
        )

        consulta = SimpleNamespace(
            patient=SimpleNamespace(nome="Luiz Henrique Felix"),
            numero_display="056",
            numero=56,
            data_inicio=datetime(2026, 8, 27, 14, 0, 0),
            appointment=None,
        )
        self.assertEqual(
            nome_arquivo_pdf_consulta_secao(consulta, "atendimento"),
            "Atendimento_056_LUIZ_HENRIQUE_FELIX_2026-08-27.pdf",
        )
        self.assertEqual(
            nome_arquivo_pdf_comparacao_fotos("Luiz Henrique Felix"),
            "Comparacao_Fotos_LUIZ_HENRIQUE_FELIX.pdf",
        )

    def test_sugestao_exame_mantem_indicador_junto(self):
        from clinica_beleza.prontuario_pdf.elements import _blocos_sugestao_exame

        texto = (
            "Prefácio geral\n"
            "- CHCM (acima): 34.9 g/dL\n"
            "Sintomas possíveis: artefato\n"
            "Recomendações: repetir\n"
            "- HDL (abaixo): 34.0 mg/dL\n"
            "Sintomas possíveis: risco\n"
            "Recomendações: exercício\n"
        )
        blocos = _blocos_sugestao_exame(texto)
        self.assertGreaterEqual(len(blocos), 3)
        self.assertIn("Prefácio", blocos[0])
        self.assertIn("CHCM", blocos[1])
        self.assertIn("Sintomas possíveis", blocos[1])
        self.assertIn("Recomendações", blocos[1])
        self.assertIn("HDL", blocos[2])

    def test_continuacao_abaixo_do_timbrado(self):
        """Identificação nas páginas seguintes usa o top_margin (abaixo do logo)."""
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import cm, mm

        from clinica_beleza.prontuario_pdf.constants import MARGIN
        from clinica_beleza.prontuario_pdf.generators import make_numbered_canvas

        top = 3.2 * cm
        Canvas = make_numbered_canvas("LUIZ HENRIQUE FELIX", "502", top_margin=top)
        c = Canvas("/tmp/lwk-test-continuacao.pdf", pagesize=A4)
        self.assertAlmostEqual(c.top_margin, float(top))
        y_esperado = A4[1] - float(top) + 3.5 * mm
        # Longe do topo absoluto (onde a logo fica) e perto da área útil.
        self.assertLess(y_esperado, A4[1] - 12 * mm)
        self.assertGreater(y_esperado, A4[1] - float(top) - 2 * mm)
        self.assertNotEqual(float(top), float(MARGIN))

    def test_meta_usa_numero_publico_e_procedimentos(self):
        proc_a = SimpleNamespace(nome="Botox")
        proc_b = SimpleNamespace(nome="Peeling")
        ap_a = SimpleNamespace(procedure=proc_a)
        ap_b = SimpleNamespace(procedure=proc_b)
        appointment = SimpleNamespace(
            appointment_procedures=SimpleNamespace(
                select_related=lambda *_a, **_k: SimpleNamespace(
                    order_by=lambda *_a, **_k: [ap_a, ap_b],
                ),
            ),
        )
        consulta = SimpleNamespace(
            patient=SimpleNamespace(nome="Ana", cpf="", data_nascimento=None, sexo="", telefone="", endereco="", cidade="", estado=""),
            professional=None,
            procedure=proc_a,
            appointment=appointment,
            data_inicio=None,
            numero=126,
            numero_display="126",
            status="COMPLETED",
            get_status_display=lambda: "Concluída",
            protocol=None,
            id=188,
        )
        self.assertEqual(_procedimentos_consulta(consulta), ["Botox", "Peeling"])
        els = _build_consulta_meta_elements(consulta, "Atendimento", self.styles)
        textos = " ".join(getattr(e, "text", "") for e in els if hasattr(e, "text"))
        self.assertIn("Atendimento:</b> #126", textos)
        self.assertIn("Procedimentos:", textos)
        self.assertIn("Botox", textos)
        self.assertIn("Peeling", textos)
        self.assertNotIn("Consulta:</b> #188", textos)
