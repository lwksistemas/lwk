"""Período contratado separado da previsão de retirada da máquina."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0138_locacao_equipamento"),
    ]

    operations = [
        migrations.AddField(
            model_name="locacaoequipamento",
            name="quantidade",
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.AddField(
            model_name="locacaoequipamento",
            name="data_fim",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="locacaoequipamento",
            name="horario_inicio",
            field=models.TimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="locacaoequipamento",
            name="horario_encerramento",
            field=models.TimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="locacaoequipamento",
            name="prorrogacoes",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
