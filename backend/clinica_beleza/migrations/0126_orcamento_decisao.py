from django.db import migrations, models


class Migration(migrations.Migration):
    """Auditoria de aceitação/recusa do orçamento (quem, quando, origem)."""

    dependencies = [
        ("clinica_beleza", "0125_termo_template_version"),
    ]

    operations = [
        migrations.AddField(
            model_name="orcamentoconsulta",
            name="decisao_em",
            field=models.DateTimeField(blank=True, null=True, verbose_name="Decisão em"),
        ),
        migrations.AddField(
            model_name="orcamentoconsulta",
            name="decisao_por",
            field=models.CharField(
                blank=True,
                default="",
                max_length=150,
                verbose_name="Decisão por",
            ),
        ),
        migrations.AddField(
            model_name="orcamentoconsulta",
            name="decisao_origem",
            field=models.CharField(
                blank=True,
                choices=[
                    ("", "—"),
                    ("FUNCIONARIO", "Funcionário"),
                    ("CLIENTE", "Cliente"),
                ],
                default="",
                max_length=20,
                verbose_name="Origem da decisão",
            ),
        ),
    ]
