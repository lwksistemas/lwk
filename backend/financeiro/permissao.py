"""A permissão vale no servidor. A tela esconder um botão não libera a API."""
from core.tenant_access import user_can_access_loja, user_is_loja_admin

CODIGOS_ANTIGOS = ("ver_painel", "ver_lancamentos", "lancar", "ver_relatorios", "configurar")

PERMISSOES = (
    ("ver_dashboard", "Visualizar dashboard"),
    ("ver_saldos", "Visualizar saldos bancários"),
    ("ver_lancamentos", "Visualizar lançamentos"),
    ("cadastrar_receitas", "Cadastrar receitas"),
    ("cadastrar_despesas", "Cadastrar despesas"),
    ("editar_lancamentos", "Editar lançamentos"),
    ("transferir", "Realizar transferências"),
    ("confirmar_pagamentos", "Confirmar pagamentos"),
    ("confirmar_recebimentos", "Confirmar recebimentos"),
    ("baixas_parciais", "Realizar baixas parciais"),
    ("cancelar", "Cancelar lançamentos"),
    ("estornar", "Realizar estornos"),
    ("gerenciar_series", "Gerenciar recorrências e parcelamentos"),
    ("gerenciar_contas", "Gerenciar contas bancárias"),
    ("gerenciar_categorias", "Gerenciar categorias e subcategorias"),
    ("ver_calendario", "Visualizar calendário"),
    ("ver_comprovantes", "Visualizar comprovantes"),
    ("anexar_comprovantes", "Anexar comprovantes"),
    ("gerenciar_usuarios", "Gerenciar usuários"),
    ("acessar_configuracoes", "Acessar configurações"),
    ("gerenciar_adequacao", "Gerenciar adequação de responsáveis"),
    ("ver_cartoes", "Visualizar cartões"),
    ("ver_limites", "Visualizar limites"),
    ("gerenciar_cartoes", "Cadastrar e editar cartões"),
    ("registrar_compras", "Registrar compras"),
    ("editar_compras", "Editar compras"),
    ("ver_faturas", "Visualizar faturas"),
    ("fechar_faturas", "Fechar faturas"),
    ("pagar_faturas", "Confirmar pagamentos de faturas"),
    ("estornar_cartoes", "Registrar estornos de cartões"),
    ("ver_historico_cartoes", "Visualizar histórico"),
    ("ver_proprios", "Visualizar os próprios registros"),
    ("ver_outros", "Visualizar registros de outros responsáveis"),
    ("ver_compartilhados", "Visualizar registros compartilhados"),
    ("ver_global", "Visualizar a visão Global"),
    ("editar_outros", "Cadastrar e editar registros de outros responsáveis"),
    ("ver_contas_outros", "Visualizar contas bancárias de outros responsáveis"),
    ("ver_cartoes_outros", "Visualizar cartões de outros responsáveis"),
    ("transferir_responsaveis", "Realizar transferências entre responsáveis"),
    ("importar_faturas", "Importar faturas"),
    ("ver_consolidado", "Consultar relatórios consolidados"),
)

GRUPOS_PERMISSAO = (
    ("dashboard", "Dashboard e consultas", (
        "ver_dashboard", "ver_saldos", "ver_lancamentos", "ver_calendario", "ver_comprovantes",
    )),
    ("lancamentos", "Lançamentos financeiros", (
        "cadastrar_receitas", "cadastrar_despesas", "editar_lancamentos", "transferir",
        "gerenciar_series", "anexar_comprovantes", "cancelar",
    )),
    ("pagamentos", "Pagamentos e recebimentos", (
        "confirmar_pagamentos", "confirmar_recebimentos", "baixas_parciais", "estornar",
    )),
    ("cadastros", "Cadastros financeiros", (
        "gerenciar_contas", "gerenciar_categorias",
    )),
    ("cartoes", "Cartões de crédito e faturas", (
        "ver_cartoes", "ver_limites", "gerenciar_cartoes", "registrar_compras", "editar_compras",
        "ver_faturas", "fechar_faturas", "pagar_faturas", "estornar_cartoes", "ver_historico_cartoes",
    )),
    ("visao", "Visão financeira e privacidade", (
        "ver_proprios", "ver_outros", "ver_compartilhados", "ver_global", "editar_outros",
        "ver_contas_outros", "ver_cartoes_outros", "transferir_responsaveis", "importar_faturas", "ver_consolidado",
    )),
    ("admin", "Administração e segurança", (
        "gerenciar_usuarios", "acessar_configuracoes", "gerenciar_adequacao",
    )),
)

