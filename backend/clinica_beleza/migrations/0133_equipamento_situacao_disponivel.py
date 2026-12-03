"""Situação inicial Disponível. Não reescreve fichas nem históricos já gravados."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0132_equipamento_documentos"),
    ]

    operations = [
        migrations.AlterField(
            model_name="equipamentoclinica",
            name="situacao",
            field=models.CharField(
                choices=[
                    ("disponivel", "Disponível"),
                    ("em_uso", "Em uso"),
                    ("manutencao", "Em manutenção"),
                    ("indisponivel", "Indisponível"),
                    ("baixado", "Baixado"),
                    ("a_devolver", "A devolver"),
                    ("devolvido", "Devolvido"),
                ],
                default="disponivel",
                max_length=20,
            ),
        ),
    ]
