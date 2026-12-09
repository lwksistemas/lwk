"""Locações da máquina. O cadastro grava a primeira; as seguintes não reescrevem as anteriores."""

from datetime import date, datetime, time
from decimal import Decimal

from django.db.models import Max, Q
from django.utils import timezone

from .estoque_equipamento_service import TERCEIROS, _data, _decimal
from .estoque_service import tenant_atomic
from .locacao_calculo import (
    MODALIDADES,
    MODALIDADES_ANTIGAS,
    PERIODOS,
    calcular_data_fim,
    calcular_locacao,
    dinheiro,
    inteiro_nao_negativo,
    texto_como_funciona,
)
from .models import (
    CategoriaProcedimento,
    ComprovanteEnvio,
    EquipamentoCategoria,
    EquipamentoClinica,
    EquipamentoProcedimento,
    FechamentoLocacao,
    FechamentoRevisao,
    Fornecedor,
    LocacaoEquipamento,
    Procedure,
    UsoEquipamento,
)

SITUACOES_ATENDIMENTO = ("disponivel", "em_uso")


def _legado(modalidade_antiga: str) -> tuple[str, str]:
    return MODALIDADES_ANTIGAS.get(modalidade_antiga, ("", "diario"))


def espelhar_modalidade_antiga(modalidade: str, periodo: str) -> str:
    if modalidade == "valor_fixo" and periodo == "mensal":
        return "mensal"
    if modalidade == "por_utilizacao":
        return "por_uso"
    if modalidade:
        return "periodo"
    return ""


def locacao_aberta(equipamento: EquipamentoClinica) -> LocacaoEquipamento | None:
    return equipamento.locacoes.filter(situacao="em_andamento").order_by("-numero").first()


def corrigir_rascunho_de_locacao_finalizada(equipamento: EquipamentoClinica) -> EquipamentoClinica:
    """Locação sem data não existe. A devolução registrada mantém a máquina como devolvida."""
    aberta = equipamento.locacoes.filter(situacao="em_andamento").order_by("-numero", "-id").first()
    if aberta is not None and aberta.data_inicio is None:
        aberta.delete()
        cache = getattr(equipamento, "_prefetched_objects_cache", None)
        if cache is not None:
            cache.pop("locacoes", None)
        aberta = None
    if aberta is not None:
        return equipamento
    anterior = equipamento.locacoes.filter(situacao="finalizada").order_by("-numero", "-id").first()
    if anterior is not None and anterior.situacao_devolucao == "devolvida" and equipamento.situacao != "devolvido":
        equipamento.situacao = "devolvido"
        if equipamento.data_devolucao is None and anterior.devolucao_em:
            equipamento.data_devolucao = timezone.localtime(anterior.devolucao_em).date()
        equipamento.save(update_fields=["situacao", "data_devolucao", "updated_at"])
    return equipamento


def locacao_vigente(equipamento: EquipamentoClinica) -> LocacaoEquipamento | None:
    return equipamento.locacoes.filter(situacao="em_andamento", data_inicio__isnull=False).order_by("-numero", "-id").first()


def aceita_atendimento(equipamento: EquipamentoClinica) -> bool:
    """Locação finalizada não entra em atendimento. A vigência é uma locação em andamento com início."""
    if equipamento.situacao not in SITUACOES_ATENDIMENTO:
        return False
    if equipamento.propriedade not in TERCEIROS:
        return True
    vigente = locacao_vigente(equipamento)
    return vigente is not None and vigente.data_inicio <= timezone.localdate()


SITUACOES_MANUAIS = ("manutencao", "indisponivel", "baixado")
SITUACOES_SEM_USO = SITUACOES_MANUAIS + ("devolvido", "a_devolver")


def _dia_da_consulta(consulta):
    momento = consulta.appointment.date
    if timezone.is_aware(momento):
        momento = timezone.localtime(momento)
    return momento.date()


def _locacao_cobre(locacao: LocacaoEquipamento, dia) -> bool:
    if locacao.situacao == "cancelada" or locacao.data_inicio is None or dia < locacao.data_inicio:
        return False
    fim = locacao.data_fim or locacao.data_encerramento or locacao.previsao_devolucao or locacao.data_inicio
    if fim < locacao.data_inicio:
        fim = locacao.data_inicio
    return dia <= fim


def _procedimento_da_maquina(equipamento: EquipamentoClinica, procedure) -> bool:
    if procedure is None:
        return False
    if equipamento.procedimentos.filter(procedure_id=procedure.id).exists():
        return True
    texto = (getattr(procedure, "categoria", "") or "").strip()
    if not texto:
        return False
    return equipamento.categorias.filter(
        Q(categoria__slug__iexact=texto) | Q(categoria__nome__iexact=texto)
    ).exists()


def maquinas_elegiveis(procedure, dia) -> list:
    """Uma máquina elegível na data do atendimento. Locação futura e situação manual ficam de fora."""
    encontradas = []
    equipamentos = EquipamentoClinica.objects.exclude(situacao__in=SITUACOES_SEM_USO).prefetch_related(
        "procedimentos", "categorias__categoria", "locacoes",
    )
    for equipamento in equipamentos:
        if not _procedimento_da_maquina(equipamento, procedure):
            continue
        if equipamento.propriedade in TERCEIROS:
            locacoes = [locacao for locacao in equipamento.locacoes.all() if _locacao_cobre(locacao, dia)]
            if len(locacoes) != 1:
                continue
            encontradas.append((equipamento, locacoes[0]))
        else:
            encontradas.append((equipamento, None))
    return encontradas


def _gravar_uso(equipamento: EquipamentoClinica, consulta, locacao: LocacaoEquipamento | None) -> None:
    uso, criado = UsoEquipamento.objects.get_or_create(
        equipamento=equipamento,
        consulta=consulta,
        defaults={
            "loja_id": equipamento.loja_id,
            "appointment_id": consulta.appointment_id,
            "profissional_id": consulta.professional_id,
            "locacao": locacao,
            "observacao": "Uso no atendimento",
        },
    )
    if not criado and uso.locacao_id is None and locacao is not None:
        uso.locacao = locacao
        uso.save(update_fields=["locacao"])


