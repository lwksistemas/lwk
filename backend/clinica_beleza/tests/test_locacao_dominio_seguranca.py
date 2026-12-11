"""Comprovante de locação escapa texto livre; PDF público tem limite; domínio só conecta na LWK."""
import socket
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from clinica_beleza import dominio_status_service as dom
from clinica_beleza.locacao_comprovante import _montar_pdf
from clinica_beleza.throttles import PublicPdfThrottle
from clinica_beleza.views_dominio_proprio import _status_validado
from clinica_beleza.views_equipamentos import FechamentoPdfPublicView

MARCACOES = (
    "<b>aberto",
    "<img src='/etc/hostname' width='5' height='5'/>",
    "<img src='http://127.0.0.1:9/x.png' width='5' height='5'/>",
)


def _fechamento(texto):
    equipamento = SimpleNamespace(nome="Laser", marca="", modelo="", numero_serie="")
    locacao = SimpleNamespace(
        equipamento=equipamento, numero_serie="", fornecedor_id=None, fornecedor=None,
        proprietario_documento="", modalidade="valor_fixo",
    )
    return SimpleNamespace(
        locacao=locacao, quantidade=1, confirmado_em=None, revisao=1,
        numero_comprovante="LOC-1", valor_total=Decimal("10.00"),
        responsavel_nome=texto, observacoes=f"linha 1\n{texto}",
    )


@patch("clinica_beleza.locacao_comprovante._linhas_demonstrativo", return_value=[["Total", "R$ 10,00"]])
@patch("clinica_beleza.locacao_comprovante._periodo_texto", return_value="01/12/2026")
@patch("clinica_beleza.locacao_comprovante._quantidade_texto", return_value="1")
@patch("clinica_beleza.locacao_comprovante._nome_locadora", return_value="Locadora")
class ComprovanteLocacaoEscapeTest(SimpleTestCase):
    def test_marcacao_em_texto_livre_nao_quebra_nem_abre_arquivo(self, *_):
        for texto in MARCACOES:
            with self.subTest(texto=texto):
                loja = {"loja_nome": texto, "loja_endereco": texto, "cor_primaria": "#8B3D52"}
                pdf = _montar_pdf(_fechamento(texto), loja, com_timbrado=False)
                self.assertTrue(pdf.startswith(b"%PDF"))

    def test_texto_comum_com_sinais_continua_funcionando(self, *_):
        loja = {"loja_nome": "Clínica A & B", "cor_primaria": "#8B3D52"}
        pdf = _montar_pdf(_fechamento("valor < 100 e > 50"), loja, com_timbrado=False)
        self.assertTrue(pdf.startswith(b"%PDF"))


class FechamentoPdfPublicoLimiteTest(SimpleTestCase):
    def test_view_publica_tem_limite_de_requisicoes(self):
        throttles = FechamentoPdfPublicView().get_throttles()
        self.assertTrue(any(isinstance(t, PublicPdfThrottle) for t in throttles))


def _addr(ip):
    familia = socket.AF_INET6 if ":" in ip else socket.AF_INET
    return (familia, socket.SOCK_STREAM, 6, "", (ip, 443))


class DnsTodosOsIpsTest(SimpleTestCase):
    def test_so_ip_da_lwk_passa(self):
        with patch("socket.getaddrinfo", return_value=[_addr(dom.IP_DNS_LWK)]):
            self.assertTrue(dom.checar_dns("app.exemplo.com.br")["ok"])

    def test_ip_mapeado_em_ipv6_conta_como_o_mesmo(self):
        with patch("socket.getaddrinfo", return_value=[_addr(dom.IP_DNS_LWK), _addr(f"::ffff:{dom.IP_DNS_LWK}")]):
            self.assertTrue(dom.checar_dns("app.exemplo.com.br")["ok"])

    def test_ip_extra_reprova(self):
        with patch("socket.getaddrinfo", return_value=[_addr(dom.IP_DNS_LWK), _addr("10.0.0.5")]):
            resultado = dom.checar_dns("app.exemplo.com.br")
        self.assertFalse(resultado["ok"])
        self.assertIn("10.0.0.5", resultado["mensagem"])

    def test_erro_de_dns_nao_devolve_texto_da_excecao(self):
        with patch("socket.getaddrinfo", side_effect=OSError("detalhe interno /etc/resolv.conf")):
            resultado = dom.checar_dns("app.exemplo.com.br")
        self.assertNotIn("resolv", resultado["mensagem"])


class ConexaoSoNoIpDaLwkTest(SimpleTestCase):
    def test_ssl_conecta_no_ip_da_lwk_com_sni_do_dominio(self):
        ssock = MagicMock()
        ssock.__enter__.return_value = ssock
        ssock.getpeercert.return_value = {
            "subjectAltName": (("DNS", "app.exemplo.com.br"),),
            "notAfter": "Jan  1 00:00:00 2030 GMT",
        }
        ctx = MagicMock()
        ctx.wrap_socket.return_value = ssock
        with patch("socket.create_connection") as conectar, patch("ssl.create_default_context", return_value=ctx):
            resultado = dom.checar_ssl("app.exemplo.com.br")
        self.assertEqual(conectar.call_args[0][0], (dom.IP_DNS_LWK, 443))
        self.assertEqual(ctx.wrap_socket.call_args.kwargs["server_hostname"], "app.exemplo.com.br")
        self.assertTrue(resultado["ok"])

    def test_http_conecta_no_ip_da_lwk_e_nao_segue_redirecionamento(self):
        resposta = MagicMock(status=302)
        with patch.object(dom, "_conectar_tls", return_value=MagicMock()) as tls, \
                patch("http.client.HTTPSConnection.request"), \
                patch("http.client.HTTPSConnection.getresponse", return_value=resposta):
            resultado = dom.checar_http("agenda.exemplo.com.br", "/agendamento-online")
        self.assertEqual(tls.call_args[0][1], dom.IP_DNS_LWK)
        self.assertEqual(resultado["status"], 302)


class VerificarValidaHostTest(SimpleTestCase):
    def test_hosts_proibidos_nao_consultam_a_rede(self):
        loja = SimpleNamespace(pk=1)
        proibe_rede = AssertionError("não deveria consultar a rede")
        with patch("socket.getaddrinfo", side_effect=proibe_rede), \
                patch("socket.create_connection", side_effect=proibe_rede), \
                patch("superadmin.models.Loja.objects") as lojas:
            lojas.using.return_value.filter.return_value.exclude.return_value.exists.return_value = False
            for host in ("localhost", "api.lwksistemas.com.br", "127.0.0.1", "lwksistemas.com.br", "x.lwksistemas.com.br"):
                with self.subTest(host=host):
                    resultado = _status_validado(host, loja=loja, campo="dominio_app", tipo="app")
                    self.assertFalse(resultado["funcionando"])
                    self.assertEqual(resultado["url"], "")
