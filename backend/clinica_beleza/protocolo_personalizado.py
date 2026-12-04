"""Protocolo montado na ficha da cliente: vários procedimentos, desconto e sessões na agenda."""

from __future__ import annotations

from decimal import ROUND_DOWN, Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from .agenda_service import AgendaValidationError
from .protocolo_comercial import (
    FORMAS_COBRANCA,
    LIMITE_BUSCA_HORARIO,
    UNIDADES_INTERVALO,
    datas_das_sessoes,
    encaixar_horarios,
    intervalos_ocupados_profissional,
)


CAMPOS_ETAPAS = (
    "materiais_necessarios",
    "preparacao",
    "execucao",
    "pos_procedimento",
    "contraindicacoes",
    "cuidados_especiais",
)


def etapas_do_pedido(data) -> dict:
    origem = data or {}
    return {chave: str(origem.get(chave) or "").strip() for chave in CAMPOS_ETAPAS}


def aplicar_desconto_protocolo(bruto, tipo: str, valor) -> tuple[Decimal, Decimal]:
    """Devolve o desconto e o líquido. Porcentagem de 0 a 100. Valor fixo não passa da soma."""
    total = Decimal(str(bruto or 0)).quantize(Decimal("0.01"))
    informado = Decimal(str(valor or 0)).quantize(Decimal("0.01"))
    tipo = (tipo or "").strip().lower()
    if tipo == "percentual":
        if informado < 0 or informado > 100:
            raise AgendaValidationError("A porcentagem do desconto fica entre 0 e 100.")
        desconto = (total * informado / Decimal(100)).quantize(Decimal("0.01"))
    elif tipo == "fixo":
        if informado < 0:
            raise AgendaValidationError("O desconto não pode ser negativo.")
        desconto = min(informado, total)
    else:
        raise AgendaValidationError("Escolha desconto em reais ou em porcentagem.")
    return desconto, (total - desconto).quantize(Decimal("0.01"))


def repartir_valor(total, pesos) -> list[Decimal]:
    """Divide o valor da sessão na proporção dos procedimentos. O resto fica no último."""
    liquido = Decimal(str(total or 0)).quantize(Decimal("0.01"))
    pesos = [Decimal(str(item or 0)) for item in pesos]
    if not pesos:
        return []
    soma = sum(pesos, Decimal(0))
    if soma <= 0:
        base = (liquido / Decimal(len(pesos))).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        partes = [base] * len(pesos)
        partes[-1] = (liquido - base * (len(pesos) - 1)).quantize(Decimal("0.01"))
        return partes
    partes = []
    acumulado = Decimal(0)
    for indice, peso in enumerate(pesos):
        if indice == len(pesos) - 1:
            partes.append((liquido - acumulado).quantize(Decimal("0.01")))
        else:
            parte = (liquido * peso / soma).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
            partes.append(parte)
            acumulado += parte
    return partes


def _normalizar_procedimento(item) -> dict:
    if isinstance(item, dict):
        procedure = item.get("procedure", item)
        tipo = (item.get("desconto_tipo") or "").strip().lower()
        valor = item.get("desconto_valor") or 0
        try:
            quantidade = int(item.get("quantidade") or 1)
        except (TypeError, ValueError):
            quantidade = 0
        distribuicao = item.get("distribuicao")
        distribuir_todas = bool(item.get("distribuir_todas_sessoes"))
    else:
        procedure = item
        tipo = ""
        valor = 0
        quantidade = 1
        distribuicao = None
        distribuir_todas = False
    if tipo not in ("", "percentual", "fixo"):
        raise AgendaValidationError("Escolha desconto em reais ou em porcentagem.")
    if quantidade < 1:
        raise AgendaValidationError("A quantidade de aplicações precisa ser pelo menos 1.")
    return {
        "procedure": procedure,
        "desconto_tipo": tipo,
        "desconto_valor": valor,
        "quantidade": quantidade,
        "distribuicao": distribuicao,
        "distribuir_todas_sessoes": distribuir_todas,
    }


def _normalizar_distribuicao(item: dict, sessoes: int) -> list[dict]:
    """Resolve a grade: atalho todas as sessões ou lista explícita. Não inventa quantidade."""
    qty = int(item["quantidade"])
    sessoes = int(sessoes)
    if item.get("distribuir_todas_sessoes"):
        if qty != sessoes:
            raise AgendaValidationError(
                "Para distribuir em todas as sessões, a quantidade de aplicações "
                "precisa ser igual ao número de sessões (1 por sessão).",
            )
        return [{"sessao": n, "quantidade": 1} for n in range(1, sessoes + 1)]

    raw = item.get("distribuicao")
    if not isinstance(raw, list) or not raw:
        raise AgendaValidationError(
            "Informe em quais sessões cada procedimento será aplicado.",
        )
    mapa: dict[int, int] = {}
    for cell in raw:
        if not isinstance(cell, dict):
            raise AgendaValidationError("Revise a distribuição por sessão.")
        try:
            sessao = int(cell.get("sessao"))
            q = int(cell.get("quantidade") or 0)
        except (TypeError, ValueError):
            raise AgendaValidationError("Revise a distribuição por sessão.")
        if sessao < 1 or sessao > sessoes:
            raise AgendaValidationError(
                f"A sessão {sessao} está fora do protocolo ({sessoes} sessões).",
            )
        if q < 1:
            continue
        mapa[sessao] = mapa.get(sessao, 0) + q
    if not mapa:
        raise AgendaValidationError(
            "Informe em quais sessões cada procedimento será aplicado.",
        )
    soma = sum(mapa.values())
    if soma != qty:
        nome = getattr(item.get("procedure"), "nome", "") or "procedimento"
        raise AgendaValidationError(
            f"A distribuição de {nome} soma {soma} aplicações, mas a quantidade é {qty}.",
        )
    return [{"sessao": s, "quantidade": mapa[s]} for s in sorted(mapa)]


