"""Resultado de equipamentos: faturamento dos procedimentos menos o custo da locação."""
from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from clinica_beleza.permissions import CLINICA_FINANCEIRO
from clinica_beleza.resultado_equipamento_service import (
    calcular_resultado_equipamentos,
    planilha_resultado,
)

from .helpers import filename_periodo, loja_atual, parse_date, pdf_response


def _inteiro(valor):
    if valor in (None, ""):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _filtros(request):
    return {
        "data_inicio": parse_date(request.query_params.get("data_inicio")),
        "data_fim": parse_date(request.query_params.get("data_fim")),
        "equipamento_id": _inteiro(request.query_params.get("equipamento")),
        "locacao_id": _inteiro(request.query_params.get("locacao")),
        "fornecedor_id": _inteiro(request.query_params.get("fornecedor")),
        "professional_id": _inteiro(request.query_params.get("professional_id")),
        "categoria_id": _inteiro(request.query_params.get("categoria")),
        "procedure_id": _inteiro(request.query_params.get("procedimento")),
        "situacao": (request.query_params.get("situacao") or "").strip(),
    }


class RelatorioResultadoEquipamentosView(APIView):
    """GET /clinica-beleza/relatorios/resultado-equipamentos/"""

    permission_classes = CLINICA_FINANCEIRO

    def get(self, request):
        return Response(calcular_resultado_equipamentos(**_filtros(request)))


class RelatorioResultadoEquipamentosPdfView(APIView):
    """GET /clinica-beleza/relatorios/resultado-equipamentos/pdf/"""

    permission_classes = CLINICA_FINANCEIRO

    def get(self, request):
        from clinica_beleza.relatorio_tabela_pdf import gerar_pdf_resultado_equipamentos

        filtros = _filtros(request)
        loja = loja_atual()
        if not loja:
            return Response({"error": "Loja não encontrada."}, status=404)
        resultado = calcular_resultado_equipamentos(**filtros)
        inicio = parse_date(resultado["periodo"]["inicio"])
        fim = parse_date(resultado["periodo"]["fim"])
        pdf = gerar_pdf_resultado_equipamentos(
            resultado=resultado,
            loja=loja,
            data_inicio=inicio,
            data_fim=fim,
        )
        return pdf_response(pdf, filename_periodo("resultado_equipamentos", inicio, fim))


class RelatorioResultadoEquipamentosXlsxView(APIView):
    """GET /clinica-beleza/relatorios/resultado-equipamentos/xlsx/"""

    permission_classes = CLINICA_FINANCEIRO

    def get(self, request):
        filtros = _filtros(request)
        resultado = calcular_resultado_equipamentos(**filtros)
        nome = filename_periodo(
            "resultado_equipamentos",
            parse_date(resultado["periodo"]["inicio"]),
            parse_date(resultado["periodo"]["fim"]),
        )
        resposta = HttpResponse(
            planilha_resultado(resultado),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resposta["Content-Disposition"] = f'attachment; filename="{nome}.xlsx"'
        return resposta
