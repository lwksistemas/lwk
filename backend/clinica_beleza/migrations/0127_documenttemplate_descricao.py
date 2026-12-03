from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0126_orcamento_decisao"),
    ]

    operations = [
        migrations.AddField(
            model_name="documenttemplate",
            name="descricao",
            field=models.TextField(
                blank=True,
                default="",
                help_text="Identificação interna do modelo (opcional).",
                verbose_name="Descrição",
            ),
        ),
    ]
