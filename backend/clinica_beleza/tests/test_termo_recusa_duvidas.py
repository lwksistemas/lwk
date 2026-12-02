"""Fase C dos termos: TENHO DÚVIDAS, NÃO CONSINTO e esclarecimento do profissional."""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase

from clinica_beleza import consentimento_interacao_service as svc
from clinica_beleza.consentimento_assinatura_adapter import ConsultaTermoAssinaturaAdapter
from clinica_beleza.consentimento_service import (
    STATUS_TERMO_DISPLAY,
    listar_termos_obrigatorios_pendentes,
    procedimentos_bloqueados_por_termo,
    sincronizar_status_consulta,
)
from clinica_beleza.models import Consulta, ConsultaTermoInteracao
from clinica_beleza.termos_consentimento_service import (
    acao_das_respostas,
    normalizar_acao_paciente,
    texto_da_manifestacao,
    validar_respostas_interativo,
)
from clinica_beleza.views_assinatura_consentimento_publicas import ConsultaAssinaturaPublicaView

SECOES = [
    {"id": "s1", "tipo": "sim_nao", "titulo": "Riscos", "texto": "", "codigo": ""},
    {"id": "s2", "tipo": "consinto", "titulo": "Manifestação", "texto": "", "codigo": ""},
]


class StatusChoicesTests(SimpleTestCase):
    def test_novos_status_nas_choices_do_termo(self):
        valores = {v for v, _ in Consulta.STATUS_ASSINATURA_TERMO_CHOICES}
        self.assertTrue({"duvidas", "esclarecido", "recusado"} <= valores)
        # Os antigos continuam.
        self.assertTrue(
            {"rascunho", "aguardando_paciente", "aguardando_profissional", "concluido"} <= valores,
        )

    def test_display_dos_novos_status(self):
        for status in ("duvidas", "esclarecido", "recusado"):
            self.assertIn(status, STATUS_TERMO_DISPLAY)

    def test_tipos_de_interacao(self):
        tipos = {v for v, _ in ConsultaTermoInteracao.TIPO_CHOICES}
        self.assertEqual(tipos, {"duvida_paciente", "esclarecimento_profissional", "recusa"})


class ValidacaoRespostasTests(SimpleTestCase):
    def test_consinto_exige_respostas_completas(self):
        self.assertIn("SIM", validar_respostas_interativo(SECOES, {}) or "")
        resp = {"s1": {"sim_nao": "sim"}, "s2": {"consinto": "duvidas"}}
        self.assertIn("CONSINTO", validar_respostas_interativo(SECOES, resp) or "")
        resp["s2"]["consinto"] = "consinto"
        self.assertIsNone(validar_respostas_interativo(SECOES, resp))

    def test_duvidas_e_recusa_nao_exigem_consinto_nem_sim(self):
        self.assertIsNone(validar_respostas_interativo(SECOES, {}, acao="duvidas"))
        self.assertIsNone(validar_respostas_interativo(SECOES, {}, acao="recusa"))

    def test_acao_consinto_explicita_continua_exigindo_tudo(self):
        self.assertIsNotNone(validar_respostas_interativo(SECOES, {}, acao="consinto"))

    def test_normalizar_acao(self):
        self.assertEqual(normalizar_acao_paciente("CONSINTO"), "consinto")
        self.assertEqual(normalizar_acao_paciente("duvidas"), "duvidas")
        self.assertEqual(normalizar_acao_paciente("nao_consinto"), "recusa")
        self.assertEqual(normalizar_acao_paciente("recuso"), "recusa")  # legado
        self.assertIsNone(normalizar_acao_paciente("talvez"))
        self.assertIsNone(normalizar_acao_paciente(None))

    def test_acao_e_texto_da_secao_consinto(self):
        resp = {"s2": {"consinto": "duvidas", "duvidas": "  Dói muito?  "}}
        self.assertEqual(acao_das_respostas(SECOES, resp), "duvidas")
        self.assertEqual(texto_da_manifestacao(SECOES, resp), "Dói muito?")
        self.assertIsNone(acao_das_respostas(SECOES, {}))
        self.assertIsNone(acao_das_respostas([SECOES[0]], resp))


def _termo(status="aguardando_paciente", com_documento=True):
    documento = MagicMock(pk=10, status_assinatura_termo=status) if com_documento else None
    return SimpleNamespace(
        pk=1,
        id=1,
        documento=documento,
        documento_id=10 if com_documento else None,
        consulta=SimpleNamespace(),
        status_assinatura_termo=status,
        save=MagicMock(),
    )


