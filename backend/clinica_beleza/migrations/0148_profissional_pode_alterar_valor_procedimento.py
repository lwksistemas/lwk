"""O administrador só altera o valor do procedimento no recebimento quando o cadastro libera."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0147_anamnese_por_cadastro"),
    ]

    operations = [
        migrations.AddField(
            model_name="professional",
            name="pode_alterar_valor_procedimento",
            field=models.BooleanField(
                default=False,
                help_text="Se marcado, o administrador pode mudar o valor do procedimento ao receber o pagamento.",
                verbose_name="Pode alterar o valor do procedimento",
            ),
        ),
    ]
