from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0116_novidade_modo_exibicao"),
    ]

    operations = [
        migrations.AddField(
            model_name="agendamentoonlineprofissional",
            name="procedimentos_ids",
            field=models.JSONField(
                blank=True,
                default=None,
                help_text=(
                    "IDs dos procedimentos liberados para este profissional no online. "
                    "null = todos os procedimentos online; [] = nenhum; lista = somente esses."
                ),
                null=True,
            ),
        ),
    ]
