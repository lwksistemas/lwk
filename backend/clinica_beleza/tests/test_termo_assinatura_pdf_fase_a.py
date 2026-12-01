"""Fase A — PDF do termo: assinatura eletrônica, situação real e nome de arquivo."""
from types import SimpleNamespace
from unittest import TestCase

from clinica_beleza.consentimento_service import formatar_rotulo_resposta_tcle
from clinica_beleza.termo_consentimento_pdf import (
    ROTULO_ASSINADO_ELETRONICAMENTE,
    _texto_rodape_assinaturas,
    content_disposition_termo,
    nome_arquivo_pdf_termo,
)


class TermoAssinaturaRodapeTest(TestCase):
    def test_bilateral_nao_declara_validade_juridica(self):
        texto = _texto_rodape_assinaturas(object(), object())
        self.assertIn("eletronicamente", texto.lower())
        self.assertNotIn("validade jurídica", texto.lower())
        self.assertNotIn("digitais", texto.lower())

    def test_parcial_nao_afirma_ambas_as_partes(self):
        texto = _texto_rodape_assinaturas(object(), None)
        self.assertIn("incompletas", texto.lower())
        self.assertIn("pendente", texto.lower())
        self.assertNotIn("ambas as partes", texto.lower())

    def test_sem_assinatura(self):
        texto = _texto_rodape_assinaturas(None, None)
        self.assertIn("nenhuma assinatura eletrônica", texto.lower())

    def test_rotulo_assinado_eletronico(self):
        self.assertEqual(ROTULO_ASSINADO_ELETRONICAMENTE, "Assinado eletronicamente")
        self.assertNotIn("digital", ROTULO_ASSINADO_ELETRONICAMENTE.lower())

    def test_resposta_nao_com_acento(self):
        self.assertEqual(formatar_rotulo_resposta_tcle("nao"), "NÃO")
        self.assertEqual(formatar_rotulo_resposta_tcle("NAO"), "NÃO")
        self.assertEqual(formatar_rotulo_resposta_tcle("sim"), "SIM")


class TermoNomeArquivoTest(TestCase):
    def test_padrao_termo_numero_proc_paciente(self):
        consulta = SimpleNamespace(
            id=560,
            numero=560,
            numero_display="560",
            patient=SimpleNamespace(nome="Luiz Henrique Felix"),
        )
        procedure = SimpleNamespace(nome="Botox Full Face")
        termo = SimpleNamespace(consulta=consulta, procedure=procedure)
        nome = nome_arquivo_pdf_termo(termo)
        self.assertEqual(nome, "Termo_560_BOTOX_FULL_FACE_LUIZ_HENRIQUE_FELIX.pdf")
        self.assertNotRegex(nome, r"[0-9a-f]{8}-[0-9a-f]{4}-")

    def test_content_disposition_com_filename_star(self):
        header = content_disposition_termo(
            "Termo_560_BOTOX_FULL_FACE_LUIZ_HENRIQUE_FELIX.pdf",
            disposition="attachment",
        )
        self.assertIn("attachment;", header)
        self.assertIn('filename="Termo_560_BOTOX_FULL_FACE_LUIZ_HENRIQUE_FELIX.pdf"', header)
        self.assertIn("filename*=UTF-8''", header)
