"""Fase D dos termos: versionamento do template e composição da sessão (protocolo)."""
import importlib
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from clinica_beleza import consentimento_service as cs
from clinica_beleza import termos_consentimento_service as ts
from clinica_beleza.models import TermoConsentimentoTemplateVersion


class _VersaoQS(list):
    def order_by(self, *_a):
        return _VersaoQS(sorted(self, key=lambda v: -v.versao))

    def first(self):
        return self[0] if self else None


class _FakeVersionManager:
    """Banco em memória só para TermoConsentimentoTemplateVersion."""

    def __init__(self):
        self.rows = []

    def filter(self, template_id=None, **_kw):
        return _VersaoQS(r for r in self.rows if r.template_id == template_id)

    def create(self, **kw):
        template = kw.pop("template")
        row = SimpleNamespace(template=template, template_id=template.pk, pk=len(self.rows) + 1, **kw)
        row.is_interativo = row.tipo == "interativo"
        self.rows.append(row)
        return row


def _template(**over):
    base = dict(
        pk=3,
        id=3,
        loja_id=9,
        nome="Termo Botox",
        tipo="simples",
        introducao="",
        conteudo="Texto v1 de {paciente_nome}.",
        secoes=[],
        obrigatorio=True,
        exige_assinatura_paciente=True,
        exige_assinatura_profissional=True,
        momento_bloqueio="nenhum",
        is_interativo=False,
    )
    base.update(over)
    return SimpleNamespace(**base)


class _VersaoTestBase(SimpleTestCase):
    def setUp(self):
        self.mgr = _FakeVersionManager()
        patch.object(TermoConsentimentoTemplateVersion, "objects", self.mgr).start()
        patch("django.db.transaction.atomic", return_value=nullcontext()).start()
        self.addCleanup(patch.stopall)


class VersionamentoTemplateTests(_VersaoTestBase):
    def test_primeira_gravacao_cria_v1(self):
        tpl = _template()
        v1 = ts.criar_versao_template(tpl, created_by_id=4)
        self.assertEqual(v1.versao, 1)
        self.assertEqual(v1.created_by_id, 4)
        self.assertEqual(v1.conteudo, "Texto v1 de {paciente_nome}.")
        self.assertEqual(v1.loja_id, 9)

    def test_editar_template_cria_v2_e_preserva_v1(self):
        tpl = _template()
        v1 = ts.criar_versao_template(tpl)
        tpl.conteudo = "Texto v2 totalmente novo."
        tpl.obrigatorio = False
        v2 = ts.criar_versao_template(tpl, created_by_id=5)

        self.assertEqual(v2.versao, 2)
        self.assertEqual(v2.conteudo, "Texto v2 totalmente novo.")
        self.assertFalse(v2.obrigatorio)
        # v1 continua exatamente como foi gravada.
        self.assertEqual(v1.versao, 1)
        self.assertEqual(v1.conteudo, "Texto v1 de {paciente_nome}.")
        self.assertTrue(v1.obrigatorio)
        self.assertEqual([r.versao for r in self.mgr.rows], [1, 2])

    def test_sem_mudanca_nao_cria_versao(self):
        tpl = _template()
        v1 = ts.criar_versao_template(tpl)
        again = ts.criar_versao_template(tpl)
        self.assertIs(again, v1)
        self.assertEqual(len(self.mgr.rows), 1)

    def test_descricao_alteracao_versao_inicial_e_diff(self):
        tpl = _template()
        v1 = ts.criar_versao_template(tpl)
        self.assertEqual(ts.descrever_alteracao_versao(None, v1), "Versão inicial")
        tpl.conteudo = "Novo texto"
        tpl.obrigatorio = False
        v2 = ts.criar_versao_template(tpl)
        desc = ts.descrever_alteracao_versao(v1, v2)
        self.assertIn("conteúdo", desc)
        self.assertIn("obrigatoriedade", desc)

    def test_forcar_cria_nova_mesmo_sem_mudanca(self):
        tpl = _template()
        ts.criar_versao_template(tpl)
        v2 = ts.criar_versao_template(tpl, forcar=True)
        self.assertEqual(v2.versao, 2)

    def test_secoes_do_snapshot_sao_copia(self):
        tpl = _template(tipo="interativo", secoes=[{"id": "a", "texto": "x"}])
        v1 = ts.criar_versao_template(tpl)
        tpl.secoes[0]["texto"] = "alterado depois"
        self.assertEqual(v1.secoes[0]["texto"], "x")

    def test_garantir_versao_cria_v1_para_template_legado(self):
        tpl = _template()
        self.assertEqual(ts.garantir_versao_template(tpl).versao, 1)
        self.assertEqual(ts.garantir_versao_template(tpl).versao, 1)

    def test_template_efetivo_prefere_versao_do_documento(self):
        v1 = SimpleNamespace(versao=1)
        termo = SimpleNamespace(
            documento=SimpleNamespace(template_version=v1),
            procedure=SimpleNamespace(termo_template=_template()),
        )
        self.assertIs(ts.template_efetivo_do_termo(termo), v1)

    def test_template_efetivo_legado_usa_template_atual(self):
        atual = _template()
        termo = SimpleNamespace(
            documento=SimpleNamespace(template_version=None),
            procedure=SimpleNamespace(termo_template=atual),
        )
        self.assertIs(ts.template_efetivo_do_termo(termo), atual)


