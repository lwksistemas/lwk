"""Registro manual de pressão arterial (aparelho de braço comum), feito no painel ou no app do celular."""
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import AuditoriaMedicao, Medicao, PessoaMonitorada

FAIXAS = {
    "sistolica": (50, 260, "Pressão sistólica"),
    "diastolica": (30, 160, "Pressão diastólica"),
    "frequencia": (25, 250, "Frequência cardíaca"),
}
# Registro manual atrasado é comum (anotou no papel); aceita até 1 ano para trás.
JANELA_MANUAL = timedelta(days=365)
NOME_FONTE = {"manual": "Registro manual", "bluetooth": "Aparelho Bluetooth"}


def _inteiro(valor, campo, obrigatorio=True):
    if valor in (None, ""):
        if obrigatorio:
            return None, f"Informe a {FAIXAS[campo][2].lower()}."
        return None, None
    try:
        numero = int(round(float(str(valor).replace(",", "."))))
    except (TypeError, ValueError):
        return None, f"{FAIXAS[campo][2]} precisa ser um número."
    minimo, maximo, rotulo = FAIXAS[campo]
    if not minimo <= numero <= maximo:
        return None, f"{rotulo} deve ficar entre {minimo} e {maximo}."
    return numero, None


def _momento(bruto, agora):
    if bruto in (None, ""):
        return agora, None
    data = parse_datetime(str(bruto))
    if data is None:
        return None, "Data e horário inválidos."
    if timezone.is_naive(data):
        data = timezone.make_aware(data, timezone.get_current_timezone())
    if data > agora + timedelta(minutes=5):
        return None, "A data e o horário não podem estar no futuro."
    if data < agora - JANELA_MANUAL:
        return None, "Registre medições de até 1 ano atrás."
    return data, None


def _foto(m: Medicao, fc: Medicao | None = None) -> dict:
    return {
        "sistolica": m.valor,
        "diastolica": m.valor2,
        "frequencia_cardiaca": fc.valor if fc else None,
        "medido_em": m.momento.isoformat() if m.momento else None,
        "observacao": m.observacao,
    }


def _auditar(medicao: Medicao, acao: str, antes: dict, depois: dict, usuario=None):
    AuditoriaMedicao(
        medicao_id=medicao.id,
        pessoa_id=medicao.pessoa_id,
        acao=acao,
        antes=antes,
        depois=depois,
        usuario_id=getattr(usuario, "id", None),
        usuario_nome=(getattr(usuario, "get_full_name", lambda: "")() or getattr(usuario, "username", "") or "celular")[:150],
    ).save()


def _validar(dados, agora):
    """(sistolica, diastolica, fc, momento, observacao) ou mensagem de erro."""
    sistolica, erro = _inteiro(dados.get("sistolica"), "sistolica")
    if erro:
        return None, erro
    diastolica, erro = _inteiro(dados.get("diastolica"), "diastolica")
    if erro:
        return None, erro
    if diastolica >= sistolica:
        return None, "A diastólica (mínima) precisa ser menor que a sistólica (máxima)."
    frequencia, erro = _inteiro(dados.get("frequencia_cardiaca"), "frequencia", obrigatorio=False)
    if erro:
        return None, erro
    momento, erro = _momento(dados.get("medido_em"), agora)
    if erro:
        return None, erro
    observacao = str(dados.get("observacao") or "").replace("\x00", "").strip()[:300]
    return (sistolica, diastolica, frequencia, momento, observacao), None


