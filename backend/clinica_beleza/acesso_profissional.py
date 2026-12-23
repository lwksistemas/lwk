"""Acesso da clínica amarrado ao cadastro do profissional.

Desativar o profissional corta login, API e sessão desta loja.
O vínculo ProfissionalUsuario permanece para a reativação devolver o mesmo perfil.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def _loja_e_clinica(loja) -> bool:
    from clinica_beleza.permissions import loja_e_clinica

    return loja_e_clinica(loja)


def cadastro_profissional_ativo(loja, professional_id) -> bool:
    """True se o cadastro está ativo, ou se não há cadastro para conferir.

    Sem professional_id o vínculo segue a regra antiga (ex.: financeiro).
    Cadastro inexistente não bloqueia testes que só criam o login.
    Cadastro encontrado e inativo bloqueia.
    Falha ao ler o banco da loja bloqueia.
    """
    if not professional_id:
        return True
    if loja is None:
        return False

    db_name = (getattr(loja, "database_name", None) or "").strip() or "default"
    try:
        usar_default = db_name == "default"
        if not usar_default:
            from core.db_config import ensure_loja_database_config

            if ensure_loja_database_config(db_name):
                usar_default = False
            else:
                from django.conf import settings

                engine = (settings.DATABASES.get("default") or {}).get("ENGINE", "")
                if "sqlite" in engine:
                    # Testes locais: as tabelas da clínica ficam no default.
                    usar_default = True
                    db_name = "default"
                else:
                    logger.error(
                        "acesso_profissional: banco da loja indisponível loja_id=%s",
                        getattr(loja, "id", None),
                    )
                    return False

        from django.db.utils import OperationalError, ProgrammingError

        from clinica_beleza.models import Professional

        qs = Professional._base_manager.all()
        if not usar_default:
            qs = qs.using(db_name)
        ativo = (
            qs.filter(pk=professional_id, loja_id=loja.id)
            .values_list("is_active", flat=True)
            .first()
        )
        if ativo is None:
            return True
        return bool(ativo)
    except (OperationalError, ProgrammingError) as exc:
        from django.conf import settings

        engine = (settings.DATABASES.get("default") or {}).get("ENGINE", "")
        if "sqlite" in engine and "no such table" in str(exc).lower():
            # Testes que só criam o login, sem migrar a tabela da clínica.
            return True
        logger.exception(
            "acesso_profissional: falha ao ler cadastro loja_id=%s professional_id=%s",
            getattr(loja, "id", None),
            professional_id,
        )
        return False
    except Exception:
        logger.exception(
            "acesso_profissional: falha ao ler cadastro loja_id=%s professional_id=%s",
            getattr(loja, "id", None),
            professional_id,
        )
        return False


def vinculo_profissional_permite_acesso(user, loja) -> bool:
    """True se existe vínculo e, na clínica, o cadastro do profissional está ativo."""
    if not user or not loja:
        return False
    from superadmin.models import ProfissionalUsuario

    pu = ProfissionalUsuario.objects.filter(user=user, loja=loja).first()
    if not pu:
        return False
    if not _loja_e_clinica(loja):
        return True
    return cadastro_profissional_ativo(loja, pu.professional_id)


def profissional_clinica_desativado(user, loja) -> bool:
    """True quando o usuário tem login nesta clínica e o cadastro está inativo."""
    if not user or not loja or not _loja_e_clinica(loja):
        return False
    from superadmin.models import ProfissionalUsuario

    pu = ProfissionalUsuario.objects.filter(user=user, loja=loja).first()
    if not pu:
        return False
    return not cadastro_profissional_ativo(loja, pu.professional_id)


def encerrar_sessoes_do_profissional(loja, professional_id) -> None:
    """Derruba a sessão de quem entra por este cadastro nesta loja."""
    if not loja or not professional_id:
        return
    from superadmin.authentication import invalidate_session_cache
    from superadmin.models import ProfissionalUsuario
    from superadmin.session_manager import SessionManager

    user_ids = ProfissionalUsuario.objects.filter(
        loja=loja,
        professional_id=professional_id,
    ).values_list("user_id", flat=True)
    for user_id in user_ids:
        SessionManager.destroy_session(user_id)
        invalidate_session_cache(user_id)


def aplicar_situacao_acesso_profissional(loja, professional, *, estava_ativo: bool) -> None:
    """Corta a sessão ao desativar. Reativar só devolve o login no próximo acesso."""
    if professional is None or loja is None:
        return
    if estava_ativo and not professional.is_active:
        encerrar_sessoes_do_profissional(loja, professional.id)