def _validar_itens(procedimentos, produtos, *, sessoes: int, exigir_grade: bool = True):
    procedimentos = [_normalizar_procedimento(item) for item in (procedimentos or [])]
    if not procedimentos:
        raise AgendaValidationError("Inclua ao menos um procedimento.")
    vistos = set()
    for item in procedimentos:
        procedure = item["procedure"]
        if procedure.id in vistos:
            raise AgendaValidationError("Cada procedimento entra uma vez no protocolo.")
        if not getattr(procedure, "is_active", True):
            raise AgendaValidationError(f"O procedimento {procedure.nome} está inativo.")
        vistos.add(procedure.id)
        if exigir_grade:
            item["distribuicao"] = _normalizar_distribuicao(item, sessoes)
        else:
            item["distribuicao"] = []

    produtos = list(produtos or [])
    produtos_vistos = set()
    for item in produtos:
        produto = item["produto"]
        try:
            quantidade = Decimal(str(item["quantidade"]).replace(",", "."))
        except (InvalidOperation, TypeError, ValueError):
            raise AgendaValidationError("A quantidade do produto por sessão precisa ser maior que zero.")
        if quantidade <= 0:
            raise AgendaValidationError("A quantidade do produto por sessão precisa ser maior que zero.")
        if produto.id in produtos_vistos:
            raise AgendaValidationError("Cada produto entra uma vez por sessão.")
        if not getattr(produto, "is_active", True):
            raise AgendaValidationError(f"O produto {produto.nome} está inativo.")
        sessoes_item = []
        for bruto in item.get("sessoes") or []:
            try:
                numero = int(bruto)
            except (TypeError, ValueError):
                raise AgendaValidationError("Revise as sessões do produto.")
            if numero < 1 or (exigir_grade and numero > int(sessoes)):
                raise AgendaValidationError(f"A sessão {numero} está fora do protocolo.")
            if numero not in sessoes_item:
                sessoes_item.append(numero)
        item["quantidade"] = quantidade
        item["sessoes"] = sorted(sessoes_item)
        produtos_vistos.add(produto.id)
    return procedimentos, produtos


def _linhas_de_preco(patient, procedimentos, precos_contratados=None):
    from .convenio_service import resolver_preco_procedimento

    convenio = None
    convenio_paciente = getattr(patient, "convenio", None)
    if convenio_paciente is not None and getattr(convenio_paciente, "is_active", False):
        convenio = convenio_paciente
    gravados = precos_contratados or {}
    linhas = []
    for item in procedimentos:
        procedure = item["procedure"]
        if procedure.id in gravados:
            unitario = Decimal(str(gravados[procedure.id] or 0)).quantize(Decimal("0.01"))
        else:
            unitario = Decimal(str(resolver_preco_procedimento(convenio, procedure) or 0)).quantize(Decimal("0.01"))
        qty = max(1, int(item.get("quantidade") or 1))
        linhas.append({
            "procedure": procedure,
            "preco_unitario": unitario,
            "preco": (unitario * qty).quantize(Decimal("0.01")),
            "quantidade": qty,
            "distribuicao": item.get("distribuicao") or [],
            "desconto_tipo": item.get("desconto_tipo") or "",
            "desconto_valor": item.get("desconto_valor") or 0,
        })
    return convenio, linhas


def _conta_do_pacote(linhas, escopo: str, desconto_tipo: str, desconto_valor) -> dict:
    """Conta do pacote: cada linha já traz preco = unitário × quantidade."""
    from .protocolo_comercial import preco_da_promocao

    modo = "individual" if (escopo or "").strip().lower() == "individual" else "total"
    conta = preco_da_promocao(linhas, modo, desconto_tipo, desconto_valor)
    # Reanexa metadados de quantidade/distribuição (preco_da_promocao não os propaga).
    por_proc = {}
    for linha in linhas:
        proc = linha.get("procedure")
        if proc is not None:
            por_proc[proc.id] = linha
    for saida in conta["linhas"]:
        proc = saida.get("procedure")
        origem = por_proc.get(getattr(proc, "id", None))
        if origem is None:
            continue
        saida["preco_unitario"] = origem.get("preco_unitario", saida["preco"])
        saida["quantidade"] = origem.get("quantidade", 1)
        saida["distribuicao"] = origem.get("distribuicao") or []
    return conta, modo


def ratear_liquido_por_sessoes(valor_total, brutos_por_sessao: list) -> list[Decimal]:
    """Rateio proporcional do líquido do pacote; resto de centavos na última sessão com bruto > 0."""
    liquido = Decimal(str(valor_total or 0)).quantize(Decimal("0.01"))
    brutos = [Decimal(str(b or 0)).quantize(Decimal("0.01")) for b in brutos_por_sessao]
    if not brutos:
        return []
    soma = sum(brutos, Decimal("0.00"))
    if soma <= 0:
        return [Decimal("0.00")] * len(brutos)
    indices_positivos = [i for i, b in enumerate(brutos) if b > 0]
    ultimo = indices_positivos[-1]
    partes = [Decimal("0.00")] * len(brutos)
    acumulado = Decimal("0.00")
    for i, bruto in enumerate(brutos):
        if bruto <= 0:
            continue
        if i == ultimo:
            partes[i] = (liquido - acumulado).quantize(Decimal("0.01"))
        else:
            parte = (liquido * bruto / soma).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
            partes[i] = parte
            acumulado += parte
    return partes


def brutos_por_sessao_das_linhas(linhas, sessoes: int) -> list[Decimal]:
    """Bruto de cada sessão = Σ (unitário × qty na sessão)."""
    brutos = [Decimal("0.00")] * max(1, int(sessoes))
    for linha in linhas:
        unit = Decimal(str(linha.get("preco_unitario") or linha.get("preco") or 0)).quantize(Decimal("0.01"))
        for cell in linha.get("distribuicao") or []:
            idx = int(cell["sessao"]) - 1
            if 0 <= idx < len(brutos):
                brutos[idx] += (unit * int(cell["quantidade"])).quantize(Decimal("0.01"))
    return [b.quantize(Decimal("0.01")) for b in brutos]


def liquidos_por_sessao_individual(linhas, sessoes: int, valor_total) -> list[Decimal]:
    """Com desconto individual: soma (líquido_unitário × qty) por sessão e ajusta centavos."""
    brutos_liq = [Decimal("0.00")] * max(1, int(sessoes))
    for linha in linhas:
        qty = max(1, int(linha.get("quantidade") or 1))
        liquido_linha = Decimal(str(linha.get("liquido") or 0)).quantize(Decimal("0.01"))
        unit_liq = (liquido_linha / Decimal(qty)).quantize(Decimal("0.0001"))
        for cell in linha.get("distribuicao") or []:
            idx = int(cell["sessao"]) - 1
            if 0 <= idx < len(brutos_liq):
                brutos_liq[idx] += (unit_liq * int(cell["quantidade"])).quantize(Decimal("0.01"))
    return ratear_liquido_por_sessoes(valor_total, brutos_liq)


