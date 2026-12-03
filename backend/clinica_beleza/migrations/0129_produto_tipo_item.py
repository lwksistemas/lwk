"""Tipo de item do produto. Registros atuais permanecem consumo."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0128_produto_finalidade_destino_saida"),
    ]

    operations = [
        migrations.AddField(
            model_name="produtoestoque",
            name="tipo_item",
            field=models.CharField(
                choices=[
                    ("consumo", "Produto de consumo"),
                    ("equipamento", "Equipamento / bem durável"),
                ],
                default="consumo",
                help_text="Consumo entra no estoque. Equipamento não compõe o valor do estoque nem sofre baixa por atendimento.",
                max_length=20,
                verbose_name="Tipo de item",
            ),
        ),
    ]
