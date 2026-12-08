"""A foto do visor fica no fechamento e aponta para o servidor de mídia."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0140_equipamento_foto_url"),
    ]

    operations = [
        migrations.AlterField(
            model_name="fechamentolocacao",
            name="foto_visor",
            field=models.CharField(blank=True, default="", max_length=500, null=True),
        ),
    ]
