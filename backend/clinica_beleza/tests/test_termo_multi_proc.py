"""Fase B dos termos: vários procedimentos por template, obrigatoriedade e bloqueio."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from clinica_beleza.consentimento_service import (
    agrupar_procedimentos_por_template,
    listar_termos_obrigatorios_pendentes,
    nomes_procedimentos_juntos,
    termo_e_obrigatorio,
)
from clinica_beleza.termos_consentimento_service import (
    ProcedimentoJaTemTermo,
    vincular_procedimento_ao_termo,
    vincular_procedimentos_ao_termo,
)


def _proc(pid, nome="Proc", template_id=None, template=None, ativo=False, legado=""):
    return SimpleNamespace(
        id=pid,
        nome=nome,
        termo_template_id=template_id,
        termo_template=template,
        termo_consentimento_ativo=ativo,
        termo_consentimento=legado,
        save=MagicMock(),
    )


def _fake_manager(todos):
    """Imita Procedure.objects.filter(termo_template_id=...) e filter(pk__in=..., is_active=True)."""
    mgr = MagicMock()

    def _filter(**kw):
        if "termo_template_id" in kw:
            return [p for p in todos if p.termo_template_id == kw["termo_template_id"]]
        if "pk__in" in kw:
            return [p for p in todos if p.id in kw["pk__in"]]
        return []

    mgr.filter.side_effect = _filter
    return mgr


class VincularProcedimentosTests(SimpleTestCase):
    def setUp(self):
        self.tpl = SimpleNamespace(id=7)

    def _vincular(self, todos, ids):
        from clinica_beleza.models import Procedure

        with patch.object(Procedure, "objects", _fake_manager(todos)):
            vincular_procedimentos_ao_termo(self.tpl, ids)

    def test_dois_procedimentos_no_mesmo_template(self):
        a, b = _proc(1, "A"), _proc(2, "B")
        self._vincular([a, b], [1, 2])
        for proc in (a, b):
            self.assertEqual(proc.termo_template, self.tpl)
            self.assertTrue(proc.termo_consentimento_ativo)
            proc.save.assert_called_once()

    def test_procedimento_com_outro_template_levanta(self):
        a = _proc(1, "A")
        b = _proc(2, "B", template_id=99, ativo=True)
        with self.assertRaises(ProcedimentoJaTemTermo):
            self._vincular([a, b], [1, 2])
        a.save.assert_not_called()

    def test_remove_quem_saiu_da_lista(self):
        a = _proc(1, "A", template_id=7, template=self.tpl, ativo=True)
        b = _proc(2, "B", template_id=7, template=self.tpl, ativo=True)
        self._vincular([a, b], [1])
        self.assertIsNone(b.termo_template)
        self.assertFalse(b.termo_consentimento_ativo)
        self.assertEqual(a.termo_template, self.tpl)

    def test_lista_vazia_ou_none_desvincula_todos(self):
        for ids in (None, []):
            a = _proc(1, "A", template_id=7, template=self.tpl, ativo=True)
            b = _proc(2, "B", template_id=7, template=self.tpl, ativo=True)
            self._vincular([a, b], ids)
            self.assertIsNone(a.termo_template)
            self.assertIsNone(b.termo_template)

    def test_wrapper_compatibilidade(self):
        a = _proc(1, "A")
        from clinica_beleza.models import Procedure

        with patch.object(Procedure, "objects", _fake_manager([a])):
            vincular_procedimento_ao_termo(self.tpl, 1)
        self.assertEqual(a.termo_template, self.tpl)


class AgrupamentoTests(SimpleTestCase):
    def test_mesmo_template_vira_um_grupo(self):
        tpl = SimpleNamespace(id=5, is_active=True)
        a = _proc(1, "Botox", template_id=5, template=tpl, ativo=True)
        b = _proc(2, "Preenchimento", template_id=5, template=tpl, ativo=True)
        grupos = agrupar_procedimentos_por_template([a, b])
        self.assertEqual(len(grupos), 1)
        self.assertIs(grupos[0][0], tpl)
        self.assertEqual([p.id for p in grupos[0][1]], [1, 2])

    def test_texto_legado_fica_sozinho(self):
        a = _proc(1, "A", ativo=True, legado="texto a")
        b = _proc(2, "B", ativo=True, legado="texto b")
        grupos = agrupar_procedimentos_por_template([a, b])
        self.assertEqual(len(grupos), 2)
        self.assertTrue(all(g[0] is None and len(g[1]) == 1 for g in grupos))

    def test_template_inativo_vira_legado(self):
        tpl = SimpleNamespace(id=5, is_active=False)
        a = _proc(1, "A", template_id=5, template=tpl, ativo=True, legado="x")
        b = _proc(2, "B", template_id=5, template=tpl, ativo=True, legado="y")
        self.assertEqual(len(agrupar_procedimentos_por_template([a, b])), 2)

    def test_templates_diferentes_grupos_diferentes(self):
        t1 = SimpleNamespace(id=1, is_active=True)
        t2 = SimpleNamespace(id=2, is_active=True)
        grupos = agrupar_procedimentos_por_template([
            _proc(1, template_id=1, template=t1),
            _proc(2, template_id=2, template=t2),
            _proc(3, template_id=1, template=t1),
        ])
        self.assertEqual([[p.id for p in g[1]] for g in grupos], [[1, 3], [2]])

    def test_placeholder_procedimentos_junta_nomes(self):
        procs = [SimpleNamespace(nome="BOTOX"), SimpleNamespace(nome="FIO"), SimpleNamespace(nome="PEELING")]
        texto = nomes_procedimentos_juntos(procs)
        self.assertIn("Botox", texto)
        self.assertIn("Peeling", texto)
        self.assertIn(" e ", texto)
        self.assertEqual(nomes_procedimentos_juntos([SimpleNamespace(nome="BOTOX")]), "Botox")


class PendentesObrigatorioTests(SimpleTestCase):
    def _termo(self, tid, doc_id, obrigatorio, status="rascunho", nome="P"):
        doc = SimpleNamespace(id=doc_id, template=SimpleNamespace(obrigatorio=obrigatorio))
        return SimpleNamespace(
            id=tid,
            documento=doc,
            documento_id=doc_id,
            procedure_id=tid,
            procedure=SimpleNamespace(nome=nome),
            status_assinatura_termo=status,
        )

    @patch("clinica_beleza.consentimento_service.garantir_termos_procedimento")
    @patch("clinica_beleza.consentimento_service.consulta_exige_termo_consentimento", return_value=True)
    def test_nao_obrigatorio_fora_da_lista(self, _exige, mock_garantir):
        mock_garantir.return_value = [
            self._termo(1, 10, obrigatorio=False, nome="Opcional"),
            self._termo(2, 11, obrigatorio=True, nome="Obrigatorio"),
        ]
        pend = listar_termos_obrigatorios_pendentes(SimpleNamespace())
        self.assertEqual([p["procedure_nome"] for p in pend], ["Obrigatorio"])

    @patch("clinica_beleza.consentimento_service.garantir_termos_procedimento")
    @patch("clinica_beleza.consentimento_service.consulta_exige_termo_consentimento", return_value=True)
    def test_documento_multi_proc_aparece_uma_vez(self, _exige, mock_garantir):
        mock_garantir.return_value = [
            self._termo(1, 10, obrigatorio=True, nome="A"),
            self._termo(2, 10, obrigatorio=True, nome="B"),
        ]
        pend = listar_termos_obrigatorios_pendentes(SimpleNamespace())
        self.assertEqual(len(pend), 1)
        self.assertEqual(pend[0]["procedure_nome"], "A, B")

    @patch("clinica_beleza.consentimento_service.garantir_termos_procedimento")
    @patch("clinica_beleza.consentimento_service.consulta_exige_termo_consentimento", return_value=True)
    def test_concluido_nao_pendente(self, _exige, mock_garantir):
        mock_garantir.return_value = [self._termo(1, 10, obrigatorio=True, status="concluido")]
        self.assertEqual(listar_termos_obrigatorios_pendentes(SimpleNamespace()), [])

    def test_legado_sem_template_e_obrigatorio(self):
        termo = SimpleNamespace(
            documento=None, procedure=SimpleNamespace(nome="X", termo_template_id=None),
        )
        self.assertTrue(termo_e_obrigatorio(termo))

    def test_documento_sem_template_e_obrigatorio(self):
        termo = SimpleNamespace(documento=SimpleNamespace(template=None))
        self.assertTrue(termo_e_obrigatorio(termo))
