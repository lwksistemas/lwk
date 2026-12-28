"""Recupera medição cardíaca histórica comprovada por um alerta já emitido.

    python manage.py lwk_saude_recuperar_fc_alerta --loja 19 --alerta 1599
"""
from django.core.management.base import BaseCommand, CommandError

from tenants.middleware import set_current_loja_id, set_current_tenant_db


class Command(BaseCommand):
    help = "Recupera, sem novo alerta, a frequência cardíaca comprovada por um alerta existente."

    def add_arguments(self, parser):
        parser.add_argument("--loja", type=int, required=True)
        parser.add_argument("--alerta", type=int, required=True)
        parser.add_argument("--responsavel", default="homologacao LWK Saude")
        parser.add_argument(
            "--motivo",
            default="lote comum apagou a medicao prioritaria depois do alerta",
        )

    def handle(self, *args, **opts):
        from core.db_config import ensure_loja_database_config
        from lwk_saude.models import PessoaMonitorada
        from lwk_saude.recuperacao_service import recuperar_fc_do_alerta
        from superadmin.models import Loja

        loja = Loja.objects.using("default").filter(pk=opts["loja"]).first()
        if loja is None:
            raise CommandError("Loja não encontrada.")
        db = loja.database_name
        if not db or not ensure_loja_database_config(db):
            raise CommandError("Banco da loja indisponível.")
        set_current_loja_id(loja.id)
        set_current_tenant_db(db)
        pessoa = PessoaMonitorada.objects.order_by("id").first()
        if pessoa is None:
            raise CommandError("Pessoa monitorada não encontrada.")
        try:
            resultado = recuperar_fc_do_alerta(
                pessoa,
                opts["alerta"],
                responsavel=opts["responsavel"],
                motivo=opts["motivo"],
            )
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(str(resultado))