class RegistrarInteracaoTests(SimpleTestCase):
    def setUp(self):
        self.criar = patch.object(ConsultaTermoInteracao, "objects", MagicMock()).start()
        self.definir = patch.object(svc, "definir_status_termo").start()
        self.notificar = patch.object(svc, "notificar_profissional_duvida").start()
        self.addCleanup(patch.stopall)

    def test_duvida_grava_interacao_status_duvidas_e_notifica(self):
        termo = _termo()
        svc.registrar_duvida_paciente(termo, "  Posso tomar anticoagulante? ", "Maria", 7)
        kwargs = self.criar.create.call_args.kwargs
        self.assertEqual(kwargs["tipo"], "duvida_paciente")
        self.assertEqual(kwargs["texto"], "Posso tomar anticoagulante?")
        self.assertEqual(kwargs["autor_nome"], "Maria")
        self.assertEqual(kwargs["loja_id"], 7)
        self.assertIs(kwargs["documento"], termo.documento)
        self.assertIs(kwargs["termo_procedimento"], termo)
        self.definir.assert_called_once_with(termo, "duvidas")
        self.notificar.assert_called_once()

    def test_duvida_sem_texto_e_rejeitada(self):
        with self.assertRaises(ValueError):
            svc.registrar_duvida_paciente(_termo(), "   ", "Maria", 7)
        self.criar.create.assert_not_called()
        self.definir.assert_not_called()

    def test_falha_na_notificacao_nao_perde_a_duvida(self):
        self.notificar.side_effect = RuntimeError("smtp fora")
        termo = _termo()
        svc.registrar_duvida_paciente(termo, "Dúvida", "Maria", 7)
        self.definir.assert_called_once_with(termo, "duvidas")

    def test_recusa_grava_interacao_e_status_recusado(self):
        termo = _termo()
        svc.registrar_recusa_paciente(termo, "", "Maria", 7)
        kwargs = self.criar.create.call_args.kwargs
        self.assertEqual(kwargs["tipo"], "recusa")
        self.assertEqual(kwargs["texto"], svc.TEXTO_RECUSA_PADRAO)
        self.definir.assert_called_once_with(termo, "recusado")
        self.notificar.assert_not_called()

    def test_recusa_guarda_motivo_informado(self):
        svc.registrar_recusa_paciente(_termo(), "Prefiro não fazer", "Maria", 7)
        self.assertEqual(self.criar.create.call_args.kwargs["texto"], "Prefiro não fazer")

    def test_esclarecimento_leva_para_esclarecido(self):
        termo = _termo(status="duvidas")
        svc.registrar_esclarecimento_profissional(termo, "Pode, sem risco.", "Dra. Ana", 7)
        self.assertEqual(self.criar.create.call_args.kwargs["tipo"], "esclarecimento_profissional")
        self.definir.assert_called_once_with(termo, "esclarecido")

    def test_esclarecimento_so_com_duvida_ou_recusa_em_aberto(self):
        for status in ("rascunho", "aguardando_paciente", "aguardando_profissional", "concluido"):
            with self.assertRaises(ValueError):
                svc.registrar_esclarecimento_profissional(_termo(status), "texto", "Ana", 7)
        self.criar.create.assert_not_called()

    def test_esclarecimento_sem_texto(self):
        with self.assertRaises(ValueError):
            svc.registrar_esclarecimento_profissional(_termo("duvidas"), " ", "Ana", 7)


class DefinirStatusTests(SimpleTestCase):
    @patch.object(svc, "sincronizar_status_consulta")
    @patch.object(svc, "ConsultaTermoProcedimento")
    def test_status_vai_para_documento_linhas_e_consulta(self, linhas, sincronizar):
        termo = _termo("aguardando_paciente")
        svc.definir_status_termo(termo, "recusado")
        self.assertEqual(termo.documento.status_assinatura_termo, "recusado")
        termo.documento.save.assert_called_once()
        linhas.objects.filter.assert_called_once_with(documento_id=10)
        self.assertEqual(linhas.objects.filter.return_value.update.call_args.kwargs["status_assinatura_termo"], "recusado")
        self.assertEqual(termo.status_assinatura_termo, "recusado")
        sincronizar.assert_called_once_with(termo.consulta)

    @patch.object(svc, "sincronizar_status_consulta")
    @patch.object(svc, "ConsultaTermoProcedimento")
    def test_termo_legado_sem_documento(self, linhas, sincronizar):
        termo = _termo("aguardando_paciente", com_documento=False)
        svc.definir_status_termo(termo, "duvidas")
        linhas.objects.filter.assert_not_called()
        self.assertEqual(termo.status_assinatura_termo, "duvidas")


