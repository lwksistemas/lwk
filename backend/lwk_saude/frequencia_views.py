"""API do módulo de frequência cardíaca. Só o dono da conta LWK Saúde."""
import hashlib
import logging

from django.http import HttpResponse
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from core.api_support import MSG_ERRO_PDF, GetObjectMixin, resposta_erro_interno

from .frequencia_service import (
    csv_historico,
    diagnostico_tecnico,
    episodios_detalhados,
    historico_item,
    medicoes_canonicas,
    atualizar_sintoma,
    desfazer_periodo_excluido,
    registrar_atividade_declarada,
    registrar_comparacao,
    registrar_periodo_excluido,
    registrar_sintoma,
    registrar_uso_exclusivo,
    resolver_periodo,
    uso_relogio_dict,
    visao_geral,
    _exame_dict,
    _janelas,
    _lado_minuto,
    _sintoma_dict,
)
from .models import (
    ComparacaoFrequencia,
    ExameCardiaco,
    PeriodoExcluidoRelatorio,
    PessoaMonitorada,
    RelatorioFrequencia,
    SintomaFrequencia,
    TIPOS_EXAME_FC,
    TIPOS_RELATORIO_FC,
)
from .permissions import contexto_saude
from .views import _DonoView, _erro, _usuario

logger = logging.getLogger(__name__)
MAX_PDF = 10 * 1024 * 1024
TIPOS_EXAME = {c for c, _ in TIPOS_EXAME_FC}
TIPOS_PDF = {c for c, _ in TIPOS_RELATORIO_FC}


def _uso_medico(request, padrao=False):
    bruto = request.query_params.get("uso_medico")
    if bruto is None or bruto == "":
        return padrao
    return bruto in ("1", "true", "sim")


def _periodo_ou_erro(request):
    try:
        return resolver_periodo(request.query_params), None
    except ValueError as exc:
        return None, _erro(str(exc))


class PessoaFrequenciaView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        periodo, erro = _periodo_ou_erro(request)
        if erro:
            return erro
        agrupamento = request.query_params.get("agrupamento") or 5
        uso_medico = _uso_medico(request, padrao=True)
        return Response(visao_geral(pessoa, periodo, agrupamento, uso_medico=uso_medico))


