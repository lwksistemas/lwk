from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0120_agendamento_online_exibir_valor_avaliacao"),
    ]

    operations = [
        migrations.AddField(
            model_name="novidade",
            name="categoria_slug",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Slug da categoria vinculada (opcional; usado se não houver procedimento).",
                max_length=80,
            ),
        ),
    ]
