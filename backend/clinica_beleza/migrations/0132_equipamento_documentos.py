"""Campos documentais da ficha. Não altera produtos, saldos nem custos."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0131_equipamento_clinica"),
    ]

    operations = [
        migrations.AddField(
            model_name="equipamentoclinica",
            name="registro_anvisa",
            field=models.CharField(blank=True, default="", max_length=40),
        ),
        migrations.AddField(
            model_name="equipamentoclinica",
            name="numero_remessa",
            field=models.CharField(blank=True, default="", max_length=40),
        ),
        migrations.AddField(
            model_name="equipamentoclinica",
            name="numero_contrato",
            field=models.CharField(blank=True, default="", max_length=40),
        ),
    ]
