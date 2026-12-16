"""Modo de teste temporário: avisos técnicos e informativos vão primeiro só aos contatos de teste.
    python manage.py lwk_saude_modo_teste --loja 19 --pessoa 1 --minutos 120 --responsavel "Nome"
    python manage.py lwk_saude_modo_teste --loja 19 --pessoa 1 --desligar --responsavel "Nome"
    python manage.py lwk_saude_modo_teste --loja 19 --pessoa 1            # situação
Saúde (queda, FC, SpO2, PA) e segurança (área segura) NÃO são limitados. Expira sozinho (máx. 4 h).
Aviso técnico real ainda ativo depois de 30 min, ou no fim do modo, é liberado a todos os contatos.
Cada ativação, prorrogação e encerramento fica no registro de auditoria.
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
        parser.add_argument("--responsavel", default="")
        # Falhas graves que o teste vai provocar de propósito (ex.: relogio_sem_sinal). Outras vão a todos na hora.
        parser.add_argument("--falhas-previstas", default=None, help="lista separada por vírgula")

    def handle(self, *args, **o):
        from lwk_saude.teste_service import (
            ativar_modo_teste, contatos_de_teste, desativar_modo_teste, modo_teste_ate, sessao_modo_teste,
        )

        if o["desligar"]:
            desativar_modo_teste(o["loja"], o["pessoa"], o["responsavel"])
            self.stdout.write("modo de teste: desligado (checagem dos avisos técnicos reais na próxima rodada, até 1 min)")
            return
        if o["minutos"]:
            if not contatos_de_teste(o["loja"]):
                self.stderr.write("Nenhum contato de teste configurado (LWK_SAUDE_TESTE_CONTATOS): o modo não limitará nada.")
            previstas = None if o["falhas_previstas"] is None else [t.strip() for t in o["falhas_previstas"].split(",") if t.strip()]
            ate = ativar_modo_teste(o["loja"], o["pessoa"], o["minutos"], o["responsavel"], previstas)
            self.stdout.write(f"modo de teste: LIGADO até {timezone.localtime(ate):%d/%m %H:%M}")
            return
        ate = modo_teste_ate(o["loja"], o["pessoa"])
        s = sessao_modo_teste(o["loja"], o["pessoa"]) or {}
        if ate:
            self.stdout.write(f"modo de teste: LIGADO desde {s.get('inicio')} até {timezone.localtime(ate):%d/%m %H:%M} por {s.get('responsavel')}")
        else:
            self.stdout.write("modo de teste: desligado" + (" (checagem de encerramento pendente)" if s else ""))
