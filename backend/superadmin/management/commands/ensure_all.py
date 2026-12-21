"""Consolida todos os ensure_* em um único comando para simplificar o releaseCommand.

Uso:
  python manage.py ensure_all

Executar **após** migrate_all_lojas no release — ensures são fallback idempotente
para schemas que ainda não receberam a migration (lojas antigas, drift pontual).

Cada ensure é executado em sequência. Falhas são logadas mas não interrompem
os próximos ensures (o deploy continua mesmo que um ensure individual falhe).
"""
from __future__ import annotations

import logging
import time

from django.core.management import call_command
from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)

# Ordem de execução dos ensures (mesma ordem anterior do releaseCommand)
ENSURES = [
    ("ensure_financeiro_lojas", {}),
    ("ensure_relatorio_comissao_table", {}),
    ("ensure_crm_config_colunas", {}),
    ("ensure_crm_atividade_colunas", {}),
    ("ensure_crm_financeiro_tabelas", {}),
    ("ensure_crm_emitente_documento_colunas", {}),
    ("ensure_crm_negociacao_historico", {}),
    ("ensure_clinica_beleza_consultas", {}),
    ("ensure_appointment_duracao_minutos", {}),
    ("ensure_professional_nascimento_sexo", {}),
    ("ensure_professional_tempo_consulta", {}),
    ("ensure_memed_timbrado_table", {}),
    ("ensure_memed_prescricao_table", {}),
    ("ensure_professional_memed_fields", {}),
    ("ensure_professional_commission_local", {}),
    ("ensure_professional_commission_convenio", {}),
    ("ensure_convenio_tables", {}),
    ("ensure_nomes_agenda_table", {}),
    ("ensure_retorno_gratuito_tables", {}),
    ("ensure_protocolo_comercial", {}),
    ("ensure_appointment_local_atendimento", {}),
    ("ensure_local_tempo_consulta", {}),
    ("ensure_local_nomeagenda_is_padrao", {}),
    ("normalizar_status_agenda", {}),
    ("ensure_estoque_produto_fields", {}),
    ("ensure_categoria_estoque", {}),
    ("ensure_despesas_tables", {}),
    ("ensure_orcamento_tables", {}),
    ("ensure_document_templates_tables", {}),
    ("ensure_termo_consentimento", {}),
    ("ensure_procedimentos_catalogo", {"all_clinica_beleza": True}),
    # Estoque: loja nova começa vazia; catálogo demo só via ensure_estoque_catalogo --slug …
    ("ensure_paciente_fotos_table", {}),
    ("ensure_patient_foto_url", {}),
    ("ensure_whatsapp_evolution_fields", {}),
    ("ensure_canal_assinatura_vendedor", {}),
    ("ensure_vendedor_config_acesso", {}),
    ("ensure_assinatura_link_enviado_em", {}),
    ("ensure_nfse_tenant_clinica_beleza", {}),
    ("ensure_payment_draft_nao_finalizadas", {}),
    ("ensure_consulta_numero", {}),
    ("ensure_auto_finalizar_consultas_schedule", {}),
    ("ensure_nfe_entrada_schedule", {}),
    ("ensure_caixa_fechamento_schedule", {}),
    ("ensure_capacidade_metricas_schedule", {}),
    ("ensure_salao_fiscal_config", {}),
    ("ensure_salao_lembrete_schedule", {}),
    ("ensure_tipo_lwk_saude", {}),
    ("ensure_tipo_financeiro", {}),
    ("ensure_financeiro_recorrencias_schedule", {}),
    ("ensure_lwk_saude_alertas_schedule", {}),
    ("ensure_suporte_schema", {}),
    ("verificar_storage_lojas", {}),
    ("setup_security_schedules", {}),
]


class Command(BaseCommand):
    help = (
        "Executa ensure_* do deploy. "
        "Use --apps clinica_beleza para não rodar ensures de CRM/WhatsApp/etc."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--apps",
            action="append",
            dest="apps",
            help="App(s) Django cujos ensures devem rodar. Ex.: clinica_beleza",
        )

    def handle(self, *args, **options):
        from superadmin.tenant_deploy import ensures_para_apps, parse_apps_option

        filtro_apps = parse_apps_option(options.get("apps"))
        fila = ensures_para_apps(filtro_apps or None, ENSURES)
        if filtro_apps:
            self.stdout.write(
                f"🚀 ensure_all só apps {', '.join(filtro_apps)}: {len(fila)} comando(s)\n",
            )
        total = len(fila)
        if total == 0:
            self.stdout.write(self.style.WARNING("Nenhum ensure mapeado para estes apps."))
            return
        sucesso = 0
        falhas = []
        inicio = time.time()

        self.stdout.write(f"🚀 ensure_all: executando {total} ensures...\n")

        for i, (cmd_name, kwargs) in enumerate(fila, 1):
            t0 = time.time()
            try:
                call_command(cmd_name, **kwargs)
                dt = time.time() - t0
                self.stdout.write(f"  [{i}/{total}] ✅ {cmd_name} ({dt:.1f}s)")
                sucesso += 1
            except Exception as e:
                dt = time.time() - t0
                self.stderr.write(f"  [{i}/{total}] ❌ {cmd_name} ({dt:.1f}s): {e}")
                falhas.append(cmd_name)
                logger.error("ensure_all: falha em %s: %s", cmd_name, e, exc_info=True)

        elapsed = time.time() - inicio
        self.stdout.write(f"\n✅ ensure_all concluído em {elapsed:.1f}s: {sucesso}/{total} OK")
        if falhas:
            self.stderr.write(
                self.style.WARNING(
                    f'⚠️ Falhas parciais ({len(falhas)}): {", ".join(falhas)} — release continua',
                ),
            )
