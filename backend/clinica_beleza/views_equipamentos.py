"""Ficha de equipamentos da clínica. Não mexe na listagem de produtos."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from tenants.middleware import ensure_loja_context

from .estoque_equipamento_service import (
    devolver_equipamento,
    gravar_foto_equipamento,
    lancar_despesa_locacao,
    remover_foto_equipamento,
    salvar_equipamento,
    url_foto_equipamento,
)
from .models import Despesa, EquipamentoAnexo, EquipamentoClinica, FechamentoLocacao
from .permissions import CLINICA_ESTOQUE, CLINICA_PDV_SERVICO
from .throttles import PublicPdfThrottle
from .views_base import resolve_loja_id_from_request


def _lancamentos(equipamento: EquipamentoClinica) -> list[dict]:
    from django.db.models import Q

    from .estoque_equipamento_service import chave_locacao, resumo_despesa

    prefixo = chave_locacao(equipamento.id, "")
    filtro = Q(chave_nfe__startswith=prefixo)
    chaves_fechamento = [
        f"LOCF{int(fechamento_id):010d}"
        for fechamento_id in FechamentoLocacao.objects.filter(locacao__equipamento=equipamento).values_list("id", flat=True)
    ]
    if chaves_fechamento:
        filtro |= Q(chave_nfe__in=chaves_fechamento)
    if equipamento.chave_nfe:
        filtro |= Q(chave_nfe=equipamento.chave_nfe)
    return [
        resumo_despesa(despesa)
        for despesa in Despesa.objects.filter(filtro).exclude(chave_nfe="").select_related("categoria").order_by("-id")[:20]
    ]


def _foto_publica(equipamento: EquipamentoClinica) -> str:
    from core.media_storage import url_publica_midia

    valor = (equipamento.foto or "").strip()
    if not valor:
        return ""
    if not (valor.startswith("https://") or valor.startswith("http://")):
        valor = url_foto_equipamento(equipamento, _loja_do_equipamento(equipamento))
    return url_publica_midia(valor) if valor else ""


def _loja_do_equipamento(equipamento: EquipamentoClinica):
    from superadmin.models import Loja

    if not equipamento.loja_id:
        return None
    return Loja.objects.filter(pk=equipamento.loja_id).only("id", "cpf_cnpj", "slug").first()


def _ficha(equipamento: EquipamentoClinica) -> dict:
    from .locacao_equipamento_service import iso_no_fuso
    from .locacao_equipamento_service import procedimentos_vinculados, serializar_locacao

    ficha = {
        "id": equipamento.id,
        "produto_id": equipamento.produto_id,
        "fornecedor_id": equipamento.fornecedor_id,
        "fornecedor_nome": (
            (equipamento.fornecedor.nome_fantasia or equipamento.fornecedor.razao_social)
            if equipamento.fornecedor_id and equipamento.fornecedor
            else ""
        ),
        "nome": equipamento.nome,
        "propriedade": equipamento.propriedade,
        "marca": equipamento.marca,
        "modelo": equipamento.modelo,
        "numero_serie": equipamento.numero_serie,
        "registro_anvisa": equipamento.registro_anvisa,
        "proprietario_nome": equipamento.proprietario_nome,
        "proprietario_documento": equipamento.proprietario_documento,
        "data_entrada": equipamento.data_entrada.isoformat() if equipamento.data_entrada else None,
        "previsao_devolucao": equipamento.previsao_devolucao.isoformat() if equipamento.previsao_devolucao else None,
        "data_devolucao": equipamento.data_devolucao.isoformat() if equipamento.data_devolucao else None,
        "valor": str(equipamento.valor),
        "modalidade_locacao": equipamento.modalidade_locacao,
        "situacao": equipamento.situacao,
        "documento_tipo": equipamento.documento_tipo,
        "chave_nfe": equipamento.chave_nfe,
        "numero_nota": equipamento.numero_nota,
        "numero_remessa": equipamento.numero_remessa,
        "numero_contrato": equipamento.numero_contrato,
        "observacoes": equipamento.observacoes,
        "exige_anvisa": equipamento.exige_anvisa,
        "foto": _foto_publica(equipamento),
        "de_terceiro": equipamento.de_terceiro,
        "locacao_aberta": None,
        "locacoes": [],
        "categorias": [{"id": item.categoria_id, "nome": item.categoria.nome} for item in equipamento.categorias.all()],
        "procedimentos": [],
        "anexos": [
            {
                "id": anexo.id,
                "nome": anexo.nome,
                "tipo": anexo.tipo,
                "locacao_id": anexo.locacao_id,
                "arquivo": anexo.arquivo.url if anexo.arquivo else "",
            }
            for anexo in equipamento.anexos.all()
        ],
        "lancamentos": _lancamentos(equipamento),
        "usos": [
            {
                "id": uso.id,
                "consulta_id": uso.consulta_id,
                "inicio": iso_no_fuso(uso.inicio),
                "locacao_id": uso.locacao_id,
                "observacao": uso.observacao,
            }
            for uso in equipamento.usos.all()[:30]
        ],
    }
    locacoes = list(equipamento.locacoes.all())
    ficha["locacoes"] = [serializar_locacao(item) for item in locacoes]
    aberta = next((item for item in ficha["locacoes"] if item["situacao"] == "em_andamento"), None)
    ficha["locacao_aberta"] = aberta
    exibicao = aberta or next((item for item in ficha["locacoes"] if item["situacao"] == "finalizada"), None)
    if exibicao:
        ficha["modalidade"] = exibicao["modalidade"]
        ficha["periodo"] = exibicao["periodo"]
        ficha["valor_fixo"] = exibicao["valor_fixo"]
        ficha["minimo_disparos"] = exibicao["minimo_disparos"]
        ficha["valor_disparo"] = exibicao["valor_disparo"]
        ficha["valor_disparo_abaixo"] = exibicao["valor_disparo_abaixo"]
        ficha["valor_hora"] = exibicao["valor_hora"]
        ficha["valor_utilizacao"] = exibicao["valor_utilizacao"]
        ficha["isencao_por_periodo"] = exibicao["isencao_por_periodo"]
        ficha["como_funciona"] = exibicao["como_funciona"]
        ficha["quantidade"] = exibicao["quantidade"]
        ficha["data_fim"] = exibicao["data_fim"]
        ficha["horario_inicio"] = exibicao["horario_inicio"]
        ficha["horario_encerramento"] = exibicao["horario_encerramento"]
        ficha["numero_nota"] = exibicao["numero_nota"]
        ficha["chave_nfe"] = exibicao["chave_nfe"]
        ficha["numero_remessa"] = exibicao["numero_remessa"]
        ficha["numero_contrato"] = exibicao["numero_contrato"]
        if not ficha["fornecedor_id"]:
            ficha["fornecedor_id"] = exibicao["fornecedor_id"]
            ficha["fornecedor_nome"] = exibicao["fornecedor_nome"]
        if aberta is None:
            if exibicao.get("data_inicio"):
                ficha["data_entrada"] = exibicao["data_inicio"]
            if exibicao.get("previsao_devolucao"):
                ficha["previsao_devolucao"] = exibicao["previsao_devolucao"]
            if exibicao.get("proprietario_nome"):
                ficha["proprietario_nome"] = exibicao["proprietario_nome"]
    ficha["procedimentos"] = procedimentos_vinculados(equipamento)
    ficha["procedimentos_ids"] = [item["id"] for item in ficha["procedimentos"] if item["individual"]]
    return ficha


class EquipamentoListView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def get(self, request):
        ensure_loja_context(request)
        qs = EquipamentoClinica.objects.select_related("fornecedor").prefetch_related(
            "anexos", "usos", "categorias__categoria", "procedimentos__procedure", "locacoes__fornecedor", "locacoes__fechamento__revisoes", "locacoes__fechamento__envios",
        ).order_by("nome", "numero_serie")
        propriedade = (request.query_params.get("propriedade") or "").strip()
        if propriedade:
            qs = qs.filter(propriedade=propriedade)
        produto = request.query_params.get("produto")
        if produto:
            qs = qs.filter(produto_id=produto)
        from .locacao_equipamento_service import corrigir_rascunho_de_locacao_finalizada

        equipamentos = [corrigir_rascunho_de_locacao_finalizada(item) for item in qs]
        return Response([_ficha(item) for item in equipamentos])

    def post(self, request):
        ensure_loja_context(request)
        try:
            equipamento = salvar_equipamento(_dados_equipamento(request), loja_id=resolve_loja_id_from_request(request))
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_ficha(equipamento), status=status.HTTP_201_CREATED)


def _payload_finalizacao(request) -> dict:
    import json

    if request.content_type and "multipart/form-data" in request.content_type:
        dados = {chave: request.data.get(chave) for chave in request.data}
        if isinstance(dados.get("dias"), str) and dados.get("dias"):
            dados["dias"] = json.loads(dados["dias"])
        return dados
    return request.data


def _nome_usuario(request) -> tuple[int | None, str]:
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return None, ""
    return user.pk, (user.get_full_name() or user.username or "")[:200]


class EquipamentoDetailView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def get(self, request, pk):
        ensure_loja_context(request)
        equipamento = EquipamentoClinica.objects.filter(pk=pk).first()
        if equipamento is None:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        return Response(_ficha(equipamento))

    def put(self, request, pk):
        ensure_loja_context(request)
        try:
            equipamento = salvar_equipamento(
                _dados_equipamento(request),
                loja_id=resolve_loja_id_from_request(request),
                equipamento_id=pk,
            )
        except LookupError:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if (request.data.get("motivo_prorrogacao") or "").strip():
            from core.audit import registrar_audit_manual

            registrar_audit_manual(request, "outro", f"Prorrogação da locação do equipamento {equipamento.nome}")
        return Response(_ficha(equipamento))

    def delete(self, request, pk):
        ensure_loja_context(request)
        from core.audit import registrar_audit_manual
        from core.media_storage import media_delete_by_url

        from .estoque_equipamento_service import excluir_equipamento

        try:
            resultado = excluir_equipamento(pk)
        except (LookupError, ValueError) as exc:
            return _erro(exc)
        for url in resultado.pop("fotos", []):
            media_delete_by_url(url)
        registrar_audit_manual(request, "outro", f"Exclusão do equipamento {resultado['nome']}", detalhes=resultado)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EquipamentoDevolverView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        try:
            equipamento = devolver_equipamento(
                pk,
                quando=request.data.get("data_devolucao"),
                hora=request.data.get("horario_devolucao"),
                responsavel=_nome_usuario(request)[1],
                representante=request.data.get("representante") or "",
                observacao=request.data.get("observacao") or "",
                condicao=request.data.get("condicao") or "",
                foto=request.FILES.get("foto"),
            )
        except LookupError:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        from core.audit import registrar_audit_manual

        registrar_audit_manual(request, "outro", f"Devolução do equipamento {equipamento.nome}")
        return Response(_ficha(equipamento))


class EquipamentoLocacaoView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        try:
            resultado = lancar_despesa_locacao(
                pk,
                competencia=str(request.data.get("competencia") or ""),
                vencimento=str(request.data.get("vencimento") or ""),
            )
        except LookupError:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultado, status=status.HTTP_201_CREATED if resultado.get("lancado") else status.HTTP_200_OK)


class EquipamentoAnexoView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        equipamento = EquipamentoClinica.objects.filter(pk=pk).first()
        if equipamento is None:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        arquivo = request.FILES.get("arquivo")
        if arquivo is None:
            return Response({"error": "Envie o contrato ou o documento."}, status=status.HTTP_400_BAD_REQUEST)
        locacao = None
        locacao_id = request.data.get("locacao")
        if locacao_id:
            locacao = equipamento.locacoes.filter(pk=locacao_id).first()
            if locacao is None:
                return Response({"error": "Locação não encontrada."}, status=status.HTTP_400_BAD_REQUEST)
            if locacao.situacao == "finalizada":
                return Response({"error": "A locação finalizada não recebe documento novo. Use a correção da locação."}, status=status.HTTP_400_BAD_REQUEST)
        anexo = EquipamentoAnexo.objects.create(
            loja_id=equipamento.loja_id,
            equipamento=equipamento,
            locacao=locacao,
            nome=(request.data.get("nome") or arquivo.name)[:200],
            tipo=(request.data.get("tipo") or "contrato")[:20],
            arquivo=arquivo,
        )
        return Response({"id": anexo.id, "nome": anexo.nome}, status=status.HTTP_201_CREATED)

    def get(self, request, pk):
        from django.http import FileResponse

        ensure_loja_context(request)
        anexo = EquipamentoAnexo.objects.filter(
            pk=request.query_params.get("anexo"),
            equipamento_id=pk,
        ).first()
        if anexo is None or not anexo.arquivo:
            return Response({"error": "Documento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        nome = anexo.nome or anexo.arquivo.name.rsplit("/", 1)[-1]
        return FileResponse(anexo.arquivo.open("rb"), as_attachment=False, filename=nome)

    def delete(self, request, pk):
        ensure_loja_context(request)
        anexo_id = request.data.get("anexo_id") or request.query_params.get("anexo")
        anexo = EquipamentoAnexo.objects.filter(pk=anexo_id, equipamento_id=pk).first()
        if anexo is None:
            return Response({"error": "Anexo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if anexo.locacao_id and anexo.locacao.situacao == "finalizada":
            return Response({"error": "O documento da locação finalizada permanece no histórico."}, status=status.HTTP_400_BAD_REQUEST)
        anexo.arquivo.delete(save=False)
        anexo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _dados_equipamento(request) -> dict:
    dados = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
    if not isinstance(dados, dict):
        dados = {chave: dados.get(chave) for chave in dados}
    _, nome = _nome_usuario(request)
    dados["responsavel_nome"] = nome
    return dados


def _erro(exc):
    if isinstance(exc, LookupError):
        return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
    return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class EquipamentoOpcoesView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def get(self, request):
        ensure_loja_context(request)
        from .locacao_equipamento_service import opcoes_vinculo

        return Response(opcoes_vinculo())


class EquipamentoCompativeisView(APIView):
    permission_classes = CLINICA_PDV_SERVICO

    def get(self, request):
        ensure_loja_context(request)
        from .locacao_equipamento_service import maquinas_compativeis
        from .models import Procedure

        procedure = Procedure.objects.filter(pk=request.query_params.get("procedimento")).first()
        if procedure is None:
            return Response({"error": "Procedimento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        return Response([
            {"id": item.id, "nome": item.nome, "numero_serie": item.numero_serie, "marca": item.marca, "modelo": item.modelo}
            for item in maquinas_compativeis(procedure)
        ])


class EquipamentoDuplicarView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        from .locacao_equipamento_service import duplicar_equipamento

        try:
            equipamento = duplicar_equipamento(pk)
        except (LookupError, ValueError) as exc:
            return _erro(exc)
        return Response(_ficha(equipamento), status=status.HTTP_201_CREATED)


class EquipamentoFotoView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        equipamento = EquipamentoClinica.objects.filter(pk=pk).first()
        if equipamento is None:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        arquivo = request.FILES.get("foto") or request.FILES.get("arquivo")
        if arquivo is None:
            return Response({"error": "Envie a foto do equipamento."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            gravar_foto_equipamento(equipamento, arquivo, _loja_do_equipamento(equipamento))
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_ficha(equipamento))

    def delete(self, request, pk):
        ensure_loja_context(request)
        equipamento = EquipamentoClinica.objects.filter(pk=pk).first()
        if equipamento is None:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        remover_foto_equipamento(equipamento)
        return Response(_ficha(equipamento))


class EquipamentoNovaLocacaoView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        from .locacao_equipamento_service import nova_locacao

        try:
            nova_locacao(pk, request.data)
        except (LookupError, ValueError) as exc:
            return _erro(exc)
        equipamento = EquipamentoClinica.objects.filter(pk=pk).first()
        return Response(_ficha(equipamento), status=status.HTTP_201_CREATED)


class EquipamentoFinalizarView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def get(self, request, pk):
        ensure_loja_context(request)
        from .locacao_equipamento_service import locacao_aberta, serializar_locacao

        equipamento = EquipamentoClinica.objects.filter(pk=pk).first()
        if equipamento is None:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        aberta = locacao_aberta(equipamento)
        if aberta is not None:
            return Response({"equipamento": _ficha(equipamento), "locacao": serializar_locacao(aberta), "fechamento": None})
        ultima = equipamento.locacoes.order_by("-numero", "-id").first()
        fechamento = getattr(ultima, "fechamento", None) if ultima and ultima.situacao == "finalizada" else None
        if ultima is None or fechamento is None:
            return Response({"error": "Não há locação em andamento."}, status=status.HTTP_400_BAD_REQUEST)
        from .locacao_equipamento_service import serializar_fechamento

        return Response({
            "equipamento": _ficha(equipamento),
            "locacao": serializar_locacao(ultima),
            "fechamento": serializar_fechamento(fechamento),
        })

    def post(self, request, pk):
        ensure_loja_context(request)
        from core.audit import registrar_audit_manual

        from .locacao_equipamento_service import finalizar_locacao, locacao_aberta, previsualizar_fechamento, serializar_fechamento

        equipamento = EquipamentoClinica.objects.filter(pk=pk).first()
        if equipamento is None:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        aberta = locacao_aberta(equipamento)
        if aberta is None:
            from .estoque_equipamento_service import gravar_foto_visor, remover_foto_visor
            from .models import FechamentoLocacao

            ultimo = FechamentoLocacao.objects.filter(locacao__equipamento=equipamento).order_by("-id").first()
            if ultimo is None:
                return Response({"error": "Não há locação em andamento."}, status=status.HTTP_400_BAD_REQUEST)
            arquivo = request.FILES.get("foto_visor")
            if arquivo:
                try:
                    gravar_foto_visor(ultimo, arquivo, _loja_do_equipamento(equipamento))
                except ValueError as exc:
                    return _erro(exc)
            elif str(request.data.get("remover_foto_visor") or "") in ("1", "true"):
                remover_foto_visor(ultimo)
            return Response(serializar_fechamento(ultimo))
        dados = _payload_finalizacao(request)
        if dados.get("preview"):
            try:
                return Response(previsualizar_fechamento(aberta, dados))
            except ValueError as exc:
                return _erro(exc)
        usuario_id, usuario_nome = _nome_usuario(request)
        try:
            fechamento = finalizar_locacao(
                aberta.id,
                dados,
                responsavel_id=usuario_id,
                responsavel_nome=usuario_nome,
                foto=request.FILES.get("foto_visor"),
            )
        except (LookupError, ValueError) as exc:
            return _erro(exc)
        registrar_audit_manual(
            request,
            "outro",
            f"Fechamento da locação {fechamento.numero_comprovante}",
            detalhes={"fechamento_id": fechamento.id, "valor_total": str(fechamento.valor_total)},
        )
        payload = serializar_fechamento(fechamento)
        aviso_foto = getattr(fechamento, "aviso_foto", "")
        if aviso_foto:
            payload["aviso_foto"] = aviso_foto
        return Response(payload, status=status.HTTP_201_CREATED)


class FechamentoPdfView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def get(self, request, pk):
        ensure_loja_context(request)
        from .locacao_comprovante import resposta_pdf
        from .models import FechamentoLocacao

        fechamento = FechamentoLocacao.objects.filter(pk=pk).first()
        if fechamento is None:
            return Response({"error": "Comprovante não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        return resposta_pdf(fechamento, baixar=request.query_params.get("baixar") == "1")


class FechamentoPdfPublicView(APIView):
    """GET público temporário (Evolution baixa o comprovante para o WhatsApp)."""

    permission_classes = []
    authentication_classes = []
    # O DRF lê o atributo antes do get(); atribuir dentro do método não limitava nada.
    throttle_classes = [PublicPdfThrottle]

    def get(self, request, pk, token):
        from .public_pdf import ler_pdf_publico

        cached = ler_pdf_publico("locacao_pdf", token)
        if not cached or cached.get("fechamento_id") != pk:
            return Response({"error": "Comprovante expirado ou inválido."}, status=status.HTTP_404_NOT_FOUND)
        pdf = cached.get("pdf")
        if not pdf:
            return Response({"error": "PDF não disponível."}, status=status.HTTP_404_NOT_FOUND)
        from django.http import HttpResponse

        response = HttpResponse(pdf, content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="comprovante-locacao-{pk}.pdf"'
        return response


class FechamentoEnviarView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        from .locacao_comprovante import enviar_comprovante, mensagem_comprovante
        from .models import FechamentoLocacao

        fechamento = FechamentoLocacao.objects.select_related("locacao__fornecedor", "locacao__equipamento").filter(pk=pk).first()
        if fechamento is None:
            return Response({"error": "Comprovante não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if request.data.get("preparar"):
            fornecedor = fechamento.locacao.fornecedor
            return Response({
                "mensagem": mensagem_comprovante(fechamento),
                "email": fornecedor.email if fornecedor else "",
                "telefone": fornecedor.telefone if fornecedor else "",
            })
        usuario_id, usuario_nome = _nome_usuario(request)
        try:
            resultado = enviar_comprovante(
                fechamento,
                canal=request.data.get("canal") or "",
                destinatario=request.data.get("destinatario") or "",
                responsavel_id=usuario_id,
                responsavel_nome=usuario_nome,
            )
        except ValueError as exc:
            return _erro(exc)
        return Response(resultado)


class FechamentoConferenciaView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        from core.audit import registrar_audit_manual

        from .locacao_equipamento_service import registrar_conferencia, serializar_fechamento

        try:
            fechamento = registrar_conferencia(pk, request.data, responsavel_nome=_nome_usuario(request)[1])
        except (LookupError, ValueError) as exc:
            return _erro(exc)
        registrar_audit_manual(request, "outro", f"Conferência da locação {fechamento.numero_comprovante}")
        return Response(serializar_fechamento(fechamento))


class FechamentoCorrigirView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        from core.audit import registrar_audit_manual

        from .locacao_equipamento_service import corrigir_fechamento, serializar_fechamento

        usuario_id, usuario_nome = _nome_usuario(request)
        try:
            fechamento = corrigir_fechamento(pk, request.data, responsavel_id=usuario_id, responsavel_nome=usuario_nome)
        except (LookupError, ValueError) as exc:
            return _erro(exc)
        registrar_audit_manual(
            request,
            "outro",
            f"Correção do comprovante {fechamento.numero_comprovante}",
            detalhes={"revisao": fechamento.revisao, "valor_total": str(fechamento.valor_total)},
        )
        return Response(serializar_fechamento(fechamento))
