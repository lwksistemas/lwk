"""Campos do cadastro importado e a opção de exigir CPF em clientes novos.

Não cria índice único de CPF. A unicidade definitiva espera a unificação.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0144_uso_locacao"),
    ]

    operations = [
        migrations.AddField(
            model_name="patient",
            name="id_sistema_anterior",
            field=models.CharField(blank=True, db_index=True, default="", max_length=40, verbose_name="ID no sistema anterior"),
        ),
        migrations.AddField(
            model_name="patient",
            name="tipo_registro_original",
            field=models.CharField(blank=True, default="", max_length=80, verbose_name="Tipo do registro original"),
        ),
        migrations.AddField(
            model_name="patient",
            name="data_cadastro_original",
            field=models.DateField(blank=True, null=True, verbose_name="Cadastro no sistema anterior"),
        ),
        migrations.AddField(
            model_name="patient",
            name="data_importacao",
            field=models.DateField(blank=True, null=True, verbose_name="Data da importação"),
        ),
        migrations.AddField(
            model_name="patient",
            name="ultima_compra_em",
            field=models.DateField(blank=True, null=True, verbose_name="Última compra importada"),
        ),
        migrations.AddField(
            model_name="patient",
            name="ultima_compra_valor",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Texto histórico da importação. Não gera lançamento financeiro.",
                max_length=40,
                verbose_name="Valor da última compra importada",
            ),
        ),
        migrations.AddField(
            model_name="patient",
            name="ticket_medio_importado",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Texto histórico da importação. Não gera lançamento financeiro.",
                max_length=40,
                verbose_name="Ticket médio importado",
            ),
        ),
        migrations.AddField(
            model_name="patient",
            name="cep_importado",
            field=models.CharField(blank=True, default="", max_length=9, verbose_name="CEP importado"),
        ),
        migrations.AddField(
            model_name="patient",
            name="bairro_importado",
            field=models.CharField(blank=True, default="", max_length=120, verbose_name="Bairro importado"),
        ),
        migrations.AddField(
            model_name="patient",
            name="cpf_dispensa_motivo",
            field=models.CharField(blank=True, default="", max_length=300, verbose_name="Motivo da dispensa de CPF"),
        ),
        migrations.AddField(
            model_name="patient",
            name="cpf_dispensa_em",
            field=models.DateTimeField(blank=True, null=True, verbose_name="Dispensa de CPF em"),
        ),
        migrations.AddField(
            model_name="patient",
            name="cpf_dispensa_usuario_id",
            field=models.IntegerField(blank=True, null=True, verbose_name="Usuário da dispensa"),
        ),
        migrations.AddField(
            model_name="patient",
            name="cpf_dispensa_usuario_nome",
            field=models.CharField(blank=True, default="", max_length=150, verbose_name="Nome de quem dispensou o CPF"),
        ),
        migrations.AddField(
            model_name="patient",
            name="observacoes_importacao_original",
            field=models.TextField(
                blank=True,
                default="",
                help_text="Cópia íntegra do texto técnico antes de sair de Observações.",
                verbose_name="Bloco original da importação",
            ),
        ),
        migrations.CreateModel(
            name="ClinicaCadastroConfig",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                (
                    "exigir_cpf_novos_clientes",
                    models.BooleanField(default=False, verbose_name="Exigir CPF no cadastro de novos clientes"),
                ),
            ],
            options={
                "verbose_name": "Configuração de cadastro",
                "db_table": "clinica_beleza_cadastro_config",
            },
        ),
        migrations.AddConstraint(
            model_name="clinicacadastroconfig",
            constraint=models.UniqueConstraint(fields=("loja_id",), name="uniq_cb_cadastro_config_loja"),
        ),
    ]
