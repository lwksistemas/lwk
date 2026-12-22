"""Cadastro de cartões de crédito. O limite utilizado soma as compras realizadas."""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib.auth.models import User

from financeiro.instituicoes import POR_CODIGO
from financeiro.models import AuditoriaCartao, Cartao, Conta
from financeiro.painel_service import dinheiro

BANDEIRAS = dict(Cartao.BANDEIRAS)
TIPOS = dict(Cartao.TIPOS)
COR = re.compile(r"^#[0-9A-Fa-f]{6}$")


class CartaoInvalido(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


class CartaoProtegido(Exception):
    def __init__(self, detalhe: dict, codigo: int = 409):
        self.detalhe = detalhe
        self.codigo = codigo


def _texto(valor, limite: int) -> str:
    return " ".join(str(valor or "").split())[:limite]


def _decimal(valor, campo: str) -> Decimal:
    if valor in (None, ""):
        raise CartaoInvalido({campo: "Informe um valor válido."})
    if isinstance(valor, str):
        bruto = valor.strip().replace(" ", "")
        if "," in bruto:
            bruto = bruto.replace(".", "").replace(",", ".")
        valor = bruto
    try:
        numero = Decimal(str(valor)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError):
        raise CartaoInvalido({campo: "Informe um valor válido."}) from None
    if numero < 0:
        raise CartaoInvalido({campo: "O valor não pode ser negativo."})
    return numero


def _dia(valor, campo: str) -> int:
    try:
        dia = int(valor)
    except (TypeError, ValueError):
        raise CartaoInvalido({campo: "Informe um dia entre 1 e 31."}) from None
    if dia < 1 or dia > 31:
        raise CartaoInvalido({campo: "Informe um dia entre 1 e 31."})
    return dia


def _no_mes(ano: int, mes: int, dia: int) -> date:
    return date(ano, mes, min(dia, calendar.monthrange(ano, mes)[1]))


def _somar_mes(origem: date, meses: int = 1) -> date:
    base = origem.month - 1 + meses
    return date(origem.year + base // 12, base % 12 + 1, 1)


def ciclo_aberto(hoje: date, dia_fechamento: int, dia_vencimento: int) -> dict:
    fechamento = _no_mes(hoje.year, hoje.month, dia_fechamento)
    if hoje >= fechamento:
        proximo = _somar_mes(fechamento)
        fechamento = _no_mes(proximo.year, proximo.month, dia_fechamento)
    vencimento = _no_mes(fechamento.year, fechamento.month, dia_vencimento)
    if vencimento <= fechamento:
        seguinte = _somar_mes(fechamento)
        vencimento = _no_mes(seguinte.year, seguinte.month, dia_vencimento)
    melhor = fechamento + timedelta(days=1)
    return {
        "fechamento": fechamento,
        "vencimento": vencimento,
        "melhor_dia": melhor,
        "fatura": f"{vencimento.month:02d}/{vencimento.year}",
    }


def _utilizado(cartao: Cartao) -> Decimal:
    from financeiro.compra_service import _utilizado_cartao, _utilizado_grupo

    if cartao.sublimite is not None:
        return _utilizado_cartao(cartao)
    return _utilizado_grupo(cartao)


def _movimentos(cartao: Cartao) -> int:
    return cartao.vinculados.count() + cartao.compras.count()


def _foto(cartao: Cartao) -> dict:
    return {
        "nome": cartao.nome,
        "instituicao": cartao.instituicao,
        "bandeira": cartao.bandeira,
        "titular": cartao.titular,
        "final": cartao.final,
        "tipo": cartao.tipo,
        "principal_id": cartao.principal_id,
        "limite_modo": cartao.limite_modo,
        "limite": f"{dinheiro(cartao.limite):f}",
        "sublimite": f"{dinheiro(cartao.sublimite):f}" if cartao.sublimite is not None else "",
        "dia_fechamento": cartao.dia_fechamento,
        "dia_vencimento": cartao.dia_vencimento,
        "conta_pagamento_id": cartao.conta_pagamento_id,
        "cor": cartao.cor,
        "observacoes": cartao.observacoes,
        "ativo": cartao.ativo,
    }


def _registrar(cartao: Cartao | None, nome: str, acao: str, antes: dict, depois: dict, usuario_id: int | None):
    AuditoriaCartao.objects.create(
        cartao=cartao, cartao_nome=nome[:120], acao=acao, antes=antes, depois=depois, usuario_id=usuario_id,
    )


def ler_cartao(dados: dict) -> dict:
    erros = {}
    for campo in ("numero", "numero_completo", "cvv", "cvc", "senha", "password"):
        if dados.get(campo) not in (None, ""):
            erros[campo] = "Não informe número completo, CVV ou senha do cartão."
    nome = _texto(dados.get("nome"), 120)
    if not nome:
        erros["nome"] = "Informe o nome de identificação do cartão."
    codigo = _texto(dados.get("instituicao_codigo"), 40)
    instituicao = _texto(dados.get("instituicao"), 120)
    if codigo and codigo not in POR_CODIGO:
        erros["instituicao_codigo"] = "Escolha uma instituição da lista ou Outros."
    elif codigo and codigo != "outros":
        instituicao = POR_CODIGO[codigo]["nome"]
    elif not instituicao:
        erros["instituicao"] = "Informe a instituição ou escolha Outros."
    bandeira = _texto(dados.get("bandeira"), 20) or "mastercard"
    if bandeira not in BANDEIRAS:
        erros["bandeira"] = "Escolha a bandeira do cartão."
    titular = _texto(dados.get("titular"), 120)
    titular_usuario_id = dados.get("titular_usuario_id") or None
    if titular_usuario_id not in (None, ""):
        try:
            titular_usuario_id = int(titular_usuario_id)
        except (TypeError, ValueError):
            erros["titular"] = "Escolha um titular válido."
            titular_usuario_id = None
        else:
            usuario = User.objects.filter(pk=titular_usuario_id).first()
            if usuario is None:
                erros["titular"] = "Escolha um titular válido."
            elif not titular:
                titular = usuario.get_full_name() or usuario.username
    if not titular:
        erros["titular"] = "Informe o titular ou escolha um usuário da loja."
    final = re.sub(r"\D", "", str(dados.get("final") or dados.get("ultimos_digitos") or ""))
    if len(final) != 4:
        erros["final"] = "Informe somente os quatro últimos dígitos."
    tipo = _texto(dados.get("tipo"), 20) or Cartao.PRINCIPAL
    if tipo not in TIPOS:
        erros["tipo"] = "Escolha principal, adicional ou virtual."
    principal = None
    principal_id = dados.get("principal_id") or dados.get("cartao_principal_id")
    if tipo == Cartao.PRINCIPAL:
        principal_id = None
    elif not principal_id:
        erros["principal_id"] = "Vincule o cartão adicional ou virtual a um principal ativo."
    else:
        principal = Cartao.objects.filter(pk=principal_id, tipo=Cartao.PRINCIPAL, ativo=True).first()
        if principal is None:
            erros["principal_id"] = "Vincule o cartão adicional ou virtual a um principal ativo."
    limite_modo = _texto(dados.get("limite_modo"), 20) or Cartao.INDIVIDUAL
    if tipo == Cartao.PRINCIPAL:
        limite_modo = Cartao.INDIVIDUAL
    if limite_modo not in dict(Cartao.LIMITES):
        erros["limite_modo"] = "Escolha limite individual ou compartilhado."
    try:
        limite = _decimal(dados.get("limite") if dados.get("limite") not in (None, "") else "0", "limite")
    except CartaoInvalido as exc:
        erros.update(exc.erros)
        limite = Decimal("0.00")
    sublimite = None
    if dados.get("sublimite") not in (None, ""):
        try:
            sublimite = _decimal(dados.get("sublimite"), "sublimite")
        except CartaoInvalido as exc:
            erros.update(exc.erros)
    if limite_modo == Cartao.COMPARTILHADO:
        if principal is None:
            erros["limite_modo"] = "O limite compartilhado exige um cartão principal."
        else:
            limite = dinheiro(principal.limite)
    try:
        fechamento = _dia(dados.get("dia_fechamento"), "dia_fechamento")
    except CartaoInvalido as exc:
        erros.update(exc.erros)
        fechamento = 1
    try:
        vencimento = _dia(dados.get("dia_vencimento"), "dia_vencimento")
    except CartaoInvalido as exc:
        erros.update(exc.erros)
        vencimento = 1
    conta = None
    conta_id = dados.get("conta_pagamento_id") or dados.get("conta_id")
    if conta_id not in (None, ""):
        conta = Conta.objects.exclude(tipo=Conta.CARTAO).filter(pk=conta_id, ativa=True).first()
        if conta is None:
            erros["conta_pagamento_id"] = "Escolha uma conta bancária ativa para o pagamento."
    cor = _texto(dados.get("cor"), 7).upper() or "#0B1F3A"
    if not COR.match(cor):
        erros["cor"] = "Informe a cor do cartão."
    if erros:
        raise CartaoInvalido(erros)
    return {
        "nome": nome,
        "instituicao": instituicao,
        "instituicao_codigo": codigo,
        "bandeira": bandeira,
        "titular": titular,
        "titular_usuario_id": titular_usuario_id,
        "final": final,
        "tipo": tipo,
        "principal": principal,
        "limite_modo": limite_modo,
        "limite": limite,
        "sublimite": sublimite,
        "dia_fechamento": fechamento,
        "dia_vencimento": vencimento,
        "conta_pagamento": conta,
        "cor": cor,
        "observacoes": _texto(dados.get("observacoes"), 500),
        "ativo": bool(dados.get("ativo", True)),
    }


def _grupo(cartao: Cartao) -> Cartao:
    if cartao.limite_modo == Cartao.COMPARTILHADO and cartao.principal_id:
        return cartao.principal
    return cartao


def _limite_exibido(cartao: Cartao) -> Decimal:
    if cartao.sublimite is not None:
        return dinheiro(cartao.sublimite)
    if cartao.limite_modo == Cartao.COMPARTILHADO and cartao.principal_id:
        return dinheiro(cartao.principal.limite)
    return dinheiro(cartao.limite)


def apresentar(cartao: Cartao, hoje: date, ver_limites: bool = True) -> dict:
    from financeiro.compra_service import fatura_atual_valor
    from financeiro.fatura_service import garantir_fatura_atual, situacao_exibida, SITUACOES

    ciclo = ciclo_aberto(hoje, cartao.dia_fechamento, cartao.dia_vencimento)
    usado = _utilizado(cartao)
    limite = _limite_exibido(cartao)
    disponivel = limite - usado
    percentual = Decimal("0.0") if limite == 0 else (usado / limite * Decimal("100")).quantize(Decimal("0.1"))
    fatura_valor = fatura_atual_valor(cartao, hoje)
    fatura = garantir_fatura_atual(cartao, hoje)
    situacao_fatura = situacao_exibida(fatura, hoje)
    corpo = {
        "id": cartao.id,
        "nome": cartao.nome,
        "instituicao": cartao.instituicao,
        "instituicao_codigo": cartao.instituicao_codigo,
        "bandeira": cartao.bandeira,
        "bandeira_rotulo": BANDEIRAS.get(cartao.bandeira, cartao.bandeira),
        "titular": cartao.titular,
        "titular_usuario_id": cartao.titular_usuario_id,
        "final": cartao.final,
        "tipo": cartao.tipo,
        "tipo_rotulo": TIPOS.get(cartao.tipo, cartao.tipo),
        "principal_id": cartao.principal_id,
        "limite_modo": cartao.limite_modo,
        "limite_modo_rotulo": "Compartilhado" if cartao.limite_modo == Cartao.COMPARTILHADO else "Individual",
        "dia_fechamento": cartao.dia_fechamento,
        "dia_vencimento": cartao.dia_vencimento,
        "conta_pagamento_id": cartao.conta_pagamento_id,
        "conta_pagamento": cartao.conta_pagamento.nome if cartao.conta_pagamento_id else "",
        "cor": cartao.cor,
        "observacoes": cartao.observacoes,
        "ativo": cartao.ativo,
        "situacao": "Ativo" if cartao.ativo else "Inativo",
        "fatura_atual": f"{fatura_valor:f}",
        "fatura_situacao": SITUACOES.get(situacao_fatura, "Aberta"),
        "fatura_competencia": ciclo["fatura"],
        "fatura_id": fatura.id,
        "fechamento": ciclo["fechamento"].isoformat(),
        "vencimento": ciclo["vencimento"].isoformat(),
        "melhor_dia": ciclo["melhor_dia"].isoformat(),
        "movimentos": _movimentos(cartao),
        "pode_excluir": _movimentos(cartao) == 0,
        "versao": cartao.atualizado_em.isoformat() if cartao.atualizado_em else "",
        "acoes_futuras": ["pagamentos"],
    }
    if ver_limites:
        corpo.update({
            "limite": f"{limite:f}",
            "limite_cadastrado": f"{dinheiro(cartao.limite):f}",
            "sublimite": f"{dinheiro(cartao.sublimite):f}" if cartao.sublimite is not None else "",
            "limite_utilizado": f"{usado:f}",
            "limite_disponivel": f"{disponivel:f}",
            "utilizacao": f"{percentual:f}",
            "limite_estimado": True,
        })
    return corpo


def _totais(cartoes: list[Cartao], hoje: date) -> dict:
    vistos = set()
    total = Decimal("0.00")
    usado = Decimal("0.00")
    for cartao in cartoes:
        if not cartao.ativo:
            continue
        grupo = _grupo(cartao)
        if grupo.id in vistos:
            continue
        vistos.add(grupo.id)
        total += dinheiro(grupo.limite)
        usado += _utilizado(grupo)
    from financeiro.compra_service import totais_faturas

    faturas = totais_faturas(hoje)
    return {
        "limite_total": f"{total:f}",
        "limite_utilizado": f"{usado:f}",
        "limite_disponivel": f"{(total - usado):f}",
        "faturas_mes": faturas["faturas_mes"],
        "faturas_aberto": faturas["faturas_aberto"],
        "faturas_vencidas": faturas["faturas_vencidas"],
        "limite_estimado": True,
    }


def _titulares(loja) -> list[dict]:
    from financeiro.models import PermissaoUsuario

    ids = [loja.owner_id] if loja and loja.owner_id else []
    ids.extend(PermissaoUsuario.objects.values_list("user_id", flat=True))
    linhas = []
    for usuario in User.objects.filter(id__in=ids).order_by("first_name", "email"):
        linhas.append({"id": usuario.id, "nome": usuario.get_full_name() or usuario.username})
    return linhas


def listar(hoje: date, loja=None, ver_limites: bool = True) -> dict:
    from financeiro.fatura_service import fechar_vencidas

    fechar_vencidas(hoje)
    cartoes = list(Cartao.objects.select_related("principal", "conta_pagamento").all())
    contas = [
        {"id": conta.id, "nome": conta.nome, "instituicao": conta.instituicao, "instituicao_codigo": conta.instituicao_codigo}
        for conta in Conta.objects.exclude(tipo=Conta.CARTAO).filter(ativa=True)
    ]
    principais = [{"id": item.id, "nome": item.nome, "final": item.final} for item in cartoes if item.tipo == Cartao.PRINCIPAL and item.ativo]
    corpo = {
        "cartoes": [apresentar(item, hoje, ver_limites) for item in cartoes],
        "contas": contas,
        "principais": principais,
        "titulares": _titulares(loja) if loja is not None else [],
        "bandeiras": [{"id": codigo, "rotulo": rotulo} for codigo, rotulo in Cartao.BANDEIRAS],
    }
    if ver_limites:
        corpo["indicadores"] = _totais(cartoes, hoje)
    else:
        corpo["indicadores"] = {
            "faturas_mes": "0.00",
            "faturas_aberto": "0.00",
            "faturas_vencidas": "0.00",
        }
    return corpo


def criar(dados: dict, hoje: date, usuario_id: int | None) -> Cartao:
    limpo = ler_cartao(dados)
    cartao = Cartao.objects.create(**limpo, usuario_id=usuario_id)
    _registrar(cartao, cartao.nome, "criado", {}, _foto(cartao), usuario_id)
    return cartao


def atualizar(cartao: Cartao, dados: dict, hoje: date, usuario_id: int | None) -> Cartao:
    versao = str(dados.get("versao") or "")
    atual = cartao.atualizado_em.isoformat() if cartao.atualizado_em else ""
    if versao and atual and versao != atual:
        raise CartaoProtegido({
            "detail": "Este cartão foi atualizado por outro usuário. Atualize os dados e tente de novo.",
            "conflito": True,
        })
    base = {
        "nome": cartao.nome,
        "instituicao": cartao.instituicao,
        "instituicao_codigo": cartao.instituicao_codigo,
        "bandeira": cartao.bandeira,
        "titular": cartao.titular,
        "titular_usuario_id": cartao.titular_usuario_id,
        "final": cartao.final,
        "tipo": cartao.tipo,
        "principal_id": cartao.principal_id,
        "limite_modo": cartao.limite_modo,
        "limite": f"{dinheiro(cartao.limite):f}",
        "sublimite": f"{dinheiro(cartao.sublimite):f}" if cartao.sublimite is not None else "",
        "dia_fechamento": cartao.dia_fechamento,
        "dia_vencimento": cartao.dia_vencimento,
        "conta_pagamento_id": cartao.conta_pagamento_id,
        "cor": cartao.cor,
        "observacoes": cartao.observacoes,
        "ativo": cartao.ativo,
    }
    limpo = ler_cartao({**base, **dados})
    usado = _utilizado(cartao)
    novo_limite = limpo["sublimite"] if limpo["sublimite"] is not None else limpo["limite"]
    mudou_limite = dinheiro(cartao.limite) != limpo["limite"] or (cartao.sublimite or None) != limpo["sublimite"]
    if mudou_limite and not dados.get("confirmar_limite"):
        detalhe = {
            "detail": "A alteração de limite exige confirmação.",
            "exige_confirmacao": True,
        }
        if novo_limite < usado:
            detalhe["detail"] = "O novo limite fica abaixo do limite utilizado. As compras existentes serão preservadas e a disponibilidade ficará negativa."
            detalhe["disponibilidade_negativa"] = True
        raise CartaoProtegido(detalhe)
    antes = _foto(cartao)
    for campo, valor in limpo.items():
        setattr(cartao, campo, valor)
    cartao.save()
    from financeiro.fatura_service import atualizar_abertas_do_cartao

    atualizar_abertas_do_cartao(cartao)
    _registrar(cartao, cartao.nome, "alterado", antes, _foto(cartao), usuario_id)
    if mudou_limite:
        _registrar(cartao, cartao.nome, "limite", antes, _foto(cartao), usuario_id)
    return cartao


def situacao(cartao: Cartao, ativo: bool, usuario_id: int | None) -> Cartao:
    if cartao.tipo == Cartao.PRINCIPAL and not ativo and cartao.vinculados.filter(ativo=True).exists():
        raise CartaoProtegido({"detail": "Inative os cartões adicionais e virtuais antes de inativar o principal."})
    antes = _foto(cartao)
    cartao.ativo = bool(ativo)
    cartao.save(update_fields=["ativo", "atualizado_em"])
    _registrar(cartao, cartao.nome, "reativado" if cartao.ativo else "inativado", antes, _foto(cartao), usuario_id)
    return cartao


def excluir(cartao: Cartao, usuario_id: int | None):
    if _movimentos(cartao):
        raise CartaoProtegido({"detail": "Este cartão tem movimentações. Inative para preservar o histórico."})
    nome = cartao.nome
    _registrar(None, nome, "excluido", _foto(cartao), {}, usuario_id)
    cartao.delete()


def historico(cartao: Cartao) -> list[dict]:
    ids = {item.usuario_id for item in cartao.auditorias.all() if item.usuario_id}
    nomes = {
        usuario.id: (usuario.get_full_name() or usuario.username)
        for usuario in User.objects.filter(id__in=ids)
    } if ids else {}
    return [
        {
            "id": item.id,
            "acao": item.acao,
            "quando": item.criado_em.isoformat() if item.criado_em else "",
            "usuario": nomes.get(item.usuario_id, "") if item.usuario_id else "Sistema",
            "antes": item.antes,
            "depois": item.depois,
        }
        for item in cartao.auditorias.all()
    ]
