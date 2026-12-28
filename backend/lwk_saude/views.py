"""API do LWK Saúde.

Painel (JWT do dono da conta): pessoas, QR de pareamento, resumo e PDF.
Celular (sem JWT): pareamento pelo código do QR e envio de medições com o token do aparelho.
"""
import logging

from datetime import timedelta

from django.core.cache import cache
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api_support import MSG_ERRO_PDF, GetObjectMixin, resposta_erro_interno
from core.pagination import paginate_queryset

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
from .models import (
    NOME_ALERTA,
    AlertaEnviado,
    AreaSegura,
    ConfirmacaoLink,
    ContatoAlerta,
    DestinoAlerta,
    Dispositivo,
    EnvioRelatorio,
    Medicao,
    PessoaMonitorada,
    RelatorioEnviado,
)
from .permissions import IsSaudeDono, contexto_saude
from .pessoa_service import aplicar_dados
from .resumo_service import painel, pessoa_dict, resumo_pessoa
from .throttles import (
    BateriaCriticaThrottle,
    ConfirmacaoThrottle,
    DispositivoThrottle,
    EventoThrottle,
    LimitesAusentesThrottle,
    LocalizacaoEventoThrottle,
    PareamentoThrottle,
    PrioridadeThrottle,
    RelatorioLinkThrottle,
    RelogioConsultaThrottle,
)

logger = logging.getLogger(__name__)

def _usuario(request) -> str:
    u = getattr(request, "user", None)
    nome = (getattr(u, "get_full_name", lambda: "")() or getattr(u, "email", "") or getattr(u, "username", "")) if u else ""
    return str(nome)[:150]


def _erro(mensagem, codigo=status.HTTP_400_BAD_REQUEST):
    return Response({"error": mensagem}, status=codigo)


MAX_DIAS_PERIODO = 92


def _periodo(request):
    """(dias, desde, ate). ?desde=AAAA-MM-DD&ate=AAAA-MM-DD (dias inteiros no fuso local) ou ?dias=N."""
    from datetime import date, datetime, time, timedelta

    bruto_desde = (request.query_params.get("desde") or "").strip()
    bruto_ate = (request.query_params.get("ate") or "").strip()
    if bruto_desde and bruto_ate:
        try:
            d1, d2 = date.fromisoformat(bruto_desde), date.fromisoformat(bruto_ate)
        except ValueError:
            return _dias(request), None, None
        if d1 > d2:
            d1, d2 = d2, d1
        d1 = max(d1, d2 - timedelta(days=MAX_DIAS_PERIODO - 1))
        fuso = timezone.get_current_timezone()
        desde = timezone.make_aware(datetime.combine(d1, time.min), fuso)
        ate = min(timezone.make_aware(datetime.combine(d2, time.max), fuso), timezone.now())
        return (d2 - d1).days + 1, desde, ate
    return _dias(request), None, None


def _dias(request, padrao=7) -> int:
    try:
        return min(31, max(1, int(request.query_params.get("dias") or padrao)))
    except (TypeError, ValueError):
        return padrao


class _DonoView(APIView):
    permission_classes = [IsAuthenticated, IsSaudeDono]


class PainelView(_DonoView):
    def get(self, request):
        from .resumo_service import totais_painel

        pessoas = list(PessoaMonitorada.objects.order_by("-ativo", "nome"))
        linhas = painel(pessoas)
        return Response({"pessoas": linhas, "totais": totais_painel(linhas)})


class MonitoramentoEntregaView(_DonoView):
    """Indicadores técnicos da entrega dos alertas desta conta e das filas do LWK Saúde."""

    def get(self, request):
        from .monitor_service import indicadores

        try:
            horas = min(168, max(1, int(request.query_params.get("horas", 24))))
        except (TypeError, ValueError):
            horas = 24
        return Response(indicadores(contexto_saude(request), horas))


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
        dias, desde, ate = _periodo(request)
        resumo = resumo_pessoa(pessoa, dias, desde, ate)
        ultimo = resumo["ultimo_contato"]
        resumo["ultimo_contato"] = ultimo.isoformat() if ultimo else None
        return Response({"pessoa": pessoa_dict(pessoa), **resumo})


class PessoaMedicoesView(GetObjectMixin, _DonoView):
    """Histórico detalhado de um indicador (?tipo=frequencia_cardiaca), do mais recente para o mais antigo."""

    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        from datetime import timedelta

        from .models import CHAVES_TIPO, Medicao
        from .resumo_service import fora_do_limite, formatar_valor

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        tipo = request.query_params.get("tipo") or ""
        if tipo not in CHAVES_TIPO:
            return _erro("Indicador inválido.")
        dias, desde, ate = _periodo(request)
        ate = ate or timezone.now()
        desde = desde or ate - timedelta(days=dias)
        qs = Medicao.objects.filter(pessoa=pessoa, tipo=tipo, momento__gte=desde, momento__lte=ate).order_by("-momento")
        from .models import AuditoriaMedicao

        editados = set(AuditoriaMedicao.objects.filter(pessoa=pessoa, acao="editado").values_list("medicao_id", flat=True))

        def item(m):
            return {
                "id": m.id,
                "em": m.momento.isoformat() if m.momento else m.fim.isoformat(),
                "inicio": m.inicio.isoformat(),
                "fim": m.fim.isoformat(),
                "valor": formatar_valor(m.tipo, m.valor, m.valor2),
                "detalhe": m.detalhe,
                "origem": m.origem,
                "recebido_em": m.recebido_em.isoformat(),
                "importacao": m.importacao,
                "fonte": m.fonte,
                "observacao": m.observacao,
                "pode_excluir": m.fonte == "manual" and not m.chave.endswith(":fc"),
                "valor_numero": m.valor,
                "valor2_numero": m.valor2,
                "editado": m.id in editados,
                "fora_do_limite": fora_do_limite(pessoa, m.tipo, m.valor, m.valor2),
                "recuperada": m.origem == "recuperacao_historica" or str(m.chave).startswith("recuperacao-fc-alerta-"),
            }

        return paginate_queryset(qs, request, to_representation=item)


