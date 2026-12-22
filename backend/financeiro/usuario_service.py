"""Usuários da mesma loja financeira. Não abre outra loja nem outra assinatura."""
from __future__ import annotations

from django.contrib.auth.models import User
from django.db import transaction

from core.password_validation import generate_provisional_password
from financeiro.models import AuditoriaAcesso, PermissaoUsuario
from financeiro.permissao import (
    FUTURAS,
    GRUPOS_PERMISSAO,
    PERFIS,
    PERMISSOES,
    marcas_do_perfil,
    pode,
    sincronizar_antigas,
)
from superadmin.models import ProfissionalUsuario, SessaoFinanceiro


class UsuarioInvalido(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


class UsuarioProtegido(Exception):
    def __init__(self, detalhe: dict, codigo: int = 409):
        self.detalhe = detalhe
        self.codigo = codigo


def _nome(texto: str) -> tuple[str, str]:
    partes = " ".join(str(texto or "").split())
    if not partes:
        raise UsuarioInvalido({"nome": "Informe o nome completo."})
    if len(partes) > 150:
        partes = partes[:150]
    primeiro, _, resto = partes.partition(" ")
    return primeiro, resto[:150]


def _email(valor: str) -> str:
    email = str(valor or "").strip().lower()
    if "@" not in email or len(email) > 150 or " " in email:
        raise UsuarioInvalido({"email": "Informe um e-mail de acesso válido."})
    return email


def _celular(valor: str) -> str:
    texto = " ".join(str(valor or "").split())
    if len(texto) > 20:
        raise UsuarioInvalido({"celular": "O celular deve ter no máximo 20 caracteres."})
    return texto


def _perfil(valor: str) -> str:
    perfil = str(valor or "").strip()
    if perfil == "proprietario" or perfil not in PERFIS:
        raise UsuarioInvalido({"perfil": "Escolha administrador, gestor financeiro, operador, somente consulta ou personalizado."})
    return perfil


def _permissoes_pedidas(perfil: str, dados) -> dict[str, bool]:
    if perfil != "personalizado":
        return marcas_do_perfil(perfil)
    recebidas = dados.get("permissoes") if isinstance(dados.get("permissoes"), dict) else {}
    return {codigo: bool(recebidas.get(codigo)) for codigo, _rotulo in PERMISSOES}


def _teto(ator, loja, marcas: dict[str, bool]):
    acima = [codigo for codigo, ligado in marcas.items() if ligado and not pode(ator, loja, codigo)]
    if acima:
        raise UsuarioProtegido({
            "detail": "Não é possível conceder uma permissão que você mesmo não possui.",
            "permissoes": acima,
        }, 403)


def _foto(user: User, marca: PermissaoUsuario | None, perfil: str) -> dict:
    return {
        "nome": (user.get_full_name() or user.username),
        "email": user.email,
        "celular": marca.celular if marca else "",
        "perfil": perfil,
        "ativo": True if marca is None else marca.ativo,
        "permissoes": {codigo: bool(getattr(marca, codigo, False)) for codigo, _rotulo in PERMISSOES} if marca else {},
    }


def _auditar(alvo_id: int | None, acao: str, antes: dict, depois: dict, usuario_id: int | None):
    AuditoriaAcesso.objects.create(
        usuario_alvo_id=alvo_id, acao=acao, antes=antes, depois=depois, usuario_id=usuario_id,
    )


def _enviar(email: str, nome: str, senha: str, loja):
    from django.core.mail import send_mail

    send_mail(
        "LWK Financeiro — senha provisória",
        (
            f"Olá, {nome}.\n\n"
            f"Sua senha provisória de acesso ao LWK Financeiro é: {senha}\n"
            "No primeiro acesso, escolha uma senha pessoal. "
            "Ninguém da loja consegue ver a senha depois disso.\n\n"
            f"Loja: {loja.nome}\n"
        ),
        None,
        [email],
        fail_silently=False,
    )


def _sessoes(loja_id: int) -> dict[int, object]:
    from django.utils import timezone
    from datetime import timedelta
    from superadmin.session_manager import SESSION_TIMEOUT_MINUTES

    limite = timezone.now() - timedelta(minutes=SESSION_TIMEOUT_MINUTES)
    recentes: dict[int, object] = {}
    for linha in SessaoFinanceiro.objects.filter(loja_id=loja_id, last_activity__gte=limite).order_by("last_activity"):
        recentes[linha.user_id] = linha.last_activity
    return recentes


def _linha_usuario(user: User, marca: PermissaoUsuario | None, perfil: str, ativo: bool, sessao) -> dict:
    return {
        "id": user.id,
        "nome": user.get_full_name() or user.username,
        "email": user.email,
        "celular": marca.celular if marca else "",
        "perfil": perfil,
        "perfil_rotulo": "Proprietário" if perfil == "proprietario" else dict(PermissaoUsuario.PERFIS).get(perfil, "Acesso"),
        "ativo": ativo,
        "situacao": "Ativo" if ativo else "Inativo",
        "ultimo_acesso": sessao.isoformat() if sessao else (user.last_login.isoformat() if user.last_login else ""),
        "sessao_ativa": sessao is not None,
        "proprietario": perfil == "proprietario",
        "permissoes": {
            codigo: True if perfil == "proprietario" else bool(getattr(marca, codigo, False))
            for codigo, _rotulo in PERMISSOES
        } if marca or perfil == "proprietario" else {},
    }


def listar(loja) -> dict:
    sessoes = _sessoes(loja.id)
    marcas = {marca.user_id: marca for marca in PermissaoUsuario.objects.all()}
    vinculos = User.objects.filter(id__in=list(marcas) + [loja.owner_id]).order_by("first_name", "email")
    linhas = []
    for user in vinculos:
        if user.id == loja.owner_id:
            linhas.append(_linha_usuario(user, marcas.get(user.id), "proprietario", True, sessoes.get(user.id)))
            continue
        marca = marcas.get(user.id)
        if marca is None:
            continue
        linhas.append(_linha_usuario(user, marca, marca.perfil or "personalizado", marca.ativo, sessoes.get(user.id)))
    return {
        "indicadores": {
            "total": len(linhas),
            "ativos": sum(1 for linha in linhas if linha["ativo"]),
            "inativos": sum(1 for linha in linhas if not linha["ativo"]),
            "conectados": sum(1 for linha in linhas if linha["sessao_ativa"]),
        },
        "usuarios": linhas,
        "perfis": [
            {"id": chave, "rotulo": rotulo, "permissoes": marcas_do_perfil(chave)}
            for chave, rotulo in PermissaoUsuario.PERFIS if chave != "proprietario"
        ],
        "conectados_criterio": "Sessão válida com atividade nos últimos 60 minutos. Não indica presença em tempo real.",
        "permissoes": [
            {
                "id": codigo,
                "rotulo": rotulo,
                "grupo": next((grupo for grupo, _nome, codigos in GRUPOS_PERMISSAO if codigo in codigos), "admin"),
                "grupo_rotulo": next((nome for _grupo, nome, codigos in GRUPOS_PERMISSAO if codigo in codigos), "Administração e segurança"),
            }
            for codigo, rotulo in PERMISSOES
        ],
        "grupos_permissoes": [{"id": grupo, "rotulo": nome} for grupo, nome, _codigos in GRUPOS_PERMISSAO],
        "futuras": [{"id": codigo, "rotulo": rotulo} for codigo, rotulo in FUTURAS],
    }


def _aplicar(marca: PermissaoUsuario, perfil: str, marcas: dict, celular: str, ativo: bool):
    marca.perfil = perfil
    marca.celular = celular
    marca.ativo = ativo
    completas = sincronizar_antigas(marcas)
    for codigo, valor in completas.items():
        if hasattr(marca, codigo):
            setattr(marca, codigo, valor)
    for codigo, _rotulo in FUTURAS:
        setattr(marca, codigo, False)
    marca.save()


def criar(loja, dados, ator, ator_id: int | None) -> dict:
    perfil = _perfil(dados.get("perfil"))
    marcas = _permissoes_pedidas(perfil, dados)
    _teto(ator, loja, marcas)
    email = _email(dados.get("email"))
    primeiro, resto = _nome(dados.get("nome"))
    celular = _celular(dados.get("celular"))
    if User.objects.filter(email__iexact=email, id=loja.owner_id).exists() or (
        loja.owner_id and User.objects.filter(pk=loja.owner_id, email__iexact=email).exists()
    ):
        raise UsuarioInvalido({"email": "Este e-mail já é o do proprietário da loja."})
    usuario = User.objects.filter(username__iexact=email).first() or User.objects.filter(email__iexact=email).first()
    if usuario and ProfissionalUsuario.objects.filter(user=usuario, loja=loja).exists():
        raise UsuarioInvalido({"email": "Este e-mail já está vinculado a esta loja."})
    senha = generate_provisional_password(8) if usuario is None else ""
    if senha:
        try:
            _enviar(email, f"{primeiro} {resto}".strip(), senha, loja)
        except Exception as exc:
            raise UsuarioInvalido({"email": "Não foi possível enviar a senha provisória. Nenhum usuário foi criado."}) from exc
    with transaction.atomic(using="default"):
        if usuario is None:
            usuario = User.objects.create_user(
                username=email, email=email, password=senha, first_name=primeiro, last_name=resto,
            )
        else:
            if not usuario.first_name:
                usuario.first_name = primeiro
                usuario.last_name = resto
                usuario.save(update_fields=["first_name", "last_name"])
        ProfissionalUsuario.objects.create(
            user=usuario, loja=loja, professional_id=0, perfil=ProfissionalUsuario.PERFIL_CAIXA,
            precisa_trocar_senha=bool(senha),
        )
    marca = PermissaoUsuario(user_id=usuario.id)
    _aplicar(marca, perfil, marcas, celular, True)
    _auditar(usuario.id, "criado", {}, _foto(usuario, marca, perfil), ator_id)
    return _linha_usuario(usuario, marca, perfil, True, None)


def _alvo(loja, user_id: int) -> tuple[User, PermissaoUsuario | None]:
    usuario = User.objects.filter(pk=user_id).first()
    if usuario is None:
        raise UsuarioProtegido({"detail": "Usuário não encontrado."}, 404)
    if usuario.id == loja.owner_id:
        return usuario, None
    marca = PermissaoUsuario.objects.filter(user_id=usuario.id).first()
    if marca is None or not ProfissionalUsuario.objects.filter(user=usuario, loja=loja).exists():
        raise UsuarioProtegido({"detail": "Usuário não encontrado."}, 404)
    return usuario, marca


def atualizar(loja, user_id: int, dados, ator, ator_id: int | None) -> dict:
    usuario, marca = _alvo(loja, user_id)
    if marca is None:
        raise UsuarioProtegido({"detail": "O proprietário não é inativado nem tem o perfil reduzido por aqui."}, 403)
    antes = _foto(usuario, marca, marca.perfil)
    if "nome" in dados:
        usuario.first_name, usuario.last_name = _nome(dados.get("nome"))
        usuario.save(update_fields=["first_name", "last_name"])
    perfil = _perfil(dados.get("perfil") or marca.perfil)
    marcas = _permissoes_pedidas(perfil, dados)
    _teto(ator, loja, marcas)
    ativo = marca.ativo if "ativo" not in dados else bool(dados.get("ativo"))
    _aplicar(marca, perfil, marcas, _celular(dados.get("celular", marca.celular)), ativo)
    if not ativo:
        SessaoFinanceiro.objects.filter(user_id=usuario.id, loja_id=loja.id).delete()
    _auditar(usuario.id, "alterado" if ativo else "inativado", antes, _foto(usuario, marca, perfil), ator_id)
    return _linha_usuario(usuario, marca, perfil, ativo, None if not ativo else _sessoes(loja.id).get(usuario.id))


def _situacao(loja, usuario, marca, ativo: bool, ator_id: int | None, antes: dict | None = None) -> dict:
    if usuario.id == loja.owner_id:
        raise UsuarioProtegido({"detail": "O proprietário não pode ser inativado."}, 403)
    anterior = antes or _foto(usuario, marca, marca.perfil)
    marca.ativo = ativo
    marca.save(update_fields=["ativo"])
    if not ativo:
        SessaoFinanceiro.objects.filter(user_id=usuario.id, loja_id=loja.id).delete()
    _auditar(usuario.id, "reativado" if ativo else "inativado", anterior, _foto(usuario, marca, marca.perfil), ator_id)
    return _linha_usuario(usuario, marca, marca.perfil, ativo, None if not ativo else _sessoes(loja.id).get(usuario.id))


def situacao(loja, user_id: int, ativo: bool, ator_id: int | None) -> dict:
    usuario, marca = _alvo(loja, user_id)
    if marca is None:
        raise UsuarioProtegido({"detail": "O proprietário não pode ser inativado."}, 403)
    return _situacao(loja, usuario, marca, ativo, ator_id)


def redefinir_senha(loja, user_id: int, ator_id: int | None) -> dict:
    usuario, marca = _alvo(loja, user_id)
    if marca is None:
        raise UsuarioProtegido({"detail": "A senha do proprietário continua no fluxo já existente da loja."}, 403)
    senha = generate_provisional_password(8)
    try:
        _enviar(usuario.email, usuario.get_full_name() or usuario.email, senha, loja)
    except Exception as exc:
        raise UsuarioInvalido({"email": "Não foi possível enviar a nova senha provisória. A senha atual foi mantida."}) from exc
    usuario.set_password(senha)
    usuario.save(update_fields=["password"])
    ProfissionalUsuario.objects.filter(user=usuario, loja=loja).update(precisa_trocar_senha=True)
    SessaoFinanceiro.objects.filter(user_id=usuario.id, loja_id=loja.id).delete()
    _auditar(usuario.id, "senha_redefinida", {}, {"email": usuario.email}, ator_id)
    return {"detail": "Enviamos uma senha provisória para o e-mail de acesso. A pessoa define a senha pessoal no primeiro acesso."}


def encerrar_sessoes(loja, user_id: int, ator_id: int | None) -> dict:
    usuario, marca = _alvo(loja, user_id)
    if marca is None and ator_id != usuario.id:
        raise UsuarioProtegido({"detail": "O proprietário encerra as próprias sessões pelo menu da conta."}, 403)
    apagadas, _ = SessaoFinanceiro.objects.filter(user_id=usuario.id, loja_id=loja.id).delete()
    _auditar(usuario.id, "sessoes_encerradas", {}, {"quantidade": apagadas}, ator_id)
    return {"encerradas": apagadas}
