"""Views de Pagamentos e Financeiro — Clínica da Beleza
"""
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .dashboard_service import data_hoje_clinica
from .financeiro_service import (
    alinhar_pendentes_com_parcela,
    aplicar_desconto_payment,
    filtrar_periodo_despesa,
    cancelar_parcela_pagamento,
    corrigir_forma_pagamento_recebido,
    criar_parcela_e_atualizar_payment,
    decimal_ou_none,
    erro_consulta_para_parcela,
    erro_excluir_payment,
    erro_status_para_parcela,
    garantir_categorias_despesa_padrao,
    montar_resumo_financeiro,
    operadores_do_caixa,
    queryset_payments_listagem,
)
from .models import CategoriaDespesa, Despesa, Payment
from .pagination import paginate_queryset
from .permissions import CLINICA_FINANCEIRO
from .serializers.financeiro import (
    CategoriaDespesaSerializer,
    DespesaSerializer,
    PaymentParcelaSerializer,
    PaymentSerializer,
)
from .throttles import PublicPdfThrottle
from .views_base import GetObjectMixin, resolve_loja_id_from_request


def _incluir_procedimentos_anteriores(resposta, request):
    """Saldo de procedimento anterior entra na primeira página, sem novo pagamento."""
    from .procedimento_anterior_service import linhas_financeiras_anteriores

    try:
        pagina = int(request.query_params.get("page") or 1)
    except (TypeError, ValueError):
        pagina = 1
    if pagina > 1:
        return resposta
    linhas = linhas_financeiras_anteriores(
        status=request.query_params.get("status"),
        date_filter=request.query_params.get("date"),
        professional_id=request.query_params.get("professional"),
        operador=request.query_params.get("operador"),
        forma=request.query_params.get("forma"),
        cliente=request.query_params.get("cliente"),
        tipo=request.query_params.get("tipo"),
        item=request.query_params.get("item"),
        inicio=request.query_params.get("inicio"),
        fim=request.query_params.get("fim"),
        patient_id=request.query_params.get("patient"),
        hoje=data_hoje_clinica(),
    )
    if not linhas:
        return resposta
    dados = resposta.data
    if isinstance(dados, list):
        return Response(linhas + dados)
    if isinstance(dados, dict) and isinstance(dados.get("results"), list):
        dados["results"] = linhas + dados["results"]
        return Response(dados)
    return resposta