def marcar_em_uso_no_inicio(consulta) -> None:
    """A primeira utilização muda para Em uso. Não mexe em manutenção nem indisponível."""
    if getattr(consulta, "appointment_id", None) is None or consulta.appointment.date is None:
        return
    dia = _dia_da_consulta(consulta)
    linhas = list(consulta.appointment.appointment_procedures.select_related("procedure"))
    procedimentos = [linha.procedure for linha in linhas if linha.procedure_id]
    if not procedimentos and consulta.appointment.procedure_id:
        procedimentos = [consulta.appointment.procedure]
    for procedure in procedimentos:
        opcoes = maquinas_elegiveis(procedure, dia)
        if len(opcoes) != 1:
            continue
        equipamento = opcoes[0][0]
        if equipamento.situacao == "disponivel":
            equipamento.situacao = "em_uso"
            equipamento.save(update_fields=["situacao", "updated_at"])


def registrar_equipamento_do_atendimento(consulta) -> None:
    """Grava a máquina e a locação da data. Duas máquinas elegíveis permanecem na conferência."""
    from .models import AppointmentProcedure

    if consulta is None or consulta.status not in ("COMPLETED", "RECEBER"):
        return
    if getattr(consulta, "appointment_id", None) is None or consulta.appointment.date is None:
        return
    dia = _dia_da_consulta(consulta)
    linhas = AppointmentProcedure.objects.filter(appointment_id=consulta.appointment_id).select_related("procedure", "equipamento")
    for linha in linhas:
        if linha.equipamento_id:
            if linha.equipamento.propriedade in TERCEIROS:
                locacoes = [locacao for locacao in linha.equipamento.locacoes.all() if _locacao_cobre(locacao, dia)]
                _gravar_uso(linha.equipamento, consulta, locacoes[0] if len(locacoes) == 1 else None)
            else:
                _gravar_uso(linha.equipamento, consulta, None)
            continue
        opcoes = maquinas_elegiveis(linha.procedure, dia)
        if len(opcoes) != 1:
            continue
        equipamento, locacao = opcoes[0]
        linha.equipamento = equipamento
        linha.save(update_fields=["equipamento"])
        _gravar_uso(equipamento, consulta, locacao)
    for uso in UsoEquipamento.objects.filter(consulta=consulta).select_related("equipamento"):
        equipamento = uso.equipamento
        if equipamento.propriedade in TERCEIROS or equipamento.situacao in SITUACOES_MANUAIS:
            continue
        if equipamento.situacao != "em_uso":
            continue
        if UsoEquipamento.objects.filter(equipamento=equipamento, consulta__status="IN_PROGRESS").exclude(consulta=consulta).exists():
            continue
        equipamento.situacao = "disponivel"
        equipamento.save(update_fields=["situacao", "updated_at"])


def marcar_a_devolver(equipamento: EquipamentoClinica) -> None:
    if equipamento.situacao in SITUACOES_MANUAIS or equipamento.situacao == "devolvido":
        return
    equipamento.situacao = "a_devolver"
    equipamento.save(update_fields=["situacao", "updated_at"])


def sugerir_quantidade(locacao: LocacaoEquipamento, hoje: date | None = None) -> int:
    """A quantidade vem do período contratado. A data de retirada não acrescenta diária."""
    del hoje
    try:
        quantidade = int(getattr(locacao, "quantidade", 1) or 1)
    except (TypeError, ValueError):
        quantidade = 1
    return max(quantidade, 1)


def _hora(valor):
    if not valor:
        return None
    if isinstance(valor, time):
        return valor
    texto = str(valor).strip()[:5]
    try:
        return datetime.strptime(texto, "%H:%M").time()
    except ValueError as exc:
        raise ValueError("Informe o horário no formato HH:MM.") from exc


def nome_locadora(locacao: LocacaoEquipamento) -> str:
    fornecedor = locacao.fornecedor
    if fornecedor is not None:
        return (fornecedor.nome_fantasia or fornecedor.razao_social or locacao.proprietario_nome or "").strip()
    return (locacao.proprietario_nome or "").strip()


def _data_fim_locacao(locacao: LocacaoEquipamento) -> str | None:
    fim = locacao.data_fim
    if fim is None and locacao.periodo not in ("personalizado", "por_utilizacao"):
        fim = calcular_data_fim(locacao.data_inicio, locacao.periodo, sugerir_quantidade(locacao), locacao.horario_inicio)
    return fim.isoformat() if fim else None


def _periodo_contratado(dados: dict, periodo: str) -> dict:
    quantidade = inteiro_nao_negativo(dados.get("quantidade") or 1, "a quantidade de períodos")
    if quantidade <= 0:
        raise ValueError("Informe a quantidade de períodos contratados.")
    inicio = _data(dados.get("data_entrada") or dados.get("data_inicio"))
    horario_inicio = _hora(dados.get("horario_inicio"))
    horario_encerramento = _hora(dados.get("horario_encerramento"))
    if periodo == "por_hora" and inicio is not None and horario_inicio is None:
        raise ValueError("Informe o horário de início da locação por hora.")
    if periodo in ("personalizado", "por_utilizacao"):
        fim = _data(dados.get("data_fim"))
    else:
        fim = calcular_data_fim(inicio, periodo, quantidade, horario_inicio)
    return {
        "quantidade": quantidade,
        "data_inicio": inicio,
        "data_fim": fim,
        "horario_inicio": horario_inicio,
        "horario_encerramento": horario_encerramento,
        "previsao_devolucao": _data(dados.get("previsao_devolucao")),
    }