class NaoContaComoConcluidoTests(SimpleTestCase):
    def _termo_pendente(self, status):
        doc = SimpleNamespace(id=10, template=SimpleNamespace(obrigatorio=True))
        return SimpleNamespace(
            id=1,
            documento=doc,
            documento_id=10,
            procedure_id=5,
            procedure=SimpleNamespace(nome="Botox"),
            status_assinatura_termo=status,
        )

    @patch("clinica_beleza.consentimento_service.garantir_termos_procedimento")
    @patch("clinica_beleza.consentimento_service.consulta_exige_termo_consentimento", return_value=True)
    def test_duvidas_e_recusado_continuam_pendentes(self, _exige, garantir):
        for status in ("duvidas", "esclarecido", "recusado"):
            garantir.return_value = [self._termo_pendente(status)]
            pend = listar_termos_obrigatorios_pendentes(SimpleNamespace())
            self.assertEqual(len(pend), 1, status)
            self.assertEqual(pend[0]["status"], status)
            self.assertEqual(pend[0]["status_display"], STATUS_TERMO_DISPLAY[status])

    @patch("clinica_beleza.consentimento_service.ConsultaTermoDocumentoProcedimento")
    @patch("clinica_beleza.consentimento_service.ConsultaTermoDocumento")
    @patch("clinica_beleza.consentimento_service.garantir_termos_procedimento")
    @patch("clinica_beleza.consentimento_service._procedimentos_com_termo_ativo")
    def test_bloqueio_so_exclui_concluido(self, ativos, _garantir, documento_cls, vinculo_cls):
        ativos.return_value = [SimpleNamespace(id=5)]
        tpl = SimpleNamespace(obrigatorio=True, momento_bloqueio="realizar_procedimento")
        doc_recusado = SimpleNamespace(id=10, template=tpl, status_assinatura_termo="recusado")
        qs = documento_cls.objects.filter.return_value.exclude.return_value.select_related.return_value
        qs.__iter__.return_value = iter([doc_recusado])
        vinculo_cls.objects.filter.return_value.values_list.return_value = [5]

        self.assertEqual(procedimentos_bloqueados_por_termo(SimpleNamespace()), {5})
        # Só o concluído sai da consulta de bloqueio — duvidas/esclarecido/recusado bloqueiam.
        documento_cls.objects.filter.return_value.exclude.assert_called_once_with(
            status_assinatura_termo="concluido",
        )


class StatusAgregadoDaConsultaTests(SimpleTestCase):
    def _status(self, termos):
        consulta = SimpleNamespace(status_assinatura_termo="rascunho", save=MagicMock())
        with patch("clinica_beleza.consentimento_service.ConsultaTermoProcedimento") as cls:
            cls.objects.filter.return_value.values_list.return_value = termos
            sincronizar_status_consulta(consulta)
        return consulta.status_assinatura_termo

    def test_duvidas_tem_prioridade(self):
        self.assertEqual(self._status(["concluido", "duvidas"]), "duvidas")

    def test_recusado_nao_vira_concluido(self):
        self.assertEqual(self._status(["concluido", "recusado"]), "recusado")
        self.assertEqual(self._status(["recusado"]), "recusado")

    def test_esclarecido(self):
        self.assertEqual(self._status(["esclarecido", "concluido"]), "esclarecido")

    def test_todos_concluidos(self):
        self.assertEqual(self._status(["concluido", "concluido"]), "concluido")


class AdapterManifestacaoTests(SimpleTestCase):
    def _termo(self):
        termo = _termo()
        termo.consulta = SimpleNamespace(patient=SimpleNamespace(nome="Maria"))
        return termo

    @patch("clinica_beleza.consentimento_interacao_service.registrar_duvida_paciente")
    def test_duvida_delega_ao_servico(self, registrar):
        termo = self._termo()
        termo.status_assinatura_termo = "duvidas"
        status = ConsultaTermoAssinaturaAdapter().registrar_manifestacao_paciente(
            termo, "duvidas", "Dúvida", 7,
        )
        registrar.assert_called_once_with(termo, "Dúvida", "Maria", 7)
        self.assertEqual(status, "duvidas")

    @patch("clinica_beleza.consentimento_interacao_service.registrar_recusa_paciente")
    def test_recusa_delega_ao_servico(self, registrar):
        termo = self._termo()
        ConsultaTermoAssinaturaAdapter().registrar_manifestacao_paciente(termo, "recusa", "", 7)
        registrar.assert_called_once_with(termo, "", "Maria", 7)

    def test_acao_invalida(self):
        with self.assertRaises(ValueError):
            ConsultaTermoAssinaturaAdapter().registrar_manifestacao_paciente(
                self._termo(), "consinto", "", 7,
            )


