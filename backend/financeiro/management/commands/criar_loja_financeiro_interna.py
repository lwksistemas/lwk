"""Cria a loja interna do LWK Financeiro, sem abrir contratação pública.

O tipo e o plano continuam inativos. A loja fica ativa, sem bloqueio e sem
boleto. O acesso usa um usuário que já existe; nenhuma senha é gerada.
"""
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from superadmin.models import FinanceiroLoja, Loja, PlanoAssinatura, TipoLoja
from superadmin.services.database_schema_service import DatabaseSchemaService


class Command(BaseCommand):
    help = "Cria a loja interna lwkfinanceiro, restrita a um usuário já existente."

    def add_arguments(self, parser):
        parser.add_argument("--owner", required=True, help="Username do administrador que já existe.")

    def handle(self, *args, **options):
        owner = User.objects.filter(username=options["owner"], is_active=True).first()
        if owner is None:
            raise CommandError("Usuário administrador não encontrado ou inativo.")
        tipo = TipoLoja.objects.filter(codigo="FINANC").first()
        if tipo is None or tipo.slug != "financeiro":
            raise CommandError("Rode ensure_tipo_financeiro antes de criar a loja.")
        plano = PlanoAssinatura.objects.filter(slug="plano-lwk-financeiro").first()
        if plano is None:
            raise CommandError("Plano interno do LWK Financeiro não encontrado.")

        loja = Loja.objects.filter(slug="lwkfinanceiro").first()
        if loja is None:
            loja = Loja(
                nome="LWK Financeiro",
                slug="lwkfinanceiro",
                atalho="lwkfinanceiro",
                database_name="loja_lwkfinanceiro",
                tipo_loja=tipo,
                plano=plano,
                owner=owner,
                is_active=True,
                is_blocked=False,
                senha_foi_alterada=True,
                senha_provisoria="",
            )
            loja.save()
            self.stdout.write(f"Loja criada: id={loja.id}")
        else:
            self.stdout.write(f"Loja já existia: id={loja.id}")

        if not loja.database_created:
            DatabaseSchemaService.configurar_schema_completo(loja)
            loja.refresh_from_db()
            self.stdout.write(f"Schema configurado: {loja.database_name}")

        financeiro, criado = FinanceiroLoja.objects.get_or_create(
            loja=loja,
            defaults={
                "data_proxima_cobranca": date.today() + timedelta(days=365),
                "valor_mensalidade": 0,
                "dia_vencimento": 10,
                "status_pagamento": "degustacao",
                "degustacao_ate": date.today() + timedelta(days=365),
            },
        )
        self.stdout.write(
            f"Cobrança {'criada' if criado else 'já existia'} "
            f"em demonstração até {financeiro.degustacao_ate}. Sem boleto."
        )
        self.stdout.write(self.style.SUCCESS("Loja interna pronta em /loja/lwkfinanceiro/financeiro"))
