"""A foto do equipamento passa a guardar a URL do servidor de mídia."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0139_locacao_periodo_contratado"),
    ]

    operations = [
        migrations.AlterField(
            model_name="equipamentoclinica",
            name="foto",
            field=models.CharField(blank=True, default="", max_length=500, null=True),
        ),
    ]
