"""Janela móvel das recorrências.

A rotina diária usa o worker geral do Django-Q. Não há container próprio.
A consulta da tela continua completando o que faltar.
"""
from __future__ import annotations

import logging
from datetime import date

from django.utils import timezone

from financeiro.models import GeracaoRecorrencia
from financeiro.serie_service import RecorrenciaIncompleta, garantir

logger = logging.getLogger(__name__)


def lojas_financeiras():
    from superadmin.models import Loja

    return (
        Loja.objects.using("default")
        .filter(is_active=True, database_created=True, tipo_loja__codigo="FINANC")
        .select_related("tipo_loja")
    )


def _abrir(loja) -> bool:
    from core.db_config import ensure_loja_database_config
    from tenants.middleware import set_current_loja_id, set_current_tenant_db

    if not loja.database_name or not ensure_loja_database_config(loja.database_name, conn_max_age=0):
        return False
    set_current_loja_id(loja.id)
    set_current_tenant_db(loja.database_name)
    return True


def _registrar(inicio, situacao: str, criadas: int, detalhe: str):
    GeracaoRecorrencia.objects.create(
        iniciado_em=inicio,
        situacao=situacao,
        criadas=criadas,
        detalhe=detalhe[:500],
    )


def preparar_leitura(hoje: date):
    """Completa a janela ao abrir o painel ou os avisos, sem derrubar a tela."""
    try:
        garantir(hoje)
    except Exception:
        logger.exception("Geração complementar do financeiro falhou")


def gerar_loja(hoje: date) -> dict:
    inicio = timezone.now()
    try:
        criadas = garantir(hoje, propagar=True)
    except RecorrenciaIncompleta:
        _registrar(inicio, "falha", 0, "Falha ao completar ocorrências. A próxima execução tenta de novo.")
        raise
    except Exception:
        _registrar(inicio, "falha", 0, "Falha inesperada. A próxima execução tenta de novo.")
        logger.exception("Falha na geração de recorrências")
        raise
    if criadas is None:
        _registrar(inicio, "em_andamento", 0, "Outra execução desta loja já estava em andamento.")
        return {"situacao": "em_andamento", "criadas": 0}
    _registrar(inicio, "ok", criadas, "")
    return {"situacao": "ok", "criadas": criadas}


def gerar_recorrencias(hoje: date | None = None) -> str:
    """Job diário. Uma loja com falha não impede as outras e volta na retentativa."""
    from tenants.middleware import set_current_loja_id, set_current_tenant_db

    dia = hoje or timezone.localdate()
    falhou = False
    for loja in lojas_financeiras():
        try:
            if not _abrir(loja):
                falhou = True
                logger.error("Loja financeira %s sem banco acessível para a recorrência", loja.id)
                continue
            gerar_loja(dia)
        except Exception:
            falhou = True
            logger.exception("Geração de recorrências da loja %s", loja.id)
        finally:
            set_current_loja_id(None)
            set_current_tenant_db("default")
    if falhou:
        raise RecorrenciaIncompleta("A geração diária ficou incompleta.")
    return "ok"