def snapshot_contrato_personalizado(contrato) -> dict:
    """Foto para auditoria (create/update/delete)."""
    procs = []
    for linha in contrato.procedimentos.select_related("procedure").order_by("id"):
        dist = [
            {"sessao": d.sessao_numero, "quantidade": d.quantidade}
            for d in contrato.distribuicao_sessoes.filter(procedure_id=linha.procedure_id).order_by("sessao_numero")
        ]
        procs.append({
            "procedure_id": linha.procedure_id,
            "nome": getattr(linha.procedure, "nome", ""),
            "valor": str(linha.valor),
            "quantidade": linha.quantidade,
            "distribuicao": dist,
            "desconto_tipo": linha.desconto_tipo,
            "desconto_valor": str(linha.desconto_valor),
        })
    return {
        "contrato_id": contrato.id,
        "nome": contrato.nome,
        "sessoes": contrato.sessoes,
        "valor_bruto": str(contrato.valor_bruto),
        "valor_total": str(contrato.valor_total),
        "desconto_escopo": contrato.desconto_escopo,
        "desconto_tipo": contrato.desconto_tipo,
        "desconto_valor": str(contrato.desconto_valor),
        "forma_cobranca": contrato.forma_cobranca,
        "composicao_version": getattr(contrato, "composicao_version", 1),
        "procedimentos": procs,
    }


def _auditar_protocolo(request, acao: str, descricao: str, detalhes: dict, sucesso: bool = True):
    if request is None:
        return
    try:
        from core.audit import registrar_audit_manual
        registrar_audit_manual(request, acao, descricao=descricao, sucesso=sucesso, detalhes=detalhes)
    except Exception:
        pass


def protocolo_quitado(contrato) -> bool:
    """Pacote integralmente quitado: não gerar nova cobrança nas sessões."""
    from .protocolo_acompanhamento import montar_acompanhamento_contrato

    acomp = montar_acompanhamento_contrato(contrato)
    try:
        recebido = Decimal(str(acomp.get("valor_recebido") or 0))
        total = Decimal(str(contrato.valor_total or 0))
    except Exception:
        return False
    if total <= 0:
        return False
    if recebido >= total:
        return True
    forma = (contrato.forma_cobranca or "").strip()
    return forma == "TOTAL" and contrato_tem_recebimento(contrato)


_STATUS_IGNORADO = ("CANCELLED", "NO_SHOW")
_STATUS_IMPEDE_EXCLUSAO = ("CONFIRMED", "IN_PROGRESS", "COMPLETED")


def protocolo_pode_editar(status_agendamentos) -> bool:
    """O pacote só muda de composição enquanto não há sessão viva na agenda."""
    return not any(status not in _STATUS_IGNORADO for status in status_agendamentos)


def motivo_impede_exclusao(status_agendamentos, tem_pagamento: bool) -> str:
    if any(status in _STATUS_IMPEDE_EXCLUSAO for status in status_agendamentos):
        return "Este protocolo já teve sessão com a cliente presente. Ele permanece no prontuário."
    if tem_pagamento:
        return "Este protocolo já tem pagamento. Ele permanece no prontuário."
    return ""


def _modalidade_do_pedido(valor: str) -> str:
    from .models import ProtocoloContrato

    texto = (valor or ProtocoloContrato.MODALIDADE_PROTOCOLO).strip().lower()
    if texto not in (ProtocoloContrato.MODALIDADE_PACOTE, ProtocoloContrato.MODALIDADE_PROTOCOLO):
        raise AgendaValidationError("Escolha pacote de procedimentos ou protocolo de tratamento.")
    return texto


def criar_protocolo_personalizado(
    *,
    patient,
    procedimentos,
    produtos,
    desconto_tipo: str,
    desconto_valor,
    desconto_escopo: str = "total",
    sessoes: int | None = None,
    intervalo_quantidade: int | None = None,
    intervalo_unidade: str = "",
    tempo_minutos: int | None = None,
    nome: str = "",
    etapas: dict | None = None,
    modalidade: str = "protocolo",
    request=None,
) -> dict:
    """Grava o contrato da cliente. Profissional, agenda e pagamento ficam para depois."""
    from .agenda_service import _bloquear_se_paciente_inadimplente
    from .models import ProtocoloContrato

    if not patient:
        raise AgendaValidationError("Selecione a cliente.")
    tipo = _modalidade_do_pedido(modalidade)
    eh_pacote = tipo == ProtocoloContrato.MODALIDADE_PACOTE
    if not eh_pacote:
        if intervalo_unidade not in UNIDADES_INTERVALO:
            raise AgendaValidationError("Escolha o intervalo em dias, semanas ou meses.")
        if int(sessoes or 0) < 1:
            raise AgendaValidationError("O protocolo precisa de ao menos uma sessão.")
        if int(intervalo_quantidade or 0) < 1:
            raise AgendaValidationError("Informe o intervalo entre as sessões.")
        if int(tempo_minutos or 0) < 1:
            raise AgendaValidationError("Informe a duração de cada atendimento, em minutos.")
        qtd_sessoes = int(sessoes)
        produtos_pedido = produtos
        etapas_pedido = etapas
    else:
        qtd_sessoes = 1
        produtos_pedido = []
        etapas_pedido = None
    procedimentos, produtos_pedido = _validar_itens(
        procedimentos, produtos_pedido, sessoes=qtd_sessoes, exigir_grade=not eh_pacote,
    )
    _convenio, linhas = _linhas_de_preco(patient, procedimentos)
    conta, modo = _conta_do_pacote(linhas, desconto_escopo, desconto_tipo, desconto_valor)
    _bloquear_se_paciente_inadimplente(patient, request=request)

    titulo = (nome or "").strip() or ("Pacote de procedimentos" if eh_pacote else "Protocolo personalizado")
    loja_id = patient.loja_id
    tipo_gravado = "" if modo == "individual" else (desconto_tipo or "").strip().lower()
    valor_gravado = conta["desconto"] if modo == "individual" else Decimal(str(desconto_valor or 0)).quantize(Decimal("0.01"))
    # Totais = Σ (unitário × quantidade de aplicações), sem multiplicar pelas sessões.
    valor_bruto_pacote = Decimal(str(conta["bruto"])).quantize(Decimal("0.01"))
    valor_total_pacote = Decimal(str(conta["liquido"])).quantize(Decimal("0.01"))

    with transaction.atomic():
        contrato = ProtocoloContrato.objects.create(
            protocol=None,
            patient=patient,
            professional=None,
            local_atendimento=None,
            modalidade=tipo,
            forma_cobranca="",
            nome=titulo,
            valor_bruto=valor_bruto_pacote,
            desconto_escopo=modo,
            desconto_tipo=tipo_gravado,
            desconto_valor=valor_gravado,
            valor_total=valor_total_pacote,
            tempo_minutos=int(tempo_minutos) if tempo_minutos else None,
            intervalo_quantidade=None if eh_pacote else int(intervalo_quantidade),
            intervalo_unidade="" if eh_pacote else intervalo_unidade,
            data_inicio=None,
            sessoes=None if eh_pacote else qtd_sessoes,
            composicao_version=2,
            loja_id=loja_id,
            **etapas_do_pedido(etapas_pedido),
        )
        _gravar_itens(contrato, conta["linhas"], produtos_pedido, loja_id, modo)

    _auditar_protocolo(
        request,
        "protocolo_personalizado_criar",
        f"Protocolo personalizado {contrato.id} criado",
        snapshot_contrato_personalizado(contrato),
    )
    return {
        "contrato_id": contrato.id,
        "nome": titulo,
        "valor_bruto": str(valor_bruto_pacote),
        "desconto": str(Decimal(str(conta["desconto"])).quantize(Decimal("0.01"))),
        "valor_total": str(valor_total_pacote),
    }


