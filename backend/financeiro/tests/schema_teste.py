"""Garante as tabelas do financeiro no SQLite de teste, sem migrar os outros apps."""


def garantir_schema_financeiro():
    from django.db import connection

    from financeiro.models import (
        AuditoriaCategoria, AuditoriaConta, AuditoriaLancamento, Aviso, AvisoPreferencia, Baixa, Categoria,
        Comprovante, Conta, Estorno, Lancamento, PermissaoUsuario, Serie,
    )

    modelos = (
        Conta, Categoria, Serie, Lancamento, AuditoriaConta, AuditoriaCategoria, Estorno, AuditoriaLancamento,
        Comprovante, Baixa, AvisoPreferencia, Aviso, PermissaoUsuario,
    )
    existentes = set(connection.introspection.table_names())
    with connection.constraint_checks_disabled():
        with connection.schema_editor() as editor:
            for modelo in modelos:
                tabela = modelo._meta.db_table
                if tabela not in existentes:
                    editor.create_model(modelo)
                    existentes.add(tabela)
                    continue
                with connection.cursor() as cursor:
                    colunas = {coluna.name for coluna in connection.introspection.get_table_description(cursor, tabela)}
                for campo in modelo._meta.local_fields:
                    if campo.column not in colunas:
                        editor.add_field(modelo, campo)
