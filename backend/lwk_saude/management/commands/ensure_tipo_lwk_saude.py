"""Cria o tipo de app LWK Saúde e um plano de teste, os dois inativos.

Inativo = não aparece no cadastro público. O superadmin vê e cria a conta.
Idempotente: não muda nada que o superadmin já tenha ajustado.
"""
from django.core.management.base import BaseCommand

from superadmin.models import PlanoAssinatura, TipoLoja


class Command(BaseCommand):
    help = "Garante o tipo de app LWK Saúde (inativo) e o plano de teste."

    def handle(self, *args, **options):
        tipo, criado = TipoLoja.objects.get_or_create(
            codigo="SAUDE",
            defaults={
                "nome": "LWK Saúde",
                "slug": "lwk-saude",
                "descricao": "Monitoramento e proteção familiar com relógio inteligente.",
                "cor_primaria": "#0F766E",
                "cor_secundaria": "#14B8A6",
                "tem_produtos": False,
                "tem_estoque": False,
                "is_active": False,
            },
        )
        self.stdout.write(f"Tipo LWK Saúde {'criado (inativo)' if criado else 'já existe'}: id={tipo.id}")

        plano, criado = PlanoAssinatura.objects.get_or_create(
            slug="lwk-saude-teste",
            defaults={
                "nome": "LWK Saúde — teste",
                "descricao": "Plano interno de teste do LWK Saúde.",
                "preco_mensal": 0,
                "max_usuarios": 5,
                "max_produtos": 0,
                "is_active": False,
            },
        )
        plano.tipos_loja.add(tipo)
        # Alertas por WhatsApp: o envio é bloqueado em plano sem a integração.
        if not plano.tem_whatsapp_integration:
            plano.tem_whatsapp_integration = True
            plano.save(update_fields=["tem_whatsapp_integration"])
            self.stdout.write("Plano de teste: integração WhatsApp ligada")
        self.stdout.write(f"Plano de teste {'criado (inativo)' if criado else 'já existe'}: id={plano.id}")
