from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0020_frequencia_uso_exclusivo"),
    ]

    operations = [
        migrations.AddField(
            model_name="dispositivo",
            name="diagnostico_fc",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="sintomafrequencia",
            name="duracao_minutos",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="sintomafrequencia",
            name="historico",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="sintomafrequencia",
            name="atualizado_em",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AddField(
            model_name="periodoexcluidorelatorio",
            name="desfeito_em",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="periodoexcluidorelatorio",
            name="desfeito_por",
            field=models.CharField(blank=True, default="", max_length=150),
        ),
        migrations.AlterField(
            model_name="sintomafrequencia",
            name="atividade",
            field=models.CharField(
                choices=[
                    ("nao_informada", "Não informada"),
                    ("repouso", "Em repouso"),
                    ("sentado", "Sentado"),
                    ("deitado", "Deitado"),
                    ("caminhando", "Caminhando"),
                    ("trabalhando", "Trabalhando"),
                    ("dirigindo", "Dirigindo"),
                    ("exercicio", "Praticando exercício"),
                    ("dormindo", "Dormindo"),
                    ("outra", "Outras atividades"),
                ],
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="atividadedeclarada",
            name="atividade",
            field=models.CharField(
                choices=[
                    ("nao_informada", "Não informada"),
                    ("repouso", "Em repouso"),
                    ("sentado", "Sentado"),
                    ("deitado", "Deitado"),
                    ("caminhando", "Caminhando"),
                    ("trabalhando", "Trabalhando"),
                    ("dirigindo", "Dirigindo"),
                    ("exercicio", "Praticando exercício"),
                    ("dormindo", "Dormindo"),
                    ("outra", "Outras atividades"),
                ],
                max_length=20,
            ),
        ),
    ]
