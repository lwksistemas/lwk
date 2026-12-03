"""Novo produto não nasce marcado para procedimento. Linhas antigas não são reescritas."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0129_produto_tipo_item"),
    ]

    operations = [
        migrations.AlterField(
            model_name="produtoestoque",
            name="uso_em_procedimentos",
            field=models.BooleanField(
                default=False,
                help_text="Disponível para protocolos e consumo de materiais no atendimento. Produtos antigos permanecem como foram revisados.",
                verbose_name="Uso em procedimentos",
            ),
        ),
    ]
