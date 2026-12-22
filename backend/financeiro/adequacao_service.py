"""Adequação de responsável. Não altera valor, saldo, data, status nem vínculo financeiro."""
from __future__ import annotations

from financeiro.models import AuditoriaAcesso, Cartao, CompraCartao, Conta, Lancamento, Serie
from financeiro.visao_service import VisaoNegada, exigir_atribuicao, ler_responsavel, rotulo_responsavel


def _sem_responsavel(usuario_id, compartilhado) -> bool:
    return not compartilhado and not usuario_id


def listar() -> dict:
    contas = [
        {
            "id": item.id,
            "tipo": "conta",
            "nome": item.nome,
            "responsavel": rotulo_responsavel(item.responsavel_usuario_id, item.compartilhada),
        }
        for item in Conta.objects.exclude(tipo=Conta.CARTAO)
        if _sem_responsavel(item.responsavel_usuario_id, item.compartilhada)
    ]
    cartoes = [
        {
            "id": item.id,
            "tipo": "cartao",
            "nome": item.nome,
            "responsavel": rotulo_responsavel(item.responsavel_usuario_id, item.compartilhado),
        }
        for item in Cartao.objects.all()
        if _sem_responsavel(item.responsavel_usuario_id, item.compartilhado)
    ]
    lancamentos = [
        {
            "id": item.id,
            "tipo": "lancamento",
            "nome": item.descricao,
            "responsavel": rotulo_responsavel(item.responsavel_usuario_id, item.compartilhado),
        }
        for item in Lancamento.objects.all()
        if _sem_responsavel(item.responsavel_usuario_id, item.compartilhado)
    ]
    series = [
        {
            "id": item.id,
            "tipo": "serie",
            "nome": item.descricao,
            "responsavel": rotulo_responsavel(item.responsavel_usuario_id, item.compartilhado),
        }
        for item in Serie.objects.all()
        if _sem_responsavel(item.responsavel_usuario_id, item.compartilhado)
    ]
    compras = [
        {
            "id": item.id,
            "tipo": "compra",
            "nome": item.descricao,
            "responsavel": rotulo_responsavel(item.responsavel_usuario_id, item.compartilhado),
        }
        for item in CompraCartao.objects.all()
        if _sem_responsavel(item.responsavel_usuario_id, item.compartilhado)
    ]
    return {
        "contas": contas,
        "cartoes": cartoes,
        "lancamentos": lancamentos,
        "series": series,
        "compras": compras,
        "total": len(contas) + len(cartoes) + len(lancamentos) + len(series) + len(compras),
    }


def _alvos(dados) -> list[tuple[str, int]]:
    saida = []
    for tipo, chave in (
        ("conta", "contas"),
        ("cartao", "cartoes"),
        ("lancamento", "lancamentos"),
        ("serie", "series"),
        ("compra", "compras"),
    ):
        for bruto in dados.get(chave) or []:
            try:
                saida.append((tipo, int(bruto)))
            except (TypeError, ValueError) as exc:
                raise VisaoNegada({chave: "Informe identificadores válidos."}, 400) from exc
    if dados.get("tipo") and dados.get("id"):
        saida.append((str(dados.get("tipo")), int(dados.get("id"))))
    if not saida:
        raise VisaoNegada({"detail": "Selecione ao menos um registro sem responsável."}, 400)
    return saida


def _buscar(tipo: str, pk: int):
    modelos = {
        "conta": Conta,
        "cartao": Cartao,
        "lancamento": Lancamento,
        "serie": Serie,
        "compra": CompraCartao,
    }
    modelo = modelos.get(tipo)
    if modelo is None:
        raise VisaoNegada({"tipo": "Tipo de registro inválido."}, 400)
    item = modelo.objects.filter(pk=pk).first()
    if item is None:
        raise VisaoNegada({"detail": "Registro não encontrado."}, 404)
    compartilhado = bool(getattr(item, "compartilhada", False) or getattr(item, "compartilhado", False))
    if not _sem_responsavel(item.responsavel_usuario_id, compartilhado):
        raise VisaoNegada({"detail": "Este registro já tem responsável."}, 409)
    return item


def aplicar(user, loja, dados, confirmar: bool) -> dict:
    responsavel_id, compartilhado = ler_responsavel(dados, user.id)
    exigir_atribuicao(user, loja, responsavel_id, compartilhado)
    previa = []
    for tipo, pk in _alvos(dados):
        item = _buscar(tipo, pk)
        previa.append({
            "tipo": tipo,
            "id": item.id,
            "nome": getattr(item, "nome", None) or getattr(item, "descricao", ""),
            "responsavel": rotulo_responsavel(responsavel_id, compartilhado),
        })
    if not confirmar:
        return {"exige_confirmacao": True, "itens": previa, "total": len(previa)}
    for linha in previa:
        item = _buscar(linha["tipo"], linha["id"])
        if linha["tipo"] == "conta":
            item.responsavel_usuario_id = responsavel_id
            item.compartilhada = compartilhado
            item.save(update_fields=["responsavel_usuario_id", "compartilhada"])
        else:
            item.responsavel_usuario_id = responsavel_id
            item.compartilhado = compartilhado
            item.save(update_fields=["responsavel_usuario_id", "compartilhado"])
        AuditoriaAcesso.objects.create(
            usuario_id=user.id,
            acao="adequacao_responsavel",
            antes={"tipo": linha["tipo"], "id": linha["id"], "responsavel": "Sem responsável"},
            depois={"tipo": linha["tipo"], "id": linha["id"], "responsavel": linha["responsavel"]},
        )
    return {"aplicados": previa, "total": len(previa), "restantes": listar()["total"]}


def historico() -> dict:
    itens = [
        {
            "id": item.id,
            "acao": item.acao,
            "antes": item.antes,
            "depois": item.depois,
            "usuario_id": item.usuario_id,
            "criado_em": item.criado_em.isoformat() if item.criado_em else "",
        }
        for item in AuditoriaAcesso.objects.filter(acao="adequacao_responsavel")
    ]
    return {"itens": itens, "total": len(itens)}