def _gravar_itens(contrato, linhas, produtos, loja_id, modo: str):
    from .models import (
        ProtocoloContratoProcedimento,
        ProtocoloContratoProduto,
        ProtocoloContratoProdutoSessao,
        ProtocoloContratoSessaoProcedimento,
    )

    contrato.procedimentos.all().delete()
    contrato.produtos_sessao.all().delete()
    contrato.produtos_por_sessao.all().delete()
    contrato.distribuicao_sessoes.all().delete()
    for linha in linhas:
        unitario = Decimal(str(linha.get("preco_unitario") or linha["preco"])).quantize(Decimal("0.01"))
        qty = max(1, int(linha.get("quantidade") or 1))
        ProtocoloContratoProcedimento.objects.create(
            contrato=contrato,
            procedure=linha["procedure"],
            valor=unitario,
            quantidade=qty,
            desconto_tipo=(linha.get("desconto_tipo") or "") if modo == "individual" else "",
            desconto_valor=(linha.get("desconto_valor") or Decimal("0.00")) if modo == "individual" else Decimal("0.00"),
            loja_id=loja_id,
        )
        for cell in linha.get("distribuicao") or []:
            ProtocoloContratoSessaoProcedimento.objects.create(
                contrato=contrato,
                procedure=linha["procedure"],
                sessao_numero=int(cell["sessao"]),
                quantidade=int(cell["quantidade"]),
                loja_id=loja_id,
            )
    for item in produtos:
        quantidade = Decimal(str(item["quantidade"])).quantize(Decimal("0.01"))
        sessoes_item = item.get("sessoes") or []
        if sessoes_item:
            for numero in sessoes_item:
                ProtocoloContratoProdutoSessao.objects.create(
                    contrato=contrato,
                    produto=item["produto"],
                    sessao_numero=int(numero),
                    quantidade=quantidade,
                    loja_id=loja_id,
                )
        else:
            ProtocoloContratoProduto.objects.create(
                contrato=contrato,
                produto=item["produto"],
                quantidade=quantidade,
                loja_id=loja_id,
            )


def atualizar_protocolo_personalizado(
    contrato,
    *,
    procedimentos,
    produtos,
    desconto_tipo: str,
    desconto_valor,
    desconto_escopo: str = "total",
    sessoes: int,
    intervalo_quantidade: int,
    intervalo_unidade: str,
    tempo_minutos: int,
    nome: str = "",
    etapas: dict | None = None,
    request=None,
    forcar_admin: bool = False,
) -> dict:
    """Atualiza o pacote. Com sessão viva, só admin e sem mexer em valores já recebidos."""
    from .agenda_service import _bloquear_se_paciente_inadimplente

    if getattr(contrato, "protocol_id", None):
        raise AgendaValidationError("Este protocolo é do catálogo da clínica.")
    status = list(contrato.agendamentos.values_list("status", flat=True))
    antes = snapshot_contrato_personalizado(contrato)
    tem_vivos = not protocolo_pode_editar(status)
    if tem_vivos and not forcar_admin:
        raise AgendaValidationError(
            "Este protocolo já está na agenda. Exclua o pacote para tirar as sessões que ainda não foram atendidas."
        )
    if tem_vivos and forcar_admin and contrato_tem_recebimento(contrato):
        raise AgendaValidationError(
            "Este protocolo já teve recebimento. Valores e grade das sessões pagas não mudam.",
        )
    from .models import ProtocoloContrato

    eh_pacote = getattr(contrato, "modalidade", ProtocoloContrato.MODALIDADE_PROTOCOLO) == ProtocoloContrato.MODALIDADE_PACOTE
    if not eh_pacote:
        if intervalo_unidade not in UNIDADES_INTERVALO:
            raise AgendaValidationError("Escolha o intervalo em dias, semanas ou meses.")
        if int(sessoes or 0) < 1:
            raise AgendaValidationError("O protocolo precisa de ao menos uma sessão.")
        if int(intervalo_quantidade or 0) < 1:
            raise AgendaValidationError("Informe o intervalo entre as sessões.")
        if int(tempo_minutos or 0) < 1:
            raise AgendaValidationError("Informe a duração de cada atendimento, em minutos.")
        qtd_sessoes = int(sessoes)
    else:
        qtd_sessoes = 1
        produtos = []
        etapas = None
    procedimentos, produtos = _validar_itens(
        procedimentos, produtos, sessoes=qtd_sessoes, exigir_grade=not eh_pacote,
    )
    precos = {linha.procedure_id: linha.valor for linha in contrato.procedimentos.all()}
    _convenio, linhas = _linhas_de_preco(contrato.patient, procedimentos, precos)
    conta, modo = _conta_do_pacote(linhas, desconto_escopo, desconto_tipo, desconto_valor)
    _bloquear_se_paciente_inadimplente(contrato.patient, request=request)
    titulo = (nome or "").strip() or "Protocolo personalizado"
    tipo_gravado = "" if modo == "individual" else (desconto_tipo or "").strip().lower()
    valor_gravado = conta["desconto"] if modo == "individual" else Decimal(str(desconto_valor or 0)).quantize(Decimal("0.01"))
    valor_bruto_pacote = Decimal(str(conta["bruto"])).quantize(Decimal("0.01"))
    valor_total_pacote = Decimal(str(conta["liquido"])).quantize(Decimal("0.01"))

    with transaction.atomic():
        contrato.nome = titulo
        contrato.valor_bruto = valor_bruto_pacote
        contrato.desconto_escopo = modo
        contrato.desconto_tipo = tipo_gravado
        contrato.desconto_valor = valor_gravado
        contrato.valor_total = valor_total_pacote
        contrato.tempo_minutos = int(tempo_minutos) if tempo_minutos else None
        contrato.intervalo_quantidade = None if eh_pacote else int(intervalo_quantidade)
        contrato.intervalo_unidade = "" if eh_pacote else intervalo_unidade
        contrato.sessoes = None if eh_pacote else qtd_sessoes
        contrato.composicao_version = 2
        for chave, texto in etapas_do_pedido(etapas).items():
            setattr(contrato, chave, texto)
        contrato.save()
        _gravar_itens(contrato, conta["linhas"], produtos, contrato.loja_id, modo)
        if tem_vivos and forcar_admin and not eh_pacote:
            _realinhar_sessoes_futuras_sem_pagamento(contrato, conta["linhas"], modo)

    depois = snapshot_contrato_personalizado(contrato)
    _auditar_protocolo(
        request,
        "protocolo_personalizado_atualizar",
        f"Protocolo personalizado {contrato.id} atualizado",
        {"antes": antes, "depois": depois, "forcar_admin": forcar_admin},
    )
    return {
        "contrato_id": contrato.id,
        "nome": titulo,
        "valor_bruto": str(valor_bruto_pacote),
        "desconto": str(Decimal(str(conta["desconto"])).quantize(Decimal("0.01"))),
        "valor_total": str(valor_total_pacote),
    }


