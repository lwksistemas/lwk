"""Ficha de equipamentos da clínica. Não mexe na listagem de produtos."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from tenants.middleware import ensure_loja_context

from .estoque_equipamento_service import (
    devolver_equipamento,
    lancar_despesa_locacao,
    salvar_equipamento,
)
from .models import Despesa, EquipamentoAnexo, EquipamentoClinica
from .permissions import CLINICA_ESTOQUE
from .views_base import resolve_loja_id_from_request


def _lancamentos(equipamento: EquipamentoClinica) -> list[dict]:
    from django.db.models import Q

    from .estoque_equipamento_service import chave_locacao

    prefixo = chave_locacao(equipamento.id, "")
    filtro = Q(chave_nfe__startswith=prefixo)
    if equipamento.chave_nfe:
        filtro |= Q(chave_nfe=equipamento.chave_nfe)
    return [
        {
            "id": despesa.id,
            "descricao": despesa.descricao,
            "valor": str(despesa.valor),
            "status": despesa.status,
            "data_vencimento": despesa.data_vencimento.isoformat() if despesa.data_vencimento else None,
            "chave_nfe": despesa.chave_nfe,
        }
        for despesa in Despesa.objects.filter(filtro).exclude(chave_nfe="").order_by("-id")[:20]
    ]


def _ficha(equipamento: EquipamentoClinica) -> dict:
    return {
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
        "de_terceiro": equipamento.de_terceiro,
        "anexos": [
            {"id": anexo.id, "nome": anexo.nome, "tipo": anexo.tipo, "arquivo": anexo.arquivo.url if anexo.arquivo else ""}
            for anexo in equipamento.anexos.all()
        ],
        "lancamentos": _lancamentos(equipamento),
        "usos": [
            {
                "id": uso.id,
                "consulta_id": uso.consulta_id,
                "inicio": uso.inicio.isoformat() if uso.inicio else None,
                "observacao": uso.observacao,
            }
            for uso in equipamento.usos.all()[:30]
        ],
    }


class EquipamentoListView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def get(self, request):
        ensure_loja_context(request)
        qs = EquipamentoClinica.objects.select_related("fornecedor").order_by("nome", "numero_serie")
        propriedade = (request.query_params.get("propriedade") or "").strip()
        if propriedade:
            qs = qs.filter(propriedade=propriedade)
        produto = request.query_params.get("produto")
        if produto:
            qs = qs.filter(produto_id=produto)
        return Response([_ficha(item) for item in qs.prefetch_related("anexos", "usos")])

    def post(self, request):
        ensure_loja_context(request)
        try:
            equipamento = salvar_equipamento(request.data, loja_id=resolve_loja_id_from_request(request))
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_ficha(equipamento), status=status.HTTP_201_CREATED)


class EquipamentoDetailView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def put(self, request, pk):
        ensure_loja_context(request)
        try:
            equipamento = salvar_equipamento(
                request.data,
                loja_id=resolve_loja_id_from_request(request),
                equipamento_id=pk,
            )
        except LookupError:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_ficha(equipamento))


class EquipamentoDevolverView(APIView):
    permission_classes = CLINICA_ESTOQUE

    def post(self, request, pk):
        ensure_loja_context(request)
        try:
            equipamento = devolver_equipamento(pk, quando=request.data.get("data_devolucao"))
        except LookupError:
            return Response({"error": "Equipamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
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
        anexo = EquipamentoAnexo.objects.create(
            loja_id=equipamento.loja_id,
            equipamento=equipamento,
            nome=(request.data.get("nome") or arquivo.name)[:200],
            tipo=(request.data.get("tipo") or "contrato")[:20],
            arquivo=arquivo,
        )
        return Response({"id": anexo.id, "nome": anexo.nome}, status=status.HTTP_201_CREATED)
