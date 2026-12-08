"""O uso no atendimento fica na locação vigente. Locação finalizada não recebe uso novo."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0143_locacao_numero_serie"),
    ]

    operations = [
        migrations.AddField(
            model_name="usoequipamento",
            name="locacao",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.deletion.SET_NULL,
                related_name="usos",
                to="clinica_beleza.locacaoequipamento",
            ),
        ),
    ]
