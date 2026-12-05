"""Taxa de avaliação independente do local. Não altera consultas já gravadas."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0134_pacote_e_produto_sessao"),
    ]

    operations = [
        migrations.AddField(
            model_name="agendaretornoconfig",
            name="taxa_avaliacao",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                help_text="Valor dos atendimentos novos do tipo Avaliação. Consultas já cobradas não mudam.",
                max_digits=10,
                null=True,
                verbose_name="Taxa de avaliação",
            ),
        ),
    ]