class FluxoPublicoTests(SimpleTestCase):
    """POST público: dúvida/recusa NÃO assinam; consinto segue o fluxo existente."""

    def setUp(self):
        self.adapter = MagicMock()
        self.adapter.registrar_manifestacao_paciente.side_effect = (
            lambda termo, acao, texto, loja_id: "duvidas" if acao == "duvidas" else "recusado"
        )
        self.assinatura = SimpleNamespace(tipo="paciente", assinado=False)
        self.termo = SimpleNamespace(
            procedure=SimpleNamespace(nome="Botox"), save=MagicMock(), respostas_interativo={},
        )
        self.tpl = SimpleNamespace(is_interativo=True, secoes=SECOES)
        self.registrar_assinatura = patch("core.assinatura_service.registrar_assinatura").start()
        patch(
            "clinica_beleza.views_assinatura_consentimento_publicas._rate_limit_assinatura_publica",
            return_value=None,
        ).start()
        patch(
            "clinica_beleza.views_assinatura_consentimento_publicas._carregar_assinatura_publica",
            return_value=(({"loja_id": 7}, self.adapter, self.assinatura, self.termo), None),
        ).start()
        patch(
            "clinica_beleza.termos_consentimento_service.template_efetivo_do_termo",
            return_value=self.tpl,
        ).start()
        self.addCleanup(patch.stopall)

    def _post(self, body):
        request = RequestFactory().post(
            "/api/clinica-beleza/assinar-consentimento/tok/",
            data=json.dumps(body),
            content_type="application/json",
        )
        return ConsultaAssinaturaPublicaView.as_view()(request, token="tok")

    def test_tenho_duvidas_grava_e_nao_assina(self):
        resp = self._post({"respostas_interativo": {"s2": {"consinto": "duvidas", "duvidas": "Dói?"}}})
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(data["proximo_status"], "duvidas")
        self.assertEqual(data["acao"], "duvidas")
        self.adapter.registrar_manifestacao_paciente.assert_called_once_with(
            self.termo, "duvidas", "Dói?", 7,
        )
        self.registrar_assinatura.assert_not_called()
        self.termo.save.assert_not_called()  # respostas parciais não viram consentimento

    def test_duvida_sem_texto_devolve_400(self):
        self.adapter.registrar_manifestacao_paciente.side_effect = ValueError("Descreva a sua dúvida.")
        resp = self._post({"respostas_interativo": {"s2": {"consinto": "duvidas"}}})
        self.assertEqual(resp.status_code, 400)
        self.registrar_assinatura.assert_not_called()

    def test_nao_consinto_registra_recusa_sem_assinar(self):
        resp = self._post({"respostas_interativo": {"s2": {"consinto": "nao_consinto"}}})
        data = json.loads(resp.content)
        self.assertEqual(data["proximo_status"], "recusado")
        self.assertEqual(data["acao"], "recusa")
        self.registrar_assinatura.assert_not_called()

    def test_acao_no_body_vale_para_termo_simples(self):
        self.tpl.is_interativo = False
        resp = self._post({"acao": "recusa", "texto": "Mudei de ideia"})
        self.assertEqual(resp.status_code, 200)
        self.adapter.registrar_manifestacao_paciente.assert_called_once_with(
            self.termo, "recusa", "Mudei de ideia", 7,
        )
        self.registrar_assinatura.assert_not_called()

    def test_consinto_incompleto_continua_bloqueado(self):
        resp = self._post({"acao": "consinto", "respostas_interativo": {"s2": {"consinto": "duvidas"}}})
        self.assertEqual(resp.status_code, 400)
        self.registrar_assinatura.assert_not_called()
        self.adapter.registrar_manifestacao_paciente.assert_not_called()

    def test_acao_invalida(self):
        resp = self._post({"acao": "quem_sabe"})
        self.assertEqual(resp.status_code, 400)

    def test_consinto_completo_segue_fluxo_de_assinatura(self):
        self.registrar_assinatura.return_value = "aguardando_profissional"
        with patch("core.assinatura_service.criar_assinatura"), patch(
            "core.assinatura_service.enviar_email_parte2",
        ), patch(
            "clinica_beleza.views_assinatura_consentimento_publicas.enviar_whatsapp_profissional",
        ):
            resp = self._post({
                "respostas_interativo": {"s1": {"sim_nao": "sim"}, "s2": {"consinto": "consinto"}},
            })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(json.loads(resp.content)["proximo_status"], "aguardando_profissional")
        self.registrar_assinatura.assert_called_once()
        self.adapter.registrar_manifestacao_paciente.assert_not_called()
        self.termo.save.assert_called_once()
