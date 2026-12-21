"""Categorias e subcategorias. Não movimentam dinheiro e não passam de dois níveis."""
from __future__ import annotations

from django.db import transaction
from django.db.models import Q

from .models import AuditoriaCategoria, Categoria, Lancamento
from .sugestoes import CORES_VALIDAS, ICONES_VALIDOS, frase_categorias, itens_catalogo, perfil_valido


class CategoriaInvalida(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


class CategoriaProtegida(Exception):
    def __init__(self, mensagem: str):
        self.mensagem = mensagem


def nome_limpo(valor) -> tuple[str, str]:
    texto = " ".join(str(valor or "").split())
    return texto, texto.casefold()


def _foto(categoria: Categoria) -> dict:
    return {
        "nome": categoria.nome,
        "tipo": categoria.tipo,
        "cor": categoria.cor,
        "icone": categoria.icone,
        "descricao": categoria.descricao,
        "ativa": categoria.ativa,
        "pai_id": categoria.pai_id,
    }


def _auditar(categoria: Categoria | None, nome: str, acao: str, antes: dict, depois: dict, usuario_id: int | None):
    AuditoriaCategoria.objects.create(
        categoria=categoria,
        categoria_nome=nome[:80],
        acao=acao,
        antes=antes,
        depois=depois,
        usuario_id=usuario_id,
    )


def _lancamentos(categoria: Categoria):
    ids = [categoria.id]
    if categoria.pai_id is None:
        ids.extend(categoria.subcategorias.values_list("id", flat=True))
    return Lancamento.objects.filter(Q(categoria_id__in=ids) | Q(subcategoria_id__in=ids))


def _tem_lancamento(categoria: Categoria) -> bool:
    return _lancamentos(categoria).exists()


def _duplicada(nome_chave: str, tipo: str, pai: Categoria | None, ignorar: int | None = None) -> bool:
    consulta = Categoria.objects.filter(chave=nome_chave)
    if pai is None:
        consulta = consulta.filter(pai__isnull=True, tipo=tipo)
    else:
        consulta = consulta.filter(pai=pai)
    if ignorar:
        consulta = consulta.exclude(pk=ignorar)
    return consulta.exists()


def _apresentar_sub(sub: Categoria, bloqueada: bool) -> dict:
    return {
        "id": sub.id,
        "nome": sub.nome,
        "tipo": sub.tipo,
        "tipo_rotulo": sub.get_tipo_display(),
        "cor": sub.cor,
        "icone": sub.icone,
        "descricao": sub.descricao,
        "ativa": sub.ativa,
        "pai_id": sub.pai_id,
        "pode_excluir": not bloqueada,
        "motivo_bloqueio": "Esta subcategoria tem lançamentos." if bloqueada else "",
    }


def apresentar(categoria: Categoria) -> dict:
    filhas = list(categoria.subcategorias.all()) if categoria.pai_id is None else []
    bloqueios = {
        filha.id: Lancamento.objects.filter(Q(categoria_id=filha.id) | Q(subcategoria_id=filha.id)).exists()
        for filha in filhas
    }
    tem_filhas = bool(filhas)
    tem_movimento = _tem_lancamento(categoria) if categoria.pai_id is None else any(bloqueios.values()) or Lancamento.objects.filter(
        Q(categoria_id=categoria.id) | Q(subcategoria_id=categoria.id)
    ).exists()
    if categoria.pai_id is None and tem_filhas:
        motivo = "Esta categoria tem subcategorias."
        pode = False
    elif tem_movimento:
        motivo = "Esta categoria tem lançamentos."
        pode = False
    else:
        motivo = ""
        pode = True
    return {
        "id": categoria.id,
        "nome": categoria.nome,
        "tipo": categoria.tipo,
        "tipo_rotulo": categoria.get_tipo_display(),
        "cor": categoria.cor,
        "icone": categoria.icone,
        "descricao": categoria.descricao,
        "ativa": categoria.ativa,
        "pai_id": categoria.pai_id,
        "pode_excluir": pode,
        "pode_mudar_tipo": categoria.pai_id is None and not tem_movimento,
        "motivo_bloqueio": motivo,
        "subcategorias": [_apresentar_sub(filha, bloqueios[filha.id]) for filha in filhas],
    }


def listar() -> dict:
    principais = list(Categoria.objects.filter(pai__isnull=True).prefetch_related("subcategorias"))
    return {
        "total": len(principais),
        "receitas": sum(1 for item in principais if item.tipo == Categoria.RECEITA and item.ativa),
        "despesas": sum(1 for item in principais if item.tipo == Categoria.DESPESA and item.ativa),
        "inativas": sum(1 for item in principais if not item.ativa),
        "categorias": [apresentar(item) for item in principais],
    }


def _ler_comum(dados: dict, atual: Categoria | None = None) -> dict:
    nome, chave = nome_limpo(dados.get("nome"))
    if not nome:
        raise CategoriaInvalida({"nome": "Informe o nome."})
    if len(nome) > 80:
        raise CategoriaInvalida({"nome": "Use no máximo 80 caracteres."})
    icone = str(dados.get("icone") or (atual.icone if atual else "doc"))
    if icone not in ICONES_VALIDOS:
        raise CategoriaInvalida({"icone": "Escolha um dos ícones disponíveis."})
    descricao = str(dados.get("descricao") if "descricao" in dados else (atual.descricao if atual else "")).strip()
    if len(descricao) > 500:
        raise CategoriaInvalida({"descricao": "Use no máximo 500 caracteres."})
    return {"nome": nome, "chave": chave, "icone": icone, "descricao": descricao}


def criar(dados: dict, usuario_id: int | None) -> Categoria:
    pai = None
    pai_id = dados.get("pai_id")
    if pai_id:
        pai = Categoria.objects.filter(pk=pai_id, pai__isnull=True).first()
        if pai is None:
            raise CategoriaInvalida({"pai_id": "A subcategoria precisa de uma categoria principal."})
    comum = _ler_comum(dados)
    if pai is None:
        tipo = dados.get("tipo")
        if tipo not in (Categoria.RECEITA, Categoria.DESPESA):
            raise CategoriaInvalida({"tipo": "Escolha receita ou despesa."})
        cor = str(dados.get("cor") or "#0B1F3A")
        if cor not in CORES_VALIDAS:
            raise CategoriaInvalida({"cor": "Escolha uma das cores disponíveis."})
    else:
        tipo = pai.tipo
        cor = pai.cor
    if _duplicada(comum["chave"], tipo, pai):
        mensagem = "Já existe uma subcategoria com este nome nesta categoria." if pai else "Já existe uma categoria com este nome e este tipo."
        raise CategoriaInvalida({"nome": mensagem})
    ativa = bool(dados.get("ativa", True))
    with transaction.atomic():
        categoria = Categoria.objects.create(
            nome=comum["nome"], chave=comum["chave"], tipo=tipo, cor=cor, icone=comum["icone"],
            descricao=comum["descricao"], ativa=ativa, pai=pai,
        )
        _auditar(categoria, categoria.nome, "criada", {}, _foto(categoria), usuario_id)
    return categoria


def atualizar(categoria: Categoria, dados: dict, usuario_id: int | None) -> Categoria:
    antes = _foto(categoria)
    comum = _ler_comum(dados, categoria)
    pai = categoria.pai
    if pai is not None and "tipo" in dados and dados.get("tipo") not in ("", None, pai.tipo):
        raise CategoriaInvalida({"tipo": "A subcategoria acompanha o tipo da categoria principal."})
    tipo = categoria.tipo
    cor = categoria.cor
    if pai is None:
        if "tipo" in dados and dados.get("tipo") not in (Categoria.RECEITA, Categoria.DESPESA):
            raise CategoriaInvalida({"tipo": "Escolha receita ou despesa."})
        tipo = dados.get("tipo") or categoria.tipo
        if "cor" in dados:
            cor = str(dados.get("cor") or "")
            if cor not in CORES_VALIDAS:
                raise CategoriaInvalida({"cor": "Escolha uma das cores disponíveis."})
    if _duplicada(comum["chave"], tipo, pai, categoria.id):
        mensagem = "Já existe uma subcategoria com este nome nesta categoria." if pai else "Já existe uma categoria com este nome e este tipo."
        raise CategoriaInvalida({"nome": mensagem})
    muda_tipo = pai is None and tipo != categoria.tipo
    if muda_tipo and _tem_lancamento(categoria):
        raise CategoriaProtegida(
            "Não é possível alterar o tipo porque já existe lançamento nesta categoria ou em uma subcategoria."
        )
    with transaction.atomic():
        categoria.nome = comum["nome"]
        categoria.chave = comum["chave"]
        categoria.icone = comum["icone"]
        categoria.descricao = comum["descricao"]
        categoria.tipo = tipo
        categoria.cor = cor
        if "ativa" in dados:
            categoria.ativa = bool(dados.get("ativa"))
        categoria.save()
        if pai is None and (muda_tipo or cor != antes["cor"]):
            for filha in categoria.subcategorias.all():
                filha.tipo = categoria.tipo
                filha.cor = categoria.cor
                filha.save()
        acao = "alterada"
        if antes["ativa"] and not categoria.ativa:
            acao = "inativada"
        elif not antes["ativa"] and categoria.ativa:
            acao = "reativada"
        _auditar(categoria, categoria.nome, acao, antes, _foto(categoria), usuario_id)
    return categoria


def situacao(categoria: Categoria, ativa: bool, usuario_id: int | None) -> Categoria:
    if categoria.ativa == ativa:
        return categoria
    antes = _foto(categoria)
    categoria.ativa = ativa
    categoria.save()
    _auditar(categoria, categoria.nome, "reativada" if ativa else "inativada", antes, _foto(categoria), usuario_id)
    return categoria


def excluir(categoria: Categoria, usuario_id: int | None):
    if categoria.pai_id is None and categoria.subcategorias.exists():
        raise CategoriaProtegida("Esta categoria tem subcategorias. Exclua ou mova as subcategorias antes.")
    if _tem_lancamento(categoria):
        raise CategoriaProtegida("Esta categoria tem lançamentos. Inative para preservar o histórico.")
    nome = categoria.nome
    antes = _foto(categoria)
    with transaction.atomic():
        _auditar(None, nome, "excluida", antes, {}, usuario_id)
        categoria.delete()


def sugestoes(perfil: str) -> dict:
    perfil = perfil_valido(perfil)
    principais = {
        (item.chave, item.tipo): item
        for item in Categoria.objects.filter(pai__isnull=True).prefetch_related("subcategorias")
    }
    grupos = []
    for item in itens_catalogo(perfil):
        existente = principais.get((item["nome"].casefold(), item["tipo"]))
        # Match by normalized catalog name, not by the suggestion key.
        chaves_filhas: set[str] = set()
        nomes_filhas: set[str] = set()
        if existente:
            for filha in existente.subcategorias.all():
                chaves_filhas.add(filha.chave)
                nomes_filhas.add(filha.nome.casefold())
        grupos.append({
            "chave": item["chave"],
            "nome": item["nome"],
            "tipo": item["tipo"],
            "cor": item["cor"],
            "icone": item["icone"],
            "existente": existente is not None,
            "categoria_id": existente.id if existente else None,
            "subcategorias": [
                {
                    "chave": sub["chave"],
                    "nome": sub["nome"],
                    "existente": sub["chave"] in chaves_filhas or sub["nome"].casefold() in nomes_filhas or sub["nome"].casefold() in chaves_filhas,
                }
                for sub in item["subcategorias"]
            ],
        })
    return {"perfil": perfil, "frase": frase_categorias(perfil), "categorias": grupos}


def _selecionados(perfil: str, selecao) -> list[tuple[dict, list[dict]]]:
    if not isinstance(selecao, list) or not selecao:
        raise CategoriaInvalida({"selecao": "Selecione ao menos uma categoria ou subcategoria."})
    indice = {item["chave"]: item for item in itens_catalogo(perfil)}
    escolhidos = []
    for entrada in selecao:
        if not isinstance(entrada, dict):
            raise CategoriaInvalida({"selecao": "A seleção enviada é inválida."})
        item = indice.get(str(entrada.get("chave") or ""))
        if item is None:
            raise CategoriaInvalida({"selecao": "Uma das categorias sugeridas não pertence a este perfil."})
        pedidas = entrada.get("subcategorias") or []
        if not isinstance(pedidas, list):
            raise CategoriaInvalida({"selecao": "A seleção de subcategorias é inválida."})
        subs = {sub["chave"]: sub for sub in item["subcategorias"]}
        marcadas = []
        for chave in pedidas:
            sub = subs.get(str(chave))
            if sub is None:
                raise CategoriaInvalida({"selecao": "Uma das subcategorias não pertence à categoria selecionada."})
            marcadas.append(sub)
        escolhidos.append((item, marcadas))
    return escolhidos


def prever_importacao(perfil: str, selecao) -> dict:
    perfil = perfil_valido(perfil)
    estado = {item["chave"]: item for item in sugestoes(perfil)["categorias"]}
    categorias_novas = []
    subcategorias_novas = []
    preservadas = []
    for item, subs in _selecionados(perfil, selecao):
        atual = estado[item["chave"]]
        if atual["existente"]:
            preservadas.append({"nome": item["nome"], "motivo": "Já cadastrada. Cor, ícone e situação permanecem."})
        else:
            categorias_novas.append(item["nome"])
        existentes = {sub["chave"] for sub in atual["subcategorias"] if sub["existente"]}
        for sub in subs:
            if sub["chave"] in existentes:
                preservadas.append({"nome": f"{item['nome']} · {sub['nome']}", "motivo": "Subcategoria já cadastrada."})
            else:
                subcategorias_novas.append({"categoria": item["nome"], "nome": sub["nome"]})
    return {
        "perfil": perfil,
        "categorias_novas": categorias_novas,
        "subcategorias_novas": subcategorias_novas,
        "preservadas": preservadas,
        "total_novos": len(categorias_novas) + len(subcategorias_novas),
    }


def importar(perfil: str, selecao, usuario_id: int | None, confirmar: bool) -> dict:
    resumo = prever_importacao(perfil, selecao)
    resumo["confirmada"] = bool(confirmar)
    if not confirmar or resumo["total_novos"] == 0:
        return resumo
    perfil = perfil_valido(perfil)
    with transaction.atomic():
        for item, subs in _selecionados(perfil, selecao):
            chave_nome = item["nome"].casefold()
            pai = Categoria.objects.filter(pai__isnull=True, tipo=item["tipo"], chave=chave_nome).first()
            if pai is None:
                pai = Categoria.objects.create(
                    nome=item["nome"], chave=chave_nome, tipo=item["tipo"], cor=item["cor"],
                    icone=item["icone"], descricao=item.get("descricao") or "", ativa=True,
                )
                _auditar(pai, pai.nome, "criada", {}, {**_foto(pai), "origem": "importacao"}, usuario_id)
            for sub in subs:
                chave_sub = sub["nome"].casefold()
                if Categoria.objects.filter(pai=pai, chave=chave_sub).exists():
                    continue
                filha = Categoria.objects.create(
                    nome=sub["nome"], chave=chave_sub, tipo=pai.tipo, cor=pai.cor,
                    icone=sub["icone"], descricao="", ativa=True, pai=pai,
                )
                _auditar(filha, filha.nome, "criada", {}, {**_foto(filha), "origem": "importacao"}, usuario_id)
        _auditar(None, "Importação", "importada", {}, resumo, usuario_id)
    return resumo


def preparar_classificacao(categoria_id, subcategoria_id):
    """Valida a escolha de um lançamento futuro. Não grava lançamento.

    A subcategoria é opcional. Transferência não usa esta classificação.
    """
    if not categoria_id and not subcategoria_id:
        return {"categoria_id": None, "subcategoria_id": None, "categoria_nome": "", "subcategoria_nome": ""}
    categoria = Categoria.objects.filter(pk=categoria_id).first() if categoria_id else None
    sub = Categoria.objects.filter(pk=subcategoria_id).first() if subcategoria_id else None
    if sub is not None and categoria is None:
        categoria = sub.pai
    if categoria is None or categoria.pai_id is not None:
        raise CategoriaInvalida({"categoria": "Selecione uma categoria principal."})
    if not categoria.ativa:
        raise CategoriaInvalida({"categoria": "Esta categoria está inativa e não recebe lançamento novo."})
    if sub is None:
        return {
            "categoria_id": categoria.id,
            "subcategoria_id": None,
            "categoria_nome": categoria.nome,
            "subcategoria_nome": "",
        }
    if sub.pai_id != categoria.id:
        raise CategoriaInvalida({"subcategoria": "A subcategoria não pertence à categoria selecionada."})
    if not sub.ativa:
        raise CategoriaInvalida({"subcategoria": "Esta subcategoria está inativa e não recebe lançamento novo."})
    return {
        "categoria_id": categoria.id,
        "subcategoria_id": sub.id,
        "categoria_nome": categoria.nome,
        "subcategoria_nome": sub.nome,
    }
