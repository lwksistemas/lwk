"""CPF vazio no texto do termo — só limpeza de exibição, sem inventar dados."""
from unittest import TestCase

from clinica_beleza.consentimento_service import (
    limpar_conteudo_termo_exibicao,
    sanitizar_cpf_vazio_no_texto_termo,
)


class TermoCpfVazioExibicaoTest(TestCase):
    def test_remove_portador_cpf_vazio(self):
        bruto = (
            "Eu, Jackeline Araújo de Souza Almeida, portador(a) do CPF , declaro ter sido "
            "informado(a) pela profissional Nayara."
        )
        limpo = sanitizar_cpf_vazio_no_texto_termo(bruto)
        self.assertNotIn("portador(a) do CPF", limpo)
        self.assertNotIn("CPF ,", limpo)
        self.assertIn("Jackeline Araújo de Souza Almeida", limpo)
        self.assertIn("declaro ter sido", limpo.casefold())

    def test_preserva_cpf_preenchido(self):
        bruto = "Eu, Ana, portador(a) do CPF 222.392.558-89, declaro."
        limpo = sanitizar_cpf_vazio_no_texto_termo(bruto)
        self.assertIn("222.392.558-89", limpo)
        self.assertIn("portador(a) do CPF", limpo)

    def test_limpar_conteudo_aplica_sanitizacao(self):
        bruto = "Eu, Camelia Miranda, portador(a) do CPF , formalizo o consentimento."
        limpo = limpar_conteudo_termo_exibicao(bruto)
        self.assertNotIn("CPF ,", limpo)
        self.assertIn("Camelia Miranda", limpo)
