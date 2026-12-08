"""Condição e foto da devolução ficam na locação, sem mexer no estoque."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0141_foto_visor_url"),
    ]

    operations = [
        migrations.AddField(
            model_name="locacaoequipamento",
            name="devolucao_condicao",
            field=models.CharField(blank=True, default="", max_length=40),
        ),
        migrations.AddField(
            model_name="locacaoequipamento",
            name="devolucao_foto",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
    ]
