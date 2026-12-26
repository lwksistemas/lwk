from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0015_gerenciar_adequacao"),
    ]

    operations = [
        migrations.AddField(
            model_name="lancamento",
            name="identificador_transacao",
            field=models.CharField(blank=True, db_index=True, default="", max_length=80),
        ),
        migrations.AddField(
            model_name="comprovante",
            name="hash_arquivo",
            field=models.CharField(blank=True, db_index=True, default="", max_length=64),
        ),
        migrations.CreateModel(
            name="MemoriaClassificacao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("chave", models.CharField(max_length=120)),
                ("tipo", models.CharField(max_length=20)),
                ("responsavel_usuario_id", models.IntegerField(blank=True, null=True)),
                ("usos", models.PositiveIntegerField(default=1)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("categoria", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="memorias", to="financeiro.categoria")),
                ("subcategoria", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="memorias_detalhe", to="financeiro.categoria")),
            ],
            options={
                "db_table": "financeiro_memoria_classificacao",
            },
        ),
        migrations.CreateModel(
            name="UsoIaFinanceiro",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("tipo", models.CharField(choices=[("comprovante", "Comprovante"), ("voz", "Voz"), ("interpretacao", "Interpretação")], max_length=20)),
                ("modelo", models.CharField(blank=True, default="", max_length=80)),
                ("sucesso", models.BooleanField(default=False)),
                ("tokens_entrada", models.PositiveIntegerField(default=0)),
                ("tokens_saida", models.PositiveIntegerField(default=0)),
                ("segundos_audio", models.PositiveIntegerField(default=0)),
                ("custo_estimado", models.DecimalField(decimal_places=6, default=0, max_digits=10)),
                ("falha", models.CharField(blank=True, default="", max_length=40)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "db_table": "financeiro_uso_ia",
                "ordering": ["-criado_em", "-id"],
            },
        ),
        migrations.AddConstraint(
            model_name="memoriaclassificacao",
            constraint=models.UniqueConstraint(fields=("loja_id", "chave", "tipo", "responsavel_usuario_id"), name="financeiro_memoria_classificacao_unica"),
        ),
    ]
