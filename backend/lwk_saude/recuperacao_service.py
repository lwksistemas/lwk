"""Recuperação auditável de medição histórica a partir de alerta já emitido.

Usa só o que o alerta comprova. Não inventa qualidade, extremos nem amostras.
Não dispara alerta, ocorrência nem notificação.
"""
from __future__ import annotations

from django.utils import timezone

from .atomicidade import atomic_loja
from .models import AlertaEnviado, AuditoriaMedicao, Dispositivo, Medicao, PessoaMonitorada

CHAVE_RECUPERACAO_PREFIXO = "recuperacao-fc-alerta-"
ORIGEM_RECUPERACAO = "recuperacao_historica"


def chave_recuperacao(alerta_id: int) -> str:
    return f"{CHAVE_RECUPERACAO_PREFIXO}{int(alerta_id)}"


def e_medicao_recuperada(medicao) -> bool:
    chave = str(getattr(medicao, "chave", "") or "")
    origem = str(getattr(medicao, "origem", "") or "")
    observacao = str(getattr(medicao, "observacao", "") or "")
    return (
        chave.startswith(CHAVE_RECUPERACAO_PREFIXO)
        or origem == ORIGEM_RECUPERACAO
        or "recuperacao_historica=1" in observacao
    )


def _bpm_do_alerta(alerta) -> float | None:
    bruto = str(getattr(alerta, "valor", "") or "").replace("bpm", "").strip()
    try:
        valor = float(bruto)
    except (TypeError, ValueError):
        return None
    return valor if valor > 0 else None


def recuperar_fc_do_alerta(
    pessoa: PessoaMonitorada,
    alerta_id: int,
    *,
    responsavel: str,
    motivo: str,
    fonte: str = "alerta_enviado",
) -> dict:
    """Grava a leitura individual comprovada pelo alerta. Idempotente pela chave do alerta."""
    alerta = AlertaEnviado.objects.filter(pessoa=pessoa, pk=alerta_id).first()
    if alerta is None:
        raise ValueError("Alerta não encontrado.")
    if alerta.tipo not in ("fc_alta", "fc_baixa"):
        raise ValueError("Só alerta cardíaco pode recuperar frequência.")
    contexto = alerta.contexto or {}
    texto = f"{alerta.valor} {alerta.mensagem}".upper()
    if contexto.get("teste") is True or contexto.get("simulado") is True or "TESTE" in texto:
        raise ValueError("Alerta de teste não recupera medição real.")
    bpm = _bpm_do_alerta(alerta)
    if bpm is None or alerta.medido_em is None or alerta.recebido_em is None:
        raise ValueError("O alerta não comprova valor, captura e recebimento.")

    chave = chave_recuperacao(alerta.id)
    existente = Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", chave=chave).first()
    if existente is not None:
        return {"criada": False, "medicao_id": existente.id, "chave": chave, "alerta_id": alerta.id}
    ja_presente = Medicao.objects.filter(
        pessoa=pessoa,
        tipo="frequencia_cardiaca",
        momento=alerta.medido_em,
        valor=bpm,
    ).first()
    if ja_presente is not None:
        return {
            "criada": False,
            "medicao_id": ja_presente.id,
            "chave": ja_presente.chave,
            "alerta_id": alerta.id,
            "ja_presente": True,
        }

    relogio = (
        Dispositivo.objects.filter(pessoa=pessoa, tipo="relogio", revogado_em__isnull=True)
        .order_by("-ultimo_contato_em")
        .first()
    )
    agora = timezone.now()
    observacao = (
        f"recuperacao_historica=1; alerta_id={alerta.id}; fonte={fonte}; "
        f"motivo={motivo}; responsavel={responsavel}; recuperado_em={agora.isoformat()}"
    )[:300]
    with atomic_loja(pessoa):
        medicao = Medicao(
            pessoa=pessoa,
            dispositivo=relogio,
            loja_id=pessoa.loja_id,
            tipo="frequencia_cardiaca",
            chave=chave,
            inicio=alerta.medido_em,
            fim=alerta.medido_em,
            valor=bpm,
            valor_min=None,
            valor_max=None,
            detalhe="",
            origem=ORIGEM_RECUPERACAO,
            aparelho=(alerta.contexto or {}).get("dispositivo") or "",
            gravado_no_hc=None,
            momento=alerta.medido_em,
            lido_em=None,
            enviado_em=alerta.enviado_aparelho_em,
            importacao=True,
            fonte="relogio",
            observacao=observacao,
            verificado_em=agora,
        )
        medicao.save()
        Medicao.objects.filter(pk=medicao.pk).update(recebido_em=alerta.recebido_em)
        medicao.recebido_em = alerta.recebido_em
        AuditoriaMedicao(
            medicao_id=medicao.id,
            pessoa=pessoa,
            loja_id=pessoa.loja_id,
            acao="recuperado",
            antes={},
            depois={
                "alerta_id": alerta.id,
                "valor": bpm,
                "momento": alerta.medido_em.isoformat(),
                "recebido_em": alerta.recebido_em.isoformat(),
                "enviado_em": alerta.enviado_aparelho_em.isoformat() if alerta.enviado_aparelho_em else None,
                "fonte": fonte,
                "motivo": motivo,
                "responsavel": responsavel,
                "recuperado_em": agora.isoformat(),
                "qualidade": None,
                "valor_min": None,
                "valor_max": None,
                "amostras": None,
            },
            usuario_nome=responsavel[:150],
        ).save()
    return {"criada": True, "medicao_id": medicao.id, "chave": chave, "alerta_id": alerta.id}
