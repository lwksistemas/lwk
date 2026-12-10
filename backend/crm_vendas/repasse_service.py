"""Grava o repasse da prestadora e impede uma segunda nota para o mesmo número."""
from __future__ import annotations

from .catalogo_pdf import CatalogoPdfError
from .models import Conta, RepassePrestadora
from .repasse_pdf import ler_repasse_pdf


class RepasseIndisponivel(CatalogoPdfError):
    pass


def _nota_aberta(loja_id: int, nfse_id: int | None):
    if not nfse_id:
        return None
    from nfse_integration.models import NFSe

    nota = NFSe.objects.filter(id=nfse_id, loja_id=loja_id).first()
    if nota and nota.status in ("emitida", "pendente"):
        return nota
    return None


def importar_repasse(loja_id: int, prestadora_id: int, arquivo: bytes, nome: str) -> tuple[RepassePrestadora, str]:
    conta = Conta.objects.filter(id=prestadora_id, loja_id=loja_id).first()
    if conta is None:
        raise RepasseIndisponivel("Escolha a prestadora que receberá a nota.")
    lido = ler_repasse_pdf(arquivo)
    existente = RepassePrestadora.objects.filter(
        loja_id=loja_id,
        prestadora_id=conta.id,
        numero=lido["numero"],
    ).first()
    if existente and _nota_aberta(loja_id, existente.nfse_id):
        raise RepasseIndisponivel(f"O repasse {lido['numero']} já tem nota emitida.")
    repasse = existente or RepassePrestadora(loja_id=loja_id, prestadora=conta, numero=lido["numero"])
    repasse.competencia = lido["competencia"]
    repasse.periodo_inicio = lido["periodo_inicio"]
    repasse.periodo_fim = lido["periodo_fim"]
    repasse.pedido = lido["pedido"]
    repasse.valor_total = lido["valor"]
    repasse.beneficiarios = lido["beneficiarios"]
    repasse.arquivo = arquivo
    repasse.arquivo_nome = (nome or "repasse.pdf")[:180]
    if existente and not _nota_aberta(loja_id, existente.nfse_id):
        repasse.nfse_id = None
    repasse.save()
    return repasse, lido["aviso"]


def exigir_repasse_para_nota(loja_id: int, repasse_id: int, conta_id) -> RepassePrestadora:
    repasse = RepassePrestadora.objects.filter(id=repasse_id, loja_id=loja_id).first()
    if repasse is None:
        raise RepasseIndisponivel("Repasse não encontrado. Importe o PDF de novo.")
    if conta_id and int(conta_id) != repasse.prestadora_id:
        raise RepasseIndisponivel("Este repasse é de outra prestadora.")
    if _nota_aberta(loja_id, repasse.nfse_id):
        raise RepasseIndisponivel(f"O repasse {repasse.numero} já tem nota emitida.")
    return repasse


def vincular_repasse_na_nota(loja_id: int, repasse_id: int, nfse_id: int) -> None:
    repasse = RepassePrestadora.objects.filter(id=repasse_id, loja_id=loja_id).first()
    if repasse is None or _nota_aberta(loja_id, repasse.nfse_id):
        return
    repasse.nfse_id = nfse_id
    repasse.save(update_fields=["nfse_id", "updated_at"])


def texto_do_repasse(repasse: RepassePrestadora) -> str:
    inicio = repasse.periodo_inicio.strftime("%d/%m/%Y") if repasse.periodo_inicio else ""
    fim = repasse.periodo_fim.strftime("%d/%m/%Y") if repasse.periodo_fim else ""
    periodo = f" · período {inicio} a {fim}" if inicio and fim else ""
    return f"Repasse {repasse.numero} · competência {repasse.competencia}{periodo}."
