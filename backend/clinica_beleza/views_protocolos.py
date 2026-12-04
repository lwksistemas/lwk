"""Views de Protocolos de Procedimentos — Clínica da Beleza
"""
from contextlib import suppress
from decimal import Decimal

from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .agenda_service import AgendaValidationError
from .models import (
    CategoriaProcedimento,
    LocalAtendimento,
    Patient,
    Procedure,
    ProcedureProtocol,
    ProdutoEstoque,
    Professional,
    ProtocoloContrato,
)
from .pagination import paginate_queryset
from .permissions import (
    CLINICA_AGENDA,
    CLINICA_CLINICAL,
    CLINICA_RECEPCAO,
    _loja_and_profissional,
    is_clinica_admin,
    professional_id_do_usuario,
    resolve_agenda_professional_scope,
)
from .protocolo_comercial import FORMAS_COBRANCA, ProtocoloAgendaConflito, agendar_protocolo
from .protocolo_personalizado import (
    agendar_protocolo_personalizado,
    atualizar_protocolo_personalizado,
    criar_protocolo_personalizado,
    excluir_protocolo_personalizado,
    motivo_impede_exclusao,
    protocolo_pode_editar,
)
from .serializers import ProcedureProtocolSerializer
from .views_base import GetObjectMixin


class ProtocolListView(APIView):
    """GET /clinica-beleza/protocolos/?procedure=&categoria=&active=true
    POST /clinica-beleza/protocolos/
    """

    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        active_only = request.query_params.get("active", "true").lower() == "true"
        queryset = ProcedureProtocol.objects.select_related("procedure").prefetch_related(
            "produtos__produto",
            "itens__procedure",
        )
        if active_only:
            queryset = queryset.filter(is_active=True)
        procedure_id = request.query_params.get("procedure")
        if procedure_id:
            with suppress(ValueError, TypeError):
                queryset = queryset.filter(procedure_id=int(procedure_id))
        categoria = (request.query_params.get("categoria") or "").strip()
        if categoria:
            queryset = queryset.filter(procedure__categoria__icontains=categoria)
        return paginate_queryset(
            queryset.order_by("procedure__nome", "nome"),
            request,
            ProcedureProtocolSerializer,
        )

    def post(self, request):
        serializer = ProcedureProtocolSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ProtocolDetailView(GetObjectMixin, APIView):
    """GET / PUT / DELETE /clinica-beleza/protocolos/<id>/"""

    permission_classes = CLINICA_RECEPCAO
    model_class = ProcedureProtocol
    not_found_message = "Protocolo não encontrado"
    select_related_fields = ["procedure"]

    def get(self, request, pk):
        obj, error = self.object_or_404(pk)
        if error:
            return error
        return Response(ProcedureProtocolSerializer(obj).data)

    def put(self, request, pk):
        obj, error = self.object_or_404(pk)
        if error:
            return error
        serializer = ProcedureProtocolSerializer(obj, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        obj, error = self.object_or_404(pk)
        if error:
            return error
        obj.is_active = False
        obj.save(update_fields=["is_active", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProtocolProdutosOpcoesView(APIView):
    """GET /clinica-beleza/protocolos/produtos/ — produtos ativos para o cadastro do protocolo."""

    permission_classes = CLINICA_RECEPCAO

    def get(self, request):
        produtos = ProdutoEstoque.objects.filter(
            is_active=True, uso_em_procedimentos=True,
        ).order_by("nome")
        return Response(
            [
                {"id": item.id, "nome": item.nome, "unidade_medida": item.unidade_medida}
                for item in produtos
            ]
        )


class ProtocolAgendarView(GetObjectMixin, APIView):
    """POST /clinica-beleza/protocolos/<id>/agendar/"""

    permission_classes = CLINICA_RECEPCAO
    model_class = ProcedureProtocol
    not_found_message = "Protocolo não encontrado"
    select_related_fields = ["procedure"]

    def post(self, request, pk):
        protocol, error = self.object_or_404(pk)
        if error:
            return error
        data = request.data or {}
        forma = (data.get("forma_cobranca") or "").strip()
        if forma not in FORMAS_COBRANCA:
            return Response(
                {"detail": "Escolha pagar por consulta ou o valor total."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        inicio = parse_datetime(str(data.get("data_inicio") or ""))
        if inicio is None:
            return Response(
                {"detail": "Informe a data e a hora da primeira sessão."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        patient = _buscar(Patient, data.get("patient"), "Paciente não encontrado.")
        professional = _buscar(Professional, data.get("professional"), "Profissional não encontrado.")
        local = _buscar(LocalAtendimento, data.get("local_atendimento"), "Local de atendimento não encontrado.")
        for item in (patient, professional, local):
            if isinstance(item, Response):
                return item
        try:
            resultado = agendar_protocolo(
                protocol=protocol,
                patient=patient,
                professional=professional,
                local_atendimento=local,
                data_inicio=inicio,
                forma_cobranca=forma,
                request=request,
            )
        except ProtocoloAgendaConflito as exc:
            return Response(
                {"detail": str(exc), "conflitos": exc.conflitos},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except AgendaValidationError as exc:
            return Response({"detail": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultado, status=status.HTTP_201_CREATED)


class ProtocoloPersonalizadoOpcoesView(APIView):
    """GET /clinica-beleza/protocolos/personalizados/opcoes/?patient="""

    permission_classes = CLINICA_CLINICAL

    def get(self, request):
        patient = _buscar(Patient, request.query_params.get("patient"), "Cliente não encontrada.")
        if isinstance(patient, Response):
            return patient
        from .convenio_service import resolver_preco_procedimento

        convenio = patient.convenio if getattr(patient, "convenio_id", None) and patient.convenio.is_active else None
        rotulos_procedimento = _rotulos_categoria_procedimento()
        procedimentos = []
        for procedure in Procedure.objects.filter(is_active=True).order_by("categoria", "nome"):
            preco = resolver_preco_procedimento(convenio, procedure)
            slug, rotulo = _categoria_de_procedimento(procedure.categoria, rotulos_procedimento)
            procedimentos.append({
                "id": procedure.id,
                "nome": procedure.nome,
                "preco": str(Decimal(str(preco or 0)).quantize(Decimal("0.01"))),
                "categoria": slug,
                "categoria_nome": rotulo,
            })
        produtos = []
        for produto in ProdutoEstoque.objects.filter(
            is_active=True, uso_em_procedimentos=True,
        ).select_related("categoria").order_by("nome"):
            slug, rotulo = _categoria_de_produto(produto)
            produtos.append({
                "id": produto.id,
                "nome": produto.nome,
                "unidade_medida": produto.unidade_medida,
                "tipo_item": getattr(produto, "tipo_item", "") or "consumo",
                "categoria": slug,
                "categoria_nome": rotulo,
            })
        return Response({
            "profissional_id": _profissional_fixo(request),
            "profissionais": [
                {"id": item.id, "nome": item.nome}
                for item in Professional.objects.filter(is_active=True).order_by("nome")
            ],
            "locais": [
                {"id": item.id, "nome": item.nome}
                for item in LocalAtendimento.objects.filter(is_active=True).order_by("nome")
            ],
            "procedimentos": procedimentos,
            "produtos": produtos,
        })


class ProtocoloPersonalizadoCreateView(APIView):
    """GET/POST /clinica-beleza/protocolos/personalizados/?patient="""

    permission_classes = CLINICA_CLINICAL

    def get(self, request):
        patient = _buscar(Patient, request.query_params.get("patient"), "Cliente não encontrada.")
        if isinstance(patient, Response):
            return patient
        contratos = (
            ProtocoloContrato.objects.filter(patient=patient, protocol__isnull=True)
            .select_related("professional")
            .prefetch_related(
                "procedimentos__procedure",
                "produtos_sessao__produto",
                "produtos_por_sessao__produto",
                "distribuicao_sessoes",
                "agendamentos__appointment_procedures",
            )
            .order_by("-created_at")
        )
        return Response([_serializar_protocolo_personalizado(item) for item in contratos])

    def post(self, request):
        data = request.data or {}
        patient = _buscar(Patient, data.get("patient"), "Cliente não encontrada.")
        if isinstance(patient, Response):
            return patient
        try:
            procedimentos = _procedimentos_do_pedido(data.get("procedimentos"))
            produtos = _produtos_do_pedido(data.get("produtos"))
            resultado = criar_protocolo_personalizado(
                patient=patient,
                procedimentos=procedimentos,
                produtos=produtos,
                desconto_tipo=str(data.get("desconto_tipo") or "").strip(),
                desconto_valor=data.get("desconto_valor") or 0,
                desconto_escopo=str(data.get("desconto_escopo") or "total").strip(),
                sessoes=int(data.get("sessoes") or 0),
                intervalo_quantidade=int(data.get("intervalo_quantidade") or 0),
                intervalo_unidade=str(data.get("intervalo_unidade") or "").strip(),
                tempo_minutos=int(data.get("tempo_minutos") or 0),
                nome=str(data.get("nome") or ""),
                etapas=data,
                modalidade=str(data.get("modalidade") or "protocolo"),
                request=request,
            )
        except (TypeError, ValueError):
            return Response({"detail": "Revise sessões, intervalo, duração e desconto."}, status=status.HTTP_400_BAD_REQUEST)
        except AgendaValidationError as exc:
            return Response({"detail": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultado, status=status.HTTP_201_CREATED)


class ProtocoloPersonalizadoDetailView(GetObjectMixin, APIView):
    """PATCH/DELETE /clinica-beleza/protocolos/personalizados/<id>/"""

    permission_classes = CLINICA_CLINICAL
    model_class = ProtocoloContrato
    not_found_message = "Protocolo não encontrado."

    def _contrato_pessoal(self, pk):
        contrato = self.get_object(pk)
        if contrato is None or getattr(contrato, "protocol_id", None):
            return None
        return contrato

    def patch(self, request, pk):
        contrato = self._contrato_pessoal(pk)
        if contrato is None:
            return Response({"detail": "Protocolo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        try:
            resultado = atualizar_protocolo_personalizado(
                contrato,
                procedimentos=_procedimentos_do_pedido(data.get("procedimentos")),
                produtos=_produtos_do_pedido(data.get("produtos")),
                desconto_tipo=str(data.get("desconto_tipo") or "").strip(),
                desconto_valor=data.get("desconto_valor") or 0,
                desconto_escopo=str(data.get("desconto_escopo") or "total").strip(),
                sessoes=int(data.get("sessoes") or 0),
                intervalo_quantidade=int(data.get("intervalo_quantidade") or 0),
                intervalo_unidade=str(data.get("intervalo_unidade") or "").strip(),
                tempo_minutos=int(data.get("tempo_minutos") or 0),
                nome=str(data.get("nome") or ""),
                etapas=data,
                request=request,
                forcar_admin=is_clinica_admin(request),
            )
        except (TypeError, ValueError):
            return Response({"detail": "Revise sessões, intervalo, duração e desconto."}, status=status.HTTP_400_BAD_REQUEST)
        except AgendaValidationError as exc:
            return Response({"detail": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultado)

    def delete(self, request, pk):
        contrato = self._contrato_pessoal(pk)
        if contrato is None:
            return Response({"detail": "Protocolo não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        try:
            excluir_protocolo_personalizado(contrato, request=request)
        except AgendaValidationError as exc:
            return Response({"detail": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _valores_da_composicao(contrato) -> list[str]:
    """Valor de cada sessão pela grade contratada, já com o desconto."""
    from .protocolo_personalizado import _linhas_conta_do_contrato, _partes_cobranca_composicao

    linhas_db = list(contrato.procedimentos.all())
    dist = list(contrato.distribuicao_sessoes.all())
    if not linhas_db or not dist or not contrato.sessoes:
        return []
    linhas_conta = _linhas_conta_do_contrato(contrato, linhas_db, dist)
    partes = _partes_cobranca_composicao(contrato, linhas_conta, "POR_CONSULTA")
    return [str(parte) for parte in partes]


class ProtocoloPersonalizadoPendentesView(APIView):
    """GET /clinica-beleza/protocolos/personalizados/pendentes/?patient="""

    permission_classes = CLINICA_AGENDA

    def get(self, request):
        from django.db.models import Count, Q

        patient = _buscar(Patient, request.query_params.get("patient"), "Cliente não encontrada.")
        if isinstance(patient, Response):
            return patient
        # Ignora CANCELLED/NO_SHOW para permitir reagendar após cancelar todas as sessões.
        contratos = (
            ProtocoloContrato.objects.filter(patient=patient, protocol__isnull=True)
            .annotate(
                sessoes_vivas=Count(
                    "agendamentos",
                    filter=~Q(agendamentos__status__in=("CANCELLED", "NO_SHOW")),
                ),
            )
            .filter(sessoes_vivas=0)
            .prefetch_related("procedimentos__procedure", "distribuicao_sessoes")
            .order_by("-created_at")
        )
        from .models import ProtocoloContrato
        from .pacote_quantidades import disponivel_por_procedimento
        from .protocolo_personalizado import mapa_quantidades_pacote

        protocolos = []
        for item in contratos:
            if getattr(item, "modalidade", "") == ProtocoloContrato.MODALIDADE_PACOTE:
                continue
            protocolos.append({
                "id": item.id,
                "nome": item.nome or "Protocolo personalizado",
                "modalidade": "protocolo",
                "sessoes": item.sessoes,
                "intervalo_quantidade": item.intervalo_quantidade,
                "intervalo_unidade": item.intervalo_unidade,
                "tempo_minutos": item.tempo_minutos,
                "valor_total": str(item.valor_total),
                "valores_sessoes": _valores_da_composicao(item),
                "procedimentos_disponiveis": [],
            })
        pacotes = (
            ProtocoloContrato.objects.filter(
                patient=patient,
                protocol__isnull=True,
                modalidade=ProtocoloContrato.MODALIDADE_PACOTE,
            )
            .prefetch_related("procedimentos__procedure", "agendamentos__appointment_procedures")
            .order_by("-created_at")
        )
        for item in pacotes:
            contratado, reservado, _realizado = mapa_quantidades_pacote(item)
            livre = disponivel_por_procedimento(contratado, reservado)
            disponiveis = []
            for linha in item.procedimentos.all():
                quantidade = int(livre.get(linha.procedure_id, 0))
                if quantidade < 1:
                    continue
                disponiveis.append({
                    "id": linha.procedure_id,
                    "nome": linha.procedure.nome,
                    "quantidade": quantidade,
                    "tempo_estimado": int(getattr(linha.procedure, "tempo_estimado", 0) or 0),
                })
            if not disponiveis:
                continue
            protocolos.append({
                "id": item.id,
                "nome": item.nome or "Pacote de procedimentos",
                "modalidade": "pacote",
                "sessoes": 1,
                "intervalo_quantidade": item.intervalo_quantidade,
                "intervalo_unidade": item.intervalo_unidade,
                "tempo_minutos": item.tempo_minutos,
                "valor_total": str(item.valor_total),
                "procedimentos_disponiveis": disponiveis,
            })
        return Response(protocolos)


class ProtocoloPersonalizadoAgendarView(APIView):
    """POST /clinica-beleza/protocolos/personalizados/<id>/agendar/"""

    permission_classes = CLINICA_AGENDA

    def post(self, request, pk):
        data = request.data or {}
        try:
            contrato = ProtocoloContrato.objects.select_related("patient", "patient__convenio").get(
                pk=pk,
                protocol__isnull=True,
            )
        except ProtocoloContrato.DoesNotExist:
            return Response({"detail": "Protocolo não encontrado."}, status=status.HTTP_404_NOT_FOUND)

        scope = resolve_agenda_professional_scope(request)
        professional_id = data.get("professional")
        if scope is not None:
            if scope and str(professional_id or scope) != str(scope):
                return Response(
                    {"detail": "Você só pode agendar na sua agenda."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            professional_id = scope
        professional = _buscar(Professional, professional_id, "Profissional não encontrada.")
        local = _buscar(LocalAtendimento, data.get("local_atendimento"), "Local de atendimento não encontrado.")
        for item in (professional, local):
            if isinstance(item, Response):
                return item
        inicio = parse_datetime(str(data.get("data_inicio") or ""))
        if inicio is None:
            return Response(
                {"detail": "Informe a data e a hora da primeira sessão."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            resultado = agendar_protocolo_personalizado(
                contrato=contrato,
                professional=professional,
                local_atendimento=local,
                data_inicio=inicio,
                forma_cobranca=str(data.get("forma_cobranca") or "").strip(),
                procedimentos=data.get("procedimentos") or None,
                request=request,
            )
        except AgendaValidationError as exc:
            return Response({"detail": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultado, status=status.HTTP_201_CREATED)


def _serializar_protocolo_personalizado(contrato):
    from .models import Payment
    from .protocolo_acompanhamento import montar_acompanhamento_contrato

    status_lista = [item.status for item in contrato.agendamentos.all()]
    appt_ids = [item.id for item in contrato.agendamentos.all()]
    tem_pagamento = (
        Payment.objects.filter(appointment_id__in=appt_ids)
        .exclude(status="CANCELLED")
        .exists()
        if appt_ids
        else False
    )
    rotulos = _rotulos_categoria_procedimento()
    dist_por_proc: dict[int, list] = {}
    for cell in contrato.distribuicao_sessoes.all():
        dist_por_proc.setdefault(cell.procedure_id, []).append({
            "sessao": cell.sessao_numero,
            "quantidade": cell.quantidade,
        })
    procedimentos = []
    for linha in contrato.procedimentos.all():
        slug, rotulo = _categoria_de_procedimento(linha.procedure.categoria, rotulos)
        dist = sorted(dist_por_proc.get(linha.procedure_id, []), key=lambda c: c["sessao"])
        procedimentos.append({
            "id": linha.procedure_id,
            "nome": linha.procedure.nome,
            "preco": str(linha.valor),
            "quantidade": int(linha.quantidade or 1),
            "distribuicao": dist,
            "categoria": slug,
            "categoria_nome": rotulo,
            "desconto_tipo": linha.desconto_tipo or "percentual",
            "desconto_valor": str(linha.desconto_valor or 0),
        })
    produtos = []
    por_sessao = list(contrato.produtos_por_sessao.all())
    if por_sessao:
        agrupado: dict[int, dict] = {}
        for linha in por_sessao:
            atual = agrupado.setdefault(linha.produto_id, {
                "produto": linha.produto,
                "quantidade": linha.quantidade,
                "sessoes": [],
            })
            atual["sessoes"].append(linha.sessao_numero)
        for produto_id, linha in agrupado.items():
            slug, rotulo = _categoria_de_produto(linha["produto"])
            produtos.append({
                "produto_id": produto_id,
                "nome": linha["produto"].nome,
                "quantidade": str(linha["quantidade"]),
                "unidade": linha["produto"].unidade_medida or "",
                "tipo_item": getattr(linha["produto"], "tipo_item", "") or "consumo",
                "sessoes": sorted(linha["sessoes"]),
                "categoria": slug,
                "categoria_nome": rotulo,
            })
    else:
        for linha in contrato.produtos_sessao.all():
            slug, rotulo = _categoria_de_produto(linha.produto)
            produtos.append({
                "produto_id": linha.produto_id,
                "nome": linha.produto.nome,
                "quantidade": str(linha.quantidade),
                "unidade": linha.produto.unidade_medida or "",
                "tipo_item": getattr(linha.produto, "tipo_item", "") or "consumo",
                "sessoes": [],
                "categoria": slug,
                "categoria_nome": rotulo,
            })
    acompanhamento = montar_acompanhamento_contrato(contrato)
    from .models import ProtocoloContrato
    from .protocolo_personalizado import mapa_quantidades_pacote

    modalidade = getattr(contrato, "modalidade", None) or ProtocoloContrato.MODALIDADE_PROTOCOLO
    recebido = Decimal(str(acompanhamento.get("valor_recebido") or 0))
    total = Decimal(str(contrato.valor_total or 0))
    if total > 0 and recebido >= total:
        situacao_financeira = "quitado"
    elif recebido > 0:
        situacao_financeira = "parcial"
    else:
        situacao_financeira = "em_aberto"
    progresso_execucao = acompanhamento
    if modalidade == ProtocoloContrato.MODALIDADE_PACOTE:
        contratado, _reservado, realizado = mapa_quantidades_pacote(contrato)
        qtd_contratada = sum(contratado.values())
        qtd_feita = sum(realizado.values())
        qtd_pendente = max(0, qtd_contratada - qtd_feita)
        progresso_execucao = {
            **acompanhamento,
            "procedimentos_contratados": qtd_contratada,
            "procedimentos_realizados": qtd_feita,
            "procedimentos_pendentes": qtd_pendente,
            "progresso_percentual": min(100, round((qtd_feita / qtd_contratada) * 100)) if qtd_contratada else 0,
        }
    return {
        "id": contrato.id,
        "modalidade": modalidade,
        "situacao_financeira": situacao_financeira,
        "nome": contrato.nome or ("Pacote de procedimentos" if modalidade == "pacote" else "Protocolo personalizado"),
        "sessoes": contrato.sessoes,
        "intervalo_quantidade": contrato.intervalo_quantidade,
        "intervalo_unidade": contrato.intervalo_unidade,
        "tempo_minutos": contrato.tempo_minutos,
        "materiais_necessarios": contrato.materiais_necessarios or "",
        "preparacao": contrato.preparacao or "",
        "execucao": contrato.execucao or "",
        "pos_procedimento": contrato.pos_procedimento or "",
        "contraindicacoes": contrato.contraindicacoes or "",
        "cuidados_especiais": contrato.cuidados_especiais or "",
        "desconto_escopo": contrato.desconto_escopo or "total",
        "desconto_tipo": contrato.desconto_tipo or "percentual",
        "desconto_valor": str(contrato.desconto_valor),
        "valor_bruto": str(contrato.valor_bruto),
        "valor_total": acompanhamento["valor_total"],
        "composicao_version": getattr(contrato, "composicao_version", 1),
        "na_agenda": acompanhamento["sessoes_agenda"],
        "pode_editar": protocolo_pode_editar(status_lista),
        "pode_excluir": motivo_impede_exclusao(status_lista, tem_pagamento) == "",
        "procedimentos": procedimentos,
        "produtos": produtos,
        **progresso_execucao,
    }


def _rotulos_categoria_procedimento():
    """Slug e nome das categorias cadastradas, para não misturar o rótulo cru."""
    por_slug = {}
    por_nome = {}
    for item in CategoriaProcedimento.objects.filter(is_active=True).order_by("ordem", "nome"):
        por_slug[item.slug.lower()] = (item.slug, item.nome)
        por_nome[item.nome.strip().lower()] = (item.slug, item.nome)
    return por_slug, por_nome


def _categoria_de_procedimento(raw, rotulos):
    por_slug, por_nome = rotulos
    texto = (raw or "").strip()
    if not texto:
        return "outro", "Outro"
    chave = texto.lower()
    if chave in por_slug:
        return por_slug[chave]
    if chave in por_nome:
        return por_nome[chave]
    return chave, texto


def _categoria_de_produto(produto):
    categoria = getattr(produto, "categoria", None)
    if categoria is not None and getattr(categoria, "is_active", True):
        return categoria.slug, categoria.nome
    return "outro", "Outro"


def _profissional_fixo(request):
    """A profissional grava o protocolo no próprio nome. Admin escolhe."""
    _loja, prof = _loja_and_profissional(request)
    if prof in (None, "superuser"):
        return None
    if getattr(prof, "perfil", None) == "profissional":
        return professional_id_do_usuario(request)
    return None


def _procedimentos_do_pedido(raw):
    if not isinstance(raw, list) or not raw:
        raise AgendaValidationError("Inclua ao menos um procedimento.")
    pedidos = []
    for item in raw:
        if isinstance(item, dict):
            pk = int(item.get("procedure") or item.get("id"))
            tipo = str(item.get("desconto_tipo") or "").strip().lower()
            valor = item.get("desconto_valor") or 0
            quantidade = item.get("quantidade")
            distribuicao = item.get("distribuicao")
            distribuir_todas = bool(item.get("distribuir_todas_sessoes"))
        else:
            pk = int(item)
            tipo = ""
            valor = 0
            quantidade = 1
            distribuicao = None
            distribuir_todas = False
        pedidos.append((pk, tipo, valor, quantidade, distribuicao, distribuir_todas))
    encontrados = {
        item.id: item
        for item in Procedure.objects.filter(pk__in=[pk for pk, *_rest in pedidos])
    }
    procedimentos = []
    for pk, tipo, valor, quantidade, distribuicao, distribuir_todas in pedidos:
        procedure = encontrados.get(pk)
        if procedure is None:
            raise AgendaValidationError("Procedimento não encontrado.")
        procedimentos.append({
            "procedure": procedure,
            "desconto_tipo": tipo,
            "desconto_valor": valor,
            "quantidade": quantidade,
            "distribuicao": distribuicao,
            "distribuir_todas_sessoes": distribuir_todas,
        })
    return procedimentos


def _produtos_do_pedido(raw):
    if not raw:
        return []
    if not isinstance(raw, list):
        raise AgendaValidationError("Revise os produtos de cada sessão.")
    ids = [int(item.get("produto_id")) for item in raw]
    encontrados = {item.id: item for item in ProdutoEstoque.objects.filter(pk__in=ids)}
    produtos = []
    for item in raw:
        produto = encontrados.get(int(item.get("produto_id")))
        if produto is None:
            raise AgendaValidationError("Produto não encontrado.")
        produtos.append({
            "produto": produto,
            "quantidade": item.get("quantidade"),
            "sessoes": item.get("sessoes") or [],
        })
    return produtos


def _buscar(model, raw_id, mensagem):
    try:
        pk = int(raw_id)
    except (TypeError, ValueError):
        return Response({"detail": mensagem}, status=status.HTTP_400_BAD_REQUEST)
    try:
        return model.objects.get(pk=pk)
    except model.DoesNotExist:
        return Response({"detail": mensagem}, status=status.HTTP_400_BAD_REQUEST)