def _realinhar_sessoes_futuras_sem_pagamento(contrato, linhas_conta, modo: str) -> None:
    """Recria AppointmentProcedure de sessões futuras sem payment, conforme a nova grade."""
    from .models import AppointmentProcedure, Payment

    forma = (contrato.forma_cobranca or "").strip()
    sessoes = int(contrato.sessoes)
    if modo == "individual":
        partes = liquidos_por_sessao_individual(linhas_conta, sessoes, contrato.valor_total)
    else:
        partes = ratear_liquido_por_sessoes(
            contrato.valor_total,
            brutos_por_sessao_das_linhas(linhas_conta, sessoes),
        )
    if forma == "TOTAL":
        partes = [Decimal("0.00")] * sessoes
        # Mantém o valor na primeira sessão viva sem payment, se já era TOTAL.
        for appt in contrato.agendamentos.order_by("sessao_numero", "date"):
            if appt.status in _STATUS_IGNORADO:
                continue
            idx = (appt.sessao_numero or 1) - 1
            if 0 <= idx < len(partes):
                partes[idx] = Decimal(str(contrato.valor_total)).quantize(Decimal("0.01"))
            break

    for appt in contrato.agendamentos.order_by("sessao_numero", "date"):
        if appt.status in _STATUS_IGNORADO or appt.status in _STATUS_IMPEDE_EXCLUSAO:
            continue
        if Payment.objects.filter(appointment_id=appt.id).exclude(status="CANCELLED").exists():
            continue
        idx = (appt.sessao_numero or 1) - 1
        valor_sessao = partes[idx] if 0 <= idx < len(partes) else Decimal("0.00")
        itens_sessao = [
            linha for linha in linhas_conta
            if any(int(c["sessao"]) == (appt.sessao_numero or 0) for c in (linha.get("distribuicao") or []))
        ]
        pesos = []
        for linha in itens_sessao:
            unit = Decimal(str(linha.get("preco_unitario") or 0))
            qty_s = next(
                (int(c["quantidade"]) for c in linha["distribuicao"] if int(c["sessao"]) == appt.sessao_numero),
                0,
            )
            pesos.append((unit * qty_s).quantize(Decimal("0.01")))
        valores = repartir_valor(valor_sessao, pesos) if pesos else []
        AppointmentProcedure.objects.filter(appointment=appt).delete()
        for ordem, (linha, valor_linha) in enumerate(zip(itens_sessao, valores, strict=False)):
            qty_s = next(
                (int(c["quantidade"]) for c in linha["distribuicao"] if int(c["sessao"]) == appt.sessao_numero),
                1,
            )
            AppointmentProcedure.objects.create(
                appointment=appt,
                procedure=linha["procedure"],
                duracao_minutos=int(contrato.tempo_minutos or 0) or None,
                valor=valor_linha,
                quantidade=qty_s,
                ordem=ordem,
                loja_id=contrato.loja_id,
            )


def excluir_protocolo_personalizado(contrato, request=None) -> None:
    """Apaga o pacote e as sessões que ainda não foram atendidas nem pagas."""
    from .models import Payment

    if getattr(contrato, "protocol_id", None):
        raise AgendaValidationError("Este protocolo é do catálogo da clínica.")
    agendamentos = list(contrato.agendamentos.all())
    status = [item.status for item in agendamentos]
    appt_ids = [item.id for item in agendamentos]
    tem_pagamento = (
        Payment.objects.filter(appointment_id__in=appt_ids)
        .exclude(status="CANCELLED")
        .exists()
        if appt_ids
        else False
    )
    motivo = motivo_impede_exclusao(status, tem_pagamento)
    if motivo:
        raise AgendaValidationError(motivo)
    foto = snapshot_contrato_personalizado(contrato)
    with transaction.atomic():
        # Remove vivos e também CANCELLED/NO_SHOW para não deixar órfãos com SET_NULL.
        for item in agendamentos:
            item.delete()
        contrato.delete()
    _auditar_protocolo(
        request,
        "protocolo_personalizado_excluir",
        f"Protocolo personalizado {foto.get('contrato_id')} excluído",
        foto,
    )


def mapa_quantidades_pacote(contrato) -> tuple[dict, dict, dict]:
    """Contratado, reservado (menos cancelados) e realizado."""
    from .pacote_quantidades import STATUS_NAO_CONTA, STATUS_REALIZADO

    contratado = {
        linha.procedure_id: int(linha.quantidade or 1)
        for linha in contrato.procedimentos.all()
    }
    reservado = {chave: 0 for chave in contratado}
    realizado = {chave: 0 for chave in contratado}
    agendamentos = contrato.agendamentos.prefetch_related("appointment_procedures")
    for appointment in agendamentos:
        if appointment.status in STATUS_NAO_CONTA:
            continue
        for item in appointment.appointment_procedures.all():
            quantidade = int(item.quantidade or 1)
            reservado[item.procedure_id] = reservado.get(item.procedure_id, 0) + quantidade
            if appointment.status == STATUS_REALIZADO:
                realizado[item.procedure_id] = realizado.get(item.procedure_id, 0) + quantidade
    return contratado, reservado, realizado


def duracao_visita_pacote(linhas, pedido, professional=None, local_atendimento=None) -> int:
    """Duração da visita: soma dos procedimentos escolhidos, sem ficar abaixo do tempo da profissional."""
    from .duracao_consulta import tempo_consulta_base_minutos

    total = 0
    for linha in linhas:
        quantidade = int((pedido or {}).get(getattr(linha, "procedure_id", None), 0) or 0)
        if quantidade < 1:
            continue
        minutos = int(getattr(getattr(linha, "procedure", None), "tempo_estimado", 0) or 0)
        total += minutos * quantidade
    base = tempo_consulta_base_minutos(professional, local_atendimento)
    if total > 0:
        return max(total, base)
    return base


