"""Leitura da chave da NF-e e do retorno da distribuição, sem consultar a SEFAZ."""
import base64
import gzip
import ssl
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from django.test import SimpleTestCase
from django.utils import timezone

from clinica_beleza.estoque_nfe_pendente_service import (
    _aplicar_consulta_chave,
    destinatario_confere,
    numero_da_chave,
    sincronizar_loja,
)
from clinica_beleza.estoque_nfe_sefaz import (
    ACAO_EVENTO,
    SefazNfeErro,
    assinar_evento,
    classificar_documento,
    contexto_tls,
    interpretar_ret_dist,
    mensagem_sem_xml_completo,
    resultado_ciencia,
    xml_completo_da_distribuicao,
    xml_dist_chave,
    xml_evento_ciencia,
)
from clinica_beleza.estoque_xml_import_service import parse_nfe_xml

CHAVE = "35261111111111111111550010000001231000000015"


def _nfe(chave=CHAVE, dest="22222222000191") -> bytes:
    return f"""<?xml version="1.0"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe">
  <NFe><infNFe Id="NFe{chave}" versao="4.00">
    <ide><nNF>123</nNF><dhEmi>2026-11-02T10:00:00-03:00</dhEmi></ide>
    <emit><CNPJ>11111111000191</CNPJ><xNome>FORNECEDOR LTDA</xNome></emit>
    <dest><CNPJ>{dest}</CNPJ><xNome>CLINICA</xNome></dest>
    <det nItem="1"><prod>
      <cProd>1</cProd><xProd>TOXINA</xProd><NCM>30029090</NCM>
      <uCom>UN</uCom><qCom>2.00</qCom><vUnCom>10.00</vUnCom><vProd>20.00</vProd>
    </prod></det>
  </infNFe></NFe>
</nfeProc>""".encode()


