"""Prévia da migração do bloco técnico em Observações. Não grava sem --aplicar.

Uso:
  python manage.py prever_dados_cadastro_pacientes --slug clinicaharmonis

--aplicar só move o bloco que a conferência reconstrói por inteiro.
Não preenche endereço e não cria lançamento financeiro.
"""
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from clinica_beleza.dados_cadastro import (
    analisar_endereco,
    aplicar_migracao_no_paciente,
    avaliar_observacoes,
)
from core.cpf_utils import somente_digitos_documento
from core.db_config import ensure_loja_database_config
from core.validators import validate_cpf
from superadmin.models import Loja
from tenants.middleware import set_current_loja_id, set_current_tenant_db


class Command(BaseCommand):
    help = "Mostra a prévia da migração das observações importadas. Sem --aplicar, não grava."

    def add_arguments(self, parser):
        parser.add_argument("--slug", required=True)
        parser.add_argument(
            "--aplicar",
            action="store_true",
            help="Grava só os blocos conferidos. Não usar em produção sem aprovação.",
        )

    def _loja(self, ident: str) -> Loja:
        loja = Loja.objects.using("default").filter(slug__iexact=ident).first()
        if loja is None:
            loja = Loja.objects.using("default").filter(atalho__iexact=ident).first()
        if loja is None:
            raise CommandError(f'Loja não encontrada para "{ident}".')
        return loja

    def handle(self, *args, **options):
        from clinica_beleza.models import Patient, Payment

        loja = self._loja(options["slug"])
        if not loja.database_created or not loja.database_name:
            raise CommandError("Schema da loja ainda não existe.")
        if not ensure_loja_database_config(loja.database_name, conn_max_age=0):
            raise CommandError("Falha ao configurar o banco da loja.")
        set_current_tenant_db(loja.database_name)
        set_current_loja_id(loja.id)

        identificados = seguros = divergentes = ja = nada = 0
        sugestao_cep = sugestao_bairro = divergencia_endereco = 0
        exemplos = []
        cpf_invalidos = []
        pagamentos_antes = Payment.objects.count()

        for paciente in Patient.objects.all().order_by("id").iterator():
            cpf = somente_digitos_documento(paciente.cpf)
            if cpf and not _cpf_aceito(cpf):
                cpf_invalidos.append(paciente.id)
            avaliacao = avaliar_observacoes(paciente.observacoes or "")
            if not avaliacao["importado"] and not paciente.id_sistema_anterior:
                nada += 1
                continue
            identificados += 1
            if paciente.id_sistema_anterior and "ID antigo:" not in (paciente.observacoes or ""):
                ja += 1
                continue
            if avaliacao["seguro"]:
                seguros += 1
                if len(exemplos) < 3:
                    exemplos.append((avaliacao["reconstruido"], avaliacao["restante"]))
            else:
                divergentes += 1
            endereco = analisar_endereco(
                paciente.endereco or "",
                (avaliacao["campos"] or {}).get("CEP", ""),
                (avaliacao["campos"] or {}).get("Bairro", ""),
            )
            if endereco["sugestao_cep"]:
                sugestao_cep += 1
            if endereco["sugestao_bairro"]:
                sugestao_bairro += 1
            if endereco["divergencias"]:
                divergencia_endereco += 1

        self.stdout.write(f"Loja {loja.atalho or loja.slug} id={loja.id}")
        self.stdout.write(f"Registros com bloco de importação: {identificados}")
        self.stdout.write(f"Podem migrar com segurança: {seguros}")
        self.stdout.write(f"Com divergência, permanecem em Observações: {divergentes}")
        self.stdout.write(f"Já migrados: {ja}")
        self.stdout.write(f"Sem bloco de importação: {nada}")
        self.stdout.write(f"CEP importado com o campo vazio: {sugestao_cep}")
        self.stdout.write(f"Bairro importado com o campo vazio: {sugestao_bairro}")
        self.stdout.write(f"Endereço já preenchido de outro modo: {divergencia_endereco}")
        self.stdout.write(f"CPF existente que não passa na validação (só o código): {', '.join(str(i) for i in cpf_invalidos) or 'nenhum'}")
        for antes, depois in exemplos:
            self.stdout.write("--- antes ---")
            self.stdout.write(antes)
            self.stdout.write("--- depois das observações ---")
            self.stdout.write(depois or "(vazio)")

        if not options["aplicar"]:
            self.stdout.write("Prévia apenas. Nenhum cadastro foi alterado.")
            return

        aplicados = 0
        with transaction.atomic():
            for paciente in Patient.objects.select_for_update().order_by("id"):
                resultado = aplicar_migracao_no_paciente(paciente)
                if resultado == "seguro":
                    paciente.save()
                    aplicados += 1
            if Payment.objects.count() != pagamentos_antes:
                raise CommandError("A migração alterou pagamentos. A transação foi desfeita.")
        self.stdout.write(self.style.SUCCESS(f"Aplicados: {aplicados}"))


def _cpf_aceito(digitos: str) -> bool:
    try:
        validate_cpf(digitos)
    except ValidationError:
        return False
    return True
