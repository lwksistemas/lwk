"""Modo de teste temporário: avisos técnicos e informativos vão só aos contatos de teste.

    python manage.py lwk_saude_modo_teste --loja 19 --pessoa 1 --minutos 120
    python manage.py lwk_saude_modo_teste --loja 19 --pessoa 1 --desligar
    python manage.py lwk_saude_modo_teste --loja 19 --pessoa 1            # status

Alertas prioritários reais (queda, FC, SpO2, PA) NÃO são limitados. Expira sozinho (máx. 4 h)
e cada alerta guarda no histórico que foi gerado em modo de teste.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone


class Command(BaseCommand):
    help = "Liga, desliga ou consulta o modo de teste de uma pessoa."

    def add_arguments(self, parser):
        parser.add_argument("--loja", type=int, required=True)
        parser.add_argument("--pessoa", type=int, required=True)
        parser.add_argument("--minutos", type=int, default=0)
        parser.add_argument("--desligar", action="store_true")

    def handle(self, *args, **o):
        from lwk_saude.teste_service import ativar_modo_teste, contatos_de_teste, desativar_modo_teste, modo_teste_ate

        if o["desligar"]:
            desativar_modo_teste(o["loja"], o["pessoa"])
            self.stdout.write("modo de teste: desligado")
            return
        if o["minutos"]:
            if not contatos_de_teste(o["loja"]):
                self.stderr.write("Nenhum contato de teste configurado (LWK_SAUDE_TESTE_CONTATOS): nada seria enviado.")
            ate = ativar_modo_teste(o["loja"], o["pessoa"], o["minutos"])
            self.stdout.write(f"modo de teste: LIGADO até {timezone.localtime(ate):%d/%m %H:%M}")
            return
        ate = modo_teste_ate(o["loja"], o["pessoa"])
        self.stdout.write(f"modo de teste: {'LIGADO até ' + timezone.localtime(ate).strftime('%d/%m %H:%M') if ate else 'desligado'}")