class PessoaPressaoView(GetObjectMixin, _DonoView):
    """POST: registra uma pressão medida com aparelho comum (sistólica, diastólica, FC, data, observação)."""

    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def post(self, request, pk):
        from .pressao_service import registrar

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        medicao, mensagem = registrar(pessoa, request.data, fonte="manual", usuario=request.user)
        if mensagem:
            return _erro(mensagem)
        from .alerta_service import agendar_verificacao

        agendar_verificacao(pessoa)
        return Response({"id": medicao.id}, status=status.HTTP_201_CREATED)


class MedicaoDetailView(GetObjectMixin, _DonoView):
    """GET: auditoria · PATCH: corrige registro manual de pressão · DELETE: apaga registro manual."""

    model_class = Medicao
    not_found_message = "Medição não encontrada."

    def get(self, request, pk):
        from .pressao_service import auditoria

        medicao, erro = self.object_or_404(pk)
        if erro:
            return erro
        return Response({"auditoria": auditoria(medicao)})

    def patch(self, request, pk):
        from .pressao_service import editar

        medicao, erro = self.object_or_404(pk)
        if erro:
            return erro
        mensagem = editar(medicao, request.data, request.user)
        if mensagem:
            return _erro(mensagem)
        return Response({"id": medicao.id})

    def delete(self, request, pk):
        from .pressao_service import excluir

        medicao, erro = self.object_or_404(pk)
        if erro:
            return erro
        mensagem = excluir(medicao, request.user)
        if mensagem:
            return _erro(mensagem)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PessoaSonoView(GetObjectMixin, _DonoView):
    """Noites (sessões agrupadas pela data em que acordou), com sessões parciais marcadas."""

    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        from .resumo_service import noites_de_sono

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        dias, desde, ate = _periodo(request)
        return Response(noites_de_sono(pessoa, dias, desde, ate))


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
            from .relatorio_service import nome_arquivo

            dias, desde, ate = _periodo(request)
            resumo = resumo_pessoa(pessoa, dias, desde, ate)
            pdf = gerar_pdf(contexto_saude(request), pessoa, resumo)
        except Exception as exc:
            return resposta_erro_interno(logger, "PDF LWK Saúde", exc, error=MSG_ERRO_PDF)
        nome = nome_arquivo(pessoa, resumo["desde"], resumo["ate"])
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


class DispositivoListView(_DonoView):
    """Todos os celulares pareados da conta, com a pessoa de cada um."""

    def get(self, request):
        from .resumo_service import _ultima_do_relogio, dispositivo_dict

        saida = []
        ultimas = {}
        for d in Dispositivo.objects.select_related("pessoa").order_by("-revogado_em", "pessoa__nome", "-pareado_em"):
            if d.pessoa_id not in ultimas:
                u = _ultima_do_relogio(d.pessoa)
                ultimas[d.pessoa_id] = u.isoformat() if u else None
            saida.append({
                **dispositivo_dict(d),
                "pessoa_id": d.pessoa_id,
                "pessoa": d.pessoa.nome,
                "bateria_minima": d.pessoa.bateria_minima,
                "sem_medicao_horas": d.pessoa.sem_medicao_horas,
                "ultima_do_relogio": ultimas[d.pessoa_id],
            })
        return Response(saida)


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
    """Manda a mensagem de teste só para este contato. {"canal": "whatsapp" | "email" | "ambos"} (padrão: ambos)."""

    model_class = ContatoAlerta
    not_found_message = "Contato não encontrado."

    def post(self, request, pk):
        from .alerta_service import entregar
        from .mensagem_service import assunto, construir, html_email, texto_whatsapp

        contato, erro = self.object_or_404(pk)
        if erro:
            return erro
        if not contato.ativo:
            return _erro("Reative o contato antes de testar.")
        pessoa = PessoaMonitorada.objects.filter(ativo=True).first() or PessoaMonitorada(nome="pessoa monitorada")
        canal = (request.data or {}).get("canal") if isinstance(request.data, dict) else None
        canal = canal if canal in ("whatsapp", "email") else "ambos"
        if canal == "whatsapp" and not contato.whatsapp:
            return _erro("Este contato não tem WhatsApp cadastrado.")
        if canal == "email" and not contato.email:
            return _erro("Este contato não tem e-mail cadastrado.")
        destino = DestinoAlerta(
            contato=contato,
            por_whatsapp=bool(contato.whatsapp) and canal in ("whatsapp", "ambos"),
            por_email=bool(contato.email) and canal in ("email", "ambos"),
        )
        loja = contexto_saude(request)
        from .localizacao_service import extra_ultima_posicao

        pessoa = (
            PessoaMonitorada.objects.filter(destinos__contato=contato, ativo=True).first()
            or pessoa
        )
        extra = {"contato": contato.nome, "teste": True, **extra_ultima_posicao(pessoa)}
        m = construir(pessoa, "teste", conta=loja.nome, extra=extra)
        envios = entregar(loja, [destino], texto_whatsapp(m), assunto(m, pessoa.nome), html_email(m), teste=True)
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


ALERTAS_SAUDE = ("fc_alta", "fc_baixa", "spo2_baixa", "pa_alta", "pa_baixa", "queda", "queda_atrasada", "queda_historica", "queda_local")
ALERTAS_SEGURANCA = ("fora_area", "parou_fora", "trajeto_fora", "voltou_area")
ALERTAS_INFORMATIVOS = ("comunicacao_ok", "medicao_ok", "bateria_ok")


def _categoria(tipo: str) -> str:
    if tipo == "teste":
        return "teste"
    if tipo in ALERTAS_SAUDE:
        return "saude"
    if tipo in ALERTAS_INFORMATIVOS:
        return "informativo"
    return "seguranca" if tipo in ALERTAS_SEGURANCA else "tecnico"


def _situacao_alerta(envios) -> str:
    if not envios:
        return "sem_destino"
    oks = {bool(e.get("ok")) for e in envios}
    if oks == {True}:
        return "enviado"
    return "falhou" if oks == {False} else "parcial"


