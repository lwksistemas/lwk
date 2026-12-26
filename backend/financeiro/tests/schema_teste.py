"""Garante as tabelas do financeiro no SQLite de teste, sem migrar os outros apps."""


def garantir_schema_financeiro():
    from django.db import connection
    from django.db.utils import OperationalError

    from financeiro.models import (
        AuditoriaAcesso, AuditoriaCartao, AuditoriaCategoria, AuditoriaCompra, AuditoriaConta, AuditoriaFatura, AuditoriaLancamento, AuditoriaSerie, Aviso, AvisoPreferencia, Baixa,
        Cartao, Categoria, CompraCartao, CompraRecorrente, Comprovante, Conta, Estorno, FaturaCartao, GeracaoFechamento, GeracaoRecorrencia, ImportacaoFatura, ImportacaoFaturaItem, Lancamento, MapeamentoFaturaCsv, MemoriaClassificacao, ParcelaCompra, PermissaoUsuario, Serie, UsoIaFinanceiro,
    )

    modelos = (
        Conta, Cartao, Categoria, Serie, Lancamento, FaturaCartao, CompraRecorrente, CompraCartao, ParcelaCompra, ImportacaoFatura, ImportacaoFaturaItem, MapeamentoFaturaCsv, AuditoriaConta, AuditoriaCartao, AuditoriaCompra, AuditoriaFatura, AuditoriaCategoria, Estorno, AuditoriaLancamento,
        Baixa, Comprovante, AvisoPreferencia, Aviso, PermissaoUsuario, AuditoriaSerie, AuditoriaAcesso, GeracaoFechamento, GeracaoRecorrencia, MemoriaClassificacao, UsoIaFinanceiro,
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
                with connection.cursor() as cursor:
                    cursor.execute("SELECT name FROM sqlite_master WHERE type IN ('index', 'table')")
                    presentes = {linha[0] for linha in cursor.fetchall()}
                for restricao in modelo._meta.constraints:
                    if restricao.name in presentes:
                        continue
                    try:
                        editor.add_constraint(modelo, restricao)
                    except OperationalError:
                        pass
