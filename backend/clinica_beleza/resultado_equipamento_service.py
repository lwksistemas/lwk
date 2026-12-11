"""Resultado após o custo da locação. Não grava equipamento, locação nem despesa.

O faturamento sai do procedimento finalizado do grupo ou do procedimento
vinculado à máquina, na locação que cobre aquele dia. O custo sai do
fechamento histórico da locação, nunca das condições atuais da máquina e
nunca somado de novo com a despesa financeira.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from django.utils import timezone

from .estoque_equipamento_service import despesas_da_locacao

CENTAVO = Decimal("0.01")
REALIZADAS = {"COMPLETED", "RECEBER"}
IGNORAR_AGENDA = {
    "CANCELLED",
    "NO_SHOW",
    "SCHEDULED",
    "PENDING",
    "CONFIRMED",
    "CLIENT_CONFIRMED",
    "PHONE_CONFIRMED",
}


def calcular_resultado_equipamentos(
    *,
    data_inicio: date | None = None,
    data_fim: date | None = None,
    equipamento_id: int | None = None,
    locacao_id: int | None = None,
    fornecedor_id: int | None = None,
    professional_id: int | None = None,
    categoria_id: int | None = None,
    procedure_id: int | None = None,
    situacao: str = "",
) -> dict:
    from .models import (
        CategoriaProcedimento,
        EquipamentoClinica,
        LocacaoEquipamento,
        Procedure,
        Professional,
        UsoEquipamento,
    )

    hoje = timezone.localdate()
    if data_inicio is None:
        data_inicio = hoje.replace(day=1)
    if data_fim is None or data_fim < data_inicio:
        data_fim = hoje
    situacao = situacao if situacao in ("finalizada", "em_andamento") else ""

    vinculos = _vinculos()
    categoria = CategoriaProcedimento.objects.filter(pk=categoria_id).first() if categoria_id else None
    locacoes = list(
        LocacaoEquipamento.objects.exclude(situacao="cancelada")
        .select_related("equipamento", "fornecedor", "fechamento")
        .order_by("equipamento__nome", "numero", "id")
    )
    usos = list(
        UsoEquipamento.objects.filter(
            consulta__isnull=False,
            consulta__appointment__date__date__gte=data_inicio,
            consulta__appointment__date__date__lte=data_fim,
        ).select_related(
            "consulta",
            "consulta__patient",
            "consulta__professional",
            "consulta__appointment",
            "consulta__appointment__professional",
            "equipamento",
            "locacao",
            "profissional",
        )
    )
    from .models import AppointmentProcedure, Consulta, Payment

    linhas_periodo = list(
        AppointmentProcedure.objects.filter(
            appointment__date__date__gte=data_inicio,
            appointment__date__date__lte=data_fim,
        ).select_related("procedure", "equipamento")
    )
    appointment_ids = {linha.appointment_id for linha in linhas_periodo}
    appointment_ids.update(uso.consulta.appointment_id for uso in usos if uso.consulta_id and uso.consulta.appointment_id)
    pagamentos = defaultdict(list)
    if appointment_ids:
        for pagamento in Payment.objects.filter(appointment_id__in=appointment_ids).exclude(
            status__in=("CANCELLED", "DRAFT"),
        ).exclude(payment_method="DESPESA"):
            pagamentos[pagamento.appointment_id].append(pagamento)
    linhas_por_consulta = defaultdict(list)
    for linha in linhas_periodo:
        linhas_por_consulta[linha.appointment_id].append(linha)
    usos_por_consulta = defaultdict(list)
    for uso in usos:
        usos_por_consulta[uso.consulta_id].append(uso)
    consultas = {
        consulta.appointment_id: consulta
        for consulta in Consulta.objects.filter(appointment_id__in=appointment_ids).select_related(
            "patient", "professional", "appointment", "appointment__professional",
        )
    } if appointment_ids else {}

    receita = defaultdict(lambda: {"faturamento": Decimal(0), "desconto": Decimal(0), "recebido": Decimal(0), "atendimentos": []})
    inconsistencias = []
    for consulta in consultas.values():
        if not _realizada(consulta):
            continue
        dia = _dia(consulta.appointment.date)
        if dia < data_inicio or dia > data_fim:
            continue
        profissional = consulta.professional or consulta.appointment.professional
        if professional_id and (profissional is None or profissional.id != professional_id):
            continue
        linhas = linhas_por_consulta.get(consulta.appointment_id, [])
        if not linhas:
            continue
        brutos = [_bruto(linha) for linha in linhas]
        bruto_total = sum(brutos, Decimal(0))
        contas = pagamentos.get(consulta.appointment_id, [])
        desconto = min(sum((Decimal(str(conta.desconto or 0)) for conta in contas), Decimal(0)), bruto_total)
        pago = sum((Decimal(str(conta.amount or 0)) for conta in contas if conta.status in ("PAID", "PARTIAL")), Decimal(0))
        liquido_total = bruto_total - desconto
        for linha, bruto in zip(linhas, brutos):
            if procedure_id and linha.procedure_id != procedure_id:
                continue
            if categoria and not _mesma_categoria(linha.procedure, categoria):
                continue
            destino = _destino(linha, usos_por_consulta.get(consulta.id, []), vinculos, dia, locacoes)
            parte_desconto = (desconto * bruto / bruto_total) if bruto_total else Decimal(0)
            liquido = _dinheiro(bruto - parte_desconto)
            parte_recebida = Decimal(0)
            if liquido_total > 0 and pago > 0:
                parte_recebida = _dinheiro(min(liquido, pago * liquido / liquido_total))
            item = {
                "data": dia.isoformat(),
                "cliente": consulta.patient.nome if consulta.patient_id else "",
                "profissional": profissional.nome if profissional else "",
                "procedimento": linha.procedure.nome if linha.procedure_id else "",
                "valor": _texto(liquido + _dinheiro(parte_desconto)),
                "desconto": _texto(parte_desconto),
                "recebido": _texto(parte_recebida),
                "a_receber": _texto(liquido - parte_recebida),
                "liquido": liquido,
                "recebido_valor": parte_recebida,
            }
            if destino["locacao_id"]:
                bolsa = receita[destino["locacao_id"]]
                bolsa["faturamento"] += liquido
                bolsa["desconto"] += _dinheiro(parte_desconto)
                bolsa["recebido"] += parte_recebida
                bolsa["atendimentos"].append(item)
            elif destino["motivo"]:
                inconsistencias.append({
                    "data": item["data"],
                    "consulta_id": consulta.id,
                    "procedimento_id": linha.id,
                    "cliente": item["cliente"],
                    "profissional": item["profissional"],
                    "procedimento": item["procedimento"],
                    "equipamento": destino["equipamento_nome"],
                    "valor": _texto(liquido),
                    "motivo": destino["motivo"],
                    "opcoes": _opcoes_na_data(destino.get("equipamento_ids") or [], dia, locacoes),
                })

    grupos = {}
    for locacao in locacoes:
        if not _locacao_visivel(
            locacao,
            data_inicio=data_inicio,
            data_fim=data_fim,
            equipamento_id=equipamento_id,
            locacao_id=locacao_id,
            fornecedor_id=fornecedor_id,
            situacao=situacao,
            tem_receita=locacao.id in receita,
        ):
            continue
        equipamento = locacao.equipamento
        intervalo = _intervalo(locacao)
        sobreposicao, contratados = _dias_no_periodo(intervalo, data_inicio, data_fim)
        provisoria = locacao.situacao != "finalizada"
        fechamento = _fechamento(locacao)
        bolsa = receita.get(locacao.id) or {"faturamento": Decimal(0), "desconto": Decimal(0), "recebido": Decimal(0), "atendimentos": []}
        faturamento = _dinheiro(bolsa["faturamento"])
        custo_rotulo = ""
        if provisoria and locacao.modalidade in ("por_disparo", "disparo_isencao", "fixo_disparo"):
            custo = None
            resultado = None
            custo_rotulo = "Aguardando finalização da locação"
        elif provisoria:
            from .locacao_calculo import calcular_locacao as calcular_custo_previsto

            try:
                quantidade = int(locacao.quantidade or 0) or max(contratados, 1)
                previsto = calcular_custo_previsto(locacao, quantidade=quantidade, disparos=None)
                cheio = Decimal(str(previsto["valor_total"]))
            except (TypeError, ValueError):
                cheio = Decimal(0)
            custo = _ratear(cheio, sobreposicao, contratados)
            resultado = _dinheiro(faturamento - custo)
            custo_rotulo = "Previsto"
        else:
            custo_cheio = Decimal(str(fechamento.valor_total or 0)) if fechamento is not None else Decimal(0)
            custo = _ratear(custo_cheio, sobreposicao, contratados)
            resultado = _dinheiro(faturamento - custo)
        lancamentos = []
        if not provisoria:
            for despesa in despesas_da_locacao(locacao):
                lancamentos.append({
                    "id": despesa.id,
                    "status": despesa.status,
                    "valor": _texto(despesa.valor),
                })
        linha = {
            "id": locacao.id,
            "numero": locacao.numero,
            "equipamento_id": equipamento.id,
            "nome": equipamento.nome,
            "modelo": equipamento.modelo or "",
            "foto": equipamento.foto or "",
            "locadora": _locadora(locacao),
            "fornecedor_id": locacao.fornecedor_id,
            "periodo": _periodo_texto(intervalo),
            "diarias": sobreposicao,
            "situacao": locacao.situacao,
            "provisoria": provisoria,
            "modalidade": locacao.modalidade,
            "faturamento": _texto(faturamento),
            "desconto": _texto(bolsa["desconto"]),
            "recebido": _texto(bolsa["recebido"]),
            "a_receber": _texto(faturamento - _dinheiro(bolsa["recebido"])),
            "custo": None if custo is None else _texto(custo),
            "custo_rotulo": custo_rotulo,
            "resultado": None if resultado is None else _texto(resultado),
            "margem": None if resultado is None else _margem(faturamento, resultado),
            "disparos": fechamento.total_disparos if fechamento is not None else None,
            "fechamento_id": fechamento.id if fechamento is not None else None,
            "lancamentos": lancamentos,
            "atendimentos": [
                {chave: valor for chave, valor in atendimento.items() if chave not in ("liquido", "recebido_valor")}
                for atendimento in bolsa["atendimentos"]
            ],
        }
        grupo = grupos.setdefault(equipamento.id, {
            "id": equipamento.id,
            "nome": equipamento.nome,
            "modelo": equipamento.modelo or "",
            "foto": equipamento.foto or "",
            "locacoes": [],
        })
        grupo["locacoes"].append(linha)

    saida_grupos = []
    total_fat = Decimal(0)
    total_custo = Decimal(0)
    grafico = []
    for grupo in grupos.values():
        definitivas = [linha for linha in grupo["locacoes"] if not linha["provisoria"]]
        fat = sum((_valor(linha["faturamento"]) for linha in definitivas), Decimal(0))
        custo = sum((_valor(linha["custo"]) for linha in definitivas), Decimal(0))
        resultado = _dinheiro(fat - custo)
        locadora = grupo["locacoes"][0]["locadora"] if len({linha["locadora"] for linha in grupo["locacoes"]}) == 1 else "Várias"
        consolidado = {
            **grupo,
            "locadora": locadora,
            "diarias": sum(linha["diarias"] for linha in definitivas),
            "provisoria": not definitivas,
            "faturamento": _texto(fat),
            "custo": _texto(custo) if definitivas else None,
            "resultado": _texto(resultado) if definitivas else None,
            "margem": _margem(fat, resultado) if definitivas else None,
        }
        saida_grupos.append(consolidado)
        if definitivas:
            total_fat += fat
            total_custo += custo
        ponto = _ponto_grafico(grupo)
        if ponto is not None:
            grafico.append(ponto)
    saida_grupos.sort(key=lambda item: item["nome"].lower())
    grafico.sort(key=lambda item: item["nome"].lower())
    total_resultado = _dinheiro(total_fat - total_custo)
    indicadores = {
        "faturamento": _texto(total_fat),
        "custo": _texto(total_custo),
        "resultado": _texto(total_resultado),
        "margem": _margem(total_fat, total_resultado),
    }
    return {
        "periodo": {"inicio": data_inicio.isoformat(), "fim": data_fim.isoformat()},
        "indicadores": indicadores,
        "grafico": grafico,
        "composicao": _composicao_visivel(grafico),
        "grupos": saida_grupos,
        "inconsistencias": inconsistencias,
        "pendencias": {
            "quantidade": len(inconsistencias),
            "faturamento": _texto(sum((_valor(item["valor"]) for item in inconsistencias), Decimal(0))),
        },
        "opcoes": _opcoes(EquipamentoClinica, LocacaoEquipamento, Professional, CategoriaProcedimento, Procedure),
    }


def vincular_atendimento_locacao(*, procedimento_id: int, equipamento_id: int, locacao_id: int) -> dict:
    """Liga um atendimento antigo à máquina e à locação do período. Não cria despesa nem altera o fechamento."""
    from .models import AppointmentProcedure, Consulta, EquipamentoClinica, LocacaoEquipamento, UsoEquipamento

    linha = AppointmentProcedure.objects.select_related("appointment", "procedure").filter(pk=procedimento_id).first()
    if linha is None or linha.appointment_id is None or linha.appointment.date is None:
        raise ValueError("Atendimento não encontrado.")
    dia = timezone.localtime(linha.appointment.date).date()
    equipamento = EquipamentoClinica.objects.filter(pk=equipamento_id).first()
    locacao = (
        LocacaoEquipamento.objects.select_related("equipamento")
        .filter(pk=locacao_id, equipamento_id=equipamento_id)
        .exclude(situacao="cancelada")
        .first()
    )
    if equipamento is None or locacao is None:
        raise ValueError("Selecione o equipamento e a locação do período do atendimento.")
    intervalo = _intervalo(locacao)
    if intervalo is None or not (intervalo[0] <= dia <= intervalo[1]):
        raise ValueError("A locação escolhida não cobre a data do atendimento.")
    if linha.equipamento_id and linha.equipamento_id != equipamento.id:
        raise ValueError("O atendimento já registra outra máquina.")
    vinculos = _vinculos()
    if linha.equipamento_id != equipamento.id and not _procedimento_do_equipamento(equipamento.id, linha.procedure, vinculos):
        raise ValueError("Este equipamento não está vinculado ao procedimento.")
    consulta = Consulta.objects.filter(appointment_id=linha.appointment_id).first()
    if consulta is None:
        raise ValueError("Atendimento não encontrado.")
    uso = UsoEquipamento.objects.filter(equipamento=equipamento, consulta=consulta).first()
    anterior = uso.locacao_id if uso is not None else None
    if uso is None:
        UsoEquipamento.objects.create(
            loja_id=equipamento.loja_id,
            equipamento=equipamento,
            consulta=consulta,
            appointment_id=linha.appointment_id,
            profissional_id=consulta.professional_id,
            locacao=locacao,
            observacao="Vínculo informado no relatório",
        )
    elif uso.locacao_id != locacao.id:
        uso.locacao = locacao
        uso.save(update_fields=["locacao"])
    if linha.equipamento_id is None:
        linha.equipamento = equipamento
        linha.save(update_fields=["equipamento"])
    return {
        "consulta_id": consulta.id,
        "procedimento_id": linha.id,
        "equipamento_id": equipamento.id,
        "locacao_id": locacao.id,
        "locacao_anterior_id": anterior,
        "data_atendimento": dia.isoformat(),
    }


def _celula_custo(locacao: dict) -> str:
    rotulo = locacao.get("custo_rotulo") or ""
    if rotulo == "Aguardando finalização da locação":
        return rotulo
    if rotulo == "Previsto":
        return f'{locacao.get("custo") or "0.00"} previsto'
    if locacao.get("provisoria"):
        return "Provisória"
    return locacao.get("custo") or ""


def _celula_resultado(locacao: dict) -> str:
    rotulo = locacao.get("custo_rotulo") or ""
    if rotulo == "Aguardando finalização da locação":
        return "Provisório"
    if rotulo == "Previsto":
        return f'{locacao.get("resultado") or "0.00"} provisório'
    if locacao.get("provisoria"):
        return "Provisória"
    return locacao.get("resultado") or ""


def _celula_situacao(locacao: dict) -> str:
    rotulo = locacao.get("custo_rotulo") or ""
    if rotulo == "Previsto":
        return "Provisória — custo previsto"
    if rotulo == "Aguardando finalização da locação":
        return "Provisória — aguardando finalização"
    if locacao.get("provisoria"):
        return "Provisória"
    return "Finalizada"


def planilha_resultado(resultado: dict) -> bytes:
    cabecalho = [
        "Equipamento", "Modelo", "Locadora", "Período", "Diárias",
        "Faturamento", "Custo da locação", "Resultado", "Margem", "Situação",
    ]
    linhas = []
    for grupo in resultado.get("grupos") or []:
        for locacao in grupo["locacoes"]:
            linhas.append([
                locacao["nome"],
                locacao["modelo"],
                locacao["locadora"],
                locacao["periodo"],
                locacao["diarias"],
                locacao["faturamento"],
                _celula_custo(locacao),
                _celula_resultado(locacao),
                "" if locacao["margem"] is None else locacao["margem"],
                _celula_situacao(locacao),
            ])
    totais = resultado.get("indicadores") or {}
    linhas.append([
        "Total", "", "", "", "",
        totais.get("faturamento") or "0.00",
        totais.get("custo") or "0.00",
        totais.get("resultado") or "0.00",
        "" if totais.get("margem") is None else totais.get("margem"),
        "",
    ])
    atendimentos = []
    for grupo in resultado.get("grupos") or []:
        for locacao in grupo["locacoes"]:
            for item in locacao.get("atendimentos") or []:
                atendimentos.append([
                    locacao.get("nome") or "",
                    item.get("data") or "",
                    item.get("cliente") or "",
                    item.get("profissional") or "",
                    item.get("procedimento") or "",
                    item.get("valor") or "",
                    item.get("desconto") or "",
                    item.get("recebido") or "",
                    item.get("a_receber") or "",
                ])
    if atendimentos:
        linhas.append([])
        linhas.append(["Atendimentos"])
        linhas.append(["Equipamento", "Data", "Cliente", "Profissional", "Procedimento", "Valor", "Desconto", "Recebido", "A receber"])
        linhas.extend(atendimentos)
    pendencias = resultado.get("inconsistencias") or []
    if pendencias:
        resumo = resultado.get("pendencias") or {}
        linhas.append([])
        linhas.append(["Atendimentos sem vínculo com equipamento ou locação"])
        linhas.append(["Estes valores não fazem parte do resultado calculado."])
        linhas.append(["Quantidade", resumo.get("quantidade", len(pendencias))])
        linhas.append(["Faturamento fora do resultado", resumo.get("faturamento") or "0.00"])
        linhas.append(["Data", "Cliente", "Procedimento", "Valor", "Motivo"])
        for item in pendencias:
            linhas.append([
                item.get("data") or "",
                item.get("cliente") or "",
                item.get("procedimento") or "",
                item.get("valor") or "",
                item.get("motivo") or "",
            ])
    return _xlsx(cabecalho, linhas)


def _opcoes(equipamento_model, locacao_model, profissional_model, categoria_model, procedimento_model) -> dict:
    return {
        "equipamentos": [
            {"id": item.id, "nome": item.nome}
            for item in equipamento_model.objects.order_by("nome", "id")
        ],
        "locacoes": [
            {
                "id": item.id,
                "equipamento_id": item.equipamento_id,
                "rotulo": f"{item.equipamento.nome} · {item.numero} · {_periodo_texto(_intervalo(item))}",
            }
            for item in locacao_model.objects.exclude(situacao="cancelada").select_related("equipamento").order_by("-numero", "-id")
        ],
        "locadoras": _locadoras(),
        "profissionais": [
            {"id": item.id, "nome": item.nome}
            for item in profissional_model.objects.order_by("nome", "id")
        ],
        "categorias": [
            {"id": item.id, "nome": item.nome}
            for item in categoria_model.objects.order_by("nome", "id")
        ],
        "procedimentos": [
            {"id": item.id, "nome": item.nome}
            for item in procedimento_model.objects.order_by("nome", "id")
        ],
        "situacoes": [
            {"id": "finalizada", "nome": "Finalizada"},
            {"id": "em_andamento", "nome": "Em andamento"},
        ],
    }


def _locadoras() -> list[dict]:
    from .models import Fornecedor, LocacaoEquipamento

    ids = set(LocacaoEquipamento.objects.exclude(fornecedor_id=None).values_list("fornecedor_id", flat=True))
    return [
        {"id": item.id, "nome": item.nome_fantasia or item.razao_social}
        for item in Fornecedor.objects.filter(pk__in=ids).order_by("razao_social", "id")
    ]


def _vinculos() -> dict:
    from .models import EquipamentoCategoria, EquipamentoProcedimento

    mapa = defaultdict(lambda: {"procs": set(), "cats": set()})
    for vinculo in EquipamentoProcedimento.objects.all():
        mapa[vinculo.equipamento_id]["procs"].add(vinculo.procedure_id)
    for vinculo in EquipamentoCategoria.objects.select_related("categoria"):
        categoria = vinculo.categoria
        if categoria is None:
            continue
        mapa[vinculo.equipamento_id]["cats"].add((categoria.nome or "").strip().lower())
        mapa[vinculo.equipamento_id]["cats"].add((categoria.slug or "").strip().lower())
    return mapa


def _destino(linha, usos, vinculos, dia, locacoes) -> dict:
    if linha.equipamento_id:
        candidatos = [linha.equipamento_id]
    else:
        candidatos = []
        for uso in usos:
            if _procedimento_do_equipamento(uso.equipamento_id, linha.procedure, vinculos):
                if uso.equipamento_id not in candidatos:
                    candidatos.append(uso.equipamento_id)
    if not candidatos:
        return _destino_pelo_cadastro(linha.procedure, dia, locacoes, vinculos)
    if len(candidatos) > 1:
        return {"locacao_id": None, "equipamento_nome": "", "equipamento_ids": candidatos, "motivo": "Mais de uma máquina possível para o mesmo procedimento"}
    equipamento_id = candidatos[0]
    uso = next((item for item in usos if item.equipamento_id == equipamento_id), None)
    nome = uso.equipamento.nome if uso is not None else (linha.equipamento.nome if linha.equipamento_id else "")
    if uso is None or uso.locacao_id is None or (uso.locacao and uso.locacao.situacao == "cancelada"):
        return {"locacao_id": None, "equipamento_nome": nome, "equipamento_ids": [equipamento_id], "motivo": "Sem locação identificada para a máquina usada"}
    return {"locacao_id": uso.locacao_id, "equipamento_nome": nome, "equipamento_ids": [equipamento_id], "motivo": ""}


def _destino_pelo_cadastro(procedure, dia, locacoes, vinculos) -> dict:
    """Uma máquina só, pelo grupo ou pelo procedimento, na locação que cobre o dia."""
    vazio = {"locacao_id": None, "equipamento_nome": "", "equipamento_ids": [], "motivo": ""}
    if not _procedimento_ligado_a_algum(procedure, vinculos):
        return vazio
    ids = [
        equipamento_id for equipamento_id in vinculos
        if _procedimento_do_equipamento(equipamento_id, procedure, vinculos)
    ]
    unicos = []
    for equipamento_id in ids:
        cobertas = _locacoes_no_dia(equipamento_id, dia, locacoes)
        if len(cobertas) == 1:
            unicos.append(cobertas[0])
    if len(unicos) == 1:
        locacao = unicos[0]
        return {
            "locacao_id": locacao.id,
            "equipamento_nome": locacao.equipamento.nome,
            "equipamento_ids": [locacao.equipamento_id],
            "motivo": "",
        }
    if len(unicos) > 1:
        return {
            "locacao_id": None,
            "equipamento_nome": "",
            "equipamento_ids": [locacao.equipamento_id for locacao in unicos],
            "motivo": "Mais de uma máquina possível para o mesmo procedimento",
        }
    return {
        "locacao_id": None,
        "equipamento_nome": "",
        "equipamento_ids": ids,
        "motivo": "Sem máquina identificada no atendimento",
    }


def _locacoes_no_dia(equipamento_id, dia, locacoes) -> list:
    cobertas = []
    for locacao in locacoes:
        if locacao.equipamento_id != equipamento_id or locacao.situacao == "cancelada":
            continue
        intervalo = _intervalo(locacao)
        if intervalo and intervalo[0] <= dia <= intervalo[1]:
            cobertas.append(locacao)
    return cobertas


def _opcoes_na_data(equipamento_ids, dia, locacoes) -> list:
    """Locações cujo período contém o dia do atendimento. Não sugere a locação vigente de outro período."""
    if not equipamento_ids:
        return []
    grupos = {}
    for locacao in locacoes:
        if locacao.equipamento_id not in equipamento_ids or locacao.situacao == "cancelada":
            continue
        intervalo = _intervalo(locacao)
        if intervalo is None or not (intervalo[0] <= dia <= intervalo[1]):
            continue
        grupo = grupos.setdefault(locacao.equipamento_id, {
            "id": locacao.equipamento_id,
            "nome": locacao.equipamento.nome,
            "locacoes": [],
        })
        grupo["locacoes"].append({
            "id": locacao.id,
            "rotulo": f"Locação {locacao.numero} · {_periodo_texto(intervalo)}",
        })
    return list(grupos.values())


def _procedimento_do_equipamento(equipamento_id, procedure, vinculos) -> bool:
    if procedure is None:
        return False
    info = vinculos.get(equipamento_id)
    if not info:
        return False
    if procedure.id in info["procs"]:
        return True
    return (procedure.categoria or "").strip().lower() in info["cats"]


def _procedimento_ligado_a_algum(procedure, vinculos) -> bool:
    if procedure is None:
        return False
    for info in vinculos.values():
        if procedure.id in info["procs"]:
            return True
        if (procedure.categoria or "").strip().lower() in info["cats"]:
            return True
    return False


def _mesma_categoria(procedure, categoria) -> bool:
    texto = (procedure.categoria or "").strip().lower() if procedure is not None else ""
    return texto in {(categoria.nome or "").strip().lower(), (categoria.slug or "").strip().lower()}


def _realizada(consulta) -> bool:
    if consulta is None or consulta.status not in REALIZADAS:
        return False
    appointment = consulta.appointment
    if appointment is None or appointment.status in IGNORAR_AGENDA:
        return False
    return True


def _dia(momento):
    if timezone.is_aware(momento):
        momento = timezone.localtime(momento)
    return momento.date()


def _bruto(linha) -> Decimal:
    if linha.valor is not None:
        return Decimal(str(linha.valor))
    if linha.procedure_id and linha.procedure.preco is not None:
        return Decimal(str(linha.procedure.preco))
    return Decimal(0)


def _locacao_visivel(locacao, *, data_inicio, data_fim, equipamento_id, locacao_id, fornecedor_id, situacao, tem_receita) -> bool:
    if equipamento_id and locacao.equipamento_id != equipamento_id:
        return False
    if locacao_id and locacao.id != locacao_id:
        return False
    if fornecedor_id and locacao.fornecedor_id != fornecedor_id:
        return False
    if situacao and locacao.situacao != situacao:
        return False
    intervalo = _intervalo(locacao)
    sobreposicao, _contratados = _dias_no_periodo(intervalo, data_inicio, data_fim)
    return sobreposicao > 0 or tem_receita


def _fechamento(locacao):
    from django.core.exceptions import ObjectDoesNotExist

    try:
        return locacao.fechamento
    except ObjectDoesNotExist:
        return None


def _intervalo(locacao):
    inicio = locacao.data_inicio
    fim = locacao.data_fim or locacao.data_encerramento or locacao.previsao_devolucao or inicio
    if inicio is None:
        return None
    if fim < inicio:
        fim = inicio
    return inicio, fim


def _dias_no_periodo(intervalo, data_inicio, data_fim) -> tuple[int, int]:
    if intervalo is None:
        return 0, 0
    inicio, fim = intervalo
    contratados = (fim - inicio).days + 1
    comeco = max(inicio, data_inicio)
    termino = min(fim, data_fim)
    if termino < comeco:
        return 0, contratados
    return (termino - comeco).days + 1, contratados


def _periodo_texto(intervalo) -> str:
    if intervalo is None:
        return "—"
    inicio, fim = intervalo
    return f"{inicio.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}"


def _locadora(locacao) -> str:
    fornecedor = locacao.fornecedor
    if fornecedor is not None:
        return fornecedor.nome_fantasia or fornecedor.razao_social or locacao.proprietario_nome or "—"
    return locacao.proprietario_nome or "—"


def _ratear(total: Decimal, dias_periodo: int, dias_contrato: int) -> Decimal:
    if dias_periodo <= 0 or dias_contrato <= 0:
        return Decimal(0)
    if dias_periodo >= dias_contrato:
        return _dinheiro(total)
    return _dinheiro(Decimal(str(total)) * Decimal(dias_periodo) / Decimal(dias_contrato))


def _margem(faturamento: Decimal, resultado: Decimal):
    if faturamento <= 0:
        return None
    return str((resultado / faturamento * Decimal(100)).quantize(CENTAVO, rounding=ROUND_HALF_UP))


def _ponto_grafico(grupo: dict) -> dict | None:
    """O gráfico acompanha o faturamento já realizado, mesmo com a locação aberta."""
    faturamento = Decimal(0)
    custo = Decimal(0)
    resultado = Decimal(0)
    custo_fechado = True
    for linha in grupo["locacoes"]:
        faturamento += _valor(linha["faturamento"])
        if linha["custo"] is None or linha["resultado"] is None:
            custo_fechado = False
            continue
        custo += _valor(linha["custo"])
        resultado += _valor(linha["resultado"])
    if faturamento <= 0 and not custo_fechado:
        return None
    return {
        "id": grupo["id"],
        "nome": grupo["nome"],
        "faturamento": float(faturamento),
        "custo": float(custo) if custo_fechado else None,
        "resultado": float(resultado) if custo_fechado else None,
    }


def _composicao_visivel(grafico: list) -> dict:
    faturamento = sum((Decimal(str(item["faturamento"])) for item in grafico), Decimal(0))
    custo = sum((Decimal(str(item["custo"])) for item in grafico if item["custo"] is not None), Decimal(0))
    resultado = sum((Decimal(str(item["resultado"])) for item in grafico if item["resultado"] is not None), Decimal(0))
    if grafico and all(item["resultado"] is not None for item in grafico):
        return _composicao(faturamento, custo, resultado)
    return {
        "modo": "absoluto",
        "faturamento": float(faturamento),
        "custo": float(custo),
        "resultado": float(resultado),
    }


def _composicao(faturamento: Decimal, custo: Decimal, resultado: Decimal) -> dict:
    base = {
        "faturamento": float(faturamento),
        "custo": float(custo),
        "resultado": float(resultado),
    }
    if faturamento <= 0 or resultado < 0:
        return {"modo": "absoluto", **base}
    return {
        "modo": "percentual",
        **base,
        "percentual_custo": float(_valor(_margem(faturamento, custo) or "0")),
        "percentual_resultado": float(_valor(_margem(faturamento, resultado) or "0")),
    }


def _dinheiro(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _texto(valor) -> str:
    return f"{_dinheiro(valor):.2f}"


def _valor(texto) -> Decimal:
    if texto in (None, ""):
        return Decimal(0)
    return Decimal(str(texto))


def _xlsx(cabecalho: list, linhas: list) -> bytes:
    corpo = [_linha_xml(cabecalho, 1)]
    for indice, linha in enumerate(linhas, start=2):
        corpo.append(_linha_xml(linha, indice))
    planilha = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(corpo)}</sheetData></worksheet>"
    )
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as arquivo:
        arquivo.writestr("[Content_Types].xml", _CONTENT_TYPES)
        arquivo.writestr("_rels/.rels", _RELS)
        arquivo.writestr("xl/workbook.xml", _WORKBOOK)
        arquivo.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS)
        arquivo.writestr("xl/worksheets/sheet1.xml", planilha)
    return buf.getvalue()


def _linha_xml(valores, numero: int) -> str:
    celulas = []
    for coluna, valor in enumerate(valores, start=1):
        ref = f"{_coluna(coluna)}{numero}"
        texto = "" if valor is None else str(valor)
        celulas.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(texto)}</t></is></c>')
    return f'<row r="{numero}">{"".join(celulas)}</row>'


def _coluna(indice: int) -> str:
    nome = ""
    while indice:
        indice, resto = divmod(indice - 1, 26)
        nome = chr(65 + resto) + nome
    return nome


_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    "</Types>"
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
    "</Relationships>"
)
_WORKBOOK = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
    '<sheets><sheet name="Resultado" sheetId="1" r:id="rId1"/></sheets></workbook>'
)
_WORKBOOK_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
    "</Relationships>"
)