def _alerta_dict(a: AlertaEnviado) -> dict:
    return {
        "categoria": _categoria(a.tipo),
        "situacao": _situacao_alerta(a.envios),
        "recebido_em": a.recebido_em.isoformat() if a.recebido_em else None,
        "id": a.id,
        "pessoa_id": a.pessoa_id,
        "pessoa": a.pessoa.nome,
        "tipo": a.tipo,
        "tipo_nome": NOME_ALERTA.get(a.tipo, a.tipo),
        "valor": a.valor,
        "medido_em": a.medido_em.isoformat() if a.medido_em else None,
        "criado_em": a.criado_em.isoformat(),
        "envios": a.envios,
        "teste": bool((a.contexto or {}).get("teste")),
    }


class AlertaListView(_DonoView):
    """Filtros: pessoa, desde/ate ou dias, categoria (saude|seguranca|tecnico|informativo), tipo, canal (whatsapp|email), situacao."""

    def get(self, request):
        q = request.query_params
        qs = AlertaEnviado.objects.select_related("pessoa").exclude(tipo="teste").order_by("-criado_em")
        pessoa_id = q.get("pessoa")
        if pessoa_id and str(pessoa_id).isdigit():
            qs = qs.filter(pessoa_id=int(pessoa_id))
        if q.get("dias") or q.get("desde"):
            dias, desde, ate = _periodo(request)
            from datetime import timedelta

            ate = ate or timezone.now()
            qs = qs.filter(criado_em__gte=desde or ate - timedelta(days=dias), criado_em__lte=ate)
        categoria = q.get("categoria")
        if categoria == "saude":
            qs = qs.filter(tipo__in=ALERTAS_SAUDE)
        elif categoria == "seguranca":
            qs = qs.filter(tipo__in=ALERTAS_SEGURANCA)
        elif categoria == "informativo":
            qs = qs.filter(tipo__in=ALERTAS_INFORMATIVOS)
        elif categoria == "tecnico":
            qs = qs.exclude(tipo__in=ALERTAS_SAUDE + ALERTAS_SEGURANCA + ALERTAS_INFORMATIVOS)
        tipo = q.get("tipo")
        if tipo and tipo in NOME_ALERTA:
            qs = qs.filter(tipo=tipo)
        canal = q.get("canal")
        if canal in ("whatsapp", "email"):
            qs = qs.filter(envios__contains=[{"canal": canal}])
        situacao = q.get("situacao")
        if situacao == "sem_destino":
            qs = qs.filter(envios=[])
        elif situacao == "enviado":
            qs = qs.filter(envios__contains=[{"ok": True}]).exclude(envios__contains=[{"ok": False}])
        elif situacao == "falhou":
            qs = qs.filter(envios__contains=[{"ok": False}]).exclude(envios__contains=[{"ok": True}])
        elif situacao == "parcial":
            qs = qs.filter(envios__contains=[{"ok": False}]).filter(envios__contains=[{"ok": True}])
        return paginate_queryset(qs, request, to_representation=_alerta_dict)


class AlertaDetailView(GetObjectMixin, _DonoView):
    """Detalhe do alerta: ocorrência, limites da época, envios por contato e canal e linha do tempo."""

    model_class = AlertaEnviado
    not_found_message = "Alerta não encontrado."

    def get(self, request, pk):
        from .historico_service import detalhe_alerta

        alerta, erro = self.object_or_404(pk)
        if erro:
            return erro
        return Response(detalhe_alerta(alerta))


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
                    str(dados.get("modelo") or ""),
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


class CelularPressaoView(_CelularAutenticadoView):
    """O app do celular registra a pressão do aparelho de braço."""

    def post(self, request):
        from .pressao_service import registrar

        def acao(dispositivo):
            medicao, mensagem = registrar(dispositivo.pessoa, request.data, fonte="manual", dispositivo=dispositivo)
            if mensagem:
                return _erro(mensagem)
            from .alerta_service import agendar_verificacao

            agendar_verificacao(dispositivo.pessoa)
            return Response({"id": medicao.id}, status=status.HTTP_201_CREATED)

        return self.executar(request, acao)


def _admitir_canal_normal(request, view, dispositivo, dados):
    """Canal normal; se ele recusar, FC fora do limite real com limites_ausentes usa a contingência.

    A contingência não consome a reserva cardíaca nem a normal. Medição normal
    com limites ausentes continua no canal normal e não esgota a reserva de 120/h.
    """
    from .prioridade_service import fc_fora_no_lote, limites_ausentes

    bloqueio = _limite_estourado(request, view, DispositivoThrottle)
    if bloqueio is None:
        return None
    if limites_ausentes(dispositivo, dados) and fc_fora_no_lote(dispositivo.pessoa, dados):
        return _limite_estourado(request, view, LimitesAusentesThrottle)
    return bloqueio