def _agendar_visita_pacote(
    *,
    contrato,
    professional,
    local_atendimento,
    data_inicio,
    procedimentos=None,
    request=None,
):
    """Uma visita com os procedimentos escolhidos. Outra data usa o que ainda sobrou."""
    from .agenda_service import registrar_criacao_agendamento, validar_regras_agendamento
    from .models import Appointment, AppointmentProcedure, ProtocoloContrato
    from .pacote_quantidades import (
        disponivel_por_procedimento,
        limitar_cobranca_ao_saldo,
        validar_reserva,
        valor_da_visita,
    )
    from .protocolo_comercial import _ciente

    if not professional:
        raise AgendaValidationError("Selecione a profissional.")
    if not local_atendimento:
        raise AgendaValidationError("Selecione o local de atendimento.")
    linhas_db = list(contrato.procedimentos.select_related("procedure").order_by("id"))
    if not linhas_db:
        raise AgendaValidationError("O pacote não tem procedimentos.")
    contratado, reservado, _realizado = mapa_quantidades_pacote(contrato)
    livre = disponivel_por_procedimento(contratado, reservado)
    pedido = {}
    if procedimentos:
        for item in procedimentos:
            if not isinstance(item, dict):
                continue
            try:
                procedure_id = int(item.get("procedure") or item.get("id"))
                quantidade = int(item.get("quantidade") or livre.get(procedure_id, 0))
            except (TypeError, ValueError):
                raise AgendaValidationError("Revise os procedimentos desta visita.")
            if quantidade > 0:
                pedido[procedure_id] = pedido.get(procedure_id, 0) + quantidade
    else:
        pedido = {chave: quantidade for chave, quantidade in livre.items() if quantidade > 0}
    if not pedido:
        raise AgendaValidationError("Não há procedimentos pendentes neste pacote.")
    try:
        validar_reserva(contratado, reservado, pedido)
    except ValueError as exc:
        raise AgendaValidationError(str(exc)) from exc

    duracao = duracao_visita_pacote(
        linhas_db, pedido, professional=professional, local_atendimento=local_atendimento,
    )
    primeira = next(
        linha for linha in linhas_db if int(pedido.get(linha.procedure_id, 0) or 0) > 0
    )
    inicio = _ciente(data_inicio)
    encaixes = encaixar_horarios(
        [inicio],
        duracao,
        intervalos_ocupados_profissional(professional, inicio, inicio + LIMITE_BUSCA_HORARIO),
    )
    encaixe = encaixes[0]
    validar_regras_agendamento(
        "AGENDAMENTO_CRIADO",
        professional,
        encaixe["inicio"],
        encaixe["fim"],
        appointment_id=None,
    )
    linhas_preco = []
    for linha in linhas_db:
        unit = Decimal(str(linha.valor or 0)).quantize(Decimal("0.01"))
        qty = max(1, int(linha.quantidade or 1))
        linhas_preco.append({
            "procedure": linha.procedure,
            "preco_unitario": unit,
            "preco": (unit * qty).quantize(Decimal("0.01")),
            "quantidade": qty,
            "distribuicao": [],
            "desconto_tipo": linha.desconto_tipo or "",
            "desconto_valor": linha.desconto_valor or 0,
        })
    conta, _modo = _conta_do_pacote(
        linhas_preco,
        contrato.desconto_escopo or "total",
        contrato.desconto_tipo or "",
        contrato.desconto_valor or 0,
    )
    liquido_por_id = {
        linha["procedure"].id: Decimal(str(linha.get("liquido") or 0)).quantize(Decimal("0.01"))
        for linha in conta["linhas"]
    }
    quitado = protocolo_quitado(contrato)
    titulo = contrato.nome or "Pacote de procedimentos"
    loja_id = contrato.loja_id
    with transaction.atomic():
        contrato_locked = (
            ProtocoloContrato.objects.select_for_update().filter(pk=contrato.pk).first()
        )
        if contrato_locked is None:
            raise AgendaValidationError("Pacote não encontrado.")
        contratado, reservado, _realizado = mapa_quantidades_pacote(contrato_locked)
        try:
            validar_reserva(contratado, reservado, pedido)
        except ValueError as exc:
            raise AgendaValidationError(str(exc)) from exc
        notes = titulo
        if encaixe["ajustado"]:
            notes = f"{notes}\nHorário ajustado para o próximo horário livre."
        appointment = Appointment.objects.create(
            date=encaixe["inicio"],
            status="SCHEDULED",
            patient=contrato_locked.patient,
            professional=professional,
            procedure=primeira.procedure,
            local_atendimento=local_atendimento,
            duracao_minutos=duracao,
            protocolo_contrato=contrato_locked,
            sessao_numero=None,
            notes=notes,
            loja_id=loja_id,
        )
        registrar_criacao_agendamento(
            appointment,
            getattr(request, "user", None) if request is not None else None,
            request=request,
        )
        from .protocolo_acompanhamento import montar_acompanhamento_contrato

        recebido = Decimal(str(montar_acompanhamento_contrato(contrato_locked).get("valor_recebido") or 0))
        alocado = Decimal("0.00")
        for outro in contrato_locked.agendamentos.prefetch_related("appointment_procedures"):
            if outro.status in ("CANCELLED", "NO_SHOW"):
                continue
            for item in outro.appointment_procedures.all():
                alocado += Decimal(str(item.valor or 0))
        saldo = (
            Decimal(str(contrato_locked.valor_total or 0)) - recebido - alocado
        ).quantize(Decimal("0.01"))
        partes = []
        linhas_visita = []
        for procedure_id, quantidade in pedido.items():
            linha = next(item for item in linhas_db if item.procedure_id == procedure_id)
            bruto = Decimal("0.00") if quitado else valor_da_visita(
                liquido_por_id.get(procedure_id, 0),
                contratado[procedure_id],
                reservado.get(procedure_id, 0),
                quantidade,
            )
            partes.append(bruto)
            linhas_visita.append((linha, quantidade))
        partes = limitar_cobranca_ao_saldo(partes, saldo)
        for ordem, ((linha, quantidade), valor) in enumerate(zip(linhas_visita, partes, strict=False)):
            AppointmentProcedure.objects.create(
                appointment=appointment,
                procedure=linha.procedure,
                duracao_minutos=duracao,
                valor=valor,
                quantidade=quantidade,
                ordem=ordem,
                loja_id=loja_id,
            )
        if contrato_locked.professional_id is None:
            contrato_locked.professional = professional
            contrato_locked.local_atendimento = local_atendimento
            contrato_locked.data_inicio = encaixe["inicio"]
            contrato_locked.save(update_fields=["professional", "local_atendimento", "data_inicio"])
    return {
        "contrato_id": contrato.id,
        "nome": titulo,
        "valor_total": str(contrato.valor_total),
        "agendamentos": [{
            "id": appointment.id,
            "sessao": None,
            "date": timezone.localtime(encaixe["inicio"]).isoformat(),
            "ajustado": encaixe["ajustado"],
        }],
    }