def rotulo_situacao_locacao(locacao: LocacaoEquipamento, hoje=None) -> str:
    """Rótulo da locação. Não substitui a situação física do equipamento."""
    hoje = hoje or timezone.localdate()
    if locacao.situacao == "finalizada":
        return "Locação finalizada"
    if locacao.situacao == "cancelada":
        return "Cancelada"
    if locacao.data_inicio and locacao.data_inicio > hoje:
        return "Locação futura"
    if locacao.data_fim and locacao.data_fim < hoje:
        return "Aguardando finalização"
    return "Locação em andamento"


def iso_no_fuso(valor):
    """Hora da loja (TIME_ZONE). O banco guarda UTC; a resposta leva o relógio local e o deslocamento."""
    if not valor:
        return None
    if timezone.is_aware(valor):
        valor = timezone.localtime(valor)
    return valor.replace(microsecond=0).isoformat()


def _lancamentos_locacao(locacao: LocacaoEquipamento) -> list[dict]:
    from .estoque_equipamento_service import despesas_da_locacao, resumo_despesa

    return [resumo_despesa(item) for item in despesas_da_locacao(locacao)]


def _lancamento_atual_id(locacao: LocacaoEquipamento):
    from .estoque_equipamento_service import buscar_despesa_locacao

    despesa = buscar_despesa_locacao(locacao)
    if despesa is None:
        return None
    from .estoque_equipamento_service import resumo_despesa

    resumo_despesa(despesa)
    return despesa.id


def serializar_locacao(locacao: LocacaoEquipamento) -> dict:
    fechamento = getattr(locacao, "fechamento", None)
    if fechamento is None:
        fechamento = FechamentoLocacao.objects.filter(locacao=locacao).first()
    fornecedor = locacao.fornecedor
    return {
        "id": locacao.id,
        "numero": locacao.numero,
        "numero_serie": locacao.numero_serie or getattr(locacao.equipamento, "numero_serie", "") or "",
        "fornecedor_id": locacao.fornecedor_id,
        "fornecedor_nome": nome_locadora(locacao),
        "fornecedor_email": fornecedor.email if fornecedor else "",
        "fornecedor_telefone": fornecedor.telefone if fornecedor else "",
        "fornecedor_documento": fornecedor.cnpj if fornecedor else locacao.proprietario_documento,
        "proprietario_nome": locacao.proprietario_nome,
        "proprietario_documento": locacao.proprietario_documento,
        "data_inicio": locacao.data_inicio.isoformat() if locacao.data_inicio else None,
        "data_fim": _data_fim_locacao(locacao),
        "previsao_devolucao": locacao.previsao_devolucao.isoformat() if locacao.previsao_devolucao else None,
        "quantidade": sugerir_quantidade(locacao),
        "horario_inicio": locacao.horario_inicio.strftime("%H:%M") if locacao.horario_inicio else "",
        "horario_encerramento": locacao.horario_encerramento.strftime("%H:%M") if locacao.horario_encerramento else "",
        "prorrogacoes": locacao.prorrogacoes or [],
        "data_encerramento": locacao.data_encerramento.isoformat() if locacao.data_encerramento else None,
        "modalidade": locacao.modalidade,
        "periodo": locacao.periodo,
        "valor_fixo": str(locacao.valor_fixo),
        "minimo_disparos": locacao.minimo_disparos,
        "valor_disparo": str(locacao.valor_disparo),
        "valor_disparo_abaixo": str(locacao.valor_disparo_abaixo),
        "valor_hora": str(locacao.valor_hora),
        "valor_utilizacao": str(locacao.valor_utilizacao),
        "isencao_por_periodo": locacao.isencao_por_periodo,
        "numero_nota": locacao.numero_nota,
        "chave_nfe": locacao.chave_nfe,
        "numero_remessa": locacao.numero_remessa,
        "numero_contrato": locacao.numero_contrato,
        "observacoes": locacao.observacoes,
        "situacao": locacao.situacao,
        "situacao_rotulo": rotulo_situacao_locacao(locacao),
        "situacao_conferencia": locacao.situacao_conferencia,
        "situacao_devolucao": locacao.situacao_devolucao,
        "devolucao_em": iso_no_fuso(locacao.devolucao_em),
        "devolucao_responsavel": locacao.devolucao_responsavel,
        "devolucao_representante": locacao.devolucao_representante,
        "devolucao_observacao": locacao.devolucao_observacao,
        "devolucao_condicao": locacao.devolucao_condicao,
        "devolucao_condicao_rotulo": _rotulo_condicao(locacao.devolucao_condicao),
        "devolucao_foto": _url_foto_devolucao(locacao),
        "quantidade_sugerida": sugerir_quantidade(locacao),
        "como_funciona": (
            texto_como_funciona(
                locacao.valor_fixo,
                locacao.minimo_disparos,
                locacao.valor_disparo_abaixo,
                locacao.valor_disparo,
                locacao.periodo,
            )
            if locacao.modalidade == "disparo_isencao"
            else []
        ),
        "fechamento": serializar_fechamento(fechamento) if fechamento else None,
        "lancamentos": _lancamentos_locacao(locacao),
        "lancamento_id": _lancamento_atual_id(locacao),
    }