class PaymentListView(APIView):
    """GET /clinica-beleza/payments/
    POST /clinica-beleza/payments/
    """

    permission_classes = CLINICA_FINANCEIRO

    def get(self, request):
        alinhar_pendentes_com_parcela()
        queryset = queryset_payments_listagem(
            status=request.query_params.get("status"),
            date_filter=request.query_params.get("date"),
            professional_id=request.query_params.get("professional"),
            operador=request.query_params.get("operador"),
            forma=request.query_params.get("forma"),
            cliente=request.query_params.get("cliente"),
            tipo=request.query_params.get("tipo"),
            item=request.query_params.get("item"),
            inicio=request.query_params.get("inicio"),
            fim=request.query_params.get("fim"),
            patient_id=request.query_params.get("patient"),
        )
        resposta = paginate_queryset(queryset, request, PaymentSerializer)
        return _incluir_procedimentos_anteriores(resposta, request)

    def post(self, request):
        serializer = PaymentSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PaymentDetailView(GetObjectMixin, APIView):
    """GET/PUT/DELETE /clinica-beleza/payments/<id>/"""

    permission_classes = CLINICA_FINANCEIRO
    model_class = Payment
    not_found_message = "Pagamento não encontrado"
    select_related_fields = (
        "appointment", "appointment__patient",
        "appointment__professional", "appointment__procedure",
    )
    prefetch_related_fields = (
        "appointment__appointment_procedures__procedure",
        "parcelas",
    )

    def get(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        return Response(PaymentSerializer(obj).data)

    def put(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        consulta = getattr(getattr(obj, "appointment", None), "consulta", None)
        if consulta is not None and consulta.status != "COMPLETED":
            return Response(
                {
                    "error": (
                        "Pagamento de consulta não finalizada só pode ser alterado "
                        "pelo Receber da consulta."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = PaymentSerializer(obj, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request, pk):
        return self.put(request, pk)

    def delete(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        if motivo := erro_excluir_payment(obj):
            return Response({"error": motivo}, status=status.HTTP_400_BAD_REQUEST)
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PaymentParcelaView(GetObjectMixin, APIView):
    """GET/POST /clinica-beleza/payments/<id>/parcelas/"""

    permission_classes = CLINICA_FINANCEIRO
    model_class = Payment
    not_found_message = "Pagamento não encontrado"
    select_related_fields = ("appointment", "appointment__consulta")

    def get(self, request, pk):
        payment, err = self.object_or_404(pk)
        if err:
            return err
        parcelas = payment.parcelas.filter(status="PAID").order_by("payment_date", "id")
        return Response({
            "valor_total": float(payment.valor_total_efetivo),
            "valor_pago": float(payment.valor_pago_parcelas),
            "saldo_devedor": float(payment.saldo_devedor),
            "desconto": float(payment.desconto or 0),
            "status": payment.status,
            "parcelas": PaymentParcelaSerializer(parcelas, many=True).data,
        })

    def post(self, request, pk):
        payment, err = self.object_or_404(pk)
        if err:
            return err

        if motivo := erro_status_para_parcela(payment):
            return Response({"error": motivo}, status=status.HTTP_400_BAD_REQUEST)

        valor = decimal_ou_none(request.data.get("valor"))
        if valor is None:
            return Response({"error": "Valor inválido."}, status=status.HTTP_400_BAD_REQUEST)

        desconto_param = request.data.get("desconto")
        has_desconto = bool(desconto_param and (decimal_ou_none(desconto_param) or 0) > 0)

        if valor <= 0 and not has_desconto:
            return Response({"error": "Valor deve ser maior que zero."}, status=status.HTTP_400_BAD_REQUEST)

        if motivo := erro_consulta_para_parcela(payment):
            return Response({"error": motivo}, status=status.HTTP_400_BAD_REQUEST)

        aplicar_desconto_payment(payment, desconto_param)
        parcela = criar_parcela_e_atualizar_payment(payment, valor, {
            "payment_method": (request.data.get("payment_method") or "CASH").strip(),
            "payment_date": request.data.get("payment_date") or data_hoje_clinica().isoformat(),
            "observacoes": request.data.get("observacoes") or "",
        })
        from .venda_produto_service import gravar_quem_recebeu

        gravar_quem_recebeu(payment, origem="financeiro", usuario=request.user)
        return Response({
            "parcela": PaymentParcelaSerializer(parcela).data if parcela else None,
            "valor_total": float(payment.valor_total_efetivo),
            "valor_pago": float(payment.valor_pago_parcelas),
            "saldo_devedor": float(payment.saldo_devedor),
            "status": payment.status,
        }, status=status.HTTP_201_CREATED)


class PaymentParcelaDetailView(GetObjectMixin, APIView):
    """DELETE /clinica-beleza/payments/<id>/parcelas/<parcela_id>/ — corrige o histórico."""

    permission_classes = CLINICA_FINANCEIRO
    model_class = Payment
    not_found_message = "Pagamento não encontrado"
    select_related_fields = ("appointment", "appointment__consulta")

    def delete(self, request, pk, parcela_id):
        payment, err = self.object_or_404(pk)
        if err:
            return err
        if motivo := erro_consulta_para_parcela(payment):
            return Response({"error": motivo}, status=status.HTTP_400_BAD_REQUEST)
        try:
            cancelar_parcela_pagamento(payment, parcela_id)
        except LookupError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        payment.refresh_from_db()
        return Response({
            "valor_total": float(payment.valor_total_efetivo),
            "valor_pago": float(payment.valor_pago_parcelas),
            "saldo_devedor": float(payment.saldo_devedor),
            "status": payment.status,
        })


class PaymentFormaView(GetObjectMixin, APIView):
    """POST /clinica-beleza/payments/<id>/forma/ — corrige a forma de um pago."""

    permission_classes = CLINICA_FINANCEIRO
    model_class = Payment
    not_found_message = "Pagamento não encontrado"
    select_related_fields = (
        "appointment", "appointment__patient",
        "appointment__professional", "appointment__procedure",
    )
    prefetch_related_fields = (
        "appointment__appointment_procedures__procedure",
        "parcelas",
    )

    def post(self, request, pk):
        payment, err = self.object_or_404(pk)
        if err:
            return err
        parcela_id, erro_id = _parcela_id_da_correcao(request.data.get("parcela_id"))
        if erro_id:
            return Response({"error": erro_id}, status=status.HTTP_400_BAD_REQUEST)
        try:
            corrigir_forma_pagamento_recebido(
                payment,
                request.data.get("payment_method"),
                parcela_id=parcela_id,
                usuario=request.user,
            )
        except LookupError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        payment.refresh_from_db()
        return Response(PaymentSerializer(payment).data)


def _parcela_id_da_correcao(raw):
    if raw in (None, ""):
        return None, None
    try:
        valor = int(raw)
    except (TypeError, ValueError):
        return None, "Lançamento inválido."
    if valor <= 0:
        return None, "Lançamento inválido."
    return valor, None


class PaymentReciboHtmlView(GetObjectMixin, APIView):
    """GET /clinica-beleza/payments/<id>/recibo-html/ — cupom de impressão (mesmo ctx do PDF)."""

    permission_classes = CLINICA_FINANCEIRO
    model_class = Payment
    not_found_message = "Pagamento não encontrado"
    select_related_fields = (
        "appointment",
        "appointment__patient",
        "appointment__local_atendimento",
        "appointment__consulta",
        "appointment__consulta__local_atendimento",
    )

    def get(self, request, pk):
        from .recibo.html import gerar_html_recibo_do_payment

        payment, err = self.object_or_404(pk)
        if err:
            return err
        try:
            html_recibo = gerar_html_recibo_do_payment(payment)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return HttpResponse(html_recibo, content_type="text/html; charset=utf-8")


class PaymentEnviarReciboView(GetObjectMixin, APIView):
    """POST /clinica-beleza/payments/<id>/enviar-recibo/"""

    permission_classes = CLINICA_FINANCEIRO
    model_class = Payment
    not_found_message = "Pagamento não encontrado"
    select_related_fields = (
        "appointment",
        "appointment__patient",
        "appointment__local_atendimento",
        "appointment__consulta",
        "appointment__consulta__local_atendimento",
    )

    def post(self, request, pk):
        from .recibo_service import enviar_recibo_pagamento

        payment, err = self.object_or_404(pk)
        if err:
            return err

        canal = (request.data.get("canal") or "").strip()
        if canal not in ("email", "whatsapp"):
            return Response({"error": 'Canal deve ser "email" ou "whatsapp".'}, status=status.HTTP_400_BAD_REQUEST)

        ok, msg = enviar_recibo_pagamento(payment, canal=canal)
        if ok:
            return Response({"success": True, "message": msg})
        return Response({"error": msg}, status=status.HTTP_400_BAD_REQUEST)


class PaymentCobrarView(GetObjectMixin, APIView):
    """POST /clinica-beleza/payments/<id>/cobrar/ — cobrança manual de inadimplente.

    Body: {"canal": "whatsapp" | "email"}. Sem canal, assume whatsapp (retrocompat).
    """

    permission_classes = CLINICA_FINANCEIRO
    model_class = Payment
    not_found_message = "Pagamento não encontrado"
    select_related_fields = (
        "appointment",
        "appointment__patient",
    )

    def post(self, request, pk):
        from .cobranca_service import enviar_cobranca

        payment, err = self.object_or_404(pk)
        if err:
            return err

        canal = (request.data.get("canal") or "whatsapp").strip().lower()
        ok, msg = enviar_cobranca(payment, canal=canal)
        if ok:
            return Response({"success": True, "message": msg})
        return Response({"error": msg}, status=status.HTTP_400_BAD_REQUEST)


# Alias retrocompatível (rota antiga cobrar-whatsapp/).
PaymentCobrarWhatsAppView = PaymentCobrarView


class ReciboPdfPublicView(APIView):
    """GET /clinica-beleza/payments/<id>/recibo-pdf/<token>/"""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PublicPdfThrottle]

    def get(self, request, pk, token):
        from clinica_beleza.public_pdf import PREFIX_RECIBO, ler_pdf_publico

        cached = ler_pdf_publico(PREFIX_RECIBO, token)
        if not cached or cached.get("payment_id") != pk:
            return Response({"error": "Recibo expirado ou inválido."}, status=status.HTTP_404_NOT_FOUND)
        pdf_bytes = cached.get("pdf")
        if not pdf_bytes:
            return Response({"error": "Recibo expirado ou inválido."}, status=status.HTTP_404_NOT_FOUND)

        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="recibo_{pk}.pdf"'
        return response


class ReciboImagemPublicView(APIView):
    """GET /clinica-beleza/payments/<id>/recibo-img/<token>/ — JPEG para WhatsApp."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PublicPdfThrottle]

    def get(self, request, pk, token):
        from clinica_beleza.public_pdf import PREFIX_RECIBO, ler_pdf_publico

        cached = ler_pdf_publico(PREFIX_RECIBO, token)
        if not cached or cached.get("payment_id") != pk:
            return Response({"error": "Recibo expirado ou inválido."}, status=status.HTTP_404_NOT_FOUND)
        imagem = cached.get("imagem")
        if not imagem:
            return Response({"error": "Recibo expirado ou inválido."}, status=status.HTTP_404_NOT_FOUND)

        response = HttpResponse(imagem, content_type="image/jpeg")
        response["Content-Disposition"] = f'inline; filename="recibo_{pk}.jpg"'
        return response


class FinanceiroResumoView(APIView):
    """GET /clinica-beleza/financeiro/resumo/"""

    permission_classes = CLINICA_FINANCEIRO

    def get(self, request):
        today = data_hoje_clinica()
        try:
            ano = int(request.query_params.get("ano") or today.year)
            mes = int(request.query_params.get("mes") or today.month)
            if not (1 <= mes <= 12):
                raise ValueError
        except (ValueError, TypeError):
            ano, mes = today.year, today.month
        corpo = montar_resumo_financeiro(ano=ano, mes=mes, today=today)
        corpo["operadores"] = operadores_do_caixa()
        return Response(corpo)


class CategoriaDespesaListView(APIView):
    """GET/POST /clinica-beleza/despesas/categorias/"""

    permission_classes = CLINICA_FINANCEIRO

    def get(self, request):
        loja_id = resolve_loja_id_from_request(request)
        if loja_id:
            garantir_categorias_despesa_padrao(loja_id)
        qs = CategoriaDespesa.objects.filter(is_active=True).order_by("nome")
        return Response(CategoriaDespesaSerializer(qs, many=True).data)

    def post(self, request):
        loja_id = resolve_loja_id_from_request(request)
        serializer = CategoriaDespesaSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(loja_id=loja_id)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DespesaListView(APIView):
    """GET/POST /clinica-beleza/despesas/"""

    permission_classes = CLINICA_FINANCEIRO

    def get(self, request):
        qs = Despesa.objects.select_related("categoria").order_by("-data_vencimento", "-created_at")
        if ident := request.query_params.get("id"):
            qs = qs.filter(pk=ident)
        if s := request.query_params.get("status"):
            qs = qs.filter(status=s)
        if c := request.query_params.get("categoria"):
            qs = qs.filter(categoria_id=c)
        if d := request.query_params.get("date"):
            qs = qs.filter(data_vencimento=d)
        qs = filtrar_periodo_despesa(qs, request.query_params.get("inicio"), request.query_params.get("fim"))
        if d := request.query_params.get("data_pagamento"):
            qs = qs.filter(data_pagamento=d)
        return paginate_queryset(qs, request, DespesaSerializer)

    def post(self, request):
        loja_id = resolve_loja_id_from_request(request)
        serializer = DespesaSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(loja_id=loja_id)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DespesaDetailView(GetObjectMixin, APIView):
    """GET/PUT/DELETE /clinica-beleza/despesas/<id>/"""

    permission_classes = CLINICA_FINANCEIRO
    model_class = Despesa
    not_found_message = "Despesa não encontrada"
    select_related_fields = ("categoria",)

    def get(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        return Response(DespesaSerializer(obj).data)

    def put(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        from .estoque_equipamento_service import despesa_vinculada_locacao

        if despesa_vinculada_locacao(obj.chave_nfe) and "chave_nfe" in request.data and request.data.get("chave_nfe") != obj.chave_nfe:
            return Response(
                {"error": "A chave que vincula esta despesa à locação não pode ser alterada."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = DespesaSerializer(obj, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        obj, err = self.object_or_404(pk)
        if err:
            return err
        from .estoque_equipamento_service import despesa_vinculada_locacao

        if despesa_vinculada_locacao(obj.chave_nfe):
            return Response(
                {"error": "Esta despesa está vinculada a uma locação. Registre o pagamento ou cancele a conta, sem excluir o vínculo."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
