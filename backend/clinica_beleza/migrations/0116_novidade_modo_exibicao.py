from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0115_novidades"),
    ]

    operations = [
        migrations.AddField(
            model_name="novidade",
            name="modo_exibicao",
            field=models.CharField(
                choices=[
                    ("banner", "Modo A — Banner completo"),
                    ("info", "Modo B — Imagem com informações"),
                ],
                default="info",
                help_text="Banner completo (só imagem) ou imagem com textos/valores.",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="novidade",
            name="procedure_id",
            field=models.IntegerField(
                blank=True,
                help_text="Procedimento vinculado à propaganda (opcional).",
                null=True,
            ),
        ),
    ]