def serializar_fechamento(fechamento: FechamentoLocacao) -> dict:
    return {
        "id": fechamento.id,
        "numero_comprovante": fechamento.numero_comprovante,
        "revisao": fechamento.revisao,
        "quantidade": fechamento.quantidade,
        "total_disparos": fechamento.total_disparos,
        "leitura_inicial": fechamento.leitura_inicial,
        "leitura_final": fechamento.leitura_final,
        "dias": fechamento.dias or [],
        "diaria_isenta": fechamento.diaria_isenta,
        "valor_periodo": str(fechamento.valor_periodo),
        "valor_disparos": str(fechamento.valor_disparos),
        "valor_unitario_disparo": str(fechamento.valor_unitario_disparo),
        "valor_total": str(fechamento.valor_total),
        "observacoes": fechamento.observacoes,
        "responsavel_nome": fechamento.responsavel_nome,
        "confirmado_em": iso_no_fuso(fechamento.confirmado_em),
        "foto_visor": _url_foto_visor(fechamento),
        "motivo_antecipacao": (fechamento.condicoes or {}).get("motivo_antecipacao") or "",
        "conferencia_representante": fechamento.conferencia_representante,
        "conferencia_em": iso_no_fuso(fechamento.conferencia_em),
        "conferencia_responsavel": fechamento.conferencia_responsavel,
        "conferencia_observacao": fechamento.conferencia_observacao,
        "conferencia_motivo": fechamento.conferencia_motivo,
        "revisoes": [
            {
                "revisao": item.revisao,
                "disparos_anteriores": item.disparos_anteriores,
                "valor_anterior": str(item.valor_anterior),
                "disparos_novos": item.disparos_novos,
                "valor_novo": str(item.valor_novo),
                "motivo": item.motivo,
                "responsavel_nome": item.responsavel_nome,
                "created_at": iso_no_fuso(item.created_at),
            }
            for item in fechamento.revisoes.all()
        ],
        "envios": [
            {
                "canal": item.canal,
                "destinatario": item.destinatario,
                "situacao": item.situacao,
                "responsavel_nome": item.responsavel_nome,
                "created_at": iso_no_fuso(item.created_at),
            }
            for item in fechamento.envios.all()
        ],
    }