class CelularMedicoesView(_CelularAutenticadoView):
    throttle_classes = []

    def post(self, request):
        dados = request.data if isinstance(request.data, dict) else {}

        def acao(dispositivo):
            from .estado_relogio import registrar_rede
            from .localizacao_service import receber as receber_posicoes
            from .prioridade_service import _evento_localizacao

            dados_envio = getattr(request, "_lwk_dados", None)
            if not isinstance(dados_envio, dict):
                dados_envio = dados
                bloqueio_normal = _admitir_canal_normal(request, self, dispositivo, dados_envio)
                if bloqueio_normal is not None:
                    espera = int(str(bloqueio_normal.get("Retry-After") or 0) or 0)
                    _registrar_429(
                        request,
                        (bloqueio_normal.data or {}).get("categoria") or "normal",
                        espera,
                        aceitas=0,
                        pendentes=1,
                        dispositivo_id=dispositivo.id,
                    )
                    return bloqueio_normal
                if _evento_localizacao(dispositivo.pessoa, dados_envio.get("localizacoes")):
                    dados_envio, pendentes, bloqueio = _filtrar_categorias(
                        request, self, dispositivo.pessoa, dados_envio, ["area"],
                    )
                    request._lwk_pendentes = pendentes
                    request._lwk_bloqueio = bloqueio

            # Rota usada e período sem conexão relatado pelo relógio: antes dos alertas (motivo do atraso).
            rede = dados_envio.get("rede") if isinstance(dados_envio.get("rede"), dict) else {}
            registrar_rede(dispositivo.id, rede.get("rota"), rede.get("sem_conexao_desde"), timezone.now())
            # FC simulada pelo relógio de teste: alerta de teste, não vira medição.
            itens = dados_envio.get("medicoes") if isinstance(dados_envio.get("medicoes"), list) else []
            simulados = [i for i in itens if isinstance(i, dict) and i.get("simulado") is True]
            if simulados:
                from .dispositivo_service import _data as _d
                from .teste_service import fc_simulada

                loja_t = loja_saude_por_slug(request.headers.get("X-Lwk-Loja") or "")
                for item in simulados:
                    if loja_t is not None and item.get("tipo") == "frequencia_cardiaca":
                        fc_simulada(loja_t, dispositivo, item, _d(dados_envio.get("enviado_em")))
                itens = [i for i in itens if i not in simulados]
            resultado = receber_medicoes(
                dispositivo,
                itens,
                str(dados_envio.get("versao_app") or ""),
                dados_envio.get("bateria"),
                dados_envio.get("enviado_em"),
                aparelho=dados_envio.get("aparelho"),
                modelo=dados_envio.get("modelo"),
                rota=(rede.get("rota") if isinstance(rede, dict) else None),
            )
            from .frequencia_service import registrar_diagnostico_fc

            diag = dict(dados_envio.get("diagnostico_fc") or {}) if isinstance(dados_envio.get("diagnostico_fc"), dict) else {}
            for campo in ("version_code", "fabricante", "sistema"):
                if dados_envio.get(campo) not in (None, ""):
                    diag[campo] = dados_envio.get(campo)
            confirmacao = dados_envio.get("confirmacao_limites") if isinstance(dados_envio.get("confirmacao_limites"), dict) else None
            if confirmacao:
                diag["confirmacao_limites"] = confirmacao
            # Encaminhamento pelo celular manda o lote sem diagnóstico: não apaga o último registro do relógio.
            if diag:
                registrar_diagnostico_fc(dispositivo, diag)
            resultado["posicoes"] = receber_posicoes(dispositivo, dados_envio.get("localizacoes"))
            from .area_service import config_relogio, pedir_se_incerta, precisa_posicao
            from .localizacao_service import ultima

            pessoa = dispositivo.pessoa
            pedir = precisa_posicao(pessoa)
            if resultado["posicoes"]:
                # Queda recente ainda sem localização: manda a mensagem complementar.
                from .queda_service import posicao_recebida

                loja = loja_saude_por_slug(request.headers.get("X-Lwk-Loja") or "")
                if loja is not None:
                    posicao_recebida(loja, pessoa)
                # Posição em dúvida: pede outra, no máximo uma vez a cada 5 minutos.
                if not pedir and pedir_se_incerta(pessoa, ultima(pessoa)):
                    pedir = "precisao_insuficiente"
            # Configuração de localização (frequência, áreas, reforço): o relógio aplica e confirma a versão.
            if pessoa.localizacao_ativa:
                resultado["localizacao_config"] = config_relogio(pessoa)
            resultado["pedir_posicao"] = bool(pedir)
            aplicada = dados_envio.get("config_localizacao")
            if isinstance(aplicada, dict) and isinstance(aplicada.get("versao"), str):
                dispositivo.config_local_aplicada = {
                    "versao": aplicada["versao"][:20],
                    "intervalo_s": aplicada.get("intervalo_s") if isinstance(aplicada.get("intervalo_s"), int) else None,
                    "areas": aplicada.get("areas") if isinstance(aplicada.get("areas"), int) else None,
                    "geofence": aplicada.get("geofence") if isinstance(aplicada.get("geofence"), str) else "",
                    "em": timezone.now().isoformat(),
                }
                dispositivo.save(update_fields=["config_local_aplicada"])
            permissoes = dados_envio.get("permissoes")
            permitida = permissoes.get("localizacao") if isinstance(permissoes, dict) else None
            if isinstance(permitida, bool) and dispositivo.localizacao_permitida is not permitida:
                dispositivo.localizacao_permitida = permitida
                dispositivo.save(update_fields=["localizacao_permitida"])
            from .alerta_service import agendar_verificacao
            from .dispositivo_service import _data as _data_iso

            agendar_verificacao(dispositivo.pessoa, enviado_aparelho_em=_data_iso(dados_envio.get("enviado_em")))
            parcial = _resposta_parcial(
                getattr(request, "_lwk_bloqueio", None),
                resultado,
                getattr(request, "_lwk_pendentes", []),
            )
            if parcial is not None:
                espera = int(str(parcial.get("Retry-After") or 0) or 0)
                aceitas = parcial.data.get("aceitas") if isinstance(parcial.data, dict) else []
                pendentes = parcial.data.get("pendentes") if isinstance(parcial.data, dict) else []
                _registrar_429(
                    request,
                    (parcial.data or {}).get("categoria") or "",
                    espera,
                    aceitas=len(aceitas or []),
                    pendentes=len(pendentes or []),
                    dispositivo_id=dispositivo.id,
                )
                return parcial
            _registrar_recuperacao_429(request, dispositivo)
            return Response(resultado)

        return self.executar(request, acao)


# --- Relógio com envio direto ------------------------------------------------------------

class RelogioSolicitarView(_CelularView):
    """O relógio registra o código que mostra na tela (sem login)."""

    throttle_classes = [PareamentoThrottle]

    def post(self, request):
        from .relogio_service import solicitar

        dados = request.data if isinstance(request.data, dict) else {}
        try:
            solicitar(dados.get("codigo"), dados.get("segredo"), dados.get("modelo") or "", dados.get("versao_app") or "")
        except ErroPareamento as exc:
            return _erro(str(exc))
        return Response({"status": "pendente"}, status=status.HTTP_201_CREATED)


