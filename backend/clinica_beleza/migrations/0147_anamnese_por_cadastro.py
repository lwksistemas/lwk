"""O prontuário principal pode guardar mais de uma anamnese, cada uma intacta."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0146_unificacao_cadastro"),
    ]

    operations = [
        migrations.AddField(
            model_name="patient",
            name="ids_sistema_anterior",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text="Identificadores antigos reunidos na unificação, para auditoria e para a importação não recriar o cadastro.",
                verbose_name="IDs no sistema anterior",
            ),
        ),
        migrations.AddField(
            model_name="patientanamnese",
            name="cadastro_origem_id",
            field=models.PositiveIntegerField(
                blank=True,
                db_index=True,
                null=True,
                verbose_name="Cadastro de origem da ficha",
            ),
        ),
        migrations.AlterField(
            model_name="patientanamnese",
            name="patient",
            field=models.ForeignKey(
                on_delete=models.deletion.CASCADE,
                related_name="anamneses",
                to="clinica_beleza.patient",
                verbose_name="Cliente",
            ),
        ),
    ]
