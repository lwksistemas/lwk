"""Contexto do usuário logado na Clínica da Beleza (nome no topo)."""

from __future__ import annotations


def resolve_user_display_name(user, *, professional_nome: str | None = None) -> str:
    """Nome para o cabeçalho: profissional vinculado, senão nome completo, senão login."""
    nome = (professional_nome or "").strip()
    if nome:
        return nome
    full = (user.get_full_name() or "").strip()
    if full:
        return full
    return (getattr(user, "username", None) or "").strip() or "Usuário"


def build_me_payload(user, loja_id: int | None) -> dict:
    """Monta GET /clinica-beleza/me/."""
    from superadmin.models import Loja, ProfissionalUsuario

    from .models import Professional

    professional_id = None
    professional_nome = None
    perfil = None
    is_administrador = bool(getattr(user, "is_superuser", False))
    pode_importar_backup = is_administrador
    if loja_id:
        if not is_administrador:
            loja = Loja.objects.filter(pk=loja_id).only("owner_id").first()
            if loja and loja.owner_id == getattr(user, "id", None):
                is_administrador = True
                pode_importar_backup = True

        pu = ProfissionalUsuario.objects.filter(user=user, loja_id=loja_id).first()
        if pu:
            perfil = pu.perfil
        if pu and pu.professional_id:
            professional_id = pu.professional_id
            try:
                professional_nome = (
                    Professional.objects.filter(id=pu.professional_id)
                    .values_list("nome", flat=True)
                    .first()
                )
            except Exception:
                professional_nome = None
        if (
            not is_administrador
            and pu
            and pu.perfil == ProfissionalUsuario.PERFIL_ADMINISTRADOR
        ):
            is_administrador = True

    if not pode_importar_backup:
        from superadmin.models import UsuarioSistema

        suporte = UsuarioSistema.objects.filter(user=user, is_active=True)
        if suporte.filter(pode_acessar_todas_lojas=True).exists() or (
            loja_id and suporte.filter(lojas_acesso=loja_id).exists()
        ):
            pode_importar_backup = True

    pode_ver_consulta = bool(
        is_administrador
        or perfil == ProfissionalUsuario.PERFIL_PROFISSIONAL
        or getattr(user, "is_superuser", False)
    )
    pode_abrir_consultas = pode_ver_consulta or perfil in (
        ProfissionalUsuario.PERFIL_RECEPCAO,
        ProfissionalUsuario.PERFIL_RECEPCIONISTA,
    )
    pode_ver_financeiro = bool(
        is_administrador
        or getattr(user, "is_superuser", False)
        or perfil
        in (
            ProfissionalUsuario.PERFIL_ADMINISTRADOR,
            ProfissionalUsuario.PERFIL_RECEPCAO,
            ProfissionalUsuario.PERFIL_RECEPCIONISTA,
            ProfissionalUsuario.PERFIL_CAIXA,
        )
    )
    from .unificacao_service import acesso as acesso_unificacao

    unificacao = acesso_unificacao(user, loja_id)
    pode_editar_estoque = bool(
        is_administrador
        or getattr(user, "is_superuser", False)
        or perfil
        in (
            ProfissionalUsuario.PERFIL_ADMINISTRADOR,
            ProfissionalUsuario.PERFIL_RECEPCAO,
            ProfissionalUsuario.PERFIL_RECEPCIONISTA,
            ProfissionalUsuario.PERFIL_ESTOQUE,
        )
    )
    return {
        "user_display_name": resolve_user_display_name(user, professional_nome=professional_nome),
        "username": getattr(user, "username", "") or "",
        "professional_id": professional_id,
        "is_administrador": is_administrador,
        "perfil": perfil,
        "pode_ver_consulta": pode_ver_consulta,
        "pode_abrir_consultas": pode_abrir_consultas,
        "pode_ver_financeiro": pode_ver_financeiro,
        "pode_editar_estoque": pode_editar_estoque,
        "pode_importar_backup": pode_importar_backup,
        "pode_unificar_cadastros": unificacao["pode_unificar"],
        "pode_reverter_unificacao": unificacao["pode_reverter"],
        "pode_alterar_valor_procedimento": _pode_alterar_valor_procedimento(user, loja_id),
    }


def _pode_alterar_valor_procedimento(user, loja_id) -> bool:
    from .permissions import usuario_pode_alterar_valor_procedimento

    return usuario_pode_alterar_valor_procedimento(user, loja_id)
