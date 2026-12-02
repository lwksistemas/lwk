"""Biblioteca de termos: arquivar com revisão, exclusão segura e duplicar."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from clinica_beleza import termos_consentimento_service as ts


class ArquivarExcluirDuplicarTests(SimpleTestCase):
    def test_arquivar_exige_revisao_quando_ha_vinculos(self):
        tpl = SimpleNamespace(id=1, is_active=True)
        procs = [SimpleNamespace(id=9, nome="Botox", is_active=True)]
        with patch.object(ts, "procedimentos_vinculados_do_template", return_value=procs):
            with self.assertRaises(ts.TermoComVinculosPendentesError) as ctx:
                ts.arquivar_termo_template(tpl)
            self.assertEqual(ctx.exception.procedimentos[0]["id"], 9)
            self.assertTrue(tpl.is_active)

    def test_arquivar_desvincula_quando_confirmado(self):
        tpl = SimpleNamespace(id=1, is_active=True, save=MagicMock())
        procs = [SimpleNamespace(id=9, nome="Botox", is_active=True)]
        with (
            patch.object(ts, "procedimentos_vinculados_do_template", return_value=procs),
            patch.object(ts, "vincular_procedimentos_ao_termo") as vinc,
        ):
            ts.arquivar_termo_template(
                tpl, confirmar_revisao_vinculos=True, desvincular=True,
            )
        vinc.assert_called_once_with(tpl, [])
        self.assertFalse(tpl.is_active)
        tpl.save.assert_called_once()

    def test_excluir_bloqueado_com_documentos(self):
        tpl = SimpleNamespace(id=2)
        with patch.object(ts, "template_tem_documentos_atendimento", return_value=True):
            with self.assertRaises(ts.TermoComDocumentosError):
                ts.excluir_termo_template_definitivo(tpl)

    def test_duplicar_nao_copia_vinculos(self):
        tpl = SimpleNamespace(
            loja_id=3,
            nome="Termo X",
            tipo="simples",
            introducao="Intro",
            conteudo="Corpo",
            secoes=[],
            obrigatorio=True,
            exige_assinatura_paciente=True,
            exige_assinatura_profissional=False,
            momento_bloqueio="realizar_procedimento",
        )
        criado = SimpleNamespace(id=99, nome="Termo X (cópia)")
        ctx = MagicMock()
        ctx.__enter__ = MagicMock(return_value=None)
        ctx.__exit__ = MagicMock(return_value=False)
        with (
            patch("clinica_beleza.estoque_service.tenant_atomic", return_value=ctx),
            patch.object(ts.TermoConsentimentoTemplate.objects, "create", return_value=criado) as create,
            patch.object(ts, "criar_versao_template") as criar_ver,
        ):
            novo = ts.duplicar_termo_template(tpl, created_by_id=7)
        self.assertIs(novo, criado)
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["nome"], "Termo X (cópia)")
        self.assertEqual(kwargs["conteudo"], "Corpo")
        self.assertTrue(kwargs["obrigatorio"])
        self.assertNotIn("procedimento_ids", kwargs)
        criar_ver.assert_called_once()