def _campos_comerciais(dados: dict, modalidade_antiga: str) -> dict:
    modalidade = (dados.get("modalidade") or "").strip().lower()
    periodo = (dados.get("periodo") or "").strip().lower()
    if not modalidade and modalidade_antiga:
        modalidade, periodo_legado = _legado(modalidade_antiga)
        periodo = periodo or periodo_legado
    if modalidade and modalidade not in MODALIDADES:
        raise ValueError("Escolha a modalidade da locação.")
    if modalidade and not periodo:
        periodo = "por_hora" if modalidade == "por_hora" else "por_utilizacao" if modalidade == "por_utilizacao" else "diario"
    if periodo and periodo not in PERIODOS:
        raise ValueError("Escolha o período de cobrança.")
    minimo = dados.get("minimo_disparos") or 0
    try:
        minimo = int(minimo or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("A quantidade mínima de disparos precisa ser um número inteiro.") from exc
    if minimo < 0:
        raise ValueError("A quantidade mínima de disparos não pode ser negativa.")
    return {
        "modalidade": modalidade,
        "periodo": periodo or "diario",
        "valor_fixo": _decimal(dados.get("valor_fixo") if "valor_fixo" in dados else dados.get("valor")),
        "minimo_disparos": minimo,
        "valor_disparo": _decimal(dados.get("valor_disparo")),
        "valor_disparo_abaixo": _decimal(dados.get("valor_disparo_abaixo")),
        "valor_hora": _decimal(dados.get("valor_hora")),
        "valor_utilizacao": _decimal(dados.get("valor_utilizacao")),
        "isencao_por_periodo": bool(dados.get("isencao_por_periodo", True)),
        "numero_nota": (dados.get("numero_nota") or "")[:20],
        "chave_nfe": (dados.get("chave_nfe") or "")[:44],
        "numero_remessa": (dados.get("numero_remessa") or "")[:40],
        "numero_contrato": (dados.get("numero_contrato") or "")[:40],
        "observacoes": dados.get("observacoes_locacao") or "",
    }


def _registrar_prorrogacao(aberta: LocacaoEquipamento, campos: dict, dados: dict) -> None:
    nova = int(campos.get("quantidade") or 1)
    atual = int(aberta.quantidade or 1)
    if nova <= atual:
        return
    motivo = (dados.get("motivo_prorrogacao") or "").strip()
    if len(motivo) < 3:
        raise ValueError("Informe o motivo da prorrogação.")
    historico = list(aberta.prorrogacoes or [])
    historico.append({
        "quantidade_anterior": atual,
        "quantidade_nova": nova,
        "data_fim_anterior": aberta.data_fim.isoformat() if aberta.data_fim else None,
        "data_fim_nova": campos["data_fim"].isoformat() if campos.get("data_fim") else None,
        "modalidade_anterior": aberta.modalidade,
        "periodo_anterior": aberta.periodo,
        "valor_fixo_anterior": str(aberta.valor_fixo),
        "valor_fixo_novo": str(campos.get("valor_fixo") or 0),
        "valor_disparo_anterior": str(aberta.valor_disparo),
        "valor_disparo_novo": str(campos.get("valor_disparo") or 0),
        "valor_disparo_abaixo_anterior": str(aberta.valor_disparo_abaixo),
        "valor_disparo_abaixo_novo": str(campos.get("valor_disparo_abaixo") or 0),
        "minimo_disparos_anterior": aberta.minimo_disparos,
        "minimo_disparos_novo": campos.get("minimo_disparos") or 0,
        "modalidade_nova": campos.get("modalidade") or "",
        "periodo_novo": campos.get("periodo") or "",
        "motivo": motivo,
        "responsavel_nome": (dados.get("responsavel_nome") or "")[:200],
        "em": iso_no_fuso(timezone.now()),
    })
    aberta.prorrogacoes = historico


def sincronizar_locacao_da_ficha(equipamento: EquipamentoClinica, dados: dict, *, abrir_nova: bool = False) -> LocacaoEquipamento | None:
    """Grava ou atualiza só a locação em andamento. Locação finalizada permanece como foi fechada."""
    if equipamento.propriedade not in TERCEIROS:
        return None
    aberta = locacao_aberta(equipamento)
    confirmar = bool(dados.get("confirmar_nova_locacao")) or abrir_nova
    if confirmar and _data(dados.get("data_entrada") or dados.get("data_inicio")) is None:
        raise ValueError("Informe a data de início da locação.")
    if aberta is None and not confirmar and equipamento.locacoes.exists():
        return None
    if (
        aberta is not None
        and aberta.data_inicio is None
        and not confirmar
        and equipamento.locacoes.filter(situacao="finalizada").exists()
    ):
        return aberta
    inicio_novo = _data(dados.get("data_entrada") or dados.get("data_inicio"))
    if confirmar and equipamento.situacao == "devolvido" and inicio_novo and inicio_novo <= timezone.localdate():
        equipamento.situacao = "disponivel"
        equipamento.data_devolucao = None
    if aberta and aberta.situacao != "em_andamento":
        return aberta
    comerciais = _campos_comerciais(dados, (dados.get("modalidade_locacao") or equipamento.modalidade_locacao or ""))
    if "observacoes_locacao" not in dados and aberta is not None:
        comerciais["observacoes"] = aberta.observacoes
    if equipamento.propriedade != "alugado":
        comerciais["modalidade"] = ""
        comerciais["valor_fixo"] = Decimal("0")
    fornecedor = None
    if dados.get("fornecedor_id"):
        fornecedor = Fornecedor.objects.filter(pk=dados.get("fornecedor_id")).first()
        if fornecedor is None:
            raise ValueError("Fornecedor não encontrado.")
    elif aberta is not None:
        fornecedor = aberta.fornecedor
    if fornecedor is not None:
        nome = (fornecedor.nome_fantasia or fornecedor.razao_social or "")[:200]
        documento = (fornecedor.cnpj or "")[:20]
    elif aberta is not None and not (dados.get("proprietario_nome") or ""):
        nome = aberta.proprietario_nome
        documento = aberta.proprietario_documento
    else:
        nome = (dados.get("proprietario_nome") or "")[:200]
        documento = (dados.get("proprietario_documento") or "")[:20]
    periodo = _periodo_contratado(dados, comerciais.get("periodo") or "diario") if equipamento.propriedade == "alugado" else {
        "quantidade": 1,
        "data_inicio": _data(dados.get("data_entrada") or dados.get("data_inicio")),
        "data_fim": _data(dados.get("data_fim")),
        "horario_inicio": None,
        "horario_encerramento": None,
        "previsao_devolucao": _data(dados.get("previsao_devolucao")),
    }
    campos = {
        **comerciais,
        "fornecedor": fornecedor,
        "proprietario_nome": nome,
        "proprietario_documento": documento,
        **periodo,
    }
    if aberta is None:
        numero = (equipamento.locacoes.aggregate(m=Max("numero"))["m"] or 0) + 1
        aberta = LocacaoEquipamento.objects.create(
            loja_id=equipamento.loja_id,
            equipamento=equipamento,
            numero=numero,
            situacao="em_andamento",
            numero_serie=(equipamento.numero_serie or "")[:80],
            **campos,
        )
    else:
        _registrar_prorrogacao(aberta, campos, dados)
        for campo, valor in campos.items():
            setattr(aberta, campo, valor)
        aberta.save()
    _espelhar_na_ficha(equipamento, aberta)
    return aberta


def _espelhar_na_ficha(equipamento: EquipamentoClinica, locacao: LocacaoEquipamento) -> None:
    equipamento.proprietario_nome = locacao.proprietario_nome
    equipamento.proprietario_documento = locacao.proprietario_documento
    equipamento.data_entrada = locacao.data_inicio
    equipamento.previsao_devolucao = locacao.previsao_devolucao
    equipamento.valor = locacao.valor_fixo if equipamento.propriedade == "alugado" else equipamento.valor
    equipamento.modalidade_locacao = espelhar_modalidade_antiga(locacao.modalidade, locacao.periodo)
    equipamento.fornecedor = locacao.fornecedor if equipamento.propriedade != "proprio" else equipamento.fornecedor
    equipamento.save()


def nova_locacao(equipamento_id: int, dados: dict) -> LocacaoEquipamento:
    equipamento = EquipamentoClinica.objects.filter(pk=equipamento_id).first()
    if equipamento is None:
        raise LookupError("Equipamento não encontrado.")
    if equipamento.propriedade not in TERCEIROS:
        raise ValueError("Equipamento próprio não abre locação.")
    if equipamento.situacao not in ("disponivel", "devolvido"):
        raise ValueError("A máquina precisa estar disponível ou já devolvida para abrir outra locação.")
    if locacao_aberta(equipamento) is not None:
        raise ValueError("Esta máquina já tem uma locação em andamento.")
    ultima = equipamento.locacoes.order_by("-numero").first()
    if ultima and not dados:
        dados = {}
    sugestao = {}
    if ultima is not None:
        sugestao = {
            "modalidade": ultima.modalidade,
            "periodo": ultima.periodo,
            "valor_fixo": ultima.valor_fixo,
            "minimo_disparos": ultima.minimo_disparos,
            "valor_disparo": ultima.valor_disparo,
            "valor_disparo_abaixo": ultima.valor_disparo_abaixo,
            "valor_hora": ultima.valor_hora,
            "valor_utilizacao": ultima.valor_utilizacao,
            "fornecedor_id": ultima.fornecedor_id,
            "proprietario_nome": ultima.proprietario_nome,
            "proprietario_documento": ultima.proprietario_documento,
        }
    sugestao.update(dados or {})
    return sincronizar_locacao_da_ficha(equipamento, sugestao, abrir_nova=True)


def duplicar_equipamento(equipamento_id: int) -> EquipamentoClinica:
    from .estoque_equipamento_service import _produto_para_procedimento, salvar_equipamento

    origem = (
        EquipamentoClinica.objects.filter(pk=equipamento_id)
        .prefetch_related("categorias", "procedimentos", "locacoes")
        .first()
    )
    if origem is None:
        raise LookupError("Equipamento não encontrado.")
    aberta = locacao_aberta(origem)
    dados = {
        "nome": origem.nome,
        "propriedade": origem.propriedade,
        "marca": origem.marca,
        "modelo": origem.modelo,
        "numero_serie": "",
        "registro_anvisa": origem.registro_anvisa,
        "exige_anvisa": origem.exige_anvisa,
        "situacao": "disponivel",
        "fornecedor_id": origem.fornecedor_id,
        "valor": origem.valor if origem.propriedade == "proprio" else 0,
    }
    if aberta is not None:
        dados.update({
            "fornecedor_id": aberta.fornecedor_id or origem.fornecedor_id,
            "proprietario_nome": aberta.proprietario_nome,
            "modalidade": aberta.modalidade,
            "periodo": aberta.periodo,
            "valor_fixo": aberta.valor_fixo,
            "minimo_disparos": aberta.minimo_disparos,
            "valor_disparo": aberta.valor_disparo,
            "valor_disparo_abaixo": aberta.valor_disparo_abaixo,
            "valor_hora": aberta.valor_hora,
            "valor_utilizacao": aberta.valor_utilizacao,
            "isencao_por_periodo": aberta.isencao_por_periodo,
        })
    novo = salvar_equipamento(dados, loja_id=origem.loja_id)
    if novo.produto_id is None:
        novo.produto = _produto_para_procedimento(novo.nome, novo.marca, novo.loja_id, "")
        novo.save(update_fields=["produto"])
    for vinculo in origem.categorias.all():
        EquipamentoCategoria.objects.get_or_create(
            equipamento=novo,
            categoria=vinculo.categoria,
            defaults={"loja_id": novo.loja_id},
        )
    for vinculo in origem.procedimentos.all():
        EquipamentoProcedimento.objects.get_or_create(
            equipamento=novo,
            procedure=vinculo.procedure,
            defaults={"loja_id": novo.loja_id},
        )
    return novo


def salvar_vinculos(equipamento: EquipamentoClinica, dados: dict) -> None:
    if "categorias" in dados:
        ids = [int(item) for item in (dados.get("categorias") or []) if str(item).isdigit() or isinstance(item, int)]
        categorias = list(CategoriaProcedimento.objects.filter(pk__in=ids, is_active=True))
        if len(categorias) != len(set(ids)):
            raise ValueError("Uma das categorias não foi encontrada.")
        equipamento.categorias.exclude(categoria_id__in=ids).delete()
        for categoria in categorias:
            EquipamentoCategoria.objects.get_or_create(
                equipamento=equipamento,
                categoria=categoria,
                defaults={"loja_id": equipamento.loja_id},
            )
    if "procedimentos" in dados:
        ids = [int(item) for item in (dados.get("procedimentos") or []) if str(item).isdigit() or isinstance(item, int)]
        procedimentos = list(Procedure.objects.filter(pk__in=ids, is_active=True))
        if len(procedimentos) != len(set(ids)):
            raise ValueError("Um dos procedimentos não foi encontrado.")
        equipamento.procedimentos.exclude(procedure_id__in=ids).delete()
        for procedure in procedimentos:
            EquipamentoProcedimento.objects.get_or_create(
                equipamento=equipamento,
                procedure=procedure,
                defaults={"loja_id": equipamento.loja_id},
            )


def procedimentos_vinculados(equipamento: EquipamentoClinica) -> list[dict]:
    individuais = {item.procedure_id: item.procedure for item in equipamento.procedimentos.select_related("procedure")}
    por_categoria = []
    categorias = list(equipamento.categorias.select_related("categoria"))
    slugs = set()
    nomes = set()
    for item in categorias:
        slugs.add(item.categoria.slug.lower())
        nomes.add(item.categoria.nome.strip().lower())
    if slugs or nomes:
        consulta = Q()
        for slug in slugs:
            consulta |= Q(categoria__iexact=slug)
        for nome in nomes:
            consulta |= Q(categoria__iexact=nome)
        por_categoria = list(Procedure.objects.filter(consulta, is_active=True))
    vistos = {}
    for procedure in list(individuais.values()) + por_categoria:
        vistos[procedure.id] = {
            "id": procedure.id,
            "nome": procedure.nome,
            "categoria": procedure.categoria,
            "individual": procedure.id in individuais,
        }
    return sorted(vistos.values(), key=lambda item: item["nome"].lower())


def maquinas_compativeis(procedure: Procedure):
    hoje = timezone.localdate()
    sem_vigencia = Q(propriedade__in=TERCEIROS) & ~Q(
        locacoes__situacao="em_andamento",
        locacoes__data_inicio__isnull=False,
        locacoes__data_inicio__lte=hoje,
    )
    por_procedimento = EquipamentoClinica.objects.filter(
        procedimentos__procedure=procedure,
        situacao__in=SITUACOES_ATENDIMENTO,
    ).exclude(sem_vigencia)
    texto = (procedure.categoria or "").strip()
    por_categoria = EquipamentoClinica.objects.none()
    if texto:
        por_categoria = EquipamentoClinica.objects.filter(
            situacao__in=SITUACOES_ATENDIMENTO,
        ).filter(
            Q(categorias__categoria__slug__iexact=texto) | Q(categorias__categoria__nome__iexact=texto)
        ).exclude(sem_vigencia)
    return (por_procedimento | por_categoria).distinct().order_by("nome", "numero_serie")


def vincular_maquina_no_atendimento(consulta, procedure: Procedure, equipamento_id=None):
    maquinas = list(maquinas_compativeis(procedure))
    if not maquinas:
        return None
    if equipamento_id:
        escolhida = next((item for item in maquinas if item.id == int(equipamento_id)), None)
        if escolhida is None:
            raise ValueError("A máquina escolhida não está disponível para este procedimento.")
    elif len(maquinas) == 1:
        escolhida = maquinas[0]
    else:
        raise ValueError("Há mais de uma máquina disponível. Selecione qual foi utilizada.")
    UsoEquipamento.objects.get_or_create(
        equipamento=escolhida,
        consulta=consulta,
        defaults={
            "loja_id": escolhida.loja_id,
            "appointment_id": getattr(consulta, "appointment_id", None),
            "profissional_id": getattr(consulta, "professional_id", None),
            "locacao": locacao_vigente(escolhida),
            "observacao": "Uso no atendimento",
        },
    )
    return escolhida


def _condicoes_snapshot(locacao: LocacaoEquipamento) -> dict:
    return {
        "modalidade": locacao.modalidade,
        "periodo": locacao.periodo,
        "valor_fixo": str(locacao.valor_fixo),
        "minimo_disparos": locacao.minimo_disparos,
        "valor_disparo": str(locacao.valor_disparo),
        "valor_disparo_abaixo": str(locacao.valor_disparo_abaixo),
        "valor_hora": str(locacao.valor_hora),
        "valor_utilizacao": str(locacao.valor_utilizacao),
        "isencao_por_periodo": locacao.isencao_por_periodo,
    }


def _disparos_informados(dados: dict):
    inicial = dados.get("leitura_inicial")
    final = dados.get("leitura_final")
    if inicial not in (None, "") and final not in (None, ""):
        inicio = inteiro_nao_negativo(inicial, "a leitura inicial")
        fim = inteiro_nao_negativo(final, "a leitura final")
        if fim < inicio:
            raise ValueError("A leitura final não pode ser menor que a inicial.")
        diferenca = fim - inicio
        if dados.get("total_disparos") not in (None, "") and int(dados.get("total_disparos")) != diferenca:
            raise ValueError("A diferença das leituras não confere com o total de disparos.")
        return diferenca, inicio, fim
    return dados.get("total_disparos"), None, None


def previsualizar_fechamento(locacao: LocacaoEquipamento, dados: dict) -> dict:
    disparos, inicial, final = _disparos_informados(dados)
    quantidade = sugerir_quantidade(locacao)
    calculo = calcular_locacao(locacao, quantidade=quantidade, disparos=disparos, dias=dados.get("dias"))
    calculo["leitura_inicial"] = inicial
    calculo["leitura_final"] = final
    calculo["condicoes"] = _condicoes_snapshot(locacao)
    calculo["periodos"] = [_periodo_json(item) for item in calculo["periodos"]]
    calculo["valor_total"] = str(calculo["valor_total"])
    calculo["valor_periodo"] = str(calculo["valor_periodo"])
    calculo["valor_disparos"] = str(calculo["valor_disparos"])
    calculo["valor_unitario"] = str(calculo["valor_unitario"])
    return calculo


def _periodo_json(parte: dict) -> dict:
    return {
        "disparos": parte.get("disparos"),
        "isenta": bool(parte.get("isenta")),
        "valor_periodo": str(dinheiro(parte.get("valor_periodo"))),
        "valor_unitario": str(dinheiro(parte.get("valor_unitario"))),
        "custo_disparos": str(dinheiro(parte.get("custo_disparos"))),
        "total": str(dinheiro(parte.get("total"))),
    }


def _rotulo_condicao(codigo: str) -> str:
    from .estoque_equipamento_service import CONDICOES_DEVOLUCAO

    return CONDICOES_DEVOLUCAO.get(codigo or "", "")


def _url_foto_devolucao(locacao: LocacaoEquipamento) -> str:
    from core.media_storage import url_publica_midia

    valor = (getattr(locacao, "devolucao_foto", "") or "").strip()
    return url_publica_midia(valor) if valor else ""


def _url_foto_visor(fechamento: FechamentoLocacao) -> str:
    from core.media_storage import url_publica_midia

    valor = getattr(fechamento, "foto_visor", "") or ""
    if hasattr(valor, "url"):
        valor = valor.url or ""
    valor = str(valor).strip()
    return url_publica_midia(valor) if valor else ""


def finalizar_locacao(locacao_id: int, dados: dict, *, responsavel_id=None, responsavel_nome="", foto=None) -> FechamentoLocacao:
    with tenant_atomic():
        locacao = LocacaoEquipamento.objects.select_for_update().filter(pk=locacao_id).first()
        if locacao is None:
            raise LookupError("Locação não encontrada.")
        existente = FechamentoLocacao.objects.filter(locacao=locacao).first()
        if locacao.situacao == "finalizada" and existente is not None:
            return existente
        if locacao.situacao != "em_andamento":
            raise ValueError("Esta locação não está em andamento.")
        motivo_antecipacao = (dados.get("motivo_antecipacao") or "").strip()
        if locacao.data_inicio and locacao.data_inicio > timezone.localdate():
            if len(motivo_antecipacao) < 3:
                raise ValueError("A locação ainda não começou. Informe a justificativa para finalizar antes do período contratado.")
        calculo = calcular_locacao(
            locacao,
            quantidade=sugerir_quantidade(locacao),
            disparos=_disparos_informados(dados)[0],
            dias=dados.get("dias"),
        )
        _, inicial, final = _disparos_informados(dados)
        condicoes = _condicoes_snapshot(locacao)
        if motivo_antecipacao:
            condicoes["motivo_antecipacao"] = motivo_antecipacao
            condicoes["antecipada_por"] = (responsavel_nome or "")[:200]
        fechamento = FechamentoLocacao.objects.create(
            loja_id=locacao.loja_id,
            locacao=locacao,
            quantidade=calculo["quantidade"],
            total_disparos=calculo["disparos"],
            leitura_inicial=inicial,
            leitura_final=final,
            dias=[_periodo_json(item) for item in calculo["periodos"]],
            condicoes=condicoes,
            diaria_isenta=calculo["isenta"],
            valor_periodo=calculo["valor_periodo"],
            valor_disparos=calculo["valor_disparos"],
            valor_unitario_disparo=calculo["valor_unitario"],
            valor_total=calculo["valor_total"],
            observacoes=dados.get("observacoes") or "",
            responsavel_id=responsavel_id,
            responsavel_nome=(responsavel_nome or "")[:200],
        )
        fechamento.numero_comprovante = f"CL-{timezone.localdate().year}-{fechamento.id:05d}"
        fechamento.save(update_fields=["numero_comprovante"])
        locacao.situacao = "finalizada"
        locacao.situacao_conferencia = "aguardando"
        locacao.data_encerramento = timezone.localdate()
        if not locacao.numero_serie:
            locacao.numero_serie = (locacao.equipamento.numero_serie or "")[:80]
        locacao.save(update_fields=["situacao", "situacao_conferencia", "data_encerramento", "numero_serie", "updated_at"])
        marcar_a_devolver(locacao.equipamento)
    if foto:
        from superadmin.models import Loja

        from .estoque_equipamento_service import gravar_foto_visor

        try:
            gravar_foto_visor(fechamento, foto, Loja.objects.filter(pk=fechamento.loja_id).first())
        except ValueError as exc:
            fechamento.aviso_foto = str(exc)
    return fechamento


def corrigir_fechamento(fechamento_id: int, dados: dict, *, responsavel_id=None, responsavel_nome="") -> FechamentoLocacao:
    motivo = (dados.get("motivo") or "").strip()
    if len(motivo) < 3:
        raise ValueError("Informe o motivo da correção.")
    with tenant_atomic():
        fechamento = FechamentoLocacao.objects.select_for_update().filter(pk=fechamento_id).select_related("locacao").first()
        if fechamento is None:
            raise LookupError("Fechamento não encontrado.")
        locacao = fechamento.locacao
        for campo, valor in (fechamento.condicoes or {}).items():
            if hasattr(locacao, campo) and campo != "isencao_por_periodo":
                if campo.startswith("valor"):
                    setattr(locacao, campo, dinheiro(valor))
                else:
                    setattr(locacao, campo, valor)
            elif campo == "isencao_por_periodo":
                locacao.isencao_por_periodo = bool(valor)
        calculo = calcular_locacao(
            locacao,
            quantidade=inteiro_nao_negativo(dados.get("quantidade") or fechamento.quantidade, "a quantidade"),
            disparos=_disparos_informados(dados)[0] if _usa_disparo(locacao.modalidade) else None,
            dias=dados.get("dias") or None,
        )
        FechamentoRevisao.objects.create(
            loja_id=fechamento.loja_id,
            fechamento=fechamento,
            revisao=fechamento.revisao,
            quantidade_anterior=fechamento.quantidade,
            disparos_anteriores=fechamento.total_disparos,
            valor_anterior=fechamento.valor_total,
            quantidade_nova=calculo["quantidade"],
            disparos_novos=calculo["disparos"],
            valor_novo=calculo["valor_total"],
            motivo=motivo,
            responsavel_id=responsavel_id,
            responsavel_nome=(responsavel_nome or "")[:200],
        )
        fechamento.revisao += 1
        fechamento.quantidade = calculo["quantidade"]
        fechamento.total_disparos = calculo["disparos"]
        fechamento.dias = [_periodo_json(item) for item in calculo["periodos"]]
        fechamento.diaria_isenta = calculo["isenta"]
        fechamento.valor_periodo = calculo["valor_periodo"]
        fechamento.valor_disparos = calculo["valor_disparos"]
        fechamento.valor_unitario_disparo = calculo["valor_unitario"]
        fechamento.valor_total = calculo["valor_total"]
        if dados.get("observacoes") is not None:
            fechamento.observacoes = dados.get("observacoes") or ""
        fechamento.save()
        from .estoque_equipamento_service import sincronizar_despesa_do_fechamento

        sincronizar_despesa_do_fechamento(fechamento)
        locacao.situacao_conferencia = "divergencia"
        locacao.save(update_fields=["situacao_conferencia", "updated_at"])
        return fechamento


def _usa_disparo(modalidade: str) -> bool:
    return modalidade in ("por_disparo", "disparo_isencao", "fixo_disparo")


def registrar_conferencia(fechamento_id: int, dados: dict, *, responsavel_nome="") -> FechamentoLocacao:
    situacao = (dados.get("situacao") or "").strip().lower()
    if situacao not in ("aguardando", "conferida", "divergencia"):
        raise ValueError("A conferência pode ficar aguardando, conferida ou com divergência.")
    fechamento = FechamentoLocacao.objects.select_related("locacao").filter(pk=fechamento_id).first()
    if fechamento is None:
        raise LookupError("Fechamento não encontrado.")
    if situacao == "divergencia" and not (dados.get("motivo") or "").strip():
        raise ValueError("Informe o motivo da divergência.")
    locacao = fechamento.locacao
    locacao.situacao_conferencia = situacao
    locacao.save(update_fields=["situacao_conferencia", "updated_at"])
    fechamento.conferencia_representante = (dados.get("representante") or "")[:200]
    fechamento.conferencia_observacao = dados.get("observacoes") or ""
    fechamento.conferencia_motivo = dados.get("motivo") or ""
    fechamento.conferencia_responsavel = (responsavel_nome or "")[:200]
    fechamento.conferencia_em = timezone.now()
    fechamento.save()
    return fechamento


def registrar_envio(fechamento: FechamentoLocacao, *, canal: str, destinatario: str, situacao: str, detalhe: str, responsavel_id=None, responsavel_nome="") -> ComprovanteEnvio:
    return ComprovanteEnvio.objects.create(
        loja_id=fechamento.loja_id,
        fechamento=fechamento,
        canal=canal[:20],
        destinatario=(destinatario or "")[:200],
        situacao=situacao[:20],
        detalhe=(detalhe or "")[:300],
        responsavel_id=responsavel_id,
        responsavel_nome=(responsavel_nome or "")[:200],
    )


def opcoes_vinculo() -> dict:
    return {
        "categorias": [
            {"id": item.id, "nome": item.nome, "slug": item.slug}
            for item in CategoriaProcedimento.objects.filter(is_active=True).order_by("ordem", "nome")
        ],
        "procedimentos": [
            {"id": item.id, "nome": item.nome, "categoria": item.categoria}
            for item in Procedure.objects.filter(is_active=True).order_by("nome")
        ],
    }
