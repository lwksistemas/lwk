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
            atalho = "lwk"
            if Loja.objects.filter(atalho__iexact=atalho).exists() or Loja.objects.filter(slug__iexact=atalho).exists():
                atalho = "lwkfinanceiro"
            loja = Loja(
                nome="LWK Financeiro",
                slug="lwkfinanceiro",
                atalho=atalho,
                login_page_url=f"/loja/{atalho}/login",
                database_name="loja_lwkfinanceiro",
                tipo_loja=tipo,
                plano=plano,
                owner=owner,
                is_active=True,
                is_blocked=False,
                senha_foi_alterada=True,
                senha_provisoria="",
                perfil_financeiro="empresarial",
            )
            loja.save()
            self.stdout.write(f"Loja criada: id={loja.id}")
        else:
            self.stdout.write(f"Loja já existia: id={loja.id}")
            self._atualizar_atalho(loja)
            loja.refresh_from_db()

        if loja.perfil_financeiro != "empresarial":
            Loja.objects.filter(pk=loja.pk).update(perfil_financeiro="empresarial")
            loja.perfil_financeiro = "empresarial"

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
        endereco = loja.atalho or loja.slug
        self.stdout.write(self.style.SUCCESS(f"Loja interna pronta em /loja/{endereco}/financeiro"))

    def _atualizar_atalho(self, loja):
        """Troca só o endereço público. Schema, slug interno e arquivos ficam."""
        if loja.atalho == "lwk":
            return
        ocupado = (
            Loja.objects.filter(atalho__iexact="lwk").exclude(pk=loja.pk).exists()
            or Loja.objects.filter(slug__iexact="lwk").exclude(pk=loja.pk).exists()
        )
        if ocupado:
            self.stdout.write("Atalho lwk já está em uso. O endereço atual foi mantido.")
            return
        Loja.objects.filter(pk=loja.pk).update(
            atalho="lwk",
            login_page_url="/loja/lwk/login",
        )
        from superadmin.loja_utils import invalidate_loja_info_publica_cache

        loja.atalho = "lwk"
        invalidate_loja_info_publica_cache(loja)
        self.stdout.write("Atalho público atualizado para lwk. Schema preservado.")