class RelogioConsultarView(_CelularView):
    """O relógio pergunta se o responsável já digitou o código no painel."""

    throttle_classes = [RelogioConsultaThrottle]

    def post(self, request):
        from .relogio_service import consultar

        dados = request.data if isinstance(request.data, dict) else {}
        return Response(consultar(dados.get("codigo"), dados.get("segredo")))


def _categoria_throttle(throttle_cls):
    nome = getattr(throttle_cls, "scope", "") or ""
    return {
        "saude_dispositivo": "normal",
        "saude_prioridade": "fc",
        "saude_local_evento": "area",
        "saude_bateria": "bateria",
        "saude_limites_ausentes": "fc",
        "saude_evento": "queda",
    }.get(nome, "normal")


def _registrar_429(request, categoria, espera, aceitas=0, pendentes=0, dispositivo_id=None):
    """Log técnico do 429. Sem token e sem conteúdo clínico."""
    prazo = ""
    if espera:
        prazo = (timezone.now() + timedelta(seconds=max(1, int(espera)))).isoformat()
    logger.warning(
        "lwk_saude_429 endpoint=%s categoria=%s retry_after=%s prazo=%s aceitas=%s pendentes=%s dispositivo=%s",
        getattr(request, "path", ""),
        categoria or "",
        int(espera or 0),
        prazo,
        int(aceitas or 0),
        int(pendentes or 0),
        dispositivo_id or "",
    )
    if dispositivo_id:
        cache.set(f"lwk_saude_429:{dispositivo_id}", categoria or "normal", 3600)


def _registrar_recuperacao_429(request, dispositivo):
    chave = f"lwk_saude_429:{dispositivo.id}"
    categoria = cache.get(chave)
    if not categoria:
        return
    cache.delete(chave)
    logger.warning(
        "lwk_saude_429_recuperado endpoint=%s categoria=%s dispositivo=%s resultado=aceito",
        getattr(request, "path", ""),
        categoria,
        dispositivo.id,
    )


def _limite_estourado(request, view, throttle_cls):
    """Aplica a reserva do tipo já validado. 429 com Retry-After; o canal normal não entra aqui."""
    throttle = throttle_cls()
    if throttle.allow_request(request, view):
        return None
    espera = throttle.wait()
    categoria = _categoria_throttle(throttle_cls)
    resposta = Response(
        {
            "error": "Muitos envios seguidos; tenta de novo depois.",
            "categoria": categoria,
        },
        status=status.HTTP_429_TOO_MANY_REQUESTS,
    )
    if espera:
        resposta["Retry-After"] = str(max(1, int(espera)))
    return resposta


def _copiar_dados(dados):
    return dict(dados) if isinstance(dados, dict) else {}


def _filtrar_categorias(request, view, pessoa, dados, categorias):
    """Consome a cota de cada categoria e retira do lote o que não couber.

    A FC fora do limite segue mesmo se localização ou bateria estiverem esgotadas.
    Localização e bateria respeitam as próprias cotas. O que não foi gravado
    permanece pendente: a resposta não pode ser 200 enquanto as versões antigas
    apagam o lote inteiro nesse código.
    """
    from .prioridade_service import _bpm_fora

    throttles = {
        "fc": PrioridadeThrottle,
        "bateria": BateriaCriticaThrottle,
        "area": LocalizacaoEventoThrottle,
    }
    filtrado = _copiar_dados(dados)
    bloqueio = None
    pendentes = []
    for cat in categorias:
        throttle_cls = throttles.get(cat)
        if throttle_cls is None:
            continue
        atual = _limite_estourado(request, view, throttle_cls)
        if atual is None:
            continue
        pendentes.append(cat)
        if bloqueio is None:
            bloqueio = atual
        if cat == "fc":
            medicoes = filtrado.get("medicoes") if isinstance(filtrado.get("medicoes"), list) else []
            filtrado["medicoes"] = [item for item in medicoes if not _bpm_fora(pessoa, item)]
        elif cat == "area":
            filtrado["localizacoes"] = []
        elif cat == "bateria":
            filtrado["bateria"] = None
    return filtrado, pendentes, bloqueio


def _resposta_parcial(bloqueio, resultado, pendentes):
    """HTTP 429: versões antigas mantêm a fila. aceitas informa o que já foi gravado."""
    if bloqueio is None:
        return None
    dados = dict(resultado or {})
    dados["error"] = "Muitos envios seguidos; tenta de novo depois."
    dados["pendentes"] = list(pendentes)
    if pendentes:
        dados["categoria"] = pendentes[0]
    bloqueio.data = dados
    return bloqueio


class CelularPrioridadeView(CelularMedicoesView):
    """FC alta/baixa, bateria crítica e evento de localização. Cada tipo usa a própria reserva."""

    throttle_classes = []

    def post(self, request):
        dados = request.data if isinstance(request.data, dict) else {}

        def acao(dispositivo):
            from .prioridade_service import categorias_prioritarias, pedido_prioritario

            ok, motivo = pedido_prioritario(dispositivo.pessoa, dados)
            if not ok:
                resposta = _erro(motivo, status.HTTP_400_BAD_REQUEST)
                resposta.data["usar_rota"] = "/api/lwk-saude/celular/medicoes/"
                return resposta
            cats = categorias_prioritarias(dispositivo.pessoa, dados)
            if not cats:
                return _erro("Este envio não é um evento prioritário.", status.HTTP_400_BAD_REQUEST)
            filtrado, pendentes, bloqueio = _filtrar_categorias(
                request, self, dispositivo.pessoa, dados, cats,
            )
            request._lwk_dados = filtrado
            request._lwk_pendentes = pendentes
            request._lwk_bloqueio = bloqueio
            if pendentes and not (
                (filtrado.get("medicoes") or [])
                or (filtrado.get("localizacoes") or [])
                or filtrado.get("bateria")
            ):
                espera = int(str(bloqueio.get("Retry-After") or 0) or 0)
                _registrar_429(
                    request,
                    (bloqueio.data or {}).get("categoria") or (pendentes[0] if pendentes else ""),
                    espera,
                    aceitas=0,
                    pendentes=len(pendentes),
                    dispositivo_id=dispositivo.id,
                )
                return bloqueio
            return super(CelularPrioridadeView, self).post(request)

        return self.executar(request, acao)