class NfeEntradaLeituraTests(SimpleTestCase):
    def test_extrai_chave_e_numero(self):
        parsed = parse_nfe_xml(_nfe())
        self.assertEqual(parsed["chave"], CHAVE)
        self.assertEqual(parsed["numero_nota"], "123")
        self.assertEqual(parsed["emitente_documento"], "11111111000191")
        self.assertEqual(numero_da_chave(CHAVE), "123")

    def test_destinatario_so_confere_com_o_mesmo_documento(self):
        self.assertTrue(destinatario_confere("22.222.222/0001-91", "22222222000191"))
        self.assertFalse(destinatario_confere("11111111000191", "22222222000191"))

    def test_resumo_e_xml_completo(self):
        resumo = (
            "<resNFe xmlns='http://www.portalfiscal.inf.br/nfe'>"
            f"<chNFe>{CHAVE}</chNFe><CNPJ>11111111000191</CNPJ>"
            "<xNome>FORNECEDOR</xNome><dhEmi>2026-11-02T10:00:00-03:00</dhEmi>"
            "<tpNF>1</tpNF><vNF>20.00</vNF></resNFe>"
        ).encode()
        info = classificar_documento(resumo)
        self.assertEqual(info["tipo"], "resumo")
        self.assertEqual(info["chave"], CHAVE)
        completo = classificar_documento(_nfe())
        self.assertEqual(completo["tipo"], "completo")
        self.assertEqual(completo["parsed"]["produtos"][0]["nome"], "TOXINA")

    def test_distribuicao_le_o_zip_e_recusa_consumo_indevido(self):
        zipado = base64.b64encode(gzip.compress(
            f"<resNFe xmlns='http://www.portalfiscal.inf.br/nfe'><chNFe>{CHAVE}</chNFe></resNFe>".encode()
        )).decode()
        xml = (
            "<retDistDFeInt xmlns='http://www.portalfiscal.inf.br/nfe'>"
            "<cStat>138</cStat><xMotivo>Documento localizado</xMotivo>"
            "<ultNSU>000000000000010</ultNSU><maxNSU>000000000000010</maxNSU>"
            f"<loteDistDFeInt><docZip NSU='10' schema='resNFe_v1.01.xsd'>{zipado}</docZip></loteDistDFeInt>"
            "</retDistDFeInt>"
        ).encode()
        ret = interpretar_ret_dist(xml)
        self.assertEqual(ret["ult_nsu"], "000000000000010")
        self.assertEqual(len(ret["documentos"]), 1)
        self.assertIn(CHAVE.encode(), ret["documentos"][0]["xml"])

        with self.assertRaises(SefazNfeErro) as ctx:
            interpretar_ret_dist(
                b"<retDistDFeInt><cStat>656</cStat><xMotivo>Consumo indevido</xMotivo>"
                b"<ultNSU>000000000000042</ultNSU><maxNSU>000000000000099</maxNSU></retDistDFeInt>"
            )
        self.assertTrue(ctx.exception.consumo_indevido)
        self.assertEqual(ctx.exception.ult_nsu, "000000000000042")
        self.assertEqual(ctx.exception.max_nsu, "000000000000099")

    def test_assinatura_nao_usa_prefixo_recusado_pela_sefaz(self):
        from datetime import datetime, timedelta, timezone

        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa

        chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        nome = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "teste")])
        agora = datetime.now(timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(nome)
            .issuer_name(nome)
            .public_key(chave.public_key())
            .serial_number(1)
            .not_valid_before(agora)
            .not_valid_after(agora + timedelta(days=1))
            .sign(chave, hashes.SHA256())
        )
        key_pem = chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        xml = assinar_evento(
            xml_evento_ciencia(cnpj="22222222000191", chave=CHAVE, homologacao=True),
            key_pem,
            cert.public_bytes(serialization.Encoding.PEM),
        )
        self.assertNotIn("ds:", xml)
        self.assertIn("<Signature", xml)
        self.assertIn("http://www.w3.org/2000/09/xmldsig#rsa-sha1", xml)
        self.assertIn("http://www.w3.org/2000/09/xmldsig#sha1", xml)
        self.assertNotIn("rsa-sha256", xml)
        self.assertTrue(ACAO_EVENTO.endswith("nfeRecepcaoEventoNF"))

    def test_evento_de_ciencia_aponta_a_chave(self):
        xml = xml_evento_ciencia(cnpj="22222222000191", chave=CHAVE, homologacao=True)
        self.assertIn("210210", xml)
        self.assertIn(CHAVE, xml)
        self.assertIn("<tpAmb>2</tpAmb>", xml)

    def test_consulta_por_chave_nao_usa_o_cursor_da_fila(self):
        xml = xml_dist_chave(cnpj="22222222000191", uf="SP", chave=CHAVE, homologacao=False)
        self.assertIn("<consChNFe>", xml)
        self.assertIn(f"<chNFe>{CHAVE}</chNFe>", xml)
        self.assertIn("<cUFAutor>35</cUFAutor>", xml)
        self.assertIn("<tpAmb>1</tpAmb>", xml)
        self.assertNotIn("ultNSU", xml)

    def test_resumo_nao_conta_como_xml_dos_produtos(self):
        resumo = (
            "<resNFe xmlns='http://www.portalfiscal.inf.br/nfe'>"
            f"<chNFe>{CHAVE}</chNFe><CNPJ>11111111000191</CNPJ></resNFe>"
        ).encode()
        ret = {"c_stat": "138", "motivo": "Documento localizado", "documentos": [{"xml": resumo}], "vazio": False}
        self.assertIsNone(xml_completo_da_distribuicao(ret, CHAVE))
        self.assertIn("ainda não liberou", mensagem_sem_xml_completo(ret))

    def test_xml_completo_da_chave_entra(self):
        ret = {"c_stat": "138", "motivo": "Documento localizado", "documentos": [{"xml": _nfe()}], "vazio": False}
        xml = xml_completo_da_distribuicao(ret, CHAVE)
        self.assertIn(b"TOXINA", xml)

    def test_rejeicao_da_ciencia_guarda_o_motivo_do_evento(self):
        bruto = (
            "<retEnvEvento><cStat>128</cStat><xMotivo>Lote de Evento Processado</xMotivo>"
            "<retEvento><infEvento><cStat>575</cStat>"
            "<xMotivo>Rejeicao: O autor do evento diverge do destinatario da NF-e</xMotivo>"
            "</infEvento></retEvento></retEnvEvento>"
        ).encode()
        with self.assertRaises(SefazNfeErro) as ctx:
            resultado_ciencia(bruto)
        self.assertIn("575", str(ctx.exception))
        self.assertIn("diverge", str(ctx.exception))

    def test_ciencia_registrada_passa(self):
        bruto = (
            "<retEnvEvento><cStat>128</cStat><xMotivo>Lote de Evento Processado</xMotivo>"
            "<retEvento><infEvento><cStat>135</cStat><xMotivo>Evento registrado</xMotivo>"
            "</infEvento></retEvento></retEnvEvento>"
        ).encode()
        resultado_ciencia(bruto)


