"""Utilitários compartilhados para comandos ensure_* (schemas multi-tenant).
"""
import logging
from collections.abc import Iterable
from contextlib import suppress

from django.db import connections

from core.schema_checks import column_exists, is_sqlite, table_exists
from superadmin.models import Loja

logger = logging.getLogger(__name__)

CONSULTA_TABLE = "clinica_beleza_consultas"
PRODUTO_ESTOQUE_TABLE = "clinica_beleza_produtoestoque"
CONSULTA_PRODUTO_TABLE = "clinica_beleza_consultaprodutoutilizado"
MIGRATION_CONSULTA_PRODUTO = "0034_consulta_produto_numero_nota"
MIGRATION_RETORNO_GRATUITO = "0047_retorno_gratuito_agenda"
MIGRATION_PATIENT_FOTO_URL = "0048_patient_foto_url"
MIGRATION_PATIENT_ANAMNESE = "0019_consulta_anamnese_evolucao"
MIGRATION_ORCAMENTO = "0077_orcamento_consulta"
MIGRATION_ORCAMENTO_ITEM_LOJA = "0078_orcamento_item_loja_id"
MIGRATION_ORCAMENTO_DECISAO = "0126_orcamento_decisao"
MIGRATION_PATIENT_PRAZO = "0081_patient_prazo_pagamento"
MIGRATION_PAYMENT_VENCIMENTO = "0082_payment_data_vencimento"
MIGRATION_PROTOCOLO_COMERCIAL = "0084_protocolo_comercial"
PATIENT_TABLE = "clinica_beleza_patient"
PAYMENT_TABLE = "clinica_beleza_payment"
PROFESSIONAL_TABLE = "clinica_beleza_professional"
PROCEDURE_TABLE = "clinica_beleza_procedure"
ANAMNESE_TABLE = "clinica_beleza_anamneses"
ORCAMENTO_CONSULTA_TABLE = "clinica_beleza_orcamento_consulta"
ORCAMENTO_ITEM_TABLE = "clinica_beleza_orcamento_item"


def _record_clinica_migration(cursor, name: str) -> None:
    cursor.execute(
        """
        INSERT INTO django_migrations (app, name, applied)
        SELECT 'clinica_beleza', %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = 'clinica_beleza' AND name = %s
        )
        """,
        [name, name],
    )


def _fk_id_type(cursor, table: str) -> str:
    """INTEGER/BIGINT da PK da tabela pai — lojas antigas usam INTEGER."""
    if is_sqlite(cursor):
        return "INTEGER"
    cursor.execute(
        """
        SELECT data_type
        FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = %s
          AND column_name = 'id'
        LIMIT 1
        """,
        [table],
    )
    row = cursor.fetchone()
    if row and str(row[0]).lower() == "bigint":
        return "BIGINT"
    return "INTEGER"


def ensure_consulta_produto_utilizado_table(cursor) -> bool:
    """Cria clinica_beleza_consultaprodutoutilizado se ausente no schema atual.
    Retorna True quando a tabela existe ou foi criada com sucesso.
    """
    if table_exists(cursor, CONSULTA_PRODUTO_TABLE):
        return True
    if not table_exists(cursor, CONSULTA_TABLE):
        logger.warning("ensure_consulta_produto: tabela %s ausente", CONSULTA_TABLE)
        return False
    if not table_exists(cursor, PRODUTO_ESTOQUE_TABLE):
        logger.warning("ensure_consulta_produto: tabela %s ausente", PRODUTO_ESTOQUE_TABLE)
        return False

    cursor.execute(f"""
        CREATE TABLE {CONSULTA_PRODUTO_TABLE} (
            id BIGSERIAL PRIMARY KEY,
            loja_id INTEGER NOT NULL,
            quantidade NUMERIC(10, 2) NOT NULL,
            lote VARCHAR(50) NOT NULL DEFAULT '',
            validade DATE NULL,
            estoque_baixado BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            consulta_id BIGINT NOT NULL
                REFERENCES {CONSULTA_TABLE}(id) ON DELETE CASCADE,
            produto_id BIGINT NOT NULL
                REFERENCES {PRODUTO_ESTOQUE_TABLE}(id) ON DELETE RESTRICT
        )
    """)
    cursor.execute(
        f"CREATE INDEX IF NOT EXISTS {CONSULTA_PRODUTO_TABLE}_loja_id_idx "
        f"ON {CONSULTA_PRODUTO_TABLE} (loja_id)",
    )
    cursor.execute(
        """
        INSERT INTO django_migrations (app, name, applied)
        SELECT 'clinica_beleza', %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = 'clinica_beleza' AND name = %s
        )
        """,
        [MIGRATION_CONSULTA_PRODUTO, MIGRATION_CONSULTA_PRODUTO],
    )
    return True


