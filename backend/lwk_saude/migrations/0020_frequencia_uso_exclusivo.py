from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0019_medicao_fc_min_max"),
    ]

    operations = [
        migrations.AddField(
            model_name="pessoamonitorada",
            name="uso_exclusivo_desde",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="comparacaofrequencia",
            name="tipo_aparelho",
            field=models.CharField(blank=True, default="", max_length=80),
        ),
        migrations.AlterField(
            model_name="sintomafrequencia",
            name="atividade",
            field=models.CharField(
                choices=[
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
        migrations.CreateModel(
            name="PeriodoExcluidoRelatorio",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("inicio", models.DateTimeField(db_index=True)),
                ("fim", models.DateTimeField()),
                ("motivo", models.CharField(choices=[("outra_pessoa", "Outra pessoa utilizou o dispositivo"), ("nao_identificado", "Não foi possível identificar quem utilizava o relógio")], max_length=24)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("usuario", models.CharField(blank=True, default="", max_length=150)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("pessoa", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="periodos_excluidos_fc", to="lwk_saude.pessoamonitorada")),
            ],
            options={"verbose_name": "Período excluído do relatório de frequência", "ordering": ["-inicio"]},
        ),
        migrations.CreateModel(
            name="AtividadeDeclarada",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("episodio_chave", models.CharField(db_index=True, max_length=40)),
                ("momento", models.DateTimeField()),
                ("atividade", models.CharField(choices=[("repouso", "Em repouso"), ("sentado", "Sentado"), ("deitado", "Deitado"), ("caminhando", "Caminhando"), ("trabalhando", "Trabalhando"), ("dirigindo", "Dirigindo"), ("exercicio", "Praticando exercício"), ("dormindo", "Dormindo"), ("outra", "Outras atividades")], max_length=20)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("usuario", models.CharField(blank=True, default="", max_length=150)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("pessoa", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="atividades_fc", to="lwk_saude.pessoamonitorada")),
            ],
            options={"verbose_name": "Atividade declarada no episódio", "ordering": ["-criado_em"]},
        ),
    ]
