"""Cria o tipo LWK Financeiro e o plano inicial, os dois inativos.

Inativo = não entra no cadastro público. O superadmin vê o tipo e liga a loja.
Não altera tipo nem plano que já tenham sido ajustados.
"""
from django.core.management.base import BaseCommand

from superadmin.models import PlanoAssinatura, TipoLoja


class Command(BaseCommand):
    help = "Garante o tipo LWK Financeiro (inativo) e o plano inicial."

    def handle(self, *args, **options):
        tipo, criado = TipoLoja.objects.get_or_create(
            codigo="FINANC",
            defaults={
                "nome": "LWK Financeiro",
                "slug": "financeiro",
                "descricao": "Controle financeiro para pessoa física, autônomo e empresa. Contratação independente dos outros apps.",
                "cor_primaria": "#16A34A",
                "cor_secundaria": "#0B1F3A",
                "tem_produtos": False,
                "tem_servicos": False,
                "tem_agendamento": False,
                "tem_estoque": False,
                "is_active": False,
            },
        )
        self.stdout.write(f"Tipo LWK Financeiro {'criado (inativo)' if criado else 'já existe'}: id={tipo.id}")
        plano, plano_criado = PlanoAssinatura.objects.get_or_create(
            slug="plano-lwk-financeiro",
            defaults={
                "nome": "LWK Financeiro",
                "descricao": "Painel, lançamentos, contas e relatórios. Os recursos de cada etapa seguem o plano contratado.",
                "preco_mensal": 0,
                "preco_anual": 0,
                "max_usuarios": 5,
                "max_pedidos_mes": 0,
                "espaco_storage_gb": 2,
                "tem_relatorios_avancados": True,
                "is_active": False,
            },
        )
        plano.tipos_loja.add(tipo)
        self.stdout.write(f"Plano {'criado (inativo)' if plano_criado else 'já existe'}: id={plano.id}")