def editar(medicao: Medicao, dados, usuario=None) -> str | None:
    """Corrige um registro manual e guarda o antes/depois na auditoria."""
    if medicao.fonte != "manual" or medicao.tipo != "pressao":
        return "Só registros manuais de pressão podem ser corrigidos."
    if not isinstance(dados, dict):
        return "Dados inválidos."
    valores, erro = _validar(dados, timezone.now())
    if erro:
        return erro
    sistolica, diastolica, frequencia, momento, observacao = valores
    fc = Medicao.objects.filter(pessoa_id=medicao.pessoa_id, chave=f"{medicao.chave}:fc").first()
    antes = _foto(medicao, fc)
    with transaction.atomic(using=medicao._state.db):
        medicao.valor, medicao.valor2 = sistolica, diastolica
        medicao.inicio = medicao.fim = medicao.momento = momento
        medicao.observacao = observacao
        medicao.detalhe = f"FC {frequencia} bpm" if frequencia else ""
        medicao.save(update_fields=["valor", "valor2", "inicio", "fim", "momento", "observacao", "detalhe"])
        if frequencia and fc:
            fc.valor = frequencia
            fc.inicio = fc.fim = fc.momento = momento
            fc.save(update_fields=["valor", "inicio", "fim", "momento"])
        elif frequencia:
            Medicao(
                pessoa_id=medicao.pessoa_id, tipo="frequencia_cardiaca", chave=f"{medicao.chave}:fc", valor=frequencia,
                inicio=momento, fim=momento, momento=momento, origem=medicao.origem, fonte="manual",
                detalhe="medida junto com a pressão", loja_id=medicao.loja_id,
            ).save()
        elif fc:
            fc.delete()
        _auditar(medicao, "editado", antes, _foto(medicao, Medicao.objects.filter(pessoa_id=medicao.pessoa_id, chave=f"{medicao.chave}:fc").first()), usuario)
    return None


def auditoria(medicao: Medicao) -> list[dict]:
    return [
        {"acao": a.acao, "em": a.em.isoformat(), "usuario": a.usuario_nome, "antes": a.antes, "depois": a.depois}
        for a in AuditoriaMedicao.objects.filter(medicao_id=medicao.id).order_by("-em")
    ]


def registrar(pessoa: PessoaMonitorada, dados, fonte: str = "manual", dispositivo=None, usuario=None):
    """Grava a pressão (e a FC, se informada). Devolve (medicao_pressao, None) ou (None, mensagem)."""
    if not isinstance(dados, dict):
        return None, "Dados inválidos."
    valores, erro = _validar(dados, timezone.now())
    if erro:
        return None, erro
    sistolica, diastolica, frequencia, momento, observacao = valores
    origem = NOME_FONTE.get(fonte, "Registro manual")
    chave = f"{fonte}:{uuid.uuid4().hex}"
    comum = {
        "pessoa": pessoa,
        "dispositivo": dispositivo,
        "inicio": momento,
        "fim": momento,
        "momento": momento,
        "gravado_no_hc": None,
        "origem": origem,
        "fonte": fonte,
        "observacao": observacao,
        "importacao": False,
    }
    with transaction.atomic(using=pessoa._state.db):
        pressao = Medicao(
            tipo="pressao",
            chave=chave,
            valor=sistolica,
            valor2=diastolica,
            detalhe=f"FC {frequencia} bpm" if frequencia else "",
            **comum,
        )
        pressao.save()
        fc = None
        if frequencia:
            fc = Medicao(tipo="frequencia_cardiaca", chave=f"{chave}:fc", valor=frequencia, detalhe="medida junto com a pressão", **comum)
            fc.save()
        _auditar(pressao, "criado", {}, _foto(pressao, fc), usuario)
    return pressao, None


def excluir(medicao: Medicao, usuario=None) -> str | None:
    """Só registros manuais podem ser apagados (os do relógio vêm do Health Connect). Fica na auditoria."""
    if medicao.fonte != "manual":
        return "Só registros manuais podem ser excluídos."
    fc = Medicao.objects.filter(pessoa_id=medicao.pessoa_id, chave=f"{medicao.chave}:fc").first()
    with transaction.atomic(using=medicao._state.db):
        _auditar(medicao, "excluido", _foto(medicao, fc), {}, usuario)
        if fc:
            fc.delete()
        medicao.delete()
    return None
