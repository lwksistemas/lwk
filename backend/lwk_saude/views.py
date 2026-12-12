"""API do LWK Saúde.

Painel (JWT do dono da conta): pessoas, QR de pareamento, resumo e PDF.
Celular (sem JWT): pareamento pelo código do QR e envio de medições com o token do aparelho.
"""
import logging

from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from clinica_beleza.pagination import paginate_queryset
from clinica_beleza.views_base import MSG_ERRO_PDF, GetObjectMixin, resposta_erro_interno

from .contato_service import aplicar_contato, contato_dict, destino_dict, salvar_destinos
from .dispositivo_service import (
    ErroPareamento,
    contexto_da_loja,
    dispositivo_pelo_token,
    gerar_codigo_pareamento,
    loja_saude_por_slug,
    parear,
    receber_medicoes,
    revogar_dispositivo,
)
from .models import NOME_ALERTA, AlertaEnviado, ContatoAlerta, DestinoAlerta, Dispositivo, PessoaMonitorada
from .permissions import IsSaudeDono, contexto_saude
from .pessoa_service import aplicar_dados
from .resumo_service import painel, pessoa_dict, resumo_pessoa
from .throttles import DispositivoThrottle, PareamentoThrottle

logger = logging.getLogger(__name__)

def _erro(mensagem, codigo=status.HTTP_400_BAD_REQUEST):
    return Response({"error": mensagem}, status=codigo)


def _dias(request, padrao=7) -> int:
    try:
        return min(31, max(1, int(request.query_params.get("dias") or padrao)))
    except (TypeError, ValueError):
        return padrao


class _DonoView(APIView):
    permission_classes = [IsAuthenticated, IsSaudeDono]


class PainelView(_DonoView):
    def get(self, request):
        pessoas = list(PessoaMonitorada.objects.order_by("-ativo", "nome"))
        return Response({"pessoas": painel(pessoas)})


class PessoaListCreateView(_DonoView):
    def get(self, request):
        return Response([pessoa_dict(p) for p in PessoaMonitorada.objects.order_by("-ativo", "nome")])

    def post(self, request):
        pessoa = PessoaMonitorada()
        erro = aplicar_dados(pessoa, request.data, parcial=False)
        if erro:
            return _erro(erro)
        pessoa.save()
        return Response(pessoa_dict(pessoa), status=status.HTTP_201_CREATED)