class AplicarXmlDoResumoTests(SimpleTestCase):
    def _ret_completo(self):
        return {"c_stat": "138", "motivo": "Documento localizado", "documentos": [{"xml": _nfe()}], "vazio": False}

    def test_xml_completo_grava_a_nota_pendente(self):
        nota = SimpleNamespace(chave=CHAVE, numero="123", loja_id=6, ultimo_erro="", save=MagicMock())
        with patch("clinica_beleza.estoque_nfe_pendente_service._salvar_completo") as salvar:
            ok = _aplicar_consulta_chave(nota, self._ret_completo(), cnpj_loja="22222222000191")
        self.assertTrue(ok)
        salvar.assert_called_once()
        self.assertIn(b"TOXINA", salvar.call_args.args[1])

    def test_so_o_resumo_nao_vira_nota(self):
        resumo = (
            "<resNFe xmlns='http://www.portalfiscal.inf.br/nfe'>"
            f"<chNFe>{CHAVE}</chNFe></resNFe>"
        ).encode()
        nota = SimpleNamespace(chave=CHAVE, ultimo_erro="", save=MagicMock())
        ret = {"c_stat": "138", "motivo": "Documento localizado", "documentos": [{"xml": resumo}], "vazio": False}
        with patch("clinica_beleza.estoque_nfe_pendente_service._salvar_completo") as salvar:
            ok = _aplicar_consulta_chave(nota, ret, cnpj_loja="22222222000191")
        self.assertFalse(ok)
        salvar.assert_not_called()
        self.assertIn("ainda não liberou", nota.ultimo_erro)

    def test_rejeicao_da_sefaz_fica_na_nota(self):
        nota = SimpleNamespace(chave=CHAVE, ultimo_erro="", save=MagicMock())
        ret = {"c_stat": "632", "motivo": "Solicitação fora de prazo", "documentos": [], "vazio": False}
        ok = _aplicar_consulta_chave(nota, ret, cnpj_loja="22222222000191")
        self.assertFalse(ok)
        self.assertIn("fora de prazo", nota.ultimo_erro)


def _estado():
    estado = MagicMock()
    estado.ult_nsu = "000000000000508"
    estado.max_nsu = "000000000000508"
    estado.consultado_em = timezone.now()
    estado.ultimo_erro = ""
    return estado


