"""Visão financeira da loja. O filtro não substitui a permissão e nunca atravessa outra loja."""
from __future__ import annotations

from django.contrib.auth.models import User
from django.db.models import Q

from financeiro.models import PermissaoUsuario
from financeiro.permissao import pode


class VisaoNegada(Exception):
    def __init__(self, detalhe: dict, codigo: int = 403):
        self.detalhe = detalhe
        self.codigo = codigo


def _nome(user_id: int | None) -> str:
    if not user_id:
        return ""
    usuario = User.objects.filter(pk=user_id).first()
    if usuario is None:
        return ""
    return usuario.get_full_name() or usuario.username


def _primeiro_nome(usuario: User) -> str:
    primeiro = (usuario.first_name or "").strip()
    if primeiro:
        return primeiro.split()[0]
    completo = (usuario.get_full_name() or usuario.username or "").strip()
    return completo.split()[0] if completo else "eu"


def _nome_complementar(usuario: User) -> str:
    ultimo = (usuario.last_name or "").strip()
    if ultimo:
        return ultimo.split()[-1]
    completo = (usuario.get_full_name() or "").strip()
    partes = completo.split()
    return partes[-1] if len(partes) > 1 else ""


def rotulos_exibicao(usuarios: list[User]) -> dict[int, str]:
    primeiros = {usuario.id: _primeiro_nome(usuario) for usuario in usuarios}
    contagem: dict[str, int] = {}
    for nome in primeiros.values():
        chave = nome.casefold()
        contagem[chave] = contagem.get(chave, 0) + 1
    saida = {}
    for usuario in usuarios:
        curto = primeiros[usuario.id]
        if contagem.get(curto.casefold(), 0) > 1:
            extra = _nome_complementar(usuario)
            saida[usuario.id] = f"{curto} {extra}".strip() if extra else curto
        else:
            saida[usuario.id] = curto
    return saida


def responsaveis_da_loja(loja) -> list[dict]:
    ids = [loja.owner_id] if loja and loja.owner_id else []
    ids.extend(PermissaoUsuario.objects.values_list("user_id", flat=True))
    linhas = []
    vistos = set()
    for usuario in User.objects.filter(id__in=ids).order_by("first_name", "email"):
        if usuario.id in vistos:
            continue
        vistos.add(usuario.id)
        linhas.append({
            "id": usuario.id,
            "nome": usuario.get_full_name() or usuario.username,
            "ativo": True if usuario.id == loja.owner_id else bool(
                PermissaoUsuario.objects.filter(user_id=usuario.id, ativo=True).exists()
            ),
        })
    return linhas


def rotulo_responsavel(usuario_id: int | None, compartilhado: bool) -> str:
    if compartilhado:
        return "Compartilhada"
    if not usuario_id:
        return "Sem responsável"
    return _nome(usuario_id) or "Sem responsável"


def ler_responsavel(dados, usuario_conectado: int | None, atual_id=None, atual_compartilhado=False) -> tuple[int | None, bool]:
    if dados is None:
        dados = {}
    if "compartilhado" in dados or "compartilhada" in dados or "responsavel_usuario_id" in dados or "responsavel" in dados:
        compartilhado = bool(dados.get("compartilhado") or dados.get("compartilhada") or str(dados.get("responsavel") or "") == "compartilhada")
        if compartilhado:
            return None, True
        bruto = dados.get("responsavel_usuario_id", dados.get("responsavel"))
        if bruto in (None, "", "eu"):
            return usuario_conectado, False
        try:
            return int(bruto), False
        except (TypeError, ValueError) as exc:
            raise VisaoNegada({"responsavel_usuario_id": "Escolha um responsável válido."}, 400) from exc
    if atual_id is not None or atual_compartilhado:
        return atual_id, bool(atual_compartilhado)
    return usuario_conectado, False


def exigir_atribuicao(user, loja, responsavel_id: int | None, compartilhado: bool):
    if compartilhado:
        if not pode(user, loja, "ver_compartilhados") and not pode(user, loja, "editar_outros"):
            raise VisaoNegada({"detail": "Sem permissão para registros compartilhados."})
        return
    if responsavel_id in (None, user.id):
        return
    if not pode(user, loja, "editar_outros"):
        raise VisaoNegada({"detail": "Sem permissão para cadastrar ou editar registros de outro responsável."})
    ids = {item["id"] for item in responsaveis_da_loja(loja)}
    if responsavel_id not in ids:
        raise VisaoNegada({"responsavel_usuario_id": "O responsável precisa ser um usuário desta loja."}, 400)


