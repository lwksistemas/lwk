from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("superadmin", "0084_sessao_financeiro_aparelho"),
    ]

    operations = [
        migrations.AddField(
            model_name="loja",
            name="perfil_financeiro",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Uso da conta financeira: pessoal, familiar ou empresarial.",
                max_length=20,
            ),
        ),
    ]