def ensure_retorno_gratuito_tables(cursor) -> bool:
    """Cria tabelas/colunas de retorno gratuito no schema atual (IF NOT EXISTS)."""
    if not table_exists(cursor, "clinica_beleza_appointment"):
        logger.warning("ensure_retorno: tabela clinica_beleza_appointment ausente")
        return False

    if not table_exists(cursor, "clinica_beleza_agenda_retorno_config"):
        cursor.execute("""
            CREATE TABLE clinica_beleza_agenda_retorno_config (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                retorno_procedimento_ativo BOOLEAN NOT NULL DEFAULT FALSE,
                retorno_consulta_ativo BOOLEAN NOT NULL DEFAULT FALSE,
                dias_retorno_consulta INTEGER NOT NULL DEFAULT 30
                    CHECK (dias_retorno_consulta >= 0),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_agenda_retorno_config_loja_id_idx "
            "ON clinica_beleza_agenda_retorno_config (loja_id)",
        )

    if not table_exists(cursor, "clinica_beleza_retorno_procedimento_regra"):
        if not table_exists(cursor, "clinica_beleza_procedure"):
            logger.warning(
                "ensure_retorno: tabela clinica_beleza_procedure ausente — regras por procedimento omitidas",
            )
        else:
            cursor.execute("""
            CREATE TABLE clinica_beleza_retorno_procedimento_regra (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                dias_retorno INTEGER NOT NULL CHECK (dias_retorno >= 1),
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                procedure_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_procedure(id) ON DELETE CASCADE,
                CONSTRAINT uniq_retorno_procedimento_loja
                    UNIQUE (procedure_id, loja_id)
            )
        """)
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS clinica_beleza_retorno_procedimento_regra_loja_id_idx "
                "ON clinica_beleza_retorno_procedimento_regra (loja_id)",
            )

    if (
        table_exists(cursor, "clinica_beleza_agenda_retorno_config")
        and not column_exists(cursor, "clinica_beleza_agenda_retorno_config", "taxa_avaliacao")
    ):
        cursor.execute(
            "ALTER TABLE clinica_beleza_agenda_retorno_config "
            "ADD COLUMN taxa_avaliacao NUMERIC(10, 2) NULL",
        )

    if (
        not column_exists(cursor, "clinica_beleza_appointment", "retorno_procedure_id")
        and table_exists(cursor, "clinica_beleza_procedure")
    ):
        cursor.execute("""
            ALTER TABLE clinica_beleza_appointment
            ADD COLUMN retorno_procedure_id BIGINT NULL
            REFERENCES clinica_beleza_procedure(id) ON DELETE SET NULL
        """)

    if table_exists(cursor, CONSULTA_TABLE):
        if not column_exists(cursor, CONSULTA_TABLE, "retorno_gratuito"):
            cursor.execute(
                f"ALTER TABLE {CONSULTA_TABLE} "
                "ADD COLUMN retorno_gratuito BOOLEAN NOT NULL DEFAULT FALSE",
            )
        if not column_exists(cursor, CONSULTA_TABLE, "retorno_tipo"):
            cursor.execute(
                f"ALTER TABLE {CONSULTA_TABLE} "
                "ADD COLUMN retorno_tipo VARCHAR(20) NOT NULL DEFAULT ''",
            )

    cursor.execute(
        """
        INSERT INTO django_migrations (app, name, applied)
        SELECT 'clinica_beleza', %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = 'clinica_beleza' AND name = %s
        )
        """,
        [MIGRATION_RETORNO_GRATUITO, MIGRATION_RETORNO_GRATUITO],
    )
    return True


def ensure_patient_foto_url_column(cursor) -> bool:
    """Adiciona foto_url em clinica_beleza_patient se ausente no schema atual."""
    if not table_exists(cursor, PATIENT_TABLE):
        logger.warning("ensure_patient_foto_url: tabela %s ausente", PATIENT_TABLE)
        return False
    if not column_exists(cursor, PATIENT_TABLE, "foto_url"):
        cursor.execute(
            f"ALTER TABLE {PATIENT_TABLE} ADD COLUMN foto_url VARCHAR(500) NOT NULL DEFAULT ''",
        )
    cursor.execute(
        """
        INSERT INTO django_migrations (app, name, applied)
        SELECT 'clinica_beleza', %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = 'clinica_beleza' AND name = %s
        )
        """,
        [MIGRATION_PATIENT_FOTO_URL, MIGRATION_PATIENT_FOTO_URL],
    )
    return True


def ensure_patient_prazo_columns(cursor) -> bool:
    """Adiciona colunas de política de prazo de pagamento em clinica_beleza_patient."""
    if not table_exists(cursor, PATIENT_TABLE):
        logger.warning("ensure_patient_prazo: tabela %s ausente", PATIENT_TABLE)
        return False
    if not column_exists(cursor, PATIENT_TABLE, "prazo_pagamento_modo"):
        cursor.execute(
            f"ALTER TABLE {PATIENT_TABLE} ADD COLUMN prazo_pagamento_modo VARCHAR(20) NOT NULL DEFAULT ''",
        )
    if not column_exists(cursor, PATIENT_TABLE, "prazo_pagamento_dias"):
        cursor.execute(
            f"ALTER TABLE {PATIENT_TABLE} ADD COLUMN prazo_pagamento_dias SMALLINT NULL",
        )
    if not column_exists(cursor, PATIENT_TABLE, "prazo_pagamento_dia_mes"):
        cursor.execute(
            f"ALTER TABLE {PATIENT_TABLE} ADD COLUMN prazo_pagamento_dia_mes SMALLINT NULL",
        )
    cursor.execute(
        """
        INSERT INTO django_migrations (app, name, applied)
        SELECT 'clinica_beleza', %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = 'clinica_beleza' AND name = %s
        )
        """,
        [MIGRATION_PATIENT_PRAZO, MIGRATION_PATIENT_PRAZO],
    )
    return True


def ensure_payment_vencimento_column(cursor) -> bool:
    """Adiciona coluna data_vencimento em clinica_beleza_payment (contas a receber a prazo)."""
    if not table_exists(cursor, PAYMENT_TABLE):
        logger.warning("ensure_payment_vencimento: tabela %s ausente", PAYMENT_TABLE)
        return False
    if not column_exists(cursor, PAYMENT_TABLE, "data_vencimento"):
        cursor.execute(
            f"ALTER TABLE {PAYMENT_TABLE} ADD COLUMN data_vencimento DATE NULL",
        )
    cursor.execute(
        f"CREATE INDEX IF NOT EXISTS cb_payment_venc_idx "
        f"ON {PAYMENT_TABLE} (loja_id, status, data_vencimento)",
    )
    cursor.execute(
        """
        INSERT INTO django_migrations (app, name, applied)
        SELECT 'clinica_beleza', %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = 'clinica_beleza' AND name = %s
        )
        """,
        [MIGRATION_PAYMENT_VENCIMENTO, MIGRATION_PAYMENT_VENCIMENTO],
    )
    return True


def ensure_patient_anamnese_table(cursor) -> bool:
    """Cria clinica_beleza_anamneses se ausente no schema atual."""
    if table_exists(cursor, ANAMNESE_TABLE):
        return True
    if not table_exists(cursor, PATIENT_TABLE):
        logger.warning("ensure_patient_anamnese: tabela %s ausente", PATIENT_TABLE)
        return False

    cursor.execute(f"""
        CREATE TABLE {ANAMNESE_TABLE} (
            id BIGSERIAL PRIMARY KEY,
            loja_id INTEGER NOT NULL,
            queixa_principal TEXT NOT NULL DEFAULT '',
            historico_medico TEXT NOT NULL DEFAULT '',
            medicamentos_uso TEXT NOT NULL DEFAULT '',
            alergias TEXT NOT NULL DEFAULT '',
            condicoes_clinicas TEXT NOT NULL DEFAULT '',
            tipo_pele TEXT NOT NULL DEFAULT '',
            pressao_arterial TEXT NOT NULL DEFAULT '',
            peso NUMERIC(5, 2) NULL,
            altura NUMERIC(4, 2) NULL,
            observacoes TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            patient_id BIGINT NOT NULL UNIQUE REFERENCES {PATIENT_TABLE}(id) ON DELETE CASCADE
        )
    """)
    cursor.execute(
        """
        INSERT INTO django_migrations (app, name, applied)
        SELECT 'clinica_beleza', %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = 'clinica_beleza' AND name = %s
        )
        """,
        [MIGRATION_PATIENT_ANAMNESE, MIGRATION_PATIENT_ANAMNESE],
    )
    return True


def _ensure_orcamento_item_loja_id(cursor) -> None:
    """ADD COLUMN + copia do pai. Nunca DROP/DELETE."""
    if not table_exists(cursor, ORCAMENTO_ITEM_TABLE):
        return
    if not column_exists(cursor, ORCAMENTO_ITEM_TABLE, "loja_id"):
        cursor.execute(f"ALTER TABLE {ORCAMENTO_ITEM_TABLE} ADD COLUMN loja_id INTEGER")
    if table_exists(cursor, ORCAMENTO_CONSULTA_TABLE):
        cursor.execute(f"""
            UPDATE {ORCAMENTO_ITEM_TABLE} AS i
            SET loja_id = o.loja_id
            FROM {ORCAMENTO_CONSULTA_TABLE} AS o
            WHERE i.orcamento_id = o.id
              AND i.loja_id IS NULL
        """)
    cursor.execute(
        f"CREATE INDEX IF NOT EXISTS {ORCAMENTO_ITEM_TABLE}_loja_id_idx "
        f"ON {ORCAMENTO_ITEM_TABLE} (loja_id)",
    )
    _record_clinica_migration(cursor, MIGRATION_ORCAMENTO_ITEM_LOJA)


def _ensure_orcamento_decisao_fields(cursor) -> None:
    """Colunas de auditoria de aceitação/recusa. Nunca DROP/DELETE."""
    if not table_exists(cursor, ORCAMENTO_CONSULTA_TABLE):
        return
    if not column_exists(cursor, ORCAMENTO_CONSULTA_TABLE, "decisao_em"):
        cursor.execute(
            f"ALTER TABLE {ORCAMENTO_CONSULTA_TABLE} ADD COLUMN decisao_em TIMESTAMPTZ NULL",
        )
    if not column_exists(cursor, ORCAMENTO_CONSULTA_TABLE, "decisao_por"):
        cursor.execute(
            f"ALTER TABLE {ORCAMENTO_CONSULTA_TABLE} "
            f"ADD COLUMN decisao_por VARCHAR(150) NOT NULL DEFAULT ''",
        )
    if not column_exists(cursor, ORCAMENTO_CONSULTA_TABLE, "decisao_origem"):
        cursor.execute(
            f"ALTER TABLE {ORCAMENTO_CONSULTA_TABLE} "
            f"ADD COLUMN decisao_origem VARCHAR(20) NOT NULL DEFAULT ''",
        )
    _record_clinica_migration(cursor, MIGRATION_ORCAMENTO_DECISAO)


DOCUMENT_TEMPLATE_TABLE = "clinica_beleza_document_templates"


def ensure_document_template_descricao_column(cursor) -> bool:
    """Garante coluna descricao em clinica_beleza_document_templates."""
    if not table_exists(cursor, DOCUMENT_TEMPLATE_TABLE):
        return False
    if column_exists(cursor, DOCUMENT_TEMPLATE_TABLE, "descricao"):
        return False
    cursor.execute(
        f"ALTER TABLE {DOCUMENT_TEMPLATE_TABLE} "
        "ADD COLUMN descricao TEXT NOT NULL DEFAULT ''",
    )
    return True


def ensure_document_template_descricao_for_tenant() -> bool:
    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    if not tenant_db or tenant_db == "default":
        return True
    try:
        conn = connections[tenant_db]
        with conn.cursor() as cursor:
            return ensure_document_template_descricao_column(cursor)
    except Exception as exc:
        logger.exception("ensure_document_template_descricao_for_tenant falhou: %s", exc)
        return False


def ensure_orcamento_tables(cursor) -> bool:
    """Cria tabelas de orçamento da consulta se ausentes no schema atual."""
    consulta_ok = table_exists(cursor, ORCAMENTO_CONSULTA_TABLE)
    item_ok = table_exists(cursor, ORCAMENTO_ITEM_TABLE)
    if consulta_ok and item_ok:
        _ensure_orcamento_item_loja_id(cursor)
        _ensure_orcamento_decisao_fields(cursor)
        _record_clinica_migration(cursor, MIGRATION_ORCAMENTO)
        return True

    if not table_exists(cursor, CONSULTA_TABLE):
        logger.warning("ensure_orcamento: tabela %s ausente", CONSULTA_TABLE)
        return False
    if not table_exists(cursor, PATIENT_TABLE):
        logger.warning("ensure_orcamento: tabela %s ausente", PATIENT_TABLE)
        return False
    if not table_exists(cursor, PROFESSIONAL_TABLE):
        logger.warning("ensure_orcamento: tabela %s ausente", PROFESSIONAL_TABLE)
        return False
    if not table_exists(cursor, PROCEDURE_TABLE):
        logger.warning("ensure_orcamento: tabela %s ausente", PROCEDURE_TABLE)
        return False

    consulta_id_type = _fk_id_type(cursor, CONSULTA_TABLE)
    patient_id_type = _fk_id_type(cursor, PATIENT_TABLE)
    professional_id_type = _fk_id_type(cursor, PROFESSIONAL_TABLE)
    procedure_id_type = _fk_id_type(cursor, PROCEDURE_TABLE)
    orcamento_pk_type = _fk_id_type(cursor, ORCAMENTO_CONSULTA_TABLE) if consulta_ok else "BIGINT"

    if not consulta_ok:
        cursor.execute(f"""
            CREATE TABLE {ORCAMENTO_CONSULTA_TABLE} (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                observacoes TEXT NOT NULL DEFAULT '',
                valor_total NUMERIC(10, 2) NOT NULL DEFAULT 0,
                validade_dias INTEGER NOT NULL DEFAULT 30,
                status VARCHAR(20) NOT NULL DEFAULT 'RASCUNHO',
                enviado_email BOOLEAN NOT NULL DEFAULT FALSE,
                enviado_whatsapp BOOLEAN NOT NULL DEFAULT FALSE,
                data_envio TIMESTAMPTZ NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                consulta_id {consulta_id_type} NOT NULL
                    REFERENCES {CONSULTA_TABLE}(id) ON DELETE CASCADE,
                patient_id {patient_id_type} NOT NULL
                    REFERENCES {PATIENT_TABLE}(id) ON DELETE CASCADE,
                professional_id {professional_id_type} NULL
                    REFERENCES {PROFESSIONAL_TABLE}(id) ON DELETE SET NULL
            )
        """)
        cursor.execute(
            f"CREATE INDEX IF NOT EXISTS {ORCAMENTO_CONSULTA_TABLE}_loja_id_idx "
            f"ON {ORCAMENTO_CONSULTA_TABLE} (loja_id)",
        )
        cursor.execute(
            f"CREATE INDEX IF NOT EXISTS {ORCAMENTO_CONSULTA_TABLE}_consulta_id_idx "
            f"ON {ORCAMENTO_CONSULTA_TABLE} (consulta_id)",
        )
        orcamento_pk_type = "BIGINT"

    if not item_ok:
        cursor.execute(f"""
            CREATE TABLE {ORCAMENTO_ITEM_TABLE} (
                id BIGSERIAL PRIMARY KEY,
                nome_procedimento VARCHAR(200) NOT NULL,
                descricao_procedimento TEXT NOT NULL DEFAULT '',
                valor_original NUMERIC(10, 2) NOT NULL,
                valor_customizado NUMERIC(10, 2) NOT NULL,
                quantidade INTEGER NOT NULL DEFAULT 1,
                observacao_item TEXT NOT NULL DEFAULT '',
                orcamento_id {orcamento_pk_type} NOT NULL
                    REFERENCES {ORCAMENTO_CONSULTA_TABLE}(id) ON DELETE CASCADE,
                procedure_id {procedure_id_type} NULL
                    REFERENCES {PROCEDURE_TABLE}(id) ON DELETE SET NULL,
                loja_id INTEGER NOT NULL
            )
        """)
        cursor.execute(
            f"CREATE INDEX IF NOT EXISTS {ORCAMENTO_ITEM_TABLE}_orcamento_id_idx "
            f"ON {ORCAMENTO_ITEM_TABLE} (orcamento_id)",
        )
        cursor.execute(
            f"CREATE INDEX IF NOT EXISTS {ORCAMENTO_ITEM_TABLE}_loja_id_idx "
            f"ON {ORCAMENTO_ITEM_TABLE} (loja_id)",
        )

    _ensure_orcamento_item_loja_id(cursor)
    _ensure_orcamento_decisao_fields(cursor)
    _record_clinica_migration(cursor, MIGRATION_ORCAMENTO)
    return True


def ensure_patient_anamnese_for_tenant() -> bool:
    """Garante tabela de anamnese no tenant da requisição atual."""
    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    if not tenant_db or tenant_db == "default":
        return True
    try:
        conn = connections[tenant_db]
        with conn.cursor() as cursor:
            return ensure_patient_anamnese_table(cursor)
    except Exception as exc:
        logger.exception("ensure_patient_anamnese_for_tenant falhou: %s", exc)
        return False


def ensure_patient_foto_url_for_tenant() -> bool:
    """Garante coluna foto_url no tenant da requisição atual."""
    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    if not tenant_db or tenant_db == "default":
        return True
    try:
        conn = connections[tenant_db]
        with conn.cursor() as cursor:
            return ensure_patient_foto_url_column(cursor)
    except Exception as exc:
        logger.exception("ensure_patient_foto_url_for_tenant falhou: %s", exc)
        return False


def ensure_patient_prazo_for_tenant() -> bool:
    """Garante colunas de prazo de pagamento no tenant da requisição atual."""
    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    if not tenant_db or tenant_db == "default":
        return True
    try:
        conn = connections[tenant_db]
        with conn.cursor() as cursor:
            return ensure_patient_prazo_columns(cursor)
    except Exception as exc:
        logger.exception("ensure_patient_prazo_for_tenant falhou: %s", exc)
        return False


def ensure_payment_vencimento_for_tenant() -> bool:
    """Garante coluna data_vencimento no tenant da requisição atual."""
    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    if not tenant_db or tenant_db == "default":
        return True
    try:
        conn = connections[tenant_db]
        with conn.cursor() as cursor:
            return ensure_payment_vencimento_column(cursor)
    except Exception as exc:
        logger.exception("ensure_payment_vencimento_for_tenant falhou: %s", exc)
        return False


def ensure_retorno_gratuito_for_tenant() -> bool:
    """Garante schema de retorno no tenant da requisição atual."""
    from tenants.middleware import get_current_tenant_db

    tenant_db = get_current_tenant_db()
    if not tenant_db or tenant_db == "default":
        return True
    try:
        conn = connections[tenant_db]
        with conn.cursor() as cursor:
            return ensure_retorno_gratuito_tables(cursor)
    except Exception as exc:
        logger.exception("ensure_retorno_gratuito_for_tenant falhou: %s", exc)
        return False


def ensure_protocolo_comercial(cursor) -> bool:
    """Colunas e tabelas do protocolo comercial (IF NOT EXISTS). Não apaga dados."""
    if not table_exists(cursor, "clinica_beleza_protocolos"):
        logger.warning("ensure_protocolo_comercial: tabela clinica_beleza_protocolos ausente")
        return False
    if not table_exists(cursor, "clinica_beleza_appointment"):
        logger.warning("ensure_protocolo_comercial: tabela clinica_beleza_appointment ausente")
        return False

    colunas_protocolo = (
        ("sessoes", "INTEGER NOT NULL DEFAULT 1"),
        ("intervalo_quantidade", "INTEGER NOT NULL DEFAULT 1"),
        ("intervalo_unidade", "VARCHAR(10) NOT NULL DEFAULT 'dias'"),
        ("valor", "NUMERIC(10,2) NOT NULL DEFAULT 0"),
    )
    for nome, tipo in colunas_protocolo:
        if not column_exists(cursor, "clinica_beleza_protocolos", nome):
            cursor.execute(
                f"ALTER TABLE clinica_beleza_protocolos ADD COLUMN {nome} {tipo}",
            )

    if (
        table_exists(cursor, PRODUTO_ESTOQUE_TABLE)
        and not table_exists(cursor, "clinica_beleza_protocolo_produto")
    ):
        cursor.execute("""
            CREATE TABLE clinica_beleza_protocolo_produto (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                quantidade NUMERIC(10,2) NOT NULL,
                produto_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_produtoestoque(id) ON DELETE RESTRICT,
                protocol_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_protocolos(id) ON DELETE CASCADE,
                CONSTRAINT cb_protocolo_produto_uniq UNIQUE (protocol_id, produto_id)
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_protocolo_produto_loja_id_idx "
            "ON clinica_beleza_protocolo_produto (loja_id)",
        )

    if (
        table_exists(cursor, PATIENT_TABLE)
        and table_exists(cursor, PROFESSIONAL_TABLE)
        and table_exists(cursor, "clinica_beleza_locais_atendimento")
        and not table_exists(cursor, "clinica_beleza_protocolo_contrato")
    ):
        cursor.execute("""
            CREATE TABLE clinica_beleza_protocolo_contrato (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                forma_cobranca VARCHAR(20) NOT NULL,
                valor_total NUMERIC(10,2) NOT NULL,
                data_inicio TIMESTAMPTZ NOT NULL,
                sessoes INTEGER NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                local_atendimento_id BIGINT NULL
                    REFERENCES clinica_beleza_locais_atendimento(id) ON DELETE SET NULL,
                patient_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_patient(id) ON DELETE CASCADE,
                professional_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_professional(id) ON DELETE RESTRICT,
                protocol_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_protocolos(id) ON DELETE RESTRICT
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_protocolo_contrato_loja_id_idx "
            "ON clinica_beleza_protocolo_contrato (loja_id)",
        )

    if (
        table_exists(cursor, "clinica_beleza_protocolo_contrato")
        and not column_exists(cursor, "clinica_beleza_appointment", "protocolo_contrato_id")
    ):
        cursor.execute("""
            ALTER TABLE clinica_beleza_appointment
            ADD COLUMN protocolo_contrato_id BIGINT NULL
            REFERENCES clinica_beleza_protocolo_contrato(id) ON DELETE SET NULL
        """)
    if not column_exists(cursor, "clinica_beleza_appointment", "sessao_numero"):
        cursor.execute(
            "ALTER TABLE clinica_beleza_appointment ADD COLUMN sessao_numero INTEGER NULL",
        )

    pronto = (
        column_exists(cursor, "clinica_beleza_protocolos", "sessoes")
        and column_exists(cursor, "clinica_beleza_protocolos", "valor")
        and table_exists(cursor, "clinica_beleza_protocolo_produto")
        and table_exists(cursor, "clinica_beleza_protocolo_contrato")
        and column_exists(cursor, "clinica_beleza_appointment", "protocolo_contrato_id")
        and column_exists(cursor, "clinica_beleza_appointment", "sessao_numero")
    )
    if not pronto:
        return False

    _ensure_protocolo_personalizado(cursor)

    cursor.execute(
        """
        INSERT INTO django_migrations (app, name, applied)
        SELECT 'clinica_beleza', %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = 'clinica_beleza' AND name = %s
        )
        """,
        [MIGRATION_PROTOCOLO_COMERCIAL, MIGRATION_PROTOCOLO_COMERCIAL],
    )
    return True


def _ensure_protocolo_personalizado(cursor) -> None:
    """Colunas e tabelas do protocolo montado na ficha da cliente. Não apaga dados."""
    if not table_exists(cursor, "clinica_beleza_protocolo_contrato"):
        return
    cursor.execute(
        "ALTER TABLE clinica_beleza_protocolo_contrato ALTER COLUMN protocol_id DROP NOT NULL",
    )
    cursor.execute(
        "ALTER TABLE clinica_beleza_protocolo_contrato ALTER COLUMN professional_id DROP NOT NULL",
    )
    cursor.execute(
        "ALTER TABLE clinica_beleza_protocolo_contrato ALTER COLUMN data_inicio DROP NOT NULL",
    )
    colunas = (
        ("nome", "VARCHAR(200) NOT NULL DEFAULT ''"),
        ("valor_bruto", "NUMERIC(10,2) NOT NULL DEFAULT 0"),
        ("desconto_tipo", "VARCHAR(20) NOT NULL DEFAULT ''"),
        ("desconto_valor", "NUMERIC(10,2) NOT NULL DEFAULT 0"),
        ("tempo_minutos", "INTEGER NULL"),
        ("intervalo_quantidade", "INTEGER NULL"),
        ("intervalo_unidade", "VARCHAR(10) NOT NULL DEFAULT ''"),
    )
    for nome, tipo in colunas:
        if not column_exists(cursor, "clinica_beleza_protocolo_contrato", nome):
            cursor.execute(
                f"ALTER TABLE clinica_beleza_protocolo_contrato ADD COLUMN {nome} {tipo}",
            )
    if not table_exists(cursor, "clinica_beleza_protocolo_contrato_procedimento"):
        cursor.execute("""
            CREATE TABLE clinica_beleza_protocolo_contrato_procedimento (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                valor NUMERIC(10,2) NOT NULL,
                quantidade INTEGER NOT NULL DEFAULT 1,
                contrato_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_protocolo_contrato(id) ON DELETE CASCADE,
                procedure_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_procedure(id) ON DELETE RESTRICT,
                CONSTRAINT cb_protocolo_contrato_proc_uniq UNIQUE (contrato_id, procedure_id)
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_protocolo_contrato_procedimento_loja_id_idx "
            "ON clinica_beleza_protocolo_contrato_procedimento (loja_id)",
        )
    if not column_exists(cursor, "clinica_beleza_protocolo_contrato_procedimento", "quantidade"):
        cursor.execute(
            "ALTER TABLE clinica_beleza_protocolo_contrato_procedimento "
            "ADD COLUMN quantidade INTEGER NOT NULL DEFAULT 1",
        )
    if not column_exists(cursor, "clinica_beleza_protocolo_contrato", "composicao_version"):
        cursor.execute(
            "ALTER TABLE clinica_beleza_protocolo_contrato "
            "ADD COLUMN composicao_version SMALLINT NOT NULL DEFAULT 1",
        )
    if not column_exists(cursor, "clinica_beleza_appointment_procedures", "quantidade"):
        cursor.execute(
            "ALTER TABLE clinica_beleza_appointment_procedures "
            "ADD COLUMN quantidade INTEGER NOT NULL DEFAULT 1",
        )
    if not table_exists(cursor, "clinica_beleza_protocolo_contrato_sessao_proc"):
        cursor.execute("""
            CREATE TABLE clinica_beleza_protocolo_contrato_sessao_proc (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                sessao_numero INTEGER NOT NULL,
                quantidade INTEGER NOT NULL DEFAULT 1,
                contrato_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_protocolo_contrato(id) ON DELETE CASCADE,
                procedure_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_procedure(id) ON DELETE RESTRICT,
                CONSTRAINT cb_protocolo_contrato_sessao_proc_uniq
                    UNIQUE (contrato_id, sessao_numero, procedure_id)
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_protocolo_contrato_sessao_proc_loja_id_idx "
            "ON clinica_beleza_protocolo_contrato_sessao_proc (loja_id)",
        )
    if not table_exists(cursor, "clinica_beleza_protocolo_contrato_produto"):
        cursor.execute("""
            CREATE TABLE clinica_beleza_protocolo_contrato_produto (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                quantidade NUMERIC(10,2) NOT NULL,
                contrato_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_protocolo_contrato(id) ON DELETE CASCADE,
                produto_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_produtoestoque(id) ON DELETE RESTRICT,
                CONSTRAINT cb_protocolo_contrato_produto_uniq UNIQUE (contrato_id, produto_id)
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_protocolo_contrato_produto_loja_id_idx "
            "ON clinica_beleza_protocolo_contrato_produto (loja_id)",
        )
    if not column_exists(cursor, "clinica_beleza_protocolo_contrato", "modalidade"):
        cursor.execute(
            "ALTER TABLE clinica_beleza_protocolo_contrato "
            "ADD COLUMN modalidade VARCHAR(20) NOT NULL DEFAULT 'protocolo'",
        )
    cursor.execute(
        "ALTER TABLE clinica_beleza_protocolo_contrato ALTER COLUMN sessoes DROP NOT NULL",
    )
    if not table_exists(cursor, "clinica_beleza_protocolo_contrato_produto_sessao"):
        cursor.execute("""
            CREATE TABLE clinica_beleza_protocolo_contrato_produto_sessao (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                sessao_numero INTEGER NOT NULL,
                quantidade NUMERIC(10,2) NOT NULL,
                contrato_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_protocolo_contrato(id) ON DELETE CASCADE,
                produto_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_produtoestoque(id) ON DELETE RESTRICT,
                CONSTRAINT cb_protocolo_contrato_produto_sessao_uniq
                    UNIQUE (contrato_id, produto_id, sessao_numero)
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_protocolo_contrato_produto_sessao_loja_id_idx "
            "ON clinica_beleza_protocolo_contrato_produto_sessao (loja_id)",
        )


MIGRATION_TERMO_MULTI_PROC = "0123_termo_multi_proc_documento"


def ensure_termo_multi_proc(cursor) -> bool:
    """Fase B dos termos: config do template, documentos multi-procedimento e remoção do unique 1:1.

    Idempotente (IF NOT EXISTS). Não apaga dados. O backfill de documentos a partir de
    ConsultaTermoProcedimento roda na migration 0123; aqui só a estrutura.
    """
    if not table_exists(cursor, "clinica_beleza_termo_template"):
        return False
    if not table_exists(cursor, "clinica_beleza_consultas"):
        return False

    colunas_template = (
        ("obrigatorio", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("exige_assinatura_paciente", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("exige_assinatura_profissional", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("momento_bloqueio", "VARCHAR(30) NOT NULL DEFAULT 'nenhum'"),
    )
    for nome, tipo in colunas_template:
        if not column_exists(cursor, "clinica_beleza_termo_template", nome):
            cursor.execute(
                f"ALTER TABLE clinica_beleza_termo_template ADD COLUMN {nome} {tipo}",
            )

    if table_exists(cursor, PROCEDURE_TABLE):
        cursor.execute("DROP INDEX IF EXISTS clin_cb_proc_termo_tpl_uniq")
        cursor.execute(
            "ALTER TABLE clinica_beleza_procedure DROP CONSTRAINT IF EXISTS clin_cb_proc_termo_tpl_uniq",
        )

    if not table_exists(cursor, "clinica_beleza_consulta_termo_documento"):
        cursor.execute("""
            CREATE TABLE clinica_beleza_consulta_termo_documento (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                conteudo_termo TEXT NOT NULL DEFAULT '',
                respostas_interativo JSONB NOT NULL DEFAULT '{}'::jsonb,
                status_assinatura_termo VARCHAR(30) NOT NULL DEFAULT 'rascunho',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                consulta_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_consultas(id) ON DELETE CASCADE,
                template_id BIGINT NULL
                    REFERENCES clinica_beleza_termo_template(id) ON DELETE SET NULL
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_consulta_termo_documento_loja_id_idx "
            "ON clinica_beleza_consulta_termo_documento (loja_id)",
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clin_cb_termodoc_cons_st_idx "
            "ON clinica_beleza_consulta_termo_documento (consulta_id, status_assinatura_termo)",
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_consulta_termo_documento_template_id_idx "
            "ON clinica_beleza_consulta_termo_documento (template_id)",
        )

    if not table_exists(cursor, "clinica_beleza_consulta_termo_doc_proc"):
        cursor.execute("""
            CREATE TABLE clinica_beleza_consulta_termo_doc_proc (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                documento_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_consulta_termo_documento(id) ON DELETE CASCADE,
                procedure_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_procedure(id) ON DELETE CASCADE,
                CONSTRAINT clin_cb_termodoc_proc_uniq UNIQUE (documento_id, procedure_id)
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_consulta_termo_doc_proc_loja_id_idx "
            "ON clinica_beleza_consulta_termo_doc_proc (loja_id)",
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_consulta_termo_doc_proc_procedure_id_idx "
            "ON clinica_beleza_consulta_termo_doc_proc (procedure_id)",
        )

    if table_exists(cursor, "clinica_beleza_consulta_termo_procedimento") and not column_exists(
        cursor, "clinica_beleza_consulta_termo_procedimento", "documento_id",
    ):
        cursor.execute(
            "ALTER TABLE clinica_beleza_consulta_termo_procedimento "
            "ADD COLUMN documento_id BIGINT NULL "
            "REFERENCES clinica_beleza_consulta_termo_documento(id) ON DELETE SET NULL",
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_consulta_termo_procedimento_documento_id_idx "
            "ON clinica_beleza_consulta_termo_procedimento (documento_id)",
        )

    if table_exists(cursor, "clinica_beleza_consulta_assinaturas_termo") and not column_exists(
        cursor, "clinica_beleza_consulta_assinaturas_termo", "termo_documento_id",
    ):
        cursor.execute(
            "ALTER TABLE clinica_beleza_consulta_assinaturas_termo "
            "ADD COLUMN termo_documento_id BIGINT NULL "
            "REFERENCES clinica_beleza_consulta_termo_documento(id) ON DELETE CASCADE",
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_consulta_assinaturas_termo_termo_documento_id_idx "
            "ON clinica_beleza_consulta_assinaturas_termo (termo_documento_id)",
        )

    _record_clinica_migration(cursor, MIGRATION_TERMO_MULTI_PROC)
    return True


MIGRATION_TERMO_INTERACAO = "0124_termo_interacao_status"
MIGRATION_TERMO_VERSAO = "0125_termo_template_version"


def ensure_termo_interacao_versao(cursor) -> bool:
    """Fases C e D dos termos: interações (dúvida/esclarecimento/recusa) e versões do template.

    Idempotente. Os novos status (duvidas/esclarecido/recusado) são só `choices` do Django:
    as colunas VARCHAR(30) existentes já comportam. Faz o backfill da versão 1 dos templates
    e liga os documentos que ainda não têm versão.
    """
    if not table_exists(cursor, "clinica_beleza_consulta_termo_documento"):
        return False
    if not table_exists(cursor, "clinica_beleza_termo_template"):
        return False

    if not table_exists(cursor, "clinica_beleza_consulta_termo_interacao"):
        cursor.execute("""
            CREATE TABLE clinica_beleza_consulta_termo_interacao (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                tipo VARCHAR(30) NOT NULL,
                texto TEXT NOT NULL DEFAULT '',
                autor_nome VARCHAR(200) NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                documento_id BIGINT NULL
                    REFERENCES clinica_beleza_consulta_termo_documento(id) ON DELETE CASCADE,
                termo_procedimento_id BIGINT NULL
                    REFERENCES clinica_beleza_consulta_termo_procedimento(id) ON DELETE CASCADE
            )
        """)
    for nome, colunas in (
        ("clinica_beleza_consulta_termo_interacao_loja_id_idx", "loja_id"),
        ("clin_cb_termoint_doc_idx", "documento_id, created_at"),
        (
            "clinica_beleza_consulta_termo_interacao_termo_procedimento_id_idx",
            "termo_procedimento_id",
        ),
    ):
        cursor.execute(
            f"CREATE INDEX IF NOT EXISTS {nome} ON clinica_beleza_consulta_termo_interacao ({colunas})",
        )

    if not table_exists(cursor, "clinica_beleza_termo_template_version"):
        cursor.execute("""
            CREATE TABLE clinica_beleza_termo_template_version (
                id BIGSERIAL PRIMARY KEY,
                loja_id INTEGER NOT NULL,
                versao INTEGER NOT NULL CHECK (versao >= 0),
                nome VARCHAR(200) NOT NULL,
                tipo VARCHAR(20) NOT NULL DEFAULT 'simples',
                introducao TEXT NOT NULL DEFAULT '',
                conteudo TEXT NOT NULL DEFAULT '',
                secoes JSONB NOT NULL DEFAULT '[]'::jsonb,
                obrigatorio BOOLEAN NOT NULL DEFAULT FALSE,
                exige_assinatura_paciente BOOLEAN NOT NULL DEFAULT TRUE,
                exige_assinatura_profissional BOOLEAN NOT NULL DEFAULT TRUE,
                momento_bloqueio VARCHAR(30) NOT NULL DEFAULT 'nenhum',
                created_by_id INTEGER NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                template_id BIGINT NOT NULL
                    REFERENCES clinica_beleza_termo_template(id) ON DELETE CASCADE,
                CONSTRAINT clin_cb_termo_tplver_uniq UNIQUE (template_id, versao)
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_termo_template_version_loja_id_idx "
            "ON clinica_beleza_termo_template_version (loja_id)",
        )

    if not column_exists(cursor, "clinica_beleza_consulta_termo_documento", "template_version_id"):
        cursor.execute(
            "ALTER TABLE clinica_beleza_consulta_termo_documento "
            "ADD COLUMN template_version_id BIGINT NULL "
            "REFERENCES clinica_beleza_termo_template_version(id) ON DELETE SET NULL",
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS clinica_beleza_consulta_termo_documento_template_version_id_idx "
            "ON clinica_beleza_consulta_termo_documento (template_version_id)",
        )

    # Backfill: v1 para cada template sem versão; documentos antigos apontam para ela.
    cursor.execute("""
        INSERT INTO clinica_beleza_termo_template_version (
            loja_id, template_id, versao, nome, tipo, introducao, conteudo, secoes,
            obrigatorio, exige_assinatura_paciente, exige_assinatura_profissional,
            momento_bloqueio, created_at
        )
        SELECT t.loja_id, t.id, 1, t.nome, t.tipo, t.introducao, t.conteudo, t.secoes,
               t.obrigatorio, t.exige_assinatura_paciente, t.exige_assinatura_profissional,
               t.momento_bloqueio, NOW()
        FROM clinica_beleza_termo_template t
        WHERE NOT EXISTS (
            SELECT 1 FROM clinica_beleza_termo_template_version v WHERE v.template_id = t.id
        )
    """)
    cursor.execute("""
        UPDATE clinica_beleza_consulta_termo_documento d
        SET template_version_id = v.id
        FROM clinica_beleza_termo_template_version v
        WHERE d.template_version_id IS NULL
          AND d.template_id IS NOT NULL
          AND v.template_id = d.template_id
          AND v.versao = 1
    """)

    _record_clinica_migration(cursor, MIGRATION_TERMO_INTERACAO)
    _record_clinica_migration(cursor, MIGRATION_TERMO_VERSAO)
    return True


def queryset_lojas_clinica_beleza():
    """Só lojas cujo tipo usa o app clinica_beleza — não Felix/CRM."""
    from superadmin.services.database_schema_service import TIPO_LOJA_EXTRA_APPS

    slugs = [k for k, apps in TIPO_LOJA_EXTRA_APPS.items() if "clinica_beleza" in apps]
    return Loja.objects.using("default").filter(
        is_active=True,
        database_created=True,
        tipo_loja__slug__in=slugs,
    ).select_related("tipo_loja")


def iter_lojas(slug_filter: str = "") -> Iterable[Loja]:
    slug = (slug_filter or "").strip().lower()
    lojas = queryset_lojas_clinica_beleza()
    for loja in lojas:
        if slug and slug not in (
            (loja.slug or "").lower(),
            (getattr(loja, "atalho", None) or "").lower(),
        ):
            continue
        yield loja