FUTURAS = (
    ("investimentos", "Investimentos"),
    ("relatorios", "Relatórios"),
)

CODIGOS = CODIGOS_ANTIGOS + tuple(codigo for codigo, _rotulo in PERMISSOES) + tuple(codigo for codigo, _rotulo in FUTURAS)

VISAO_TODAS = (
    "ver_proprios", "ver_outros", "ver_compartilhados", "ver_global", "editar_outros",
    "ver_contas_outros", "ver_cartoes_outros", "transferir_responsaveis", "importar_faturas", "ver_consolidado",
)
VISAO_PROPRIA = ("ver_proprios",)
VER = ("ver_dashboard", "ver_saldos", "ver_lancamentos", "ver_calendario", "ver_comprovantes") + VISAO_PROPRIA
CARTOES_GESTOR = (
    "ver_cartoes", "ver_limites", "gerenciar_cartoes", "registrar_compras", "editar_compras",
    "ver_faturas", "fechar_faturas", "pagar_faturas", "estornar_cartoes", "ver_historico_cartoes",
)
CARTOES_OPERADOR = (
    "ver_cartoes", "ver_limites", "registrar_compras", "editar_compras", "ver_faturas", "ver_historico_cartoes",
)
CARTOES_CONSULTA = ("ver_cartoes", "ver_limites", "ver_faturas", "ver_historico_cartoes")
FINANCEIRO = (
    "ver_dashboard", "ver_saldos", "ver_lancamentos", "cadastrar_receitas", "cadastrar_despesas",
    "editar_lancamentos", "transferir", "confirmar_pagamentos", "confirmar_recebimentos",
    "baixas_parciais", "cancelar", "estornar", "gerenciar_series", "gerenciar_contas",
    "gerenciar_categorias", "ver_calendario", "ver_comprovantes", "anexar_comprovantes",
) + CARTOES_GESTOR + VISAO_TODAS
OPERADOR = (
    "ver_dashboard", "ver_saldos", "ver_lancamentos", "cadastrar_receitas", "cadastrar_despesas",
    "editar_lancamentos", "confirmar_pagamentos", "confirmar_recebimentos", "baixas_parciais",
    "ver_calendario", "ver_comprovantes", "anexar_comprovantes",
) + CARTOES_OPERADOR + VISAO_PROPRIA
ADMIN = FINANCEIRO + ("gerenciar_usuarios", "acessar_configuracoes", "gerenciar_adequacao")

PERFIS = {
    "administrador": ADMIN,
    "gestor": FINANCEIRO,
    "operador": OPERADOR,
    "consulta": VER + CARTOES_CONSULTA,
    "personalizado": (),
}

LEGADO = {
    "ver_dashboard": "ver_painel",
    "ver_saldos": "ver_painel",
    "ver_calendario": "ver_lancamentos",
    "ver_comprovantes": "ver_lancamentos",
    "cadastrar_receitas": "lancar",
    "cadastrar_despesas": "lancar",
    "editar_lancamentos": "lancar",
    "transferir": "lancar",
    "confirmar_pagamentos": "lancar",
    "confirmar_recebimentos": "lancar",
    "baixas_parciais": "lancar",
    "cancelar": "lancar",
    "estornar": "lancar",
    "gerenciar_series": "lancar",
    "anexar_comprovantes": "lancar",
    "gerenciar_contas": "configurar",
    "gerenciar_categorias": "configurar",
    "acessar_configuracoes": "configurar",
    "gerenciar_usuarios": "configurar",
    "relatorios": "ver_relatorios",
}


