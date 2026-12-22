from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0010_faturas_limites"),
    ]

    operations = [
        migrations.CreateModel(
            name="GeracaoFechamento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("iniciado_em", models.DateTimeField()),
                ("concluido_em", models.DateTimeField(auto_now_add=True)),
                ("situacao", models.CharField(max_length=20)),
                ("fechadas", models.PositiveIntegerField(default=0)),
                ("detalhe", models.TextField(blank=True, default="")),
            ],
            options={
                "db_table": "financeiro_geracao_fechamento",
                "ordering": ["-iniciado_em", "-id"],
            },
        ),
    ]
