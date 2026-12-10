"""View de geração de relatórios PDF do CRM.
Extraído de views.py para melhor organização.
"""
import logging

from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from .permissions import IsCrmTipoLoja
from rest_framework.response import Response

from core.email_delivery import create_email_message, send_prepared
from tenants.middleware import get_current_loja_id

from .utils import get_current_vendedor_id, usuario_administra_crm, vendedor_tem_controle_qualidade

logger = logging.getLogger(__name__)

@api_view(["POST"])
@permission_classes([IsAuthenticated, IsCrmTipoLoja])
def gerar_relatorio(request):
    """Gera relatório de vendas em PDF.

    POST /crm-vendas/relatorios/gerar/
    Body: {
        "tipo": "vendas_total" | "vendas_vendedor" | "comissoes",
        "periodo": "mes_atual" | "mes_passado" | etc,
        "vendedor_id": 123 (opcional, apenas para vendas_vendedor),
        "acao": "pdf" | "email"
    }

    Vendedores só podem gerar relatórios das próprias vendas.
    Admin (proprietário) vê todos os relatórios.
    """
    try:
        from .relatorios import (
            gerar_relatorio_negociacao_ganhos,
            gerar_relatorio_vendas_total,
            gerar_relatorio_vendas_vendedor,
        )
    except ImportError as e:
        logger.error(f"Erro ao importar módulo de relatórios: {e}")
        return Response({
            "detail": "Módulo de relatórios não disponível. Entre em contato com o suporte.",
        }, status=500)

    from superadmin.models import Loja

    loja_id = get_current_loja_id()
    if not loja_id:
        return Response({"detail": "Loja não identificada."}, status=400)

    current_vendedor_id = get_current_vendedor_id(request)
    tipo = request.data.get("tipo", "vendas_total")
    periodo = request.data.get("periodo", "mes_atual")
    vendedor_id = request.data.get("vendedor_id")
    empresa_prestadora_id = request.data.get("empresa_prestadora_id")
    acao = request.data.get("acao", "pdf")
    data_inicio_custom = request.data.get("data_inicio")
    data_fim_custom = request.data.get("data_fim")
    serie_agrupamento = request.data.get("serie_agrupamento")

    # Dono, administrador e controle de qualidade veem a loja.
    # Sem vínculo, o relatório não sai. Vendedor comum fica nas próprias vendas.
    ve_a_loja = usuario_administra_crm(request) or vendedor_tem_controle_qualidade(request)
    if not ve_a_loja:
        if current_vendedor_id is None:
            return Response({"detail": "Sem vínculo de vendedor."}, status=status.HTTP_403_FORBIDDEN)
        if tipo == "vendas_total":
            return Response(
                {"detail": 'Vendedores só podem gerar relatórios das próprias vendas. Use "Vendas por Vendedor" ou "Comissões".'},
                status=status.HTTP_403_FORBIDDEN,
            )
        vendedor_id = current_vendedor_id

    try:
        # Gerar PDF
        from .models import Vendedor as VendedorModel
        nome_vendedor_label = ""
        if vendedor_id:
            vend = VendedorModel.objects.filter(id=vendedor_id).first()
            if vend:
                nome_vendedor_label = "_" + (vend.nome or "vendedor").replace(" ", "_").lower()[:30]
        periodo_label = periodo
        if periodo == "personalizado" and data_inicio_custom and data_fim_custom:
            periodo_label = f"{data_inicio_custom}_a_{data_fim_custom}"

        comissao_somente = None if usuario_administra_crm(request) else current_vendedor_id
        assunto_painel = "Relatório"
        if tipo == "painel":
            from .relatorios_painel import PainelRelatorioErro
            from .relatorios_painel_pdf import _TITULOS, gerar_relatorio_do_painel

            aba_pdf = (request.data.get("aba") or "visao_geral").strip()
            try:
                pdf_buffer = gerar_relatorio_do_painel(request, {
                    "aba": aba_pdf,
                    "periodo": periodo,
                    "data_inicio": data_inicio_custom,
                    "data_fim": data_fim_custom,
                    "vendedor_id": vendedor_id,
                    "empresa_prestadora_id": empresa_prestadora_id,
                    "produto_id": request.data.get("produto_id"),
                    "situacao": request.data.get("situacao") or "",
                    "recorte": request.data.get("recorte") or "",
                })
            except PainelRelatorioErro as erro:
                return Response({"detail": str(erro)}, status=400)
            filename = f"relatorio_{aba_pdf}_{periodo_label}.pdf"
            assunto_painel = _TITULOS.get(aba_pdf, "Relatório")
        elif tipo == "vendas_total":
            pdf_buffer = gerar_relatorio_vendas_total(loja_id, periodo, empresa_prestadora_id=empresa_prestadora_id, data_inicio_custom=data_inicio_custom, data_fim_custom=data_fim_custom, comissao_somente_vendedor_id=comissao_somente)
            filename = f"relatorio_vendas_total_{periodo_label}.pdf"
        elif tipo == "nfse_emitidas":
            if not ve_a_loja:
                return Response(
                    {"detail": "Só o administrador da loja gera o relatório de notas fiscais."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            from .relatorios_nfse_pdf import gerar_relatorio_nfse_emitidas

            pdf_buffer = gerar_relatorio_nfse_emitidas(
                loja_id,
                periodo,
                empresa_prestadora_id=empresa_prestadora_id,
                data_inicio_custom=data_inicio_custom,
                data_fim_custom=data_fim_custom,
            )
            filename = f"relatorio_nfse_emitidas_{periodo_label}.pdf"
        elif tipo in ["vendas_vendedor", "comissoes"]:
            pdf_buffer = gerar_relatorio_vendas_vendedor(loja_id, periodo, vendedor_id, empresa_prestadora_id=empresa_prestadora_id, data_inicio_custom=data_inicio_custom, data_fim_custom=data_fim_custom, comissao_somente_vendedor_id=comissao_somente)
            filename = f"relatorio_vendas{nome_vendedor_label}_{periodo_label}.pdf"
        elif tipo == "negociacao_ganhos":
            pdf_buffer = gerar_relatorio_negociacao_ganhos(
                loja_id,
                periodo,
                vendedor_id=vendedor_id,
                empresa_prestadora_id=empresa_prestadora_id,
                data_inicio_custom=data_inicio_custom,
                data_fim_custom=data_fim_custom,
            )
            filename = f"relatorio_controle_qualidade_{periodo_label}.pdf"
        elif tipo == "prestadoras":
            from .relatorios_prestadoras_pdf import gerar_relatorio_prestadoras

            pdf_buffer = gerar_relatorio_prestadoras(request, {
                "periodo": periodo,
                "data_inicio": data_inicio_custom,
                "data_fim": data_fim_custom,
                "vendedor_id": vendedor_id,
                "empresa_prestadora_id": empresa_prestadora_id,
            })
            filename = f"relatorio_prestadoras_{periodo_label}.pdf"
        elif tipo == "vendas_leads":
            from .relatorios_vendas_leads_pdf import gerar_relatorio_vendas_leads

            pdf_buffer = gerar_relatorio_vendas_leads(
                loja_id,
                periodo,
                data_inicio_custom=data_inicio_custom,
                data_fim_custom=data_fim_custom,
                serie_agrupamento=serie_agrupamento,
                vendedor_id=None if ve_a_loja else current_vendedor_id,
            )
            filename = f"relatorio_vendas_leads_{periodo_label}.pdf"
        else:
            return Response({"detail": "Tipo de relatório inválido."}, status=400)

        # Se ação for PDF, retornar arquivo
        if acao == "pdf":
            response = HttpResponse(pdf_buffer.read(), content_type="application/pdf")
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            return response

        # Se ação for email, enviar por email
        if acao == "email":
            loja = Loja.objects.using("default").get(id=loja_id)
            user_email = request.user.email

            if not user_email:
                return Response({"detail": "Usuário não possui email cadastrado."}, status=400)

            assunto = {
                "nfse_emitidas": "Notas fiscais emitidas",
                "prestadoras": "Relatório de prestadoras",
                "painel": assunto_painel,
            }.get(tipo, "Relatório de Vendas")
            email = create_email_message(
                subject=f"{assunto} - {loja.nome}",
                body=f"Segue em anexo o relatório solicitado.\n\nPeríodo: {periodo}\nTipo: {tipo}",
                to=[user_email],
            )
            email.attach(filename, pdf_buffer.read(), "application/pdf")
            send_prepared(email, fail_silently=False)

            return Response({
                "success": True,
                "message": f"Relatório enviado para {user_email}",
            })

        return Response({"detail": "Ação inválida."}, status=400)

    except Exception as e:
        logger.exception(f"Erro ao gerar relatório: {e}")
        from nfse_integration.mensagens_erro import ERR_RELATORIO

        return Response({"detail": ERR_RELATORIO}, status=500)



# ============================================================================
# VIEWS PÚBLICAS DE ASSINATURA DIGITAL (sem autenticação)
# ============================================================================