def loja_e_financeira(loja) -> bool:
    slug = ""
    tipo = getattr(loja, "tipo_loja", None)
    if tipo is not None:
        slug = (getattr(tipo, "slug", "") or "").strip().lower()
    if slug == "financeiro":
        return True
    nome = (getattr(tipo, "nome", "") or "").lower()
    return "financeiro" in nome and "clinica" not in nome


def marcas_do_perfil(perfil: str) -> dict[str, bool]:
    escolhidas = set(PERFIS.get(perfil, ()))
    marcas = {codigo: codigo in escolhidas for codigo, _rotulo in PERMISSOES}
    marcas.update({codigo: False for codigo, _rotulo in FUTURAS})
    return marcas


def sincronizar_antigas(marcas: dict[str, bool]) -> dict[str, bool]:
    completas = dict(marcas)
    completas["ver_painel"] = bool(marcas.get("ver_dashboard") or marcas.get("ver_saldos"))
    completas["ver_lancamentos"] = bool(marcas.get("ver_lancamentos"))
    completas["lancar"] = any(marcas.get(codigo) for codigo in (
        "cadastrar_receitas", "cadastrar_despesas", "editar_lancamentos", "transferir",
        "confirmar_pagamentos", "confirmar_recebimentos", "baixas_parciais", "cancelar",
        "estornar", "gerenciar_series", "anexar_comprovantes",
    ))
    completas["configurar"] = any(marcas.get(codigo) for codigo in (
        "gerenciar_contas", "gerenciar_categorias", "gerenciar_usuarios", "acessar_configuracoes",
    ))
    completas["ver_relatorios"] = bool(marcas.get("relatorios"))
    return completas


def _marca_da_loja(user, loja):
    """Lê a permissão no schema da loja, mesmo quando o login ainda não abriu o tenant."""
    from core.db_config import ensure_loja_database_config
    from tenants.middleware import (
        get_current_loja_id,
        get_current_tenant_db,
        set_current_loja_id,
        set_current_tenant_db,
    )

    from .models import PermissaoUsuario

    atual_loja = get_current_loja_id()
    atual_db = get_current_tenant_db()
    trocou = atual_loja != loja.id
    if trocou:
        nome = (getattr(loja, "database_name", None) or "").strip()
        if nome and nome != "default":
            if not ensure_loja_database_config(nome):
                return None
            set_current_tenant_db(nome)
        set_current_loja_id(loja.id)
    try:
        return PermissaoUsuario.objects.filter(user_id=user.id).first()
    finally:
        if trocou:
            set_current_tenant_db(atual_db)
            set_current_loja_id(atual_loja)


def pode(user, loja, codigo: str) -> bool:
    if codigo not in CODIGOS:
        return False
    if not user or not getattr(user, "is_active", False):
        return False
    if not user_can_access_loja(user, loja) or not loja_e_financeira(loja):
        return False
    if getattr(user, "is_superuser", False) or loja.owner_id == user.id:
        return True
    marca = _marca_da_loja(user, loja)
    if marca is None or not marca.ativo:
        return False
    if not (marca.perfil or "").strip():
        return bool(getattr(marca, LEGADO.get(codigo, codigo), False))
    if user_is_loja_admin(user, loja) and marca.perfil == "administrador":
        return codigo not in {item for item, _rotulo in FUTURAS}
    return bool(getattr(marca, codigo, False))


def usuario_ativo(user, loja) -> bool:
    if not user or not user.is_active or not loja_e_financeira(loja):
        return False
    if getattr(user, "is_superuser", False) or loja.owner_id == user.id:
        return True
    marca = _marca_da_loja(user, loja)
    return bool(marca and marca.ativo)
