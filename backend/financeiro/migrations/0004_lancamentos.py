import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0003_categorias_subcategorias"),
    ]

    operations = [
        migrations.AddField(
            model_name="lancamento",
            name="forma",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
        migrations.AddField(
            model_name="lancamento",
            name="observacoes",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="lancamento",
            name="chave_idempotencia",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.AddField(
            model_name="lancamento",
            name="valor_desconto",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=14),
        ),
        migrations.AddField(
            model_name="lancamento",
            name="valor_juros",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=14),
        ),
        migrations.AddField(
            model_name="lancamento",
            name="valor_multa",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=14),
        ),
        migrations.AddField(
            model_name="lancamento",
            name="criado_em",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="lancamento",
            name="atualizado_em",
            field=models.DateTimeField(auto_now=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AlterModelOptions(
            name="lancamento",
            options={"ordering": ["-data_vencimento", "-id"]},
        ),
        migrations.AddConstraint(
            model_name="lancamento",
            constraint=models.UniqueConstraint(
                condition=models.Q(("chave_idempotencia", ""), _negated=True),
                fields=("loja_id", "chave_idempotencia"),
                name="financeiro_lancamento_idempotente",
            ),
        ),
        migrations.CreateModel(
            name="Estorno",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("motivo", models.TextField()),
                ("data_efetiva", models.DateField()),
                ("efeito_origem", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("efeito_destino", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("lancamento", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="estornos", to="financeiro.lancamento")),
            ],
            options={"db_table": "financeiro_estorno", "ordering": ["-criado_em", "-id"]},
        ),
        migrations.CreateModel(
            name="AuditoriaLancamento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("lancamento_numero", models.IntegerField(blank=True, null=True)),
                ("descricao", models.CharField(blank=True, default="", max_length=200)),
                ("acao", models.CharField(max_length=40)),
                ("antes", models.JSONField(blank=True, default=dict)),
                ("depois", models.JSONField(blank=True, default=dict)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("lancamento", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="auditorias", to="financeiro.lancamento")),
            ],
            options={"db_table": "financeiro_auditoria_lancamento", "ordering": ["-criado_em", "-id"]},
        ),
        migrations.CreateModel(
            name="Comprovante",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("nome", models.CharField(max_length=180)),
                ("tipo", models.CharField(max_length=40)),
                ("conteudo", models.BinaryField()),
                ("tamanho", models.PositiveIntegerField()),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("lancamento", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="comprovantes", to="financeiro.lancamento")),
            ],
            options={"db_table": "financeiro_comprovante", "ordering": ["id"]},
        ),
    ]
