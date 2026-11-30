from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0117_agendamento_online_profissional_procedimentos"),
    ]

    operations = [
        migrations.AddField(
            model_name="agendamentoonlineconfig",
            name="permitir_consulta_avaliacao",
            field=models.BooleanField(
                default=False,
                help_text="Na página pública, permite agendar só a consulta de avaliação, sem procedimento.",
            ),
        ),
    ]