class ImutabilidadeDoDocumentoTests(_VersaoTestBase):
    def _consulta(self):
        return SimpleNamespace(loja_id=9, patient=SimpleNamespace(nome="Maria"))

    def test_documento_antigo_continua_com_conteudo_da_v1(self):
        tpl = _template()
        v1 = ts.criar_versao_template(tpl)
        tpl.conteudo = "Texto v2 totalmente novo."
        v2 = ts.criar_versao_template(tpl)
        proc = SimpleNamespace(nome="Botox", termo_template=tpl)

        with patch.object(cs, "_ctx_base_termo", return_value={"paciente_nome": "Maria"}):
            doc_antigo = cs.montar_conteudo_termo_procedimento(
                self._consulta(), proc, [proc], template=v1,
            )
            doc_novo = cs.montar_conteudo_termo_procedimento(
                self._consulta(), proc, [proc], template=v2,
            )
        self.assertIn("Texto v1", doc_antigo)
        self.assertNotIn("v2", doc_antigo)
        self.assertIn("Texto v2", doc_novo)

    def test_texto_com_respostas_usa_snapshot_do_documento(self):
        tpl = _template(tipo="interativo", introducao="Intro v1", conteudo="", secoes=[
            {"id": "s1", "tipo": "sim_nao", "titulo": "Riscos v1", "texto": "Leia v1", "codigo": "1"},
        ])
        v1 = ts.criar_versao_template(tpl)
        tpl.introducao = "Intro v2"
        tpl.secoes = [{"id": "s1", "tipo": "sim_nao", "titulo": "Riscos v2", "texto": "Leia v2", "codigo": "1"}]
        ts.criar_versao_template(tpl)

        proc = SimpleNamespace(nome="Botox", termo_template=tpl)
        termo = SimpleNamespace(
            consulta=self._consulta(),
            procedure=proc,
            documento=SimpleNamespace(template_version=v1),
            documento_id=None,
            respostas_interativo={"s1": {"sim_nao": "sim"}},
            conteudo_termo="",
        )
        with patch.object(cs, "_ctx_base_termo", return_value={}):
            texto = cs.texto_termo_com_respostas(termo)
        self.assertIn("Intro v1", texto)
        self.assertIn("Riscos v1", texto)
        self.assertNotIn("v2", texto)
        self.assertIn("Resposta: SIM", texto)

    def test_concluido_usa_texto_congelado_sem_olhar_template(self):
        termo = SimpleNamespace(
            status_assinatura_termo="concluido",
            respostas_interativo={cs.CHAVE_TEXTO_ASSINADO: "Texto assinado em v1"},
            save=MagicMock(),
        )
        with patch.object(ts, "template_efetivo_do_termo", side_effect=AssertionError("não deve ler template")):
            self.assertEqual(cs.texto_termo_assinado(termo), "Texto assinado em v1")
        termo.save.assert_not_called()

    def test_envio_repinca_rascunho_para_versao_mais_recente(self):
        v1, v2 = SimpleNamespace(pk=1), SimpleNamespace(pk=2)
        doc = SimpleNamespace(
            template_id=3,
            template=_template(),
            template_version_id=1,
            template_version=v1,
            status_assinatura_termo="rascunho",
            save=MagicMock(),
        )
        with patch.object(cs, "_versao_vigente", return_value=v2):
            cs.fixar_versao_vigente_no_envio(doc)
        self.assertIs(doc.template_version, v2)
        doc.save.assert_called_once()

    def test_apos_envio_a_versao_fica_congelada(self):
        for status in ("aguardando_paciente", "duvidas", "aguardando_profissional", "concluido"):
            v1 = SimpleNamespace(pk=1)
            doc = SimpleNamespace(
                template_id=3,
                template=_template(),
                template_version_id=1,
                template_version=v1,
                status_assinatura_termo=status,
                save=MagicMock(),
            )
            with patch.object(cs, "_versao_vigente", return_value=SimpleNamespace(pk=2)):
                cs.fixar_versao_vigente_no_envio(doc)
            self.assertIs(doc.template_version, v1, status)
            doc.save.assert_not_called()

    def test_documento_sem_template_nao_tem_versao(self):
        doc = SimpleNamespace(template_id=None, status_assinatura_termo="rascunho", save=MagicMock())
        cs.fixar_versao_vigente_no_envio(doc)
        cs.fixar_versao_vigente_no_envio(None)
        doc.save.assert_not_called()


