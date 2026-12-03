"""Templates clínicos: placeholders novos, preview, duplicar, residuais e filtros."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from clinica_beleza.documento_service import (
    contexto_preview_ficticio,
    criar_documento,
    duplicar_template,
    placeholders_residuais,
    render_template,
    template_em_uso,
)
from clinica_beleza.views_documentos import _filtrar_templates, _resumo_templates


class PlaceholdersNovosTest(TestCase):
    def _ctx(self, **overrides):
        patient = MagicMock(nome="Ana", cpf="111", data_nascimento="01/01/1990")
        professional = MagicMock(
            nome="Dr. B",
            registro_profissional="99",
            conselho="CRM",
            formatar_conselho=MagicMock(return_value="CRM"),
        )
        consulta = MagicMock()
        consulta.procedure = MagicMock(nome="Laser")
        consulta.data_inicio = datetime(2025, 7, 10, 14, 30, 0)
        consulta.appointment_date = consulta.data_inicio
        consulta.loja_id = 1
        loja = SimpleNamespace(
            nome="Clínica Exemplo",
            logradouro="Rua A",
            numero="10",
            bairro="Centro",
            cidade="BH",
            uf="MG",
            telefone_contato="31999999999",
        )
        ctx = {
            "patient": patient,
            "professional": professional,
            "consulta": consulta,
            "loja": loja,
            "now": datetime(2025, 7, 10, 14, 30, 0),
        }
        ctx.update(overrides)
        return ctx

    def test_clinica_e_consulta_datetime(self):
        ctx = self._ctx()
        with patch(
            "clinica_beleza.documento_service._telefone_loja",
            return_value="31999999999",
        ), patch(
            "clinica_beleza.documento_service._endereco_loja",
            return_value="Rua A, 10",
        ):
            texto = render_template(
                "{{clinica_nome}} | {{clinica_endereco}} | {{clinica_telefone}} | "
                "{{consulta_data}} | {{consulta_hora}}",
                ctx,
            )
        self.assertIn("Clínica Exemplo", texto)
        self.assertIn("Rua A, 10", texto)
        self.assertIn("31999999999", texto)
        self.assertIn("10/07/2025", texto)
        self.assertIn("14:30", texto)

    def test_preview_ficticio_rotula_exemplo(self):
        ctx = contexto_preview_ficticio()
        rendered = render_template("Paciente {{paciente_nome}}", ctx)
        self.assertIn("[Exemplo]", rendered)

    def test_residuais_detecta_tokens(self):
        from clinica_beleza.documento_service import placeholders_invalidos

        # Na emissão, qualquer {{...}} remanescente bloqueia.
        self.assertEqual(
            placeholders_residuais("Oi {{paciente_nome}} e {{foo_bar}}"),
            ["{{foo_bar}}", "{{paciente_nome}}"],
        )
        self.assertEqual(placeholders_residuais("sem tokens"), [])
        # No cadastro, só desconhecidos/malformados geram aviso.
        self.assertEqual(
            placeholders_invalidos("Oi {{paciente_nome}} e {{foo_bar}}"),
            ["{{foo_bar}}"],
        )
        self.assertEqual(placeholders_invalidos("{{paciente_nome}}"), [])

    def test_detecta_placeholder_malformado_conselho(self):
        """Modelos antigos com `{profissional_conselho}}` devem gerar aviso."""
        from clinica_beleza.documento_service import placeholders_invalidos

        texto = (
            "{{profissional_nome}} {profissional_conselho}} "
            "texto.{{data_atual}}"
        )
        self.assertEqual(placeholders_invalidos(texto), ["{profissional_conselho}}"])
        rendered = render_template(texto, self._ctx())
        self.assertNotIn("{{profissional_nome}}", rendered)
        self.assertNotIn("{{data_atual}}", rendered)
        self.assertIn("{profissional_conselho}}", rendered)
        self.assertEqual(placeholders_residuais(rendered), ["{profissional_conselho}}"])


class CriarDocumentoResiduaisTest(TestCase):
    def test_rejeita_placeholder_residual(self):
        consulta = MagicMock(status="IN_PROGRESS", patient=MagicMock(), loja_id=1)
        with self.assertRaises(ValueError) as cm:
            criar_documento(
                consulta=consulta,
                professional=MagicMock(),
                tipo="receituario",
                conteudo="Receita para {{paciente_nome}}",
            )
        self.assertIn("campos não preenchidos", str(cm.exception))


class DuplicarEEmUsoTest(SimpleTestCase):
    @patch("tenants.middleware.get_current_tenant_db", return_value="default")
    @patch("clinica_beleza.documento_service.DocumentTemplate.objects")
    def test_duplicar_sufixo_e_ativo(self, mock_objects, _db):
        tpl = SimpleNamespace(
            professional_id=3,
            nome="Receita padrão",
            tipo="receituario",
            descricao="desc",
            conteudo="texto",
            loja_id=9,
        )
        criado = MagicMock()
        mock_objects.create.return_value = criado
        result = duplicar_template(tpl)
        self.assertIs(result, criado)
        kwargs = mock_objects.create.call_args.kwargs
        self.assertEqual(kwargs["nome"], "Receita padrão (cópia)")
        self.assertTrue(kwargs["is_active"])
        self.assertEqual(kwargs["descricao"], "desc")
        self.assertEqual(kwargs["conteudo"], "texto")

    @patch("clinica_beleza.documento_service.DocumentoClinico.objects")
    def test_template_em_uso(self, mock_docs):
        mock_docs.filter.return_value.exists.return_value = True
        self.assertTrue(template_em_uso(SimpleNamespace(id=5)))
        mock_docs.filter.assert_called_once_with(template_id=5)


class FiltrarTemplatesViewHelpersTest(SimpleTestCase):
    def test_situacao_default_ativos(self):
        request = SimpleNamespace(query_params={})
        qs = MagicMock()
        qs.filter.return_value = qs
        _filtrar_templates(qs, request)
        qs.filter.assert_called_with(is_active=True)

    def test_situacao_inativos_e_busca(self):
        request = SimpleNamespace(
            query_params={"situacao": "inativos", "q": "laser", "tipo": "atestado"},
        )
        qs = MagicMock()
        qs.filter.return_value = qs
        _filtrar_templates(qs, request)
        self.assertEqual(qs.filter.call_count, 3)

    @patch("clinica_beleza.views_documentos.DocumentTemplate.objects")
    def test_resumo_agrega(self, mock_objects):
        qs = MagicMock()
        mock_objects.filter.return_value = qs
        qs.aggregate.return_value = {
            "total": 10,
            "ativos": 8,
            "inativos": 2,
            "receituario": 4,
            "pedido_exame": 3,
            "atestado": 2,
            "documento_personalizado": 1,
        }
        self.assertEqual(
            _resumo_templates(SimpleNamespace(id=1)),
            {
                "total": 10,
                "ativos": 8,
                "inativos": 2,
                "receituario": 4,
                "pedido_exame": 3,
                "atestado": 2,
                "documento_personalizado": 1,
            },
        )


class RenderTimezoneAwareConsultaTest(TestCase):
    def test_consulta_data_hora_com_timezone(self):
        dt = timezone.make_aware(datetime(2025, 8, 1, 9, 5, 0))
        consulta = MagicMock(data_inicio=dt, appointment_date=None, procedure=None, loja_id=None)
        ctx = {
            "patient": MagicMock(nome="X", cpf="", data_nascimento=""),
            "professional": MagicMock(
                nome="Y",
                registro_profissional="",
                conselho="",
                formatar_conselho=MagicMock(return_value=""),
            ),
            "consulta": consulta,
            "now": dt,
        }
        result = render_template("{{consulta_data}} {{consulta_hora}}", ctx)
        self.assertRegex(result, r"\d{2}/\d{2}/\d{4} \d{2}:\d{2}")
