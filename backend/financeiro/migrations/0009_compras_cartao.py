from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0008_cartoes_cadastro"),
    ]

    operations = [
        migrations.CreateModel(
            name="FaturaCartao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("competencia", models.DateField()),
                ("fechamento", models.DateField()),
                ("vencimento", models.DateField()),
                ("situacao", models.CharField(choices=[("aberta", "Aberta"), ("fechada", "Fechada"), ("parcial", "Parcialmente paga"), ("paga", "Paga")], default="aberta", max_length=20)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("cartao", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="faturas", to="financeiro.cartao")),
            ],
            options={"db_table": "financeiro_fatura_cartao", "ordering": ["-competencia", "-id"]},
        ),
        migrations.CreateModel(
            name="CompraRecorrente",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("descricao", models.CharField(max_length=200)),
                ("estabelecimento", models.CharField(blank=True, default="", max_length=160)),
                ("valor", models.DecimalField(decimal_places=2, max_digits=14)),
                ("dia", models.PositiveSmallIntegerField(default=1)),
                ("ativa", models.BooleanField(default=True)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("cartao", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="recorrencias", to="financeiro.cartao")),
                ("categoria", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="compras_recorrentes", to="financeiro.categoria")),
                ("subcategoria", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="compras_recorrentes_detalhe", to="financeiro.categoria")),
            ],
            options={"db_table": "financeiro_compra_recorrente", "ordering": ["descricao", "id"]},
        ),
        migrations.CreateModel(
            name="CompraCartao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("descricao", models.CharField(max_length=200)),
                ("estabelecimento", models.CharField(blank=True, default="", max_length=160)),
                ("data_compra", models.DateField()),
                ("data_original", models.DateField(blank=True, null=True)),
                ("competencia", models.DateField()),
                ("valor_total", models.DecimalField(decimal_places=2, max_digits=14)),
                ("valor_informado", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("tipo", models.CharField(choices=[("avista", "À vista"), ("parcelada", "Parcelada"), ("recorrente", "Recorrente")], default="avista", max_length=20)),
                ("parcelas_qtd", models.PositiveIntegerField(default=1)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("origem", models.CharField(choices=[("manual", "Manual"), ("importacao", "Importação"), ("externo", "Externo")], default="manual", max_length=20)),
                ("identificacao_externa", models.CharField(blank=True, default="", max_length=80)),
                ("conciliacao", models.CharField(default="pendente", max_length=20)),
                ("realizada", models.BooleanField(default=True)),
                ("chave_idempotencia", models.CharField(blank=True, default="", max_length=64)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("cartao", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="compras", to="financeiro.cartao")),
                ("categoria", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="compras_cartao", to="financeiro.categoria")),
                ("compra_manual", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="importadas", to="financeiro.compracartao")),
                ("recorrencia", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="ocorrencias", to="financeiro.comprarecorrente")),
                ("subcategoria", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="compras_cartao_detalhe", to="financeiro.categoria")),
            ],
            options={"db_table": "financeiro_compra_cartao", "ordering": ["-data_compra", "-id"]},
        ),
        migrations.CreateModel(
            name="ParcelaCompra",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("numero", models.PositiveIntegerField()),
                ("total", models.PositiveIntegerField()),
                ("competencia", models.DateField()),
                ("valor", models.DecimalField(decimal_places=2, max_digits=14)),
                ("valor_informado", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("identificacao_externa", models.CharField(blank=True, default="", max_length=80)),
                ("compra", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="parcelas", to="financeiro.compracartao")),
                ("fatura", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="parcelas", to="financeiro.faturacartao")),
                ("lancamento", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="parcelas_cartao", to="financeiro.lancamento")),
            ],
            options={"db_table": "financeiro_parcela_compra", "ordering": ["numero", "id"]},
        ),
        migrations.CreateModel(
            name="AuditoriaCompra",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("compra_descricao", models.CharField(blank=True, default="", max_length=200)),
                ("acao", models.CharField(max_length=40)),
                ("antes", models.JSONField(blank=True, default=dict)),
                ("depois", models.JSONField(blank=True, default=dict)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("compra", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="auditorias", to="financeiro.compracartao")),
            ],
            options={"db_table": "financeiro_auditoria_compra", "ordering": ["-criado_em", "-id"]},
        ),
        migrations.AddConstraint(
            model_name="faturacartao",
            constraint=models.UniqueConstraint(fields=("loja_id", "cartao", "competencia"), name="financeiro_fatura_cartao_unica"),
        ),
        migrations.AddConstraint(
            model_name="compracartao",
            constraint=models.UniqueConstraint(condition=models.Q(("chave_idempotencia", ""), _negated=True), fields=("loja_id", "chave_idempotencia"), name="financeiro_compra_cartao_idempotente"),
        ),
        migrations.AddConstraint(
            model_name="compracartao",
            constraint=models.UniqueConstraint(condition=models.Q(("identificacao_externa", ""), _negated=True), fields=("loja_id", "cartao", "identificacao_externa"), name="financeiro_compra_cartao_externa"),
        ),
        migrations.AddConstraint(
            model_name="parcelacompra",
            constraint=models.UniqueConstraint(fields=("loja_id", "compra", "numero"), name="financeiro_parcela_compra_unica"),
        ),
    ]