class SerializerVersionaTests(SimpleTestCase):
    def _serializer(self, user_id=5):
        from clinica_beleza.serializers.termos_consentimento import TermoConsentimentoTemplateSerializer

        request = SimpleNamespace(user=SimpleNamespace(id=user_id, is_authenticated=True))
        return TermoConsentimentoTemplateSerializer(context={"request": request})

    def test_update_grava_versao(self):
        from rest_framework import serializers

        ser = self._serializer()
        tpl = _template()
        with patch.object(serializers.ModelSerializer, "update", return_value=tpl), patch.object(
            ser, "_aplicar_vinculo",
        ), patch(
            "clinica_beleza.serializers.termos_consentimento.criar_versao_template",
        ) as criar:
            ser.update(tpl, {"conteudo": "novo"})
        criar.assert_called_once_with(tpl, created_by_id=5)

    def test_create_grava_versao(self):
        from rest_framework import serializers

        ser = self._serializer()
        tpl = _template()
        with patch.object(serializers.ModelSerializer, "create", return_value=tpl), patch.object(
            ser, "_aplicar_vinculo",
        ), patch(
            "clinica_beleza.serializers.termos_consentimento.criar_versao_template",
        ) as criar:
            ser.create({"nome": "x", "procedimento_ids": [1]})
        criar.assert_called_once_with(tpl, created_by_id=5)

    def test_usuario_anonimo_sem_id(self):
        from clinica_beleza.serializers.termos_consentimento import TermoConsentimentoTemplateSerializer

        ser = TermoConsentimentoTemplateSerializer(context={})
        self.assertIsNone(ser._usuario_id())


