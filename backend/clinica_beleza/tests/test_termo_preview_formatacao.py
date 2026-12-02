"""Preview fictício e formatação leve no PDF do termo."""
from django.test import SimpleTestCase

from clinica_beleza.termo_consentimento_pdf import _pdf_linha_conteudo, _pdf_multiline


class TermoPdfFormatacaoTests(SimpleTestCase):
    def test_texto_legado_sem_marcadores_permanece_escapado(self):
        self.assertEqual(_pdf_linha_conteudo("A < B & C"), "A &lt; B &amp; C")

    def test_negrito_italico_apos_escape(self):
        self.assertIn("<b>importante</b>", _pdf_linha_conteudo("texto **importante** aqui"))
        self.assertIn("<i>aviso</i>", _pdf_linha_conteudo("leia *aviso* agora"))

    def test_titulo_e_lista(self):
        self.assertTrue(_pdf_linha_conteudo("## Riscos").startswith("<b>"))
        self.assertTrue(_pdf_linha_conteudo("- Item um").startswith("• "))

    def test_multiline_preserva_quebras(self):
        out = _pdf_multiline("Linha 1\n## Título\n- a")
        self.assertIn("<br/>", out)
        self.assertIn("• ", out)


class TermoPreviewMontagemTests(SimpleTestCase):
    def test_montar_preview_com_dados_ficticios(self):
        from clinica_beleza.termo_consentimento_preview import montar_termo_preview

        termo, procs = montar_termo_preview(
            loja_id=1,
            payload={
                "nome": "Termo teste",
                "tipo": "simples",
                "conteudo": "Eu, {paciente_nome}, autorizo {procedimentos}.",
                "procedimento_nomes": ["Botox", "Peeling"],
            },
        )
        self.assertEqual(termo.consulta.patient.nome, "Paciente Exemplo da Silva")
        self.assertEqual(len(procs), 2)
        self.assertIn("Botox", termo.procedure.nome)