class PessoaDetailView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        return Response(pessoa_dict(pessoa))

    def patch(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        mensagem = aplicar_dados(pessoa, request.data, parcial=True)
        if mensagem:
            return _erro(mensagem)
        pessoa.save()
        return Response(pessoa_dict(pessoa))

    put = patch


class PessoaResumoView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        resumo = resumo_pessoa(pessoa, _dias(request))
        ultimo = resumo["ultimo_contato"]
        resumo["ultimo_contato"] = ultimo.isoformat() if ultimo else None
        return Response({"pessoa": pessoa_dict(pessoa), **resumo})


class PessoaSincronizacaoView(GetObjectMixin, _DonoView):
    """Atraso de cada etapa (relógio → Health Connect → app → servidor → alertas), por tipo."""

    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        from .resumo_service import sincronizacao

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        return Response(sincronizacao(pessoa, _dias(request)))


class PessoaPdfView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        from .relatorio_service import gerar_pdf

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        try:
            pdf = gerar_pdf(contexto_saude(request), pessoa, resumo_pessoa(pessoa, _dias(request)))
        except Exception as exc:
            return resposta_erro_interno(logger, "PDF LWK Saúde", exc, error=MSG_ERRO_PDF)
        nome = f"relatorio_lwk_saude_{pessoa.id}_{timezone.localtime():%Y%m%d_%H%M}.pdf"
        resposta = HttpResponse(pdf, content_type="application/pdf")
        resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        resposta["Cache-Control"] = "no-store"
        return resposta


class PessoaPareamentoView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def post(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        if not pessoa.ativo:
            return _erro("Reative a pessoa antes de parear um celular.")
        return Response(gerar_codigo_pareamento(contexto_saude(request), pessoa))


class DispositivoRevogarView(GetObjectMixin, _DonoView):
    model_class = Dispositivo
    not_found_message = "Celular não encontrado."

    def delete(self, request, pk):
        dispositivo, erro = self.object_or_404(pk)
        if erro:
            return erro
        revogar_dispositivo(dispositivo)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------- contatos e alertas ----------


def _contatos_qs():
    return ContatoAlerta.objects.prefetch_related("destinos__pessoa").order_by("-ativo", "nome")


class ContatoListCreateView(_DonoView):
    def get(self, request):
        return Response([contato_dict(c) for c in _contatos_qs()])

    def post(self, request):
        contato = ContatoAlerta()
        erro = aplicar_contato(contato, request.data, parcial=False)
        if erro:
            return _erro(erro)
        contato.save()
        return Response(contato_dict(_contatos_qs().get(pk=contato.pk)), status=status.HTTP_201_CREATED)


class ContatoDetailView(GetObjectMixin, _DonoView):
    model_class = ContatoAlerta
    not_found_message = "Contato não encontrado."

    def patch(self, request, pk):
        contato, erro = self.object_or_404(pk)
        if erro:
            return erro
        mensagem = aplicar_contato(contato, request.data, parcial=True)
        if mensagem:
            return _erro(mensagem)
        contato.save()
        return Response(contato_dict(_contatos_qs().get(pk=contato.pk)))

    def delete(self, request, pk):
        contato, erro = self.object_or_404(pk)
        if erro:
            return erro
        contato.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ContatoTesteView(GetObjectMixin, _DonoView):
    """Manda um alerta de teste só para este contato, pelos canais que ele tem."""

    model_class = ContatoAlerta
    not_found_message = "Contato não encontrado."

    def post(self, request, pk):
        from .alerta_service import entregar, montar_mensagem

        contato, erro = self.object_or_404(pk)
        if erro:
            return erro
        if not contato.ativo:
            return _erro("Reative o contato antes de testar.")
        pessoa = PessoaMonitorada.objects.filter(ativo=True).first() or PessoaMonitorada(nome="pessoa monitorada")
        destino = DestinoAlerta(contato=contato, por_whatsapp=bool(contato.whatsapp), por_email=bool(contato.email))
        loja = contexto_saude(request)
        envios = entregar(loja, [destino], montar_mensagem(pessoa, "teste", conta=loja.nome), "LWK Saúde — alerta de teste")
        return Response({"envios": envios})


class PessoaDestinosView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def _lista(self, pessoa):
        return [destino_dict(d) for d in DestinoAlerta.objects.filter(pessoa=pessoa).select_related("contato")]

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        return Response(self._lista(pessoa))

    def put(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        dados = request.data if isinstance(request.data, dict) else {}
        mensagem = salvar_destinos(pessoa, dados.get("destinos"))
        if mensagem:
            return _erro(mensagem)
        return Response(self._lista(pessoa))


def _alerta_dict(a: AlertaEnviado) -> dict:
    return {
        "id": a.id,
        "pessoa_id": a.pessoa_id,
        "pessoa": a.pessoa.nome,
        "tipo": a.tipo,
        "tipo_nome": NOME_ALERTA.get(a.tipo, a.tipo),
        "valor": a.valor,
        "medido_em": a.medido_em.isoformat() if a.medido_em else None,
        "criado_em": a.criado_em.isoformat(),
        "envios": a.envios,
    }


class AlertaListView(_DonoView):
    def get(self, request):
        qs = AlertaEnviado.objects.select_related("pessoa").order_by("-criado_em")
        pessoa_id = request.query_params.get("pessoa")
        if pessoa_id and str(pessoa_id).isdigit():
            qs = qs.filter(pessoa_id=int(pessoa_id))
        return paginate_queryset(qs, request, to_representation=_alerta_dict)


# ---------- rotas do celular (sem JWT) ----------


class _CelularView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []


class CelularParearView(_CelularView):
    throttle_classes = [PareamentoThrottle]

    def post(self, request):
        dados = request.data if isinstance(request.data, dict) else {}
        loja = loja_saude_por_slug(str(dados.get("loja") or ""))
        if loja is None:
            return _erro("Código vencido ou já usado. Gere um QR novo no painel.")
        try:
            with contexto_da_loja(loja):
                token, pessoa = parear(
                    loja,
                    str(dados.get("codigo") or ""),
                    str(dados.get("aparelho") or ""),
                    str(dados.get("versao_app") or ""),
                )
        except ErroPareamento as exc:
            return _erro(str(exc))
        logger.info("LWK Saúde: celular pareado loja=%s pessoa=%s", loja.id, pessoa.id)
        return Response({"token": token, "pessoa": pessoa.nome, "conta": loja.nome}, status=status.HTTP_201_CREATED)


class _CelularAutenticadoView(_CelularView):
    throttle_classes = [DispositivoThrottle]

    def executar(self, request, acao):
        loja = loja_saude_por_slug(request.headers.get("X-Lwk-Loja") or "")
        if loja is None:
            return _erro("Celular não pareado.", status.HTTP_401_UNAUTHORIZED)
        try:
            with contexto_da_loja(loja):
                dispositivo = dispositivo_pelo_token(request.headers.get("X-Dispositivo-Token") or "")
                if dispositivo is None:
                    return _erro("Celular não pareado.", status.HTTP_401_UNAUTHORIZED)
                return acao(dispositivo)
        except ErroPareamento as exc:
            return _erro(str(exc))


class CelularStatusView(_CelularAutenticadoView):
    def get(self, request):
        def acao(dispositivo):
            return Response({"pessoa": dispositivo.pessoa.nome, "pareado_em": dispositivo.pareado_em.isoformat()})

        return self.executar(request, acao)


class CelularMedicoesView(_CelularAutenticadoView):
    def post(self, request):
        dados = request.data if isinstance(request.data, dict) else {}

        def acao(dispositivo):
            return Response(
                receber_medicoes(
                    dispositivo,
                    dados.get("medicoes"),
                    str(dados.get("versao_app") or ""),
                    dados.get("bateria"),
                    dados.get("enviado_em"),
                ),
            )

        return self.executar(request, acao)