class CelularEventoView(_CelularAutenticadoView):
    """Evento do relógio (queda): grava, enfileira e responde. Não espera os envios terminarem."""

    throttle_classes = [EventoThrottle]

    def post(self, request):
        from .relogio_service import registrar_evento

        loja = loja_saude_por_slug(request.headers.get("X-Lwk-Loja") or "")

        def acao(dispositivo):
            return Response(registrar_evento(loja, dispositivo, request.data))

        return self.executar(request, acao)


class PessoaRelogioView(GetObjectMixin, _DonoView):
    """POST {codigo}: liga o relógio que mostra este código à pessoa."""

    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def post(self, request, pk):
        from .relogio_service import vincular
        from .resumo_service import dispositivo_dict

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        codigo = request.data.get("codigo") if isinstance(request.data, dict) else None
        try:
            dispositivo = vincular(contexto_saude(request), pessoa, codigo)
        except ErroPareamento as exc:
            return _erro(str(exc))
        return Response(dispositivo_dict(dispositivo), status=status.HTTP_201_CREATED)


class PessoaLocalizacaoView(GetObjectMixin, _DonoView):
    """GET: situação (autorização, última posição, áreas). PATCH {ativa, aceite}: liga/desliga."""

    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        from .localizacao_service import situacao

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        return Response(situacao(pessoa))

    def patch(self, request, pk):
        from .localizacao_service import autorizar, salvar_monitoramento, situacao

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        dados = request.data if isinstance(request.data, dict) else {}
        if "ativa" in dados:
            mensagem = autorizar(pessoa, dados.get("ativa"), dados.get("aceite"), request.user)
            if mensagem:
                return _erro(mensagem)
        if isinstance(dados.get("monitoramento"), dict):
            mensagem = salvar_monitoramento(pessoa, dados["monitoramento"])
            if mensagem:
                return _erro(mensagem)
        if dados.get("encerrar_reforco") is True:
            from .area_service import encerrar_reforco

            encerrar_reforco(pessoa, _usuario(request) or "quem administra a conta")
        return Response(situacao(pessoa))


class PessoaAreasView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def post(self, request, pk):
        from .localizacao_service import area_dict, salvar_area

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        area, mensagem = salvar_area(pessoa, request.data)
        if mensagem:
            return _erro(mensagem)
        return Response(area_dict(area), status=status.HTTP_201_CREATED)


class AreaDetailView(GetObjectMixin, _DonoView):
    model_class = AreaSegura
    not_found_message = "Área não encontrada."

    def patch(self, request, pk):
        from .localizacao_service import area_dict, salvar_area

        area, erro = self.object_or_404(pk)
        if erro:
            return erro
        area, mensagem = salvar_area(area.pessoa, request.data, area)
        if mensagem:
            return _erro(mensagem)
        return Response(area_dict(area))

    def delete(self, request, pk):
        area, erro = self.object_or_404(pk)
        if erro:
            return erro
        from .area_service import area_alterada

        # Excluir a área onde a pessoa está não pode virar "saída da área".
        area_alterada(area)
        area.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BuscarEnderecoView(_DonoView):
    """?q=endereço -> até 5 resultados com coordenadas."""

    def get(self, request):
        from .localizacao_service import buscar_endereco

        try:
            return Response(buscar_endereco(request.query_params.get("q") or ""))
        except ErroPareamento as exc:
            return _erro(str(exc))


# ---------- envio automático de relatório ----------

class PessoaEnviosRelatorioView(GetObjectMixin, _DonoView):
    """GET: envios automáticos da pessoa · POST: cria um."""

    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        from .relatorio_envio_service import envio_dict

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        return Response([envio_dict(e) for e in EnvioRelatorio.objects.filter(pessoa=pessoa)])

    def post(self, request, pk):
        from datetime import time

        from .relatorio_envio_service import aplicar_envio, envio_dict

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        envio = EnvioRelatorio(pessoa=pessoa, loja_id=pessoa.loja_id, hora=time(8, 0))
        mensagem = aplicar_envio(envio, request.data)
        if mensagem:
            return _erro(mensagem)
        envio.save()
        return Response(envio_dict(envio), status=status.HTTP_201_CREATED)


class EnvioRelatorioDetailView(GetObjectMixin, _DonoView):
    model_class = EnvioRelatorio
    not_found_message = "Envio automático não encontrado."

    def patch(self, request, pk):
        from .relatorio_envio_service import aplicar_envio, envio_dict

        envio, erro = self.object_or_404(pk)
        if erro:
            return erro
        mensagem = aplicar_envio(envio, request.data)
        if mensagem:
            return _erro(mensagem)
        envio.save()
        return Response(envio_dict(envio))

    def delete(self, request, pk):
        envio, erro = self.object_or_404(pk)
        if erro:
            return erro
        envio.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EnvioRelatorioAgoraView(GetObjectMixin, _DonoView):
    """Manda o relatório agora (teste), sem mudar a agenda."""

    model_class = EnvioRelatorio
    not_found_message = "Envio automático não encontrado."

    def post(self, request, pk):
        from .relatorio_envio_service import enviar_agora, envio_dict

        envio, erro = self.object_or_404(pk)
        if erro:
            return erro
        try:
            enviar_agora(contexto_saude(request), envio, usuario=_usuario(request))
        except Exception as exc:
            return resposta_erro_interno(logger, "Relatório automático LWK Saúde", exc, error=MSG_ERRO_PDF)
        return Response(envio_dict(envio))