def procedimentos_da_sessao(linhas_conta, sessao: int) -> list:
    """Só os procedimentos distribuídos para esta sessão."""
    itens = []
    for linha in linhas_conta:
        qty_s = next(
            (
                int(c["quantidade"])
                for c in (linha.get("distribuicao") or [])
                if int(c["sessao"]) == int(sessao)
            ),
            0,
        )
        if qty_s >= 1:
            itens.append((linha, qty_s))
    return itens


def agendar_protocolo_personalizado(
    *,
    contrato,
    professional,
    local_atendimento,
    data_inicio,
    forma_cobranca: str = "",
    procedimentos=None,
    request=None,
) -> dict:
    """A secretaria escolhe a profissional e cria as sessões no horário livre dela."""
    from .models import ProtocoloContrato

    if getattr(contrato, "modalidade", ProtocoloContrato.MODALIDADE_PROTOCOLO) == ProtocoloContrato.MODALIDADE_PACOTE:
        return _agendar_visita_pacote(
            contrato=contrato,
            professional=professional,
            local_atendimento=local_atendimento,
            data_inicio=data_inicio,
            procedimentos=procedimentos,
            request=request,
        )
    from .agenda_service import registrar_criacao_agendamento, validar_regras_agendamento
    from .models import Appointment, AppointmentProcedure
    from .protocolo_comercial import _ciente

    from .protocolo_acompanhamento import contrato_tem_agendamento_vivo

    if getattr(contrato, "protocol_id", None):
        raise AgendaValidationError("Este protocolo é do catálogo. Agende pelo procedimento.")
    if not professional:
        raise AgendaValidationError("Selecione a profissional.")
    if not local_atendimento:
        raise AgendaValidationError("Selecione o local de atendimento.")
    if not contrato.tempo_minutos or not contrato.intervalo_quantidade or not contrato.intervalo_unidade:
        raise AgendaValidationError("O protocolo está sem duração ou intervalo.")
    forma = (forma_cobranca or "").strip()
    if forma and forma not in FORMAS_COBRANCA:
        raise AgendaValidationError("Escolha pagar por consulta ou o valor total.")

    linhas_db = list(contrato.procedimentos.select_related("procedure").order_by("id"))
    if not linhas_db:
        raise AgendaValidationError("O protocolo não tem procedimentos.")
    dist_rows = list(contrato.distribuicao_sessoes.all())
    if not dist_rows:
        raise AgendaValidationError(
            "Este protocolo está sem a distribuição por sessão. Edite o pacote antes de agendar.",
        )
    linhas_conta = _linhas_conta_do_contrato(contrato, linhas_db, dist_rows)
    inicio = _ciente(data_inicio)
    datas = [
        _ciente(item)
        for item in datas_das_sessoes(
            inicio,
            int(contrato.sessoes),
            int(contrato.intervalo_quantidade),
            contrato.intervalo_unidade,
        )
    ]
    encaixes = encaixar_horarios(
        datas,
        int(contrato.tempo_minutos),
        intervalos_ocupados_profissional(professional, datas[0], datas[-1] + LIMITE_BUSCA_HORARIO),
    )
    slots = []
    for indice, encaixe in enumerate(encaixes):
        slots.append({
            "sessao": indice + 1,
            "inicio": encaixe["inicio"],
            "fim": encaixe["fim"],
            "ajustado": encaixe["ajustado"],
        })
    for slot in slots:
        validar_regras_agendamento(
            "AGENDAMENTO_CRIADO",
            professional,
            slot["inicio"],
            slot["fim"],
            appointment_id=None,
        )

    titulo = contrato.nome or "Protocolo personalizado"
    primeiro = linhas_db[0].procedure
    loja_id = contrato.loja_id
    sessoes = int(contrato.sessoes)
    partes = None
    if forma in FORMAS_COBRANCA:
        partes = _partes_cobranca_composicao(contrato, linhas_conta, forma, appointment_id=None)
    convenio = None
    convenio_paciente = getattr(contrato.patient, "convenio", None)
    if convenio_paciente is not None and getattr(convenio_paciente, "is_active", False):
        convenio = convenio_paciente

    with transaction.atomic():
        from .models import ProtocoloContrato as _ProtocoloContrato

        contrato_locked = (
            _ProtocoloContrato.objects.select_for_update().filter(pk=contrato.pk).first()
        )
        if contrato_locked is None:
            raise AgendaValidationError("Protocolo não encontrado.")
        if contrato_tem_agendamento_vivo(contrato_locked):
            raise AgendaValidationError("Este protocolo já está na agenda.")
        contrato = contrato_locked
        contrato.professional = professional
        contrato.local_atendimento = local_atendimento
        contrato.data_inicio = slots[0]["inicio"]
        campos = ["professional", "local_atendimento", "data_inicio"]
        if forma in FORMAS_COBRANCA:
            contrato.forma_cobranca = forma
            campos.append("forma_cobranca")
        contrato.save(update_fields=campos)
        criados = []
        for slot in slots:
            notes = f"{titulo} — sessão {slot['sessao']} de {contrato.sessoes}"
            if slot["ajustado"]:
                notes = f"{notes}\nHorário ajustado para o próximo horário livre."
            appointment = Appointment.objects.create(
                date=slot["inicio"],
                status="SCHEDULED",
                patient=contrato.patient,
                professional=professional,
                procedure=primeiro,
                local_atendimento=local_atendimento,
                convenio=convenio,
                duracao_minutos=int(contrato.tempo_minutos),
                protocolo_contrato=contrato,
                sessao_numero=slot["sessao"],
                notes=notes,
                loja_id=loja_id,
            )
            registrar_criacao_agendamento(
                appointment,
                getattr(request, "user", None) if request is not None else None,
                request=request,
            )
            itens_sessao = procedimentos_da_sessao(linhas_conta, slot["sessao"])
            pesos = []
            for linha, qty_s in itens_sessao:
                unit = Decimal(str(linha.get("preco_unitario") or 0))
                pesos.append((unit * qty_s).quantize(Decimal("0.01")))
            if partes is None:
                valores = [Decimal("0.00")] * len(itens_sessao)
            else:
                indice = slot["sessao"] - 1
                valor_sessao = partes[indice] if 0 <= indice < len(partes) else Decimal("0.00")
                valores = repartir_valor(valor_sessao, pesos) if pesos else []
            for ordem, ((linha, qty_s), valor_linha) in enumerate(zip(itens_sessao, valores, strict=False)):
                AppointmentProcedure.objects.create(
                    appointment=appointment,
                    procedure=linha["procedure"],
                    duracao_minutos=int(contrato.tempo_minutos),
                    valor=valor_linha,
                    quantidade=qty_s,
                    ordem=ordem,
                    loja_id=loja_id,
                )
            criados.append(
                {
                    "id": appointment.id,
                    "sessao": slot["sessao"],
                    "date": timezone.localtime(slot["inicio"]).isoformat(),
                    "ajustado": slot["ajustado"],
                }
            )

    return {
        "contrato_id": contrato.id,
        "nome": titulo,
        "valor_total": str(contrato.valor_total),
        "agendamentos": criados,
    }