class PessoaFrequenciaHistoricoView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        periodo, erro = _periodo_ou_erro(request)
        if erro:
            return erro
        uso_medico = _uso_medico(request, padrao=True)
        itens = medicoes_canonicas(pessoa, periodo["desde"], periodo["ate"], uso_medico=uso_medico)
        fonte = (request.query_params.get("fonte") or "").strip()
        if fonte:
            itens = [m for m in itens if m.fonte == fonte]
        situacao = (request.query_params.get("situacao") or "").strip()
        if situacao == "fora":
            itens = [m for m in itens if _lado_minuto(pessoa, m) is not None]
        elif situacao == "acima":
            itens = [m for m in itens if _lado_minuto(pessoa, m) == "alta"]
        elif situacao == "abaixo":
            itens = [m for m in itens if _lado_minuto(pessoa, m) == "baixa"]
        elif situacao == "dentro":
            itens = [m for m in itens if _lado_minuto(pessoa, m) is None]
        busca = (request.query_params.get("q") or "").strip().lower()
        if busca:
            itens = [m for m in itens if busca in (m.origem or "").lower() or busca in (m.aparelho or "").lower()]
        ordem = request.query_params.get("ordem") or "-momento"
        if ordem.lstrip("-") not in ("momento", "valor", "recebido_em"):
            ordem = "-momento"
        reverso = ordem.startswith("-")
        campo = ordem.lstrip("-")
        itens = sorted(itens, key=lambda m: (getattr(m, campo) or m.momento, m.id), reverse=reverso)
        sonos = _janelas(pessoa, "sono", periodo["desde"], periodo["ate"])
        exercicios = _janelas(pessoa, "exercicio", periodo["desde"], periodo["ate"])
        representacao = lambda m: historico_item(pessoa, m, sonos, exercicios)
        if (request.query_params.get("all") or "").strip().lower() in ("1", "true", "yes"):
            return Response([representacao(m) for m in itens])
        try:
            page = max(1, int(request.query_params.get("page") or 1))
        except (ValueError, TypeError):
            page = 1
        try:
            page_size = min(200, max(1, int(request.query_params.get("page_size") or 50)))
        except (ValueError, TypeError):
            page_size = 50
        total = len(itens)
        total_pages = max(1, (total + page_size - 1) // page_size) if total else 1
        if page > total_pages:
            page = total_pages
        offset = (page - 1) * page_size
        return Response({
            "count": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "results": [representacao(m) for m in itens[offset:offset + page_size]],
        })


class PessoaFrequenciaEpisodiosView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        periodo, erro = _periodo_ou_erro(request)
        if erro:
            return erro
        uso_medico = _uso_medico(request, padrao=True)
        return Response({"criterios": visao_geral(pessoa, periodo, uso_medico=uso_medico)["criterios_episodio"], "episodios": episodios_detalhados(pessoa, periodo, uso_medico=uso_medico)})

    def post(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        item, mensagem = registrar_atividade_declarada(pessoa, request.data, _usuario(request))
        if mensagem:
            return _erro(mensagem)
        return Response({"id": item.id, "episodio_chave": item.episodio_chave, "atividade": item.atividade}, status=status.HTTP_201_CREATED)


class PessoaFrequenciaSintomasView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        periodo, erro = _periodo_ou_erro(request)
        if erro:
            return erro
        itens = SintomaFrequencia.objects.filter(pessoa=pessoa, momento__gte=periodo["desde"], momento__lte=periodo["ate"])
        automaticos = []
        for tipo, nome in (("sono", "Sono identificado automaticamente"), ("exercicio", "Exercício identificado automaticamente")):
            for janela in _janelas(pessoa, tipo, periodo["desde"], periodo["ate"]):
                automaticos.append({
                    "tipo": tipo,
                    "nome": nome,
                    "inicio": janela.inicio.isoformat() if janela.inicio else None,
                    "fim": (janela.fim or janela.inicio).isoformat() if (janela.fim or janela.inicio) else None,
                })
        return Response({"declarados": [_sintoma_dict(s) for s in itens], "automaticos": automaticos})

    def post(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        sintoma, mensagem = registrar_sintoma(pessoa, request.data, _usuario(request))
        if mensagem:
            return _erro(mensagem)
        return Response(_sintoma_dict(sintoma), status=status.HTTP_201_CREATED)


class SintomaFrequenciaDetailView(GetObjectMixin, _DonoView):
    model_class = SintomaFrequencia
    not_found_message = "Sintoma não encontrado."

    def patch(self, request, pk):
        sintoma, erro = self.object_or_404(pk)
        if erro:
            return erro
        item, mensagem = atualizar_sintoma(sintoma, request.data, _usuario(request))
        if mensagem:
            return _erro(mensagem)
        return Response(_sintoma_dict(item))


class PessoaFrequenciaExamesView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        return Response([_exame_dict(e) for e in ExameCardiaco.objects.filter(pessoa=pessoa)])

    def post(self, request, pk):
        from datetime import date

        from core.media_storage import media_upload

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        tipo = request.data.get("tipo") or ""
        if tipo not in TIPOS_EXAME:
            return _erro("Informe o tipo de exame.")
        titulo = str(request.data.get("titulo") or "").strip()[:160]
        if not titulo:
            return _erro("Informe o título do exame.")
        arquivo = request.FILES.get("arquivo")
        if not arquivo:
            return _erro("Anexe o PDF do exame.")
        conteudo = arquivo.read()
        if len(conteudo) > MAX_PDF:
            return _erro("O PDF deve ter no máximo 10 MB.")
        if not conteudo.startswith(b"%PDF"):
            return _erro("Envie um arquivo PDF.")
        realizado = request.data.get("realizado_em") or None
        if realizado:
            try:
                realizado = date.fromisoformat(str(realizado))
            except ValueError:
                return _erro("Data do exame inválida.")
        sha = hashlib.sha256(conteudo).hexdigest()
        url = media_upload(contexto_saude(request), conteudo, filename=f"{sha[:32]}.pdf", folder=f"lwk-saude-exames-p{pessoa.id}/pdf")
        if not url:
            return _erro("Não foi possível guardar o PDF na pasta privada da conta.")
        exame = ExameCardiaco(
            pessoa=pessoa,
            tipo=tipo,
            titulo=titulo,
            realizado_em=realizado,
            observacoes=str(request.data.get("observacoes") or "")[:2000],
            documento_url=url,
            documento_sha256=sha,
            documento_tamanho=len(conteudo),
            nome_arquivo=str(getattr(arquivo, "name", "exame.pdf"))[:180],
            usuario=_usuario(request),
        )
        exame.save()
        return Response(_exame_dict(exame), status=status.HTTP_201_CREATED)


class ExameCardiacoArquivoView(GetObjectMixin, _DonoView):
    model_class = ExameCardiaco
    not_found_message = "Exame não encontrado."

    def get(self, request, pk):
        from core.media_storage import media_baixar_arquivo

        exame, erro = self.object_or_404(pk)
        if erro:
            return erro
        pdf = media_baixar_arquivo(exame.documento_url) if exame.documento_url else None
        if not pdf:
            return _erro("Não foi possível ler o exame guardado.", status.HTTP_404_NOT_FOUND)
        if hashlib.sha256(pdf).hexdigest() != exame.documento_sha256:
            return _erro("O arquivo guardado não confere com o original.", status.HTTP_409_CONFLICT)
        resposta = HttpResponse(pdf, content_type="application/pdf")
        inline = (request.query_params.get("inline") or "") in ("1", "true", "sim")
        disposicao = "inline" if inline else "attachment"
        resposta["Content-Disposition"] = f'{disposicao}; filename="{exame.nome_arquivo or "exame.pdf"}"'
        resposta["Cache-Control"] = "no-store"
        return resposta

    def delete(self, request, pk):
        exame, erro = self.object_or_404(pk)
        if erro:
            return erro
        exame.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PessoaFrequenciaDiagnosticoView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        periodo, erro = _periodo_ou_erro(request)
        if erro:
            return erro
        return Response(diagnostico_tecnico(pessoa, periodo, request.query_params))

    def post(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        item, mensagem = registrar_comparacao(pessoa, request.data, _usuario(request))
        if mensagem:
            return _erro(mensagem)
        return Response({"id": item.id}, status=status.HTTP_201_CREATED)


class PessoaFrequenciaCsvView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        periodo, erro = _periodo_ou_erro(request)
        if erro:
            return erro
        uso_medico = _uso_medico(request, padrao=True)
        csv = csv_historico(pessoa, periodo, uso_medico=uso_medico)
        resposta = HttpResponse(csv, content_type="text/csv; charset=utf-8")
        resposta["Content-Disposition"] = 'attachment; filename="frequencia_cardiaca.csv"'
        resposta["Cache-Control"] = "no-store"
        return resposta


class PessoaFrequenciaPdfView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        from .frequencia_relatorio_service import gerar_pdf_fc, guardar_relatorio, nome_arquivo_fc

        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        periodo, erro = _periodo_ou_erro(request)
        if erro:
            return erro
        tipo = request.query_params.get("tipo") or "completo"
        if tipo not in TIPOS_PDF:
            return _erro("Tipo de relatório inválido.")
        incluir = (request.query_params.get("exames") or "") in ("1", "true", "sim")
        uso_medico = (request.query_params.get("uso_medico") or "1") not in ("0", "false", "nao")
        try:
            pdf = gerar_pdf_fc(contexto_saude(request), pessoa, periodo, tipo, incluir, uso_medico=uso_medico)
        except Exception as exc:
            return resposta_erro_interno(logger, "PDF frequência cardíaca", exc, error=MSG_ERRO_PDF)
        try:
            guardar_relatorio(contexto_saude(request), pessoa, periodo, tipo, pdf, _usuario(request), incluir)
        except Exception:
            logger.exception("Falha ao guardar PDF de frequência cardíaca")
        nome = nome_arquivo_fc(pessoa, periodo, tipo)
        resposta = HttpResponse(pdf, content_type="application/pdf")
        resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        resposta["Cache-Control"] = "no-store"
        return resposta


class PessoaFrequenciaRelatoriosView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        itens = RelatorioFrequencia.objects.filter(pessoa=pessoa)[:50]
        return Response([{
            "id": r.id,
            "tipo": r.tipo,
            "recorte": r.recorte,
            "desde": r.desde.isoformat(),
            "ate": r.ate.isoformat(),
            "versao": r.versao,
            "gerado_em": r.gerado_em.isoformat(),
            "tem_arquivo": bool(r.documento_url),
            "usuario": r.usuario,
        } for r in itens])


class PessoaFrequenciaUsoView(GetObjectMixin, _DonoView):
    model_class = PessoaMonitorada
    not_found_message = "Pessoa não encontrada."

    def get(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        return Response(uso_relogio_dict(pessoa))

    def patch(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        pessoa, mensagem = registrar_uso_exclusivo(pessoa, request.data)
        if mensagem:
            return _erro(mensagem)
        return Response(uso_relogio_dict(pessoa))

    def post(self, request, pk):
        pessoa, erro = self.object_or_404(pk)
        if erro:
            return erro
        item, mensagem = registrar_periodo_excluido(pessoa, request.data, _usuario(request))
        if mensagem:
            return _erro(mensagem)
        return Response(uso_relogio_dict(pessoa), status=status.HTTP_201_CREATED)


class PeriodoExcluidoFcView(GetObjectMixin, _DonoView):
    model_class = PeriodoExcluidoRelatorio
    not_found_message = "Período não encontrado."

    def delete(self, request, pk):
        item, erro = self.object_or_404(pk)
        if erro:
            return erro
        pessoa = item.pessoa
        desfazer_periodo_excluido(item, _usuario(request))
        return Response(uso_relogio_dict(pessoa))


class RelatorioFrequenciaPdfView(GetObjectMixin, _DonoView):
    model_class = RelatorioFrequencia
    not_found_message = "Relatório não encontrado."

    def get(self, request, pk):
        from core.media_storage import media_baixar_arquivo

        rel, erro = self.object_or_404(pk)
        if erro:
            return erro
        pdf = media_baixar_arquivo(rel.documento_url) if rel.documento_url else None
        if not pdf:
            return _erro("O PDF original não está disponível.", status.HTTP_404_NOT_FOUND)
        if hashlib.sha256(pdf).hexdigest() != rel.documento_sha256:
            return _erro("O documento guardado não confere com o original.", status.HTTP_409_CONFLICT)
        resposta = HttpResponse(pdf, content_type="application/pdf")
        resposta["Content-Disposition"] = f'attachment; filename="frequencia_cardiaca_v{rel.versao}.pdf"'
        resposta["Cache-Control"] = "no-store"
        return resposta