class RelatorioLinkView(_CelularView):
    """Link seguro do WhatsApp: abre o PDF sem login. Assinado e com validade (relatorio_envio_service.DIAS_LINK)."""

    throttle_classes = [RelatorioLinkThrottle]

    def get(self, request, token):
        from .relatorio_envio_service import pdf_do_link

        try:
            arquivo = pdf_do_link(token)
        except Exception as exc:
            return resposta_erro_interno(logger, "Link do relatório LWK Saúde", exc, error=MSG_ERRO_PDF)
        if arquivo is None:
            return HttpResponse(
                "Link vencido ou inválido. Peça um relatório novo para quem cuida da conta LWK Saúde.",
                status=404,
                content_type="text/plain; charset=utf-8",
            )
        pdf, nome = arquivo
        resposta = HttpResponse(pdf, content_type="application/pdf")
        resposta["Content-Disposition"] = f'inline; filename="{nome}"'
        resposta["Cache-Control"] = "no-store"
        resposta["X-Robots-Tag"] = "noindex"
        return resposta


# ---------- Etapa B2: reenvio, confirmação do familiar, histórico de relatórios ----------

class AlertaReenviarView(GetObjectMixin, _DonoView):
    """POST {contato_id, canais: ["whatsapp","email"], motivo, aceitar_risco}: reenvia o alerta (mesma ocorrência)."""

    model_class = AlertaEnviado
    not_found_message = "Alerta não encontrado."

    def post(self, request, pk):
        from .entrega_service import ErroReenvio, reenviar
        from .historico_service import detalhe_alerta

        alerta, erro = self.object_or_404(pk)
        if erro:
            return erro
        dados = request.data if isinstance(request.data, dict) else {}
        try:
            reenviar(
                contexto_saude(request), alerta, dados.get("contato_id"), dados.get("canais"), dados.get("motivo"),
                _usuario(request), aceitar_risco=dados.get("aceitar_risco") is True,
            )
        except ErroReenvio as exc:
            return Response({"error": str(exc), "codigo": exc.codigo}, status=status.HTTP_409_CONFLICT if exc.codigo != "invalido" else status.HTTP_400_BAD_REQUEST)
        alerta.refresh_from_db()
        return Response(detalhe_alerta(alerta))


class PessoaModoTesteEncerrarView(GetObjectMixin, _DonoView):
    """POST: encerra agora o modo de teste da pessoa (quem administra a conta). Fica na auditoria com o nome.
    Os avisos técnicos reais ainda ativos são enviados a todos na próxima rodada (até 1 min), sem duplicar."""

    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def post(self, request, pk):
        from .teste_service import desativar_modo_teste, modo_teste_ate, situacao_modo_teste

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        if modo_teste_ate(pessoa.loja_id, pessoa.id) is not None:
            desativar_modo_teste(pessoa.loja_id, pessoa.id, _usuario(request) or "quem administra a conta")
        return Response(situacao_modo_teste(pessoa))


class ConfirmacaoRevogarView(GetObjectMixin, _DonoView):
    model_class = ConfirmacaoLink
    not_found_message = "Link não encontrado."

    def post(self, request, pk):
        from .confirmacao_service import revogar

        link, erro = self.object_or_404(pk)
        if erro:
            return erro
        revogar(link, f"Revogado por {_usuario(request) or 'quem administra a conta'}.")
        return Response({"revogado_em": link.revogado_em.isoformat()})


class ConfirmarPublicoView(_CelularView):
    """Página do familiar (sem login). GET só mostra; registrar exige POST com a ação escolhida."""

    throttle_classes = [ConfirmacaoThrottle]

    def _resposta(self, html, codigo=200):
        r = HttpResponse(html, status=codigo, content_type="text/html; charset=utf-8")
        r["Cache-Control"] = "no-store"
        r["X-Robots-Tag"] = "noindex, nofollow"
        r["Referrer-Policy"] = "no-referrer"
        r["X-Frame-Options"] = "DENY"
        from .confirmacao_service import CSP_PAGINA

        r["Content-Security-Policy"] = CSP_PAGINA
        return r

    def _link(self, loja_id, token):
        from superadmin.models import Loja

        from .confirmacao_service import validar
        from .permissions import loja_e_saude

        loja = Loja.objects.select_related("tipo_loja").filter(id=loja_id, is_active=True).first()
        if loja is None or not loja_e_saude(loja):
            return None, None, "Link inválido."
        return (loja, *validar_em(loja, token, validar))

    def get(self, request, loja_id, token):
        from .confirmacao_service import pagina_erro, pagina_link

        loja, link, motivo = self._link(loja_id, token)
        if link is None:
            return self._resposta(pagina_erro(motivo), 404)
        with contexto_da_loja(loja):
            return self._resposta(pagina_link(link))

    def post(self, request, loja_id, token):
        from .confirmacao_service import pagina_erro, pagina_link, pagina_obrigado, registrar

        loja, link, motivo = self._link(loja_id, token)
        if link is None:
            return self._resposta(pagina_erro(motivo), 404)
        acao = str((request.data or {}).get("acao") or "")
        with contexto_da_loja(loja):
            if registrar(link, acao) is None:
                return self._resposta(pagina_link(link), 400)
            return self._resposta(pagina_obrigado(acao))


class ConfirmarCurtoView(ConfirmarPublicoView):
    """Mesmo link, endereço curto: /api/c/<conta>.<token>/."""

    def get(self, request, codigo):
        from .confirmacao_service import separar_codigo

        loja_id, token = separar_codigo(codigo)
        return super().get(request, loja_id or 0, token)

    def post(self, request, codigo):
        from .confirmacao_service import separar_codigo

        loja_id, token = separar_codigo(codigo)
        return super().post(request, loja_id or 0, token)


def validar_em(loja, token, validar):
    """Valida o token dentro do schema da conta."""
    with contexto_da_loja(loja):
        link, motivo = validar(token)
        if link is not None:
            # Carrega o que a página usa antes de sair do contexto.
            _ = link.alerta.pessoa.nome
        return link, motivo