class BackfillMigrationTests(SimpleTestCase):
    def test_backfill_cria_v1_e_liga_documentos(self):
        mod = importlib.import_module("clinica_beleza.migrations.0125_termo_template_version")
        tpl = SimpleNamespace(
            pk=3, loja_id=9, nome="T", tipo="interativo", introducao="i", conteudo="c",
            secoes=[{"id": "a"}], obrigatorio=True, exige_assinatura_paciente=True,
            exige_assinatura_profissional=False, momento_bloqueio="nenhum",
        )
        Template, Versao, Documento = MagicMock(), MagicMock(), MagicMock()
        Template.objects.using.return_value.all.return_value.iterator.return_value = [tpl]
        Versao.objects.using.return_value.get_or_create.return_value = (SimpleNamespace(pk=77), True)
        apps = SimpleNamespace(
            get_model=lambda _app, nome: {
                "TermoConsentimentoTemplate": Template,
                "TermoConsentimentoTemplateVersion": Versao,
                "ConsultaTermoDocumento": Documento,
            }[nome],
        )
        schema_editor = SimpleNamespace(connection=SimpleNamespace(alias="loja_db"))

        mod._backfill_versoes(apps, schema_editor)

        kw = Versao.objects.using.return_value.get_or_create.call_args.kwargs
        self.assertEqual(kw["template_id"], 3)
        self.assertEqual(kw["versao"], 1)
        self.assertEqual(kw["defaults"]["secoes"], [{"id": "a"}])
        self.assertFalse(kw["defaults"]["exige_assinatura_profissional"])
        Documento.objects.using.return_value.filter.assert_called_once_with(
            template_id=3, template_version__isnull=True,
        )
        Documento.objects.using.return_value.filter.return_value.update.assert_called_once_with(
            template_version_id=77,
        )


class ProtocoloSessaoTests(SimpleTestCase):
    """Protocolo personalizado: só entram os procedimentos da sessão desta consulta.

    `agendar_protocolo_personalizado` e `_realinhar_sessoes_futuras_sem_pagamento` gravam
    em `appointment_procedures` apenas os itens da sessão; os procedimentos das outras
    sessões do contrato ficam só no contrato (ProtocoloContratoSessaoProcedimento).
    """

    @staticmethod
    def _proc(pid, com_termo=True):
        return SimpleNamespace(
            id=pid,
            nome=f"Proc {pid}",
            termo_consentimento_ativo=com_termo,
            termo_template_id=None,
            termo_template=None,
            termo_consentimento="Texto do termo" if com_termo else "",
        )

    def _consulta(self, procs_da_sessao, procedure=None):
        ap_qs = MagicMock()
        ap_qs.select_related.return_value.all.return_value = [
            SimpleNamespace(procedure=p) for p in procs_da_sessao
        ]
        appointment = SimpleNamespace(appointment_procedures=ap_qs)
        produtos = MagicMock()
        produtos.select_related.return_value.all.return_value = []
        return SimpleNamespace(
            appointment=appointment,
            produtos_estoque=produtos,
            procedure_id=getattr(procedure, "id", None),
            procedure=procedure,
        )

    def test_so_procedimentos_da_sessao_do_agendamento(self):
        sessao_1 = [self._proc(1), self._proc(2, com_termo=False)]
        # O contrato também tem o procedimento 3 (outra sessão): não está no agendamento.
        resultado = cs._procedimentos_com_termo_ativo(self._consulta(sessao_1))
        self.assertEqual([p.id for p in resultado], [1])

    def test_sessao_diferente_gera_termos_diferentes(self):
        sessao_2 = [self._proc(3)]
        resultado = cs._procedimentos_com_termo_ativo(self._consulta(sessao_2))
        self.assertEqual([p.id for p in resultado], [3])

    def test_sem_duplicar_procedimento_principal_da_sessao(self):
        p1 = self._proc(1)
        resultado = cs._procedimentos_com_termo_ativo(self._consulta([p1], procedure=p1))
        self.assertEqual([p.id for p in resultado], [1])

    def test_sessao_sem_procedimento_com_termo(self):
        self.assertEqual(cs._procedimentos_com_termo_ativo(self._consulta([self._proc(1, False)])), [])
