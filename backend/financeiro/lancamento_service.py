"""Lançamentos e transferências. Só o realizado muda saldo. Transferência não é receita nem despesa.

O saldo inicial é a abertura da data de referência. Movimento anterior fica no histórico.
O estorno reabre a obrigação original e não cria outro lançamento.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
from datetime import date, datetime, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from .conta_service import _saldos
from .models import AuditoriaLancamento, Categoria, Comprovante, Conta, Estorno, Lancamento
from .painel_service import _afeta_saldo, _fim_mes, dinheiro, intervalo_periodo, saldo_calculado
from .visao_service import rotulo_responsavel

FORMAS = {
    "a_definir": "A definir",
    "pix": "Pix",
    "dinheiro": "Dinheiro",
    "debito": "Cartão de débito",
    "boleto": "Boleto bancário",
    "transferencia": "Transferência bancária",
    "deposito": "Depósito bancário",
    "debito_automatico": "Débito automático",
    "cheque": "Cheque",
    "outro": "Outro",
    "cartao_credito": "Cartão de crédito",
}
TIPOS_ANEXO = {"application/pdf", "image/jpeg", "image/png"}
LIMITE_ANEXO = 5_000_000


class LancamentoInvalido(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


class LancamentoProtegido(Exception):
    def __init__(self, detalhe: dict, codigo: int = 409):
        self.detalhe = detalhe
        self.codigo = codigo


def _banco_da_loja() -> str:
    from tenants.middleware import get_current_tenant_db

    return get_current_tenant_db() or "default"


def _atomico():
    """Abre a transação no banco da loja.

    atomic() sem using usa o banco default. O lançamento mora em outro banco,
    e o select_for_update recusa a operação fora da transação desse banco.
    """
    return transaction.atomic(using=_banco_da_loja())


def _travar_contas(*contas):
    ids = sorted({conta.id for conta in contas if conta is not None and getattr(conta, "id", None)})
    if ids:
        list(Conta.objects.select_for_update().filter(pk__in=ids).order_by("id"))


def _data(valor, campo: str) -> date:
    try:
        return date.fromisoformat(str(valor or "")[:10])
    except ValueError as exc:
        raise LancamentoInvalido({campo: "Informe uma data válida."}) from exc


def _valor(valor) -> "object":
    texto = str(valor or "").strip().replace("R$", "").replace(" ", "")
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        numero = dinheiro(texto)
    except Exception as exc:
        raise LancamentoInvalido({"valor": "Informe um valor maior que zero."}) from exc
    if numero <= 0:
        raise LancamentoInvalido({"valor": "Informe um valor maior que zero."})
    return numero


def _conta_elegivel(conta_id, campo: str) -> Conta:
    conta = Conta.objects.filter(pk=conta_id).exclude(tipo=Conta.CARTAO).first()
    if conta is None:
        raise LancamentoInvalido({campo: "Escolha uma conta da loja."})
    if not conta.ativa:
        raise LancamentoInvalido({campo: "Esta conta está inativa e não recebe lançamento novo."})
    return conta


def _classificacao(tipo: str, categoria_id, subcategoria_id):
    if tipo == Lancamento.TRANSFERENCIA:
        if categoria_id or subcategoria_id:
            raise LancamentoInvalido({"categoria": "Transferência não usa categoria."})
        return None, None, ""
    categoria = None
    sub = None
    if subcategoria_id and not categoria_id:
        sub = Categoria.objects.filter(pk=subcategoria_id, pai__isnull=False).select_related("pai").first()
        if sub is None:
            raise LancamentoInvalido({"subcategoria": "Escolha uma subcategoria da loja."})
        categoria = sub.pai
    elif categoria_id:
        categoria = Categoria.objects.filter(pk=categoria_id, pai__isnull=True).first()
        if categoria is None:
            raise LancamentoInvalido({"categoria": "Escolha uma categoria principal."})
        if subcategoria_id:
            sub = Categoria.objects.filter(pk=subcategoria_id, pai=categoria).first()
            if sub is None:
                raise LancamentoInvalido({"subcategoria": "A subcategoria precisa pertencer à categoria escolhida."})
    for item, campo in ((categoria, "categoria"), (sub, "subcategoria")):
        if item is None:
            continue
        if not item.ativa or (item.pai_id and not item.pai.ativa):
            raise LancamentoInvalido({campo: "Categoria inativa não recebe lançamento novo."})
        if item.tipo != tipo:
            raise LancamentoInvalido({campo: "A categoria precisa ser do mesmo tipo do lançamento."})
    nome = ""
    if categoria is not None:
        nome = categoria.nome
        if sub is not None:
            nome = f"{categoria.nome} · {sub.nome}"
    return categoria, sub, nome


def _situacao(tipo: str, valor) -> str:
    texto = str(valor or "").strip().lower()
    if tipo == Lancamento.TRANSFERENCIA:
        if texto in {"programada", "previsto"}:
            return Lancamento.PREVISTO
        if texto in {"realizada", "realizado"}:
            return Lancamento.REALIZADO
        raise LancamentoInvalido({"situacao": "A transferência é programada ou realizada."})
    if texto in {"previsto", "prevista"}:
        return Lancamento.PREVISTO
    if texto in {"realizado", "recebido", "pago"}:
        return Lancamento.REALIZADO
    raise LancamentoInvalido({"situacao": "A situação é previsto, recebido ou pago."})


def _foto(item: Lancamento) -> dict:
    return {
        "numero": item.id,
        "tipo": item.tipo,
        "status": item.status,
        "descricao": item.descricao,
        "valor": f"{dinheiro(item.valor):f}",
        "valor_pago": f"{dinheiro(item.valor_pago):f}",
        "data_competencia": item.data_competencia.isoformat(),
        "data_vencimento": item.data_vencimento.isoformat(),
        "data_pagamento": item.data_pagamento.isoformat() if item.data_pagamento else "",
        "conta_id": item.conta_id,
        "conta_destino_id": item.conta_destino_id,
        "categoria_id": item.categoria_id,
        "subcategoria_id": item.subcategoria_id,
        "forma": item.forma,
        "observacoes": item.observacoes,
        "responsavel_usuario_id": item.responsavel_usuario_id,
        "compartilhado": item.compartilhado,
    }


def _auditar(item: Lancamento, acao: str, antes: dict, depois: dict, usuario_id: int | None):
    AuditoriaLancamento.objects.create(
        lancamento=item,
        lancamento_numero=item.id,
        descricao=item.descricao,
        acao=acao,
        antes=antes,
        depois=depois,
        usuario_id=usuario_id,
    )


def _anexar(item: Lancamento, anexos, usuario_id: int | None, baixa=None):
    if not anexos:
        return
    if not isinstance(anexos, list):
        raise LancamentoInvalido({"comprovante": "Envie a lista de comprovantes."})
    existentes = item.comprovantes.filter(baixa=baixa) if baixa is not None else item.comprovantes.filter(baixa__isnull=True)
    if existentes.count() + len(anexos) > 3:
        mensagem = "Esta baixa aceita até 3 comprovantes." if baixa is not None else "Um lançamento aceita até 3 comprovantes."
        raise LancamentoInvalido({"comprovante": mensagem})
    for anexo in anexos:
        if not isinstance(anexo, dict):
            raise LancamentoInvalido({"comprovante": "Não foi possível ler o comprovante."})
        tipo = str(anexo.get("tipo") or "")
        if tipo not in TIPOS_ANEXO:
            raise LancamentoInvalido({"comprovante": "O comprovante precisa ser PDF, JPG ou PNG."})
        try:
            conteudo = base64.b64decode(str(anexo.get("conteudo") or ""), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise LancamentoInvalido({"comprovante": "Não foi possível ler o comprovante."}) from exc
        if not conteudo or len(conteudo) > LIMITE_ANEXO:
            raise LancamentoInvalido({"comprovante": "O comprovante precisa ter até 5 MB."})
        nome = " ".join(str(anexo.get("nome") or "comprovante").split())[:180]
        from financeiro.arquivo_service import guardar

        pasta = "pdf" if tipo == "application/pdf" else "docs"
        url = guardar(nome, conteudo, pasta)
        Comprovante.objects.create(
            lancamento=item, baixa=baixa, nome=nome, tipo=tipo,
            conteudo=b"" if url else conteudo, arquivo_url=url,
            tamanho=len(conteudo), usuario_id=usuario_id,
            hash_arquivo=hashlib.sha256(conteudo).hexdigest(),
        )


def _saldo_da(conta: Conta):
    entradas, saidas = _saldos()
    return saldo_calculado(
        {
            "id": conta.id,
            "saldo_inicial": conta.saldo_inicial,
            "data_saldo": conta.data_saldo,
            "tipo": conta.tipo,
            "ativa": conta.ativa,
            "considerar_disponivel": conta.considerar_disponivel,
        },
        entradas,
        saidas,
    )


def _altera(conta: Conta | None, status: str, efetiva: date | None) -> bool:
    if conta is None or status != Lancamento.REALIZADO or efetiva is None:
        return False
    return _afeta_saldo(efetiva, conta.data_saldo)


def _mensagem_saldo(tipo: str, status: str, altera: bool, negativa: bool) -> str:
    if status != Lancamento.REALIZADO:
        if tipo == Lancamento.TRANSFERENCIA:
            return "A transferência programada não altera os saldos até a confirmação da realização."
        return "Este lançamento não altera o saldo enquanto estiver previsto."
    if not altera:
        return "A data é anterior à referência do saldo inicial. O histórico guarda o lançamento e o saldo da conta não muda."
    if negativa:
        return "A conta de origem ficaria negativa. A gravação precisa da confirmação explícita."
    if tipo == Lancamento.RECEITA:
        return "Este recebimento altera o saldo da conta."
    if tipo == Lancamento.DESPESA:
        return "Este pagamento altera o saldo da conta."
    return "Esta transferência altera o saldo das duas contas."


def _exigir_negativo(origem: Conta, valor, status: str, efetiva: date | None, confirmar: bool):
    if not _altera(origem, status, efetiva):
        return False
    previsto = _saldo_da(origem) - valor
    if previsto < 0 and not confirmar:
        raise LancamentoProtegido({
            "exige_confirmacao": True,
            "saldo_atual": f"{_saldo_da(origem):f}",
            "saldo_previsto": f"{previsto:f}",
            "detail": "A conta de origem ficaria negativa. Confirme para continuar.",
        })
    return previsto < 0


def _montar(dados, hoje: date):
    tipo = str(dados.get("tipo") or "").strip().lower()
    if tipo not in {Lancamento.RECEITA, Lancamento.DESPESA, Lancamento.TRANSFERENCIA}:
        raise LancamentoInvalido({"tipo": "O lançamento é receita, despesa ou transferência."})
    descricao = " ".join(str(dados.get("descricao") or "").split())
    if not descricao:
        raise LancamentoInvalido({"descricao": "Informe a descrição."})
    valor = _valor(dados.get("valor"))
    status = _situacao(tipo, dados.get("situacao") or dados.get("status"))
    competencia = _data(dados.get("data_competencia") or dados.get("data") or hoje.isoformat(), "data_competencia").replace(day=1)
    vencimento = _data(dados.get("data_vencimento") or dados.get("data") or competencia.isoformat(), "data_vencimento")
    efetiva = None
    if status == Lancamento.REALIZADO:
        efetiva = _data(dados.get("data_pagamento") or dados.get("data_efetiva") or dados.get("data"), "data_pagamento")
        if efetiva > hoje:
            raise LancamentoInvalido({"data_pagamento": "A data efetiva não pode ser futura."})
    origem = _conta_elegivel(dados.get("conta_id") or dados.get("conta"), "conta_id")
    destino = None
    if tipo == Lancamento.TRANSFERENCIA:
        destino = _conta_elegivel(dados.get("conta_destino_id") or dados.get("conta_destino"), "conta_destino_id")
        if destino.id == origem.id:
            raise LancamentoInvalido({"conta_destino_id": "A origem e o destino precisam ser contas diferentes."})
    categoria, sub, nome = _classificacao(tipo, dados.get("categoria_id"), dados.get("subcategoria_id"))
    forma = str(dados.get("forma") or "").strip().lower()
    if forma and forma not in FORMAS:
        raise LancamentoInvalido({"forma": "Escolha uma forma de pagamento conhecida."})
    if forma == "debito_automatico" and tipo != Lancamento.DESPESA:
        raise LancamentoInvalido({"forma": "Débito automático vale somente para despesa."})
    if tipo == Lancamento.TRANSFERENCIA:
        forma = ""
    return {
        "tipo": tipo,
        "descricao": descricao[:200],
        "valor": valor,
        "status": status,
        "data_competencia": competencia,
        "data_vencimento": vencimento,
        "data_pagamento": efetiva,
        "valor_pago": valor if status == Lancamento.REALIZADO else dinheiro(0),
        "conta": origem,
        "conta_destino": destino,
        "categoria": categoria,
        "subcategoria": sub,
        "categoria_nome": nome,
        "forma": forma,
        "observacoes": str(dados.get("observacoes") or "")[:2000],
        "identificador_transacao": " ".join(str(dados.get("identificador_transacao") or "").split())[:80],
        "anexos": dados.get("comprovantes") or [],
        "confirmar_negativo": bool(dados.get("confirmar_negativo")),
        "responsavel_usuario_id": dados.get("_responsavel_usuario_id"),
        "compartilhado": bool(dados.get("_compartilhado")),
    }


def _repetido(chave: str):
    if not chave:
        return None
    return Lancamento.objects.filter(chave_idempotencia=chave).first()


def _origem_da_copia(dados):
    bruto = dados.get("origem_id")
    if bruto in (None, "", 0, "0"):
        return None
    try:
        numero = int(bruto)
    except (TypeError, ValueError) as exc:
        raise LancamentoInvalido({"origem_id": "A origem da duplicação é inválida."}) from exc
    origem = Lancamento.objects.filter(pk=numero).first()
    if origem is None:
        raise LancamentoInvalido({"origem_id": "O lançamento de origem não foi encontrado."})
    return origem


def criar(dados, hoje: date, usuario_id: int | None) -> tuple[Lancamento, bool]:
    forma = str((dados or {}).get("forma") or "").strip().lower()
    if forma == "cartao_credito":
        from financeiro.compra_service import CompraInvalida, CompraProtegida, criar as criar_compra

        try:
            compra, repetida = criar_compra(dados, hoje, usuario_id)
        except CompraInvalida as exc:
            raise LancamentoInvalido(exc.erros) from exc
        except CompraProtegida as exc:
            raise LancamentoProtegido(exc.detalhe, exc.codigo) from exc
        parcela = compra.parcelas.select_related("lancamento").first()
        if parcela is None or parcela.lancamento_id is None:
            raise LancamentoInvalido({"forma": "A compra recorrente futura ainda não gera despesa realizada."})
        return parcela.lancamento, repetida
    chave = str(dados.get("chave_idempotencia") or "").strip()[:64]
    existente = _repetido(chave)
    if existente is not None:
        return existente, True
    origem = _origem_da_copia(dados)
    from financeiro.visao_service import ler_responsavel

    dados = dict(dados or {})
    if origem is not None and "responsavel_usuario_id" not in dados and "compartilhado" not in dados:
        dados["responsavel_usuario_id"] = origem.responsavel_usuario_id
        dados["compartilhado"] = origem.compartilhado
    responsavel_id, compartilhado = ler_responsavel(dados, usuario_id)
    dados["_responsavel_usuario_id"] = responsavel_id
    dados["_compartilhado"] = compartilhado
    limpo = _montar(dados, hoje)
    if origem is not None:
        limpo["status"] = Lancamento.PREVISTO
        limpo["data_pagamento"] = None
        limpo["valor_pago"] = dinheiro(0)
        limpo["anexos"] = []
    try:
        with _atomico():
            _travar_contas(limpo["conta"], limpo["conta_destino"])
            if limpo["tipo"] == Lancamento.TRANSFERENCIA:
                from financeiro.permissao import pode
                from financeiro.visao_service import VisaoNegada
                from superadmin.models import Loja
                from tenants.middleware import get_current_loja_id

                origem_conta = limpo["conta"]
                destino_conta = limpo["conta_destino"]
                if origem_conta and destino_conta and (
                    origem_conta.responsavel_usuario_id != destino_conta.responsavel_usuario_id
                    or bool(origem_conta.compartilhada) != bool(destino_conta.compartilhada)
                ):
                    loja = Loja.objects.using("default").filter(pk=get_current_loja_id()).first()
                    usuario = None
                    if usuario_id:
                        from django.contrib.auth.models import User
                        usuario = User.objects.filter(pk=usuario_id).first()
                    if loja and usuario and not pode(usuario, loja, "transferir_responsaveis"):
                        raise VisaoNegada({"detail": "Sem permissão para transferir entre responsáveis."})
            negativa = False
            if limpo["tipo"] in {Lancamento.DESPESA, Lancamento.TRANSFERENCIA}:
                negativa = _exigir_negativo(
                    limpo["conta"], limpo["valor"], limpo["status"], limpo["data_pagamento"], limpo["confirmar_negativo"],
                )
            item = Lancamento.objects.create(
                tipo=limpo["tipo"], status=limpo["status"], descricao=limpo["descricao"], valor=limpo["valor"],
                valor_pago=limpo["valor_pago"], data_competencia=limpo["data_competencia"],
                data_vencimento=limpo["data_vencimento"], data_pagamento=limpo["data_pagamento"],
                categoria=limpo["categoria"], subcategoria=limpo["subcategoria"], categoria_nome=limpo["categoria_nome"],
                conta=limpo["conta"], conta_destino=limpo["conta_destino"], forma=limpo["forma"],
                observacoes=limpo["observacoes"], chave_idempotencia=chave, usuario_id=usuario_id,
                responsavel_usuario_id=limpo["responsavel_usuario_id"], compartilhado=limpo["compartilhado"],
                identificador_transacao=limpo["identificador_transacao"],
            )
            _anexar(item, limpo["anexos"], usuario_id)
            if dados.get("memoria_chave") and limpo["categoria"] is not None:
                from financeiro.ia_service import gravar_memoria
                gravar_memoria(
                    dados.get("memoria_chave"), limpo["tipo"], limpo["categoria"].id,
                    limpo["subcategoria"].id if limpo["subcategoria"] is not None else None,
                    limpo["responsavel_usuario_id"] or usuario_id,
                )
            if dados.get("serie_id"):
                item.serie_id = int(dados.get("serie_id"))
                item.ocorrencia = int(dados.get("ocorrencia") or 0) or None
                item.parcelas = int(dados.get("parcelas") or 0) or None
                item.save(update_fields=["serie", "ocorrencia", "parcelas"])
            if origem is not None:
                _auditar(item, "duplicada", {"origem": origem.id}, {**_foto(item), "origem": origem.id}, usuario_id)
            else:
                _auditar(item, "criada", {}, {**_foto(item), "saldo_negativo_confirmado": negativa}, usuario_id)
    except IntegrityError:
        existente = _repetido(chave)
        if existente is not None:
            return existente, True
        raise
    return item, False


def atualizar(item: Lancamento, dados, hoje: date, usuario_id: int | None) -> Lancamento:
    with _atomico():
        item = Lancamento.objects.select_for_update().get(pk=item.pk)
        _travar_contas(item.conta, item.conta_destino)
        versao = str((dados or {}).get("versao") or "")
        atual = item.atualizado_em.isoformat() if item.atualizado_em else ""
        if versao and versao != atual:
            raise LancamentoProtegido({
                "detail": "Este lançamento foi atualizado por outro usuário. Atualize os dados e tente de novo.",
                "conflito": True,
            })
        if item.status == Lancamento.CANCELADO:
            raise LancamentoProtegido({"detail": "Lançamento cancelado não é editado. Duplique para fazer outro."})
        if item.forma == "cartao_credito":
            raise LancamentoProtegido({"detail": "A compra no cartão é alterada pela tela de compras."})
        antes = _foto(item)
        if item.status == Lancamento.REALIZADO or dinheiro(item.valor_pago) > 0:
            item.descricao = " ".join(str(dados.get("descricao") or item.descricao).split())[:200]
            item.observacoes = str(dados.get("observacoes") if "observacoes" in dados else item.observacoes)[:2000]
            if item.tipo != Lancamento.TRANSFERENCIA and dados.get("forma"):
                forma = str(dados.get("forma")).strip().lower()
                if forma not in FORMAS:
                    raise LancamentoInvalido({"forma": "Escolha uma forma de pagamento conhecida."})
                item.forma = forma
            categoria, sub, nome = _classificacao(
                item.tipo,
                dados.get("categoria_id", item.categoria_id),
                dados.get("subcategoria_id", item.subcategoria_id),
            )
            item.categoria, item.subcategoria, item.categoria_nome = categoria, sub, nome
            _anexar(item, dados.get("comprovantes") or [], usuario_id)
            item.save()
            _auditar(item, "alterada", antes, _foto(item), usuario_id)
            return item
        from financeiro.visao_service import ler_responsavel

        mesclado = {**_foto(item), **dados, "tipo": item.tipo, "valor": dados.get("valor", item.valor)}
        if "responsavel_usuario_id" in dados or "compartilhado" in dados or "responsavel" in dados:
            mesclado["_responsavel_usuario_id"], mesclado["_compartilhado"] = ler_responsavel(
                dados, usuario_id, item.responsavel_usuario_id, item.compartilhado,
            )
        else:
            mesclado["_responsavel_usuario_id"] = item.responsavel_usuario_id
            mesclado["_compartilhado"] = item.compartilhado
        limpo = _montar(mesclado, hoje)
        if limpo["tipo"] in {Lancamento.DESPESA, Lancamento.TRANSFERENCIA}:
            _exigir_negativo(limpo["conta"], limpo["valor"], limpo["status"], limpo["data_pagamento"], limpo["confirmar_negativo"])
        for campo in (
            "descricao", "valor", "status", "valor_pago", "data_competencia", "data_vencimento", "data_pagamento",
            "categoria", "subcategoria", "categoria_nome", "conta", "conta_destino", "forma", "observacoes",
            "responsavel_usuario_id", "compartilhado", "identificador_transacao",
        ):
            setattr(item, campo, limpo[campo])
        item.save()
        _anexar(item, limpo["anexos"], usuario_id)
        _auditar(item, "alterada", antes, _foto(item), usuario_id)
        return item


def confirmar(item: Lancamento, dados, hoje: date, usuario_id: int | None) -> Lancamento:
    with _atomico():
        item = Lancamento.objects.select_for_update().get(pk=item.pk)
        _travar_contas(item.conta, item.conta_destino)
        if item.status != Lancamento.PREVISTO:
            raise LancamentoProtegido({"detail": "Só um lançamento previsto ou programado pode ser confirmado."})
        if item.forma == "cartao_credito":
            raise LancamentoProtegido({"detail": "A compra no cartão é paga pela fatura, sem nova despesa na categoria."})
        antes = _foto(item)
        efetiva = _data(dados.get("data_pagamento") or dados.get("data_efetiva") or hoje.isoformat(), "data_pagamento")
        if efetiva > hoje:
            raise LancamentoInvalido({"data_pagamento": "A data efetiva não pode ser futura."})
        if item.tipo != Lancamento.TRANSFERENCIA:
            restante = dinheiro(item.valor) - dinheiro(item.valor_pago)
            efetivo = _valor(dados.get("valor_efetivo") if dados.get("valor_efetivo") not in (None, "") else restante)
            if efetivo <= 0 or efetivo > restante:
                raise LancamentoInvalido({"valor_efetivo": "A baixa precisa ser maior que zero e não pode passar do saldo restante."})
            if dados.get("conta_id"):
                item.conta = _conta_elegivel(dados.get("conta_id"), "conta_id")
            if dados.get("forma"):
                forma = str(dados.get("forma")).strip().lower()
                if forma not in FORMAS:
                    raise LancamentoInvalido({"forma": "Escolha uma forma de pagamento conhecida."})
                item.forma = forma
        else:
            _exigir_negativo(item.conta, dinheiro(item.valor), Lancamento.REALIZADO, efetiva, bool(dados.get("confirmar_negativo")))
        if "observacoes" in dados:
            item.observacoes = str(dados.get("observacoes") or "")[:2000]
        if item.tipo == Lancamento.TRANSFERENCIA:
            item.valor_pago = dinheiro(item.valor)
            item.data_pagamento = efetiva
            item.status = Lancamento.REALIZADO
        else:
            from financeiro.models import Baixa

            baixa = Baixa.objects.create(
                lancamento=item, valor=efetivo, data_efetiva=efetiva,
                conta=item.conta, forma=item.forma, usuario_id=usuario_id,
            )
            pago = dinheiro(item.valor_pago) + efetivo
            item.valor_pago = pago
            item.data_pagamento = efetiva
            item.status = Lancamento.REALIZADO if pago >= dinheiro(item.valor) else Lancamento.PREVISTO
        item.save()
        if item.tipo == Lancamento.TRANSFERENCIA:
            _anexar(item, dados.get("comprovantes") or [], usuario_id)
        else:
            _anexar(item, dados.get("comprovantes") or [], usuario_id, baixa=baixa)
        _auditar(item, "confirmada", antes, _foto(item), usuario_id)
        return item


def cancelar(item: Lancamento, dados, usuario_id: int | None) -> Lancamento:
    motivo = " ".join(str((dados or {}).get("motivo") or "").split())
    if not motivo:
        raise LancamentoInvalido({"motivo": "Informe o motivo do cancelamento."})
    with _atomico():
        item = Lancamento.objects.select_for_update().get(pk=item.pk)
        if item.status != Lancamento.PREVISTO or dinheiro(item.valor_pago) > 0:
            raise LancamentoProtegido({"detail": "Lançamento realizado ou parcial não é cancelado. Use o estorno para preservar o histórico."})
        if item.forma == "cartao_credito":
            raise LancamentoProtegido({"detail": "A compra no cartão permanece no histórico da fatura."})
        antes = _foto(item)
        item.status = Lancamento.CANCELADO
        item.save(update_fields=["status", "atualizado_em"])
        _auditar(item, "cancelada", antes, {**_foto(item), "motivo": motivo}, usuario_id)
        return item


def estornar(item: Lancamento, dados, hoje: date, usuario_id: int | None) -> Lancamento:
    motivo = " ".join(str(dados.get("motivo") or "").split())
    if not motivo:
        raise LancamentoInvalido({"motivo": "Informe o motivo do estorno."})
    efetiva = _data(dados.get("data_efetiva") or hoje.isoformat(), "data_efetiva")
    if efetiva > hoje:
        raise LancamentoInvalido({"data_efetiva": "A data do estorno não pode ser futura."})
    with _atomico():
        item = Lancamento.objects.select_for_update().get(pk=item.pk)
        _travar_contas(item.conta, item.conta_destino)
        if item.status != Lancamento.REALIZADO:
            raise LancamentoProtegido({"detail": "Este lançamento não está realizado e não pode ser estornado de novo."})
        antes = _foto(item)
        valor = dinheiro(item.valor)
        afeta_origem = bool(item.conta_id and item.data_pagamento and _afeta_saldo(item.data_pagamento, item.conta.data_saldo))
        afeta_destino = bool(
            item.tipo == Lancamento.TRANSFERENCIA and item.conta_destino_id and item.data_pagamento
            and _afeta_saldo(item.data_pagamento, item.conta_destino.data_saldo)
        )
        if not afeta_origem:
            efeito_origem = dinheiro(0)
        elif item.tipo == Lancamento.RECEITA:
            efeito_origem = -valor
        else:
            efeito_origem = valor
        efeito_destino = -valor if afeta_destino else dinheiro(0)
        Estorno.objects.create(
            lancamento=item, motivo=motivo[:2000], data_efetiva=efetiva,
            efeito_origem=efeito_origem, efeito_destino=efeito_destino, usuario_id=usuario_id,
        )
        from django.utils import timezone

        from financeiro.models import Baixa

        agora = timezone.now()
        for baixa in Baixa.objects.select_for_update().filter(lancamento=item, estornada=False):
            baixa.estornada = True
            baixa.motivo_estorno = motivo[:2000]
            baixa.estornado_em = agora
            baixa.usuario_estorno_id = usuario_id
            baixa.save(update_fields=["estornada", "motivo_estorno", "estornado_em", "usuario_estorno_id"])
        item.status = Lancamento.PREVISTO
        item.data_pagamento = None
        item.valor_pago = dinheiro(0)
        item.save(update_fields=["status", "data_pagamento", "valor_pago", "atualizado_em"])
        _auditar(item, "estornada", antes, {**_foto(item), "motivo": motivo, "data_estorno": efetiva.isoformat(), "reabre_obrigacao": True}, usuario_id)
        return item


def estornar_baixa(item: Lancamento, baixa_id: int, dados, hoje: date, usuario_id: int | None) -> Lancamento:
    from financeiro.models import Baixa

    motivo = " ".join(str((dados or {}).get("motivo") or "").split())
    if not motivo:
        raise LancamentoInvalido({"motivo": "Informe o motivo do estorno."})
    with _atomico():
        item = Lancamento.objects.select_for_update().get(pk=item.pk)
        baixa = Baixa.objects.select_for_update().get(pk=baixa_id, lancamento=item)
        if baixa.estornada:
            raise LancamentoProtegido({"detail": "Esta baixa já foi estornada."})
        from django.utils import timezone

        antes = _foto(item)
        baixa.estornada = True
        baixa.motivo_estorno = motivo[:2000]
        baixa.estornado_em = timezone.now()
        baixa.usuario_estorno_id = usuario_id
        baixa.save(update_fields=["estornada", "motivo_estorno", "estornado_em", "usuario_estorno_id"])
        item.valor_pago = max(dinheiro(item.valor_pago) - dinheiro(baixa.valor), dinheiro(0))
        if item.valor_pago < dinheiro(item.valor):
            item.status = Lancamento.PREVISTO
        if item.valor_pago == 0:
            item.data_pagamento = None
        item.save(update_fields=["valor_pago", "status", "data_pagamento", "atualizado_em"])
        efeito = dinheiro(baixa.valor) if item.tipo == Lancamento.DESPESA else -dinheiro(baixa.valor)
        Estorno.objects.create(
            lancamento=item, motivo=motivo[:2000], data_efetiva=baixa.data_efetiva,
            efeito_origem=efeito, efeito_destino=dinheiro(0), usuario_id=usuario_id,
        )
        _auditar(item, "estornada", antes, {**_foto(item), "motivo": motivo, "baixa": baixa.id}, usuario_id)
        return item


def duplicar(item: Lancamento, hoje: date, usuario_id: int | None) -> Lancamento:
    with _atomico():
        novo = Lancamento.objects.create(
            tipo=item.tipo, status=Lancamento.PREVISTO, descricao=item.descricao, valor=item.valor,
            valor_pago=dinheiro(0), data_competencia=item.data_competencia, data_vencimento=item.data_vencimento,
            categoria=item.categoria, subcategoria=item.subcategoria, categoria_nome=item.categoria_nome,
            conta=item.conta, conta_destino=item.conta_destino, forma=item.forma, observacoes=item.observacoes,
            usuario_id=usuario_id, responsavel_usuario_id=item.responsavel_usuario_id, compartilhado=item.compartilhado,
        )
        _auditar(novo, "duplicada", {"origem": item.id}, _foto(novo), usuario_id)
        return novo


def _intervalo(hoje: date, codigo: str, inicio: date | None, fim: date | None):
    """Período da listagem e dos indicadores. O mês atual vai até o fim do mês.

    O painel continua fechando o mês no dia de hoje. Aqui o vencimento futuro
    do mesmo mês precisa aparecer, como uma receita prevista para o dia 31.
    """
    mapa = {"mes_passado": "mes_anterior", "anual": "ano_atual"}
    if codigo == "hoje":
        return hoje, hoje
    if codigo == "todos":
        return date(2000, 1, 1), date(2100, 12, 31)
    if codigo == "proximo_mes":
        inicio_prox = date(hoje.year + 1, 1, 1) if hoje.month == 12 else date(hoje.year, hoje.month + 1, 1)
        return inicio_prox, _fim_mes(inicio_prox)
    if codigo == "mes" and inicio:
        inicio_mes = inicio.replace(day=1)
        return inicio_mes, _fim_mes(inicio_mes)
    if codigo in {"proximos_7", "proximos_15", "proximos_30", "proximos_60", "proximos_90"}:
        dias = int(codigo.split("_")[1])
        return hoje, hoje + timedelta(days=dias - 1)
    if codigo in {"mes_passado", "mes_anterior"}:
        fim_ant = hoje.replace(day=1) - timedelta(days=1)
        return fim_ant.replace(day=1), fim_ant
    ini, fim_p = intervalo_periodo(hoje, mapa.get(codigo, codigo), inicio, fim)
    if codigo == "mes_atual":
        return ini, _fim_mes(hoje)
    if codigo == "trimestre":
        mes_fim = ((hoje.month - 1) // 3) * 3 + 3
        return ini, _fim_mes(date(hoje.year, mes_fim, 1))
    if codigo == "semestre":
        return ini, _fim_mes(date(hoje.year, 6 if hoje.month <= 6 else 12, 1))
    if codigo in {"anual", "ano_atual"}:
        return date(hoje.year, 1, 1), date(hoje.year, 12, 31)
    return ini, fim_p


def _dia_lista(item: Lancamento, tipo_data: str):
    if tipo_data == "competencia":
        return item.data_competencia
    if tipo_data == "vencimento":
        return item.data_vencimento
    if tipo_data == "realizacao":
        return item.data_pagamento if item.status == Lancamento.REALIZADO else None
    if item.status == Lancamento.REALIZADO and item.data_pagamento:
        return item.data_pagamento
    return item.data_vencimento


def _no_periodo(dia: date | None, inicio: date, fim: date) -> bool:
    return bool(dia and inicio <= dia <= fim)


def _transferencia_na_visao(item: Lancamento, contas_ids: set[int] | None) -> bool:
    if contas_ids is None:
        return True
    return item.conta_id in contas_ids or item.conta_destino_id in contas_ids


def indicadores(hoje: date, codigo: str, inicio: date | None, fim: date | None, sem_cartao: bool = False, visao=None) -> dict:
    from financeiro.visao_service import combina, filtrar_contas

    ini, fim_p = _intervalo(hoje, codigo, inicio, fim)
    receitas = despesas = transferencias = dinheiro(0)
    q_receitas = q_despesas = q_transferencias = 0
    prev_receitas = prev_despesas = prev_transferencias = dinheiro(0)
    q_prev_receitas = q_prev_despesas = q_prev_transferencias = 0
    canc_transferencias = dinheiro(0)
    q_canc_transferencias = 0
    contas_ids = None
    if visao:
        contas_ids = {conta.id for conta in filtrar_contas(Conta.objects.exclude(tipo=Conta.CARTAO), visao)}
    for item in Lancamento.objects.prefetch_related("baixas"):
        if visao and item.tipo != Lancamento.TRANSFERENCIA and not combina(visao, item.responsavel_usuario_id, item.compartilhado):
            continue
        if item.tipo == Lancamento.TRANSFERENCIA and not _transferencia_na_visao(item, contas_ids):
            continue
        if item.suspensa:
            continue
        if sem_cartao and item.forma == "cartao_credito":
            continue
        baixas = [baixa for baixa in item.baixas.all() if not baixa.estornada]
        if baixas and item.tipo != Lancamento.TRANSFERENCIA:
            entrou = False
            for baixa in baixas:
                if not _no_periodo(baixa.data_efetiva, ini, fim_p):
                    continue
                entrou = True
                if item.tipo == Lancamento.RECEITA:
                    receitas += dinheiro(baixa.valor)
                else:
                    despesas += dinheiro(baixa.valor)
            if entrou:
                if item.tipo == Lancamento.RECEITA:
                    q_receitas += 1
                else:
                    q_despesas += 1
        elif item.status == Lancamento.REALIZADO and _no_periodo(item.data_pagamento, ini, fim_p):
            valor = dinheiro(item.valor)
            if item.tipo == Lancamento.RECEITA:
                receitas += valor
                q_receitas += 1
            elif item.tipo == Lancamento.DESPESA:
                despesas += valor
                q_despesas += 1
            elif item.tipo == Lancamento.TRANSFERENCIA:
                transferencias += valor
                q_transferencias += 1
        if item.status == Lancamento.PREVISTO and item.tipo != Lancamento.TRANSFERENCIA and _no_periodo(item.data_vencimento, ini, fim_p):
            falta = dinheiro(item.valor) - dinheiro(item.valor_pago)
            if falta <= 0:
                continue
            if item.tipo == Lancamento.RECEITA:
                prev_receitas += falta
                q_prev_receitas += 1
            else:
                prev_despesas += falta
                q_prev_despesas += 1
        if item.tipo == Lancamento.TRANSFERENCIA and item.status == Lancamento.PREVISTO and _no_periodo(item.data_vencimento, ini, fim_p):
            prev_transferencias += dinheiro(item.valor)
            q_prev_transferencias += 1
        if item.tipo == Lancamento.TRANSFERENCIA and item.status == Lancamento.CANCELADO and _no_periodo(item.data_vencimento, ini, fim_p):
            canc_transferencias += dinheiro(item.valor)
            q_canc_transferencias += 1
    return {
        "inicio": ini.isoformat(),
        "fim": fim_p.isoformat(),
        "receitas_realizadas": {"valor": f"{receitas:f}", "quantidade": q_receitas, "base": "Data efetiva de recebimento, no período."},
        "despesas_realizadas": {"valor": f"{despesas:f}", "quantidade": q_despesas, "base": "Data efetiva de pagamento, no período."},
        "resultado": {"valor": f"{(receitas - despesas):f}", "base": "Receitas realizadas menos despesas realizadas."},
        "transferencias_realizadas": {"valor": f"{transferencias:f}", "quantidade": q_transferencias, "base": "Data efetiva da transferência. Fica fora do resultado."},
        "transferencias_programadas": {"valor": f"{prev_transferencias:f}", "quantidade": q_prev_transferencias, "base": "Data prevista da transferência ainda em aberto. Não altera o saldo."},
        "transferencias_canceladas": {"valor": f"{canc_transferencias:f}", "quantidade": q_canc_transferencias, "base": "Data prevista da transferência cancelada, no período."},
        "receitas_previstas": {"valor": f"{prev_receitas:f}", "quantidade": q_prev_receitas, "base": "Vencimento no período, ainda em aberto. Não altera o saldo."},
        "despesas_previstas": {"valor": f"{prev_despesas:f}", "quantidade": q_prev_despesas, "base": "Vencimento no período, ainda em aberto. Não altera o saldo."},
    }


def _rotulo_situacao(item: Lancamento, hoje: date | None = None) -> str:
    from django.utils import timezone

    referencia = hoje or timezone.localdate()
    if item.status == Lancamento.CANCELADO:
        return "Cancelado"
    if item.status == Lancamento.REALIZADO:
        if item.tipo == Lancamento.TRANSFERENCIA:
            return "Transferido"
        return "Recebido" if item.tipo == Lancamento.RECEITA else "Pago"
    pago = dinheiro(item.valor_pago)
    if item.status == Lancamento.PREVISTO and 0 < pago < dinheiro(item.valor):
        return "Parcial"
    if item.data_vencimento and item.data_vencimento < referencia:
        return "Vencido"
    if item.tipo == Lancamento.TRANSFERENCIA:
        return "Programada"
    return "Previsto"


def _obrigacao_pedida(item: Lancamento, hoje: date, pedido: str, ini: date, fim: date) -> bool:
    if not pedido:
        return True
    if item.suspensa or item.status == Lancamento.CANCELADO:
        return False
    falta = dinheiro(item.valor) - dinheiro(item.valor_pago)
    if pedido == "realizado":
        return _realizado_no_periodo(item, ini, fim) > 0
    if item.status != Lancamento.PREVISTO or falta <= 0:
        return False
    if not _no_periodo(item.data_vencimento, ini, fim):
        return False
    pago = dinheiro(item.valor_pago)
    if pedido == "parcial":
        return pago > 0
    if pago > 0:
        return False
    if pedido == "vence_hoje":
        return item.data_vencimento == hoje
    if pedido == "vencido":
        return bool(item.data_vencimento and item.data_vencimento < hoje)
    if pedido == "a_vencer":
        return bool(item.data_vencimento and item.data_vencimento > hoje)
    if pedido == "aberto":
        return True
    return False


def _situacao_pedida(rotulo: str, status: str, pedido: str) -> bool:
    if not pedido:
        return True
    alvo = pedido.casefold()
    atual = rotulo.casefold()
    if alvo in {"realizada", "realizado", "transferido"} and atual == "transferido":
        return True
    if alvo in {"cancelada", "cancelado"} and atual == "cancelado":
        return True
    if alvo in {"programada", "programado"} and atual == "programada":
        return True
    return atual == alvo or status == alvo


def _busca_aceita(item: Lancamento, busca: str) -> bool:
    if not busca:
        return True
    if busca in item.descricao.casefold():
        return True
    numero = busca.lstrip("#").removeprefix("nº").removeprefix("n°").strip()
    return numero.isdigit() and int(numero) == item.id


def _linha(item: Lancamento, hoje: date | None = None) -> dict:
    return {
        "id": item.id,
        "numero": item.id,
        "tipo": item.tipo,
        "tipo_rotulo": dict(Lancamento.TIPOS).get(item.tipo, item.tipo),
        "status": item.status,
        "situacao": _rotulo_situacao(item, hoje),
        "descricao": item.descricao,
        "valor": f"{dinheiro(item.valor):f}",
        "valor_pago": f"{dinheiro(item.valor_pago):f}",
        "data_competencia": item.data_competencia.isoformat(),
        "competencia": f"{item.data_competencia.month:02d}/{item.data_competencia.year}",
        "restante": f"{(dinheiro(item.valor) - dinheiro(item.valor_pago)):f}",
        "serie_id": item.serie_id,
        "ocorrencia": item.ocorrencia,
        "parcelas": item.parcelas,
        "suspensa": item.suspensa,
        "data_vencimento": item.data_vencimento.isoformat(),
        "data_pagamento": item.data_pagamento.isoformat() if item.data_pagamento else "",
        "categoria_id": item.categoria_id,
        "categoria": item.categoria.nome if item.categoria_id else "",
        "categoria_icone": item.categoria.icone if item.categoria_id else "",
        "categoria_cor": item.categoria.cor if item.categoria_id else "",
        "subcategoria_id": item.subcategoria_id,
        "subcategoria": item.subcategoria.nome if item.subcategoria_id else "",
        "conta_id": item.conta_id,
        "conta": item.conta.nome if item.conta_id else ("Cartão de crédito" if item.forma == "cartao_credito" else ""),
        "instituicao": item.conta.instituicao if item.conta_id else "",
        "instituicao_codigo": item.conta.instituicao_codigo if item.conta_id else "",
        "conta_destino_id": item.conta_destino_id,
        "conta_destino": item.conta_destino.nome if item.conta_destino_id else "",
        "instituicao_destino": item.conta_destino.instituicao if item.conta_destino_id else "",
        "instituicao_destino_codigo": item.conta_destino.instituicao_codigo if item.conta_destino_id else "",
        "responsavel_origem": rotulo_responsavel(
            item.conta.responsavel_usuario_id, item.conta.compartilhada,
        ) if item.conta_id else "",
        "responsavel_destino": rotulo_responsavel(
            item.conta_destino.responsavel_usuario_id, item.conta_destino.compartilhada,
        ) if item.conta_destino_id else "",
        "forma": item.forma,
        "forma_rotulo": FORMAS.get(item.forma, ""),
        "observacoes": item.observacoes,
        "responsavel_usuario_id": item.responsavel_usuario_id,
        "compartilhado": item.compartilhado,
        "responsavel": rotulo_responsavel(item.responsavel_usuario_id, item.compartilhado),
        "conta_a_definir": item.tipo != Lancamento.TRANSFERENCIA and not item.conta_id and item.forma != "cartao_credito",
        "altera_saldo": _altera(item.conta, item.status, item.data_pagamento),
        "criado_em": item.criado_em.isoformat() if item.criado_em else "",
    }


def _nomes(ids: set[int]) -> dict[int, str]:
    from django.contrib.auth.models import User

    if not ids:
        return {}
    return {usuario.id: usuario.get_full_name() or usuario.username for usuario in User.objects.filter(id__in=ids)}


def _eventos(auditorias, estornos, nomes) -> list[dict]:
    restantes = list(estornos)
    eventos = []
    for reg in sorted(auditorias, key=lambda registro: (registro.criado_em, registro.id)):
        depois = reg.depois if isinstance(reg.depois, dict) else {}
        antes = reg.antes if isinstance(reg.antes, dict) else {}
        efeito_origem = ""
        efeito_destino = ""
        if reg.acao == "estornada":
            for indice, estorno in enumerate(restantes):
                if estorno.motivo == str(depois.get("motivo") or ""):
                    efeito_origem = f"{dinheiro(estorno.efeito_origem):f}"
                    efeito_destino = f"{dinheiro(estorno.efeito_destino):f}"
                    restantes.pop(indice)
                    break
        eventos.append({
            "acao": reg.acao,
            "quando": reg.criado_em.isoformat() if reg.criado_em else "",
            "usuario": "Sistema" if not reg.usuario_id else nomes.get(reg.usuario_id, ""),
            "motivo": str(depois.get("motivo") or ""),
            "origem": antes.get("origem") or depois.get("origem") or None,
            "efeito_origem": efeito_origem,
            "efeito_destino": efeito_destino,
        })
    return eventos


def _baixas(item: Lancamento, nomes: dict[int, str]) -> list[dict]:
    linhas = []
    for baixa in item.baixas.select_related("conta").prefetch_related("comprovantes"):
        linhas.append({
            "id": baixa.id,
            "valor": f"{dinheiro(baixa.valor):f}",
            "data_efetiva": baixa.data_efetiva.isoformat(),
            "conta": baixa.conta.nome,
            "conta_id": baixa.conta_id,
            "forma": baixa.forma,
            "usuario": "Sistema" if not baixa.usuario_id else nomes.get(baixa.usuario_id, ""),
            "estornada": baixa.estornada,
            "situacao": "Estornada" if baixa.estornada else "Ativa",
            "comprovantes": [
                {"id": anexo.id, "nome": anexo.nome, "tipo": anexo.tipo, "tamanho": anexo.tamanho}
                for anexo in baixa.comprovantes.all()
            ],
            "estorno": {
                "motivo": baixa.motivo_estorno,
                "quando": baixa.estornado_em.isoformat() if baixa.estornado_em else "",
                "usuario": nomes.get(baixa.usuario_estorno_id, ""),
            } if baixa.estornada else None,
        })
    return linhas


def detalhar(item: Lancamento) -> dict:
    linha = _linha(item)
    auditorias = list(item.auditorias.all())
    estornos = list(item.estornos.all())
    baixas = list(item.baixas.all())
    nomes = _nomes({
        item.usuario_id,
        *(reg.usuario_id for reg in auditorias),
        *(reg.usuario_id for reg in estornos),
        *(baixa.usuario_id for baixa in baixas),
        *(baixa.usuario_estorno_id for baixa in baixas),
    } - {None})
    origem = _saldo_da(item.conta) if item.conta_id else dinheiro(0)
    destino = _saldo_da(item.conta_destino) if item.conta_destino_id else dinheiro(0)
    linha.update({
        "usuario": "Sistema" if not item.usuario_id else nomes.get(item.usuario_id, ""),
        "versao": item.atualizado_em.isoformat() if item.atualizado_em else "",
        "comprovantes": [
            {"id": anexo.id, "nome": anexo.nome, "tipo": anexo.tipo, "tamanho": anexo.tamanho}
            for anexo in item.comprovantes.filter(baixa__isnull=True)
        ],
        "historico": _eventos(auditorias, estornos, nomes),
        "estornos": [
            {
                "motivo": reg.motivo,
                "data_efetiva": reg.data_efetiva.isoformat(),
                "quando": reg.criado_em.isoformat(),
                "usuario": "Sistema" if not reg.usuario_id else nomes.get(reg.usuario_id, ""),
                "efeito_origem": f"{dinheiro(reg.efeito_origem):f}",
                "efeito_destino": f"{dinheiro(reg.efeito_destino):f}",
                "reabre_obrigacao": True,
            }
            for reg in estornos
        ],
        "baixas": _baixas(item, nomes),
        "saldo_origem": f"{origem:f}",
        "saldo_destino": f"{destino:f}",
        "mensagem_saldo": _mensagem_saldo(item.tipo, item.status, linha["altera_saldo"], False),
    })
    return linha


def _realizado_no_periodo(item: Lancamento, ini: date, fim_p: date):
    """Soma o que foi pago no período. Baixa e pagamento integral não entram duas vezes."""
    baixas = list(item.baixas.all())
    if baixas:
        total = dinheiro(0)
        for baixa in baixas:
            if not baixa.estornada and _no_periodo(baixa.data_efetiva, ini, fim_p):
                total += dinheiro(baixa.valor)
        return total
    pago = dinheiro(item.valor_pago)
    if pago > 0 and _no_periodo(item.data_pagamento, ini, fim_p):
        return pago
    return dinheiro(0)


def resumo_obrigacoes(
    hoje: date,
    tipo: str,
    sem_cartao: bool = False,
    codigo: str = "mes_atual",
    inicio: date | None = None,
    fim: date | None = None,
    visao=None,
) -> dict:
    from financeiro.visao_service import combina

    ini, fim_p = _intervalo(hoje, codigo, inicio, fim)
    a_vencer = vence_hoje = vencido = parcial = realizado = dinheiro(0)
    for item in Lancamento.objects.filter(tipo=tipo).prefetch_related("baixas"):
        if visao and not combina(visao, item.responsavel_usuario_id, item.compartilhado):
            continue
        if item.suspensa or item.status == Lancamento.CANCELADO:
            continue
        if sem_cartao and item.forma == "cartao_credito":
            continue
        falta = dinheiro(item.valor) - dinheiro(item.valor_pago)
        if item.status == Lancamento.PREVISTO and falta > 0 and _no_periodo(item.data_vencimento, ini, fim_p):
            if dinheiro(item.valor_pago) > 0:
                parcial += falta
            elif item.data_vencimento == hoje:
                vence_hoje += falta
            elif item.data_vencimento < hoje:
                vencido += falta
            else:
                a_vencer += falta
        realizado += _realizado_no_periodo(item, ini, fim_p)
    total_aberto = a_vencer + vence_hoje + vencido + parcial
    return {
        "a_vencer": f"{a_vencer:f}",
        "vence_hoje": f"{vence_hoje:f}",
        "vencido": f"{vencido:f}",
        "parcial": f"{parcial:f}",
        "total_aberto": f"{total_aberto:f}",
        "realizado_periodo": f"{realizado:f}",
        "base_aberto": "Saldo em aberto com vencimento no período selecionado.",
        "base_realizado": "Pagamentos integrais e parciais com data efetiva no período selecionado, sem estornos.",
        "base_vencimento": "Obrigações em aberto usam a data de vencimento.",
        "base_efetiva": "Pagamentos e recebimentos realizados usam a data efetiva.",
    }


def listar(hoje: date, params, visao=None) -> dict:
    codigo = str(params.get("periodo") or "mes_atual")
    inicio = None
    fim = None
    if params.get("inicio"):
        inicio = _data(params.get("inicio"), "inicio")
    if params.get("fim"):
        fim = _data(params.get("fim"), "fim")
    ini, fim_p = _intervalo(hoje, codigo, inicio, fim)
    from financeiro.serie_service import garantir

    garantir(hoje, fim_p)
    tipo_data = str(params.get("tipo_data") or "movimento")
    busca = " ".join(str(params.get("busca") or "").split()).casefold()
    tipo = str(params.get("tipo") or "")
    conta_id = str(params.get("conta_id") or "")
    conta_origem_id = str(params.get("conta_origem_id") or "")
    conta_destino_id = str(params.get("conta_destino_id") or "")
    categoria_id = str(params.get("categoria_id") or "")
    sub_id = str(params.get("subcategoria_id") or "")
    situacao = str(params.get("situacao") or "")
    obrigacao = str(params.get("obrigacao") or "").strip()
    origem = str(params.get("origem") or "")
    sem_cartao = str(params.get("sem_cartao") or "").lower() in {"1", "true", "sim", "on"}
    exibir_cancelados = str(params.get("exibir_cancelados") or "").lower() in {"1", "true", "sim", "on"}
    from financeiro.models import Conta
    from financeiro.visao_service import filtrar_contas, filtrar_lancamentos

    consulta = Lancamento.objects.select_related("categoria", "subcategoria", "conta", "conta_destino")
    contas_visao = filtrar_contas(Conta.objects.exclude(tipo=Conta.CARTAO), visao)
    consulta = filtrar_lancamentos(consulta, visao, {conta.id for conta in contas_visao})
    linhas = []
    for item in consulta:
        if sem_cartao and item.forma == "cartao_credito":
            continue
        if obrigacao in {"a_vencer", "vence_hoje", "vencido", "parcial", "aberto"}:
            if not _obrigacao_pedida(item, hoje, obrigacao, ini, fim_p):
                continue
        elif obrigacao == "realizado":
            if not _obrigacao_pedida(item, hoje, obrigacao, ini, fim_p):
                continue
        elif not _no_periodo(_dia_lista(item, tipo_data), ini, fim_p):
            continue
        if item.suspensa:
            continue
        if item.status == Lancamento.CANCELADO and not exibir_cancelados and situacao.casefold() not in {"cancelado", "cancelada"}:
            continue
        if origem == "unico" and item.serie_id:
            continue
        if origem == "recorrente" and (not item.serie_id or item.parcelas):
            continue
        if origem == "parcelado" and not item.parcelas:
            continue
        if not _busca_aceita(item, busca):
            continue
        if tipo and item.tipo != tipo:
            continue
        if conta_id and str(item.conta_id) != conta_id and str(item.conta_destino_id) != conta_id:
            continue
        if conta_origem_id and str(item.conta_id) != conta_origem_id:
            continue
        if conta_destino_id and str(item.conta_destino_id) != conta_destino_id:
            continue
        if categoria_id and str(item.categoria_id) != categoria_id:
            continue
        if sub_id and str(item.subcategoria_id) != sub_id:
            continue
        if not _situacao_pedida(_rotulo_situacao(item, hoje), item.status, situacao):
            continue
        linhas.append(_linha(item, hoje))
    contas = [
        {
            "id": conta.id,
            "nome": conta.nome,
            "instituicao": conta.instituicao,
            "instituicao_codigo": conta.instituicao_codigo,
            "tipo": conta.tipo,
            "saldo_atual": f"{_saldo_da(conta):f}",
            "data_saldo": conta.data_saldo.isoformat() if conta.data_saldo else "",
        }
        for conta in contas_visao if conta.ativa
    ]
    categorias = []
    for categoria in Categoria.objects.filter(pai__isnull=True, ativa=True).prefetch_related("subcategorias"):
        categorias.append({
            "id": categoria.id,
            "nome": categoria.nome,
            "tipo": categoria.tipo,
            "cor": categoria.cor,
            "icone": categoria.icone,
            "subcategorias": [
                {"id": sub.id, "nome": sub.nome, "icone": sub.icone}
                for sub in categoria.subcategorias.all() if sub.ativa
            ],
        })
    return {
        "periodo": {"codigo": codigo, "inicio": ini.isoformat(), "fim": fim_p.isoformat()},
        "indicadores": indicadores(hoje, codigo, inicio, fim, sem_cartao, visao),
        "obrigacoes": resumo_obrigacoes(hoje, tipo, sem_cartao, codigo, inicio, fim, visao) if tipo in {Lancamento.RECEITA, Lancamento.DESPESA} else None,
        "lancamentos": linhas,
        "contas": contas,
        "categorias": categorias,
    }


def previsao(dados, hoje: date) -> dict:
    limpo = _montar(dados, hoje)
    altera = _altera(limpo["conta"], limpo["status"], limpo["data_pagamento"])
    saldo = _saldo_da(limpo["conta"])
    depois = saldo
    if altera and limpo["tipo"] == Lancamento.RECEITA:
        depois = saldo + limpo["valor"]
    elif altera and limpo["tipo"] in {Lancamento.DESPESA, Lancamento.TRANSFERENCIA}:
        depois = saldo - limpo["valor"]
    destino = None
    destino_depois = None
    if limpo["conta_destino"] is not None:
        destino = _saldo_da(limpo["conta_destino"])
        destino_depois = destino + limpo["valor"] if _altera(limpo["conta_destino"], limpo["status"], limpo["data_pagamento"]) else destino
    negativa = bool(depois < 0 and limpo["tipo"] in {Lancamento.DESPESA, Lancamento.TRANSFERENCIA} and altera)
    return {
        "altera_saldo": altera,
        "saldo_atual": f"{saldo:f}",
        "saldo_previsto": f"{depois:f}",
        "saldo_destino_atual": f"{destino:f}" if destino is not None else "",
        "saldo_destino_previsto": f"{destino_depois:f}" if destino_depois is not None else "",
        "fica_negativo": negativa,
        "mensagem_saldo": _mensagem_saldo(limpo["tipo"], limpo["status"], altera, negativa),
    }