def _linhas_conta_do_contrato(contrato, linhas_db, dist_rows) -> list[dict]:
    """Monta linhas com unitário, quantidade e distribuição a partir do que está no banco."""
    dist_por_proc: dict[int, list] = {}
    for row in dist_rows:
        dist_por_proc.setdefault(row.procedure_id, []).append({
            "sessao": row.sessao_numero,
            "quantidade": row.quantidade,
        })
    linhas = []
    for linha in linhas_db:
        qty = max(1, int(linha.quantidade or 1))
        unit = Decimal(str(linha.valor or 0)).quantize(Decimal("0.01"))
        linhas.append({
            "procedure": linha.procedure,
            "preco_unitario": unit,
            "preco": (unit * qty).quantize(Decimal("0.01")),
            "quantidade": qty,
            "distribuicao": sorted(dist_por_proc.get(linha.procedure_id, []), key=lambda c: c["sessao"]),
            "desconto_tipo": linha.desconto_tipo or "",
            "desconto_valor": linha.desconto_valor or 0,
        })
    if (getattr(contrato, "desconto_escopo", "") or "") == "individual":
        conta, _modo = _conta_do_pacote(linhas, "individual", "", 0)
        return conta["linhas"]
    return linhas


def _partes_cobranca_composicao(contrato, linhas_conta, forma: str, appointment_id=None) -> list[Decimal]:
    """Líquido por sessão conforme composição (POR_CONSULTA) ou pacote na sessão alvo (TOTAL)."""
    sessoes = int(contrato.sessoes)
    if forma == "TOTAL":
        partes = [Decimal("0.00")] * sessoes
        liquido = Decimal(str(contrato.valor_total or 0)).quantize(Decimal("0.01"))
        if appointment_id:
            # Será preenchido pelo caller que conhece o índice; default 1ª sessão.
            partes[0] = liquido
        else:
            partes[0] = liquido
        return partes
    if (getattr(contrato, "desconto_escopo", "") or "") == "individual":
        return liquidos_por_sessao_individual(linhas_conta, sessoes, contrato.valor_total)
    return ratear_liquido_por_sessoes(
        contrato.valor_total,
        brutos_por_sessao_das_linhas(linhas_conta, sessoes),
    )


def contrato_tem_recebimento(contrato) -> bool:
    """Há dinheiro recebido em alguma sessão. Conta só aberta, ainda sem valor, não trava a escolha."""
    from django.db.models import Q

    from .models import Payment

    ids = list(contrato.agendamentos.values_list("id", flat=True))
    if not ids:
        return False
    return (
        Payment.objects.filter(appointment_id__in=ids)
        .exclude(status="CANCELLED")
        .filter(Q(amount__gt=0) | ~Q(status="PENDING"))
        .exists()
    )


def definir_pagamento_protocolo(contrato, forma: str, appointment_id=None) -> None:
    """Grava o valor total nesta sessão ou rateia pela composição das sessões, no recebimento."""
    from .models import AppointmentProcedure

    forma = (forma or "").strip()
    if forma not in FORMAS_COBRANCA:
        raise AgendaValidationError(
            "Escolha pagar tudo na primeira sessão ou dividir pelas sessões.",
        )
    atual = (getattr(contrato, "forma_cobranca", None) or "").strip()
    if atual == forma:
        return
    if contrato_tem_recebimento(contrato):
        raise AgendaValidationError(
            "Este protocolo já teve recebimento. A forma de cobrança não muda.",
        )
    if getattr(contrato, "protocol_id", None):
        raise AgendaValidationError("O pagamento deste protocolo já foi definido no agendamento.")
    linhas_db = list(contrato.procedimentos.select_related("procedure").order_by("id"))
    if not linhas_db:
        raise AgendaValidationError("O protocolo não tem procedimentos.")
    agendamentos = list(contrato.agendamentos.order_by("sessao_numero", "date"))
    if not agendamentos:
        raise AgendaValidationError("Agende o protocolo antes de definir o pagamento.")
    dist_rows = list(contrato.distribuicao_sessoes.all())
    linhas_conta = _linhas_conta_do_contrato(contrato, linhas_db, dist_rows)
    try:
        alvo = int(appointment_id) if appointment_id else None
    except (TypeError, ValueError):
        alvo = None

    sessoes = int(contrato.sessoes)
    if forma == "TOTAL":
        liquido = Decimal(str(contrato.valor_total or 0)).quantize(Decimal("0.01"))
        partes = [Decimal("0.00")] * sessoes
        aplicado = False
        for item in agendamentos:
            if alvo and item.id != alvo:
                continue
            indice_total = (item.sessao_numero or 1) - 1
            if 0 <= indice_total < len(partes):
                partes[indice_total] = liquido
                aplicado = True
            if alvo:
                break
        if not aplicado and partes:
            partes[0] = liquido
    else:
        partes = _partes_cobranca_composicao(contrato, linhas_conta, "POR_CONSULTA")

    with transaction.atomic():
        contrato.forma_cobranca = forma
        contrato.save(update_fields=["forma_cobranca"])
        for appointment in agendamentos:
            indice = (appointment.sessao_numero or 1) - 1
            valor_sessao = partes[indice] if 0 <= indice < len(partes) else Decimal("0.00")
            procs = {
                item.procedure_id: item
                for item in AppointmentProcedure.objects.filter(appointment=appointment)
            }
            itens = []
            pesos = []
            for linha in linhas_conta:
                qty_s = next(
                    (
                        int(c["quantidade"])
                        for c in (linha.get("distribuicao") or [])
                        if int(c["sessao"]) == (appointment.sessao_numero or 0)
                    ),
                    0,
                )
                if qty_s < 1:
                    continue
                itens.append((linha, qty_s))
                unit = Decimal(str(linha.get("preco_unitario") or 0))
                pesos.append((unit * qty_s).quantize(Decimal("0.01")))
            valores = repartir_valor(valor_sessao, pesos) if pesos else []
            for (linha, qty_s), valor_linha in zip(itens, valores, strict=False):
                procedimento = procs.get(linha["procedure"].id)
                if procedimento is None:
                    continue
                procedimento.valor = valor_linha
                procedimento.quantidade = qty_s
                procedimento.save(update_fields=["valor", "quantidade"])
