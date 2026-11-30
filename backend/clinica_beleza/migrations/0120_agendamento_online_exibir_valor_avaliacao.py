from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0119_agendamento_online_profissional_avaliacao"),
    ]

    operations = [
        migrations.AddField(
            model_name="agendamentoonlineconfig",
            name="exibir_valor_avaliacao",
            field=models.BooleanField(
                default=True,
                help_text="Na página pública, mostra o valor da Avaliação (taxa do local de atendimento).",
            ),
        ),
    ]