class PessoaRelatoriosEnviadosView(GetObjectMixin, _DonoView):
    """Histórico de envios de relatório da pessoa (últimos 100)."""

    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        from .models import RelatorioEnviado
        from .relatorio_envio_service import registro_dict

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        qs = RelatorioEnviado.objects.filter(pessoa=pessoa).select_related("pessoa").prefetch_related("itens")[:100]
        return Response([registro_dict(r) for r in qs])


class RelatorioEnviadoPdfView(GetObjectMixin, _DonoView):
    """PDF do relatório enviado (gerado de novo com o mesmo período e indicadores)."""

    model_class = RelatorioEnviado
    not_found_message = "Relatório não encontrado."

    def get(self, request, pk):
        from .relatorio_envio_service import DocumentoIndisponivel, pdf_para_ver

        rel, erro = self.object_or_404(pk)
        if erro:
            return erro
        try:
            pdf, nome, original = pdf_para_ver(contexto_saude(request), rel)
        except DocumentoIndisponivel as exc:
            return _erro(str(exc), status.HTTP_409_CONFLICT)
        except Exception as exc:
            return resposta_erro_interno(logger, "PDF do histórico LWK Saúde", exc, error=MSG_ERRO_PDF)
        r = HttpResponse(pdf, content_type="application/pdf")
        # A tela avisa quando não é o documento original.
        r["X-Documento-Original"] = "sim" if original else "nao"
        disp = "inline" if request.query_params.get("ver") == "1" else "attachment"
        r["Content-Disposition"] = f'{disp}; filename="{nome}"'
        r["Cache-Control"] = "no-store"
        return r


class RelatorioEnviadoReenviarView(GetObjectMixin, _DonoView):
    model_class = RelatorioEnviado
    not_found_message = "Relatório não encontrado."

    def post(self, request, pk):
        from .relatorio_envio_service import registro_dict, reenviar_registro

        rel, erro = self.object_or_404(pk)
        if erro:
            return erro
        try:
            novo = reenviar_registro(contexto_saude(request), rel, _usuario(request))
        except Exception as exc:
            return resposta_erro_interno(logger, "Reenvio de relatório LWK Saúde", exc, error=MSG_ERRO_PDF)
        if novo is None:
            return _erro("Este relatório não tem destinatários para reenviar.")
        return Response(registro_dict(novo), status=status.HTTP_201_CREATED)


class RelatorioEnviadoNovaVersaoView(GetObjectMixin, _DonoView):
    """Gera uma versão atualizada do relatório (não substitui nem envia)."""

    model_class = RelatorioEnviado
    not_found_message = "Relatório não encontrado."

    def post(self, request, pk):
        from .relatorio_envio_service import nova_versao, registro_dict

        rel, erro = self.object_or_404(pk)
        if erro:
            return erro
        try:
            nova = nova_versao(contexto_saude(request), rel, _usuario(request))
        except Exception as exc:
            return resposta_erro_interno(logger, "Nova versão de relatório LWK Saúde", exc, error=MSG_ERRO_PDF)
        return Response(registro_dict(nova), status=status.HTTP_201_CREATED)


class BannerPublicoView(_CelularView):
    """Banner institucional do WhatsApp. Sem dado de pessoa; a Evolution busca esta URL."""

    def get(self, request):
        from .interativa_service import BANNER_ARQUIVO

        if not BANNER_ARQUIVO.is_file():
            return HttpResponse(status=404)
        resp = FileResponse(BANNER_ARQUIVO.open("rb"), content_type="image/png")
        resp["Cache-Control"] = "public, max-age=86400"
        return resp


class ConfiguracaoMensagemView(_DonoView):
    """Liga ou desliga botões e banner dos alertas e do teste."""

    def get(self, request):
        from .interativa_service import ler_config, url_banner

        loja = contexto_saude(request)
        cfg = ler_config(loja.id)
        return Response({
            "mensagens_interativas": cfg.mensagens_interativas,
            "banner": cfg.banner,
            "somente_teste": cfg.somente_teste,
            "banner_url": url_banner(),
        })

    def patch(self, request):
        from .interativa_service import salvar_config, url_banner

        loja = contexto_saude(request)
        dados = request.data if isinstance(request.data, dict) else {}
        cfg = salvar_config(loja.id, dados)
        return Response({
            "mensagens_interativas": cfg.mensagens_interativas,
            "banner": cfg.banner,
            "somente_teste": cfg.somente_teste,
            "banner_url": url_banner(),
        })


class MensagemReferenciaView(_DonoView):
    """Prévia da mensagem de teste: texto tradicional e o que o WhatsApp recebe com botão."""

    def get(self, request):
        from .interativa_service import ler_config, preparar, url_banner
        from .mensagem_service import construir, texto_whatsapp

        loja = contexto_saude(request)
        pessoa = PessoaMonitorada.objects.filter(ativo=True).first() or PessoaMonitorada(nome="pessoa monitorada")
        extra = {"contato": "contato de alerta", "teste": True}
        try:
            from .localizacao_service import extra_ultima_posicao

            extra.update(extra_ultima_posicao(pessoa) if getattr(pessoa, "id", None) else {})
        except Exception:
            pass
        texto = texto_whatsapp(construir(pessoa, "teste", conta=loja.nome, extra=extra))
        corpo, botoes = preparar(texto)
        cfg = ler_config(loja.id)
        return Response({
            "texto": texto,
            "texto_botao": corpo,
            "botoes": botoes,
            "banner": cfg.banner,
            "banner_url": url_banner(),
            "somente_teste": cfg.somente_teste,
            "mensagens_interativas": cfg.mensagens_interativas,
        })


class MensagemTesteContaView(_DonoView):
    """Envia a mensagem de teste para um contato autorizado."""

    def post(self, request):
        contato_id = (request.data or {}).get("contato_id") if isinstance(request.data, dict) else None
        try:
            contato_id = int(contato_id)
        except (TypeError, ValueError):
            return _erro("Escolha o contato que vai receber o teste.")
        return ContatoTesteView().post(request, contato_id)