class SincronizarResumoTests(SimpleTestCase):
    def _rodar(self, *, pode, puxar, baixar=(0, "")):
        estado = _estado()
        cred = {"cnpj": "22222222000191", "uf": "SP", "homologacao": False, "key_pem": b"", "cert_pem": b""}
        with patch("clinica_beleza.estoque_nfe_pendente_service._credencial_loja", return_value=cred), \
             patch("clinica_beleza.models.NfeDistribuicaoEstado") as modelo, \
             patch("clinica_beleza.estoque_nfe_pendente_service._pode_consultar", return_value=pode), \
             patch("clinica_beleza.estoque_nfe_pendente_service._puxar_lote", side_effect=puxar) as fila, \
             patch("clinica_beleza.estoque_nfe_pendente_service._ciencias") as ciencias, \
             patch("clinica_beleza.estoque_nfe_pendente_service._baixar_xmls", return_value=baixar) as baixa:
            modelo.objects.get_or_create.return_value = (estado, False)
            resultado = sincronizar_loja(SimpleNamespace(id=6))
        return resultado, fila, ciencias, baixa

    def test_consumo_indevido_ainda_registra_ciencia_e_nao_baixa(self):
        erro = SefazNfeErro("Consumo indevido", consumo_indevido=True, ult_nsu="000000000000508", max_nsu="000000000000508")
        resultado, fila, ciencias, baixa = self._rodar(pode=True, puxar=erro)
        fila.assert_called_once()
        ciencias.assert_called_once()
        self.assertTrue(ciencias.call_args.kwargs["avisar_espera"])
        baixa.assert_not_called()
        self.assertFalse(resultado["ok"])
        self.assertIn("consumo indevido", resultado["detail"].lower())

    def test_fila_em_espera_nao_pula_a_ciencia(self):
        resultado, fila, ciencias, baixa = self._rodar(pode=False, puxar=None)
        fila.assert_not_called()
        ciencias.assert_called_once()
        baixa.assert_not_called()
        self.assertFalse(resultado["ok"])

    def test_fila_livre_baixa_o_xml_pela_chave(self):
        resultado, _fila, ciencias, baixa = self._rodar(pode=True, puxar=lambda *a, **k: 0, baixar=(1, ""))
        ciencias.assert_called_once()
        self.assertFalse(ciencias.call_args.kwargs["avisar_espera"])
        baixa.assert_called_once()
        self.assertTrue(resultado["ok"])
        self.assertEqual(resultado["novas"], 1)


class RaizLetsEncryptTests(SimpleTestCase):
    def test_raiz_yr_confere_com_a_publicada(self):
        from core.nfe.sefaz import _RAIZ_YR

        cert = x509.load_pem_x509_certificate(_RAIZ_YR.read_bytes())
        self.assertEqual(cert.subject.rfc4514_string(), "CN=Root YR,O=ISRG,C=US")
        self.assertEqual(
            cert.fingerprint(hashes.SHA256()).hex().upper(),
            "E57B7E6F150C419102E8D5C055729FF967B9D1A829BF00CEC89CA604EBF4A86F",
        )

    def test_contexto_inclui_a_raiz_yr_e_as_raizes_do_sistema(self):
        ctx = contexto_tls()
        assuntos = [
            x509.load_der_x509_certificate(der).subject.rfc4514_string()
            for der in ctx.get_ca_certs(binary_form=True)
        ]
        self.assertIn("CN=Root YR,O=ISRG,C=US", assuntos)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)


class CienciaFalhouTests(SimpleTestCase):
    def test_resumo_nao_apaga_o_erro_da_ciencia(self):
        resumo = (
            "<resNFe xmlns='http://www.portalfiscal.inf.br/nfe'>"
            f"<chNFe>{CHAVE}</chNFe></resNFe>"
        ).encode()
        nota = SimpleNamespace(
            chave=CHAVE,
            ultimo_erro="A conexão com a SEFAZ foi recusada na verificação do certificado do servidor.",
            save=MagicMock(),
        )
        ret = {"c_stat": "138", "motivo": "Documento localizado", "documentos": [{"xml": resumo}], "vazio": False}
        ok = _aplicar_consulta_chave(nota, ret, cnpj_loja="22222222000191", ciencia_ok=False)
        self.assertFalse(ok)
        self.assertIn("recusada", nota.ultimo_erro)
        nota.save.assert_not_called()