def resolver(user, loja, params) -> dict:
    bruto = str((params or {}).get("visao") or "minha").strip().lower()
    responsavel = (params or {}).get("responsavel_id") or (params or {}).get("responsavel")
    if bruto in {"", "minha", "eu"}:
        if not pode(user, loja, "ver_proprios") and not pode(user, loja, "ver_dashboard") and not pode(user, loja, "ver_lancamentos"):
            raise VisaoNegada({"detail": "Sem permissão para ver os próprios registros."})
        return {
            "modo": "minha",
            "usuario_id": user.id,
            "rotulo": f"Minha visão — {_nome(user.id) or 'eu'}",
            "sem_responsavel": False,
        }
    if bruto in {"compartilhada", "familia", "empresa"}:
        if not pode(user, loja, "ver_compartilhados"):
            raise VisaoNegada({"detail": "Sem permissão para a visão compartilhada."})
        return {"modo": "compartilhada", "usuario_id": None, "rotulo": "Compartilhada — Família", "sem_responsavel": False}
    if bruto in {"global", "todos"}:
        if not pode(user, loja, "ver_global"):
            raise VisaoNegada({"detail": "Sem permissão para a visão Global."})
        admin = pode(user, loja, "gerenciar_usuarios") or pode(user, loja, "acessar_configuracoes")
        return {
            "modo": "global",
            "usuario_id": None,
            "rotulo": "Global — Todos",
            "sem_responsavel": admin,
        }
    if bruto in {"outro", "responsavel"} or responsavel:
        if not pode(user, loja, "ver_outros"):
            raise VisaoNegada({"detail": "Sem permissão para ver outro responsável."})
        try:
            alvo = int(responsavel)
        except (TypeError, ValueError) as exc:
            raise VisaoNegada({"responsavel_id": "Informe o responsável autorizado."}, 400) from exc
        ids = {item["id"] for item in responsaveis_da_loja(loja)}
        if alvo not in ids:
            raise VisaoNegada({"detail": "Responsável não encontrado nesta loja."}, 404)
        if alvo == user.id:
            return resolver(user, loja, {"visao": "minha"})
        return {"modo": "outro", "usuario_id": alvo, "rotulo": _nome(alvo), "sem_responsavel": False}
    raise VisaoNegada({"visao": "Escolha minha visão, outro responsável, compartilhada ou Global."}, 400)


def autorizado(user, loja, usuario_id: int | None, compartilhado: bool) -> bool:
    if compartilhado:
        return pode(user, loja, "ver_compartilhados") or pode(user, loja, "ver_global")
    if usuario_id == user.id:
        return True
    if usuario_id is None:
        return pode(user, loja, "ver_global") and (
            pode(user, loja, "gerenciar_usuarios") or pode(user, loja, "acessar_configuracoes")
        )
    return pode(user, loja, "ver_outros") or pode(user, loja, "ver_global")


def combina(visao: dict | None, usuario_id: int | None, compartilhado: bool) -> bool:
    if not visao:
        return True
    modo = visao.get("modo")
    if modo == "global":
        if usuario_id is None and not compartilhado:
            return bool(visao.get("sem_responsavel"))
        return True
    if modo == "compartilhada":
        return bool(compartilhado)
    if compartilhado:
        return False
    return usuario_id == visao.get("usuario_id")


def filtrar_contas(contas, visao: dict | None):
    if not visao:
        return list(contas)
    return [conta for conta in contas if combina(visao, conta.responsavel_usuario_id, conta.compartilhada)]


def filtrar_cartoes(cartoes, visao: dict | None):
    if not visao:
        return list(cartoes)
    return [cartao for cartao in cartoes if combina(visao, cartao.responsavel_usuario_id, cartao.compartilhado)]


def filtrar_lancamentos(itens, visao: dict | None, contas_ids: set[int] | None = None):
    if not visao:
        return list(itens)
    contas_ids = contas_ids or set()
    saida = []
    for item in itens:
        if item.tipo == "transferencia":
            if item.conta_id in contas_ids or item.conta_destino_id in contas_ids:
                saida.append(item)
            continue
        if combina(visao, item.responsavel_usuario_id, item.compartilhado):
            saida.append(item)
    return saida


def q_responsavel(visao: dict | None, campo_usuario="responsavel_usuario_id", campo_comp="compartilhado") -> Q:
    if not visao or visao.get("modo") == "global":
        if visao and visao.get("modo") == "global" and not visao.get("sem_responsavel"):
            return Q(**{campo_comp: True}) | Q(**{f"{campo_usuario}__isnull": False})
        return Q()
    if visao.get("modo") == "compartilhada":
        return Q(**{campo_comp: True})
    return Q(**{campo_usuario: visao.get("usuario_id"), campo_comp: False})


def opcoes_visao(user, loja) -> dict:
    pessoas = responsaveis_da_loja(loja)
    usuarios = list(User.objects.filter(id__in=[item["id"] for item in pessoas]))
    rotulos = rotulos_exibicao(usuarios)
    meu_rotulo = rotulos.get(user.id) or _primeiro_nome(user)
    opcoes = [{"id": "minha", "rotulo": f"Minha visão — {meu_rotulo}"}]
    if pode(user, loja, "ver_outros"):
        for pessoa in pessoas:
            if pessoa["id"] == user.id:
                continue
            opcoes.append({
                "id": f"outro:{pessoa['id']}",
                "rotulo": rotulos.get(pessoa["id"]) or pessoa["nome"],
                "responsavel_id": pessoa["id"],
            })
    if pode(user, loja, "ver_global"):
        opcoes.append({"id": "global", "rotulo": "Global — Todos"})
    return {
        "padrao": "minha",
        "usuario_id": user.id,
        "opcoes": opcoes,
        "responsaveis": pessoas,
        "permissoes": {
            "ver_proprios": pode(user, loja, "ver_proprios"),
            "ver_outros": pode(user, loja, "ver_outros"),
            "ver_compartilhados": pode(user, loja, "ver_compartilhados"),
            "ver_global": pode(user, loja, "ver_global"),
            "editar_outros": pode(user, loja, "editar_outros"),
            "ver_contas_outros": pode(user, loja, "ver_contas_outros"),
            "ver_cartoes_outros": pode(user, loja, "ver_cartoes_outros"),
            "transferir_responsaveis": pode(user, loja, "transferir_responsaveis"),
            "importar_faturas": pode(user, loja, "importar_faturas"),
            "ver_consolidado": pode(user, loja, "ver_consolidado"),
        },
    }
