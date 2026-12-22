from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0011_geracao_fechamento"),
    ]

    operations = [
        migrations.CreateModel(
            name="ImportacaoFatura",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("competencia", models.DateField()),
                ("fechamento", models.DateField()),
                ("vencimento", models.DateField()),
                ("formato", models.CharField(max_length=10)),
                ("nome_arquivo", models.CharField(max_length=180)),
                ("hash_arquivo", models.CharField(db_index=True, max_length=64)),
                ("conteudo", models.BinaryField()),
                ("tamanho", models.PositiveIntegerField(default=0)),
                ("situacao", models.CharField(choices=[("previa", "Prévia"), ("confirmada", "Confirmada"), ("desfeita", "Desfeita")], default="previa", max_length=20)),
                ("valor_informado", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("totais", models.JSONField(blank=True, default=dict)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("confirmado_em", models.DateTimeField(blank=True, null=True)),
                ("desfeito_em", models.DateTimeField(blank=True, null=True)),
                ("detalhe", models.TextField(blank=True, default="")),
                ("cartao", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="importacoes", to="financeiro.cartao")),
                ("fatura", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="importacoes", to="financeiro.faturacartao")),
            ],
            options={
                "db_table": "financeiro_importacao_fatura",
                "ordering": ["-criado_em", "-id"],
            },
        ),
        migrations.CreateModel(
            name="ImportacaoFaturaItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("linha", models.PositiveIntegerField(default=1)),
                ("data_compra", models.DateField()),
                ("descricao", models.CharField(max_length=200)),
                ("valor", models.DecimalField(decimal_places=2, max_digits=14)),
                ("natureza", models.CharField(default="compra", max_length=20)),
                ("parcela_numero", models.PositiveIntegerField(default=1)),
                ("parcela_total", models.PositiveIntegerField(default=1)),
                ("cartao_final", models.CharField(blank=True, default="", max_length=4)),
                ("identificacao_externa", models.CharField(blank=True, default="", max_length=80)),
                ("categoria_sugerida", models.CharField(blank=True, default="", max_length=80)),
                ("situacao", models.CharField(default="nova", max_length=24)),
                ("acao", models.CharField(default="criar", max_length=20)),
                ("cartao", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="itens_importados", to="financeiro.cartao")),
                ("compra", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="itens_importacao", to="financeiro.compracartao")),
                ("importacao", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="itens", to="financeiro.importacaofatura")),
            ],
            options={
                "db_table": "financeiro_importacao_fatura_item",
                "ordering": ["linha", "id"],
            },
        ),
    ]
