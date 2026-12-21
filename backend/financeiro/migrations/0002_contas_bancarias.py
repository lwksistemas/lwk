from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0001_inicial"),
    ]

    operations = [
        migrations.AddField(
            model_name="conta",
            name="agencia",
            field=models.CharField(blank=True, default="", max_length=15),
        ),
        migrations.AddField(
            model_name="conta",
            name="considerar_disponivel",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="conta",
            name="cor",
            field=models.CharField(default="#0B1F3A", max_length=7),
        ),
        migrations.AddField(
            model_name="conta",
            name="data_saldo",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="conta",
            name="icone",
            field=models.CharField(default="banco", max_length=20),
        ),
        migrations.AddField(
            model_name="conta",
            name="instituicao_codigo",
            field=models.CharField(blank=True, default="", max_length=40),
        ),
        migrations.AddField(
            model_name="conta",
            name="numero",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
        migrations.AddField(
            model_name="conta",
            name="observacoes",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="conta",
            name="titular",
            field=models.CharField(blank=True, default="", max_length=120),
        ),
        migrations.AlterField(
            model_name="conta",
            name="instituicao",
            field=models.CharField(blank=True, default="", max_length=120),
        ),
        migrations.AlterField(
            model_name="conta",
            name="tipo",
            field=models.CharField(
                choices=[
                    ("corrente", "Conta corrente"),
                    ("poupanca", "Conta poupança"),
                    ("digital", "Conta digital"),
                    ("carteira", "Carteira em dinheiro"),
                    ("investimento", "Conta de investimentos"),
                    ("outros", "Outros"),
                    ("banco", "Conta bancária"),
                    ("caixa", "Caixa em dinheiro"),
                    ("cartao", "Cartão de crédito"),
                ],
                default="corrente",
                max_length=20,
            ),
        ),
        migrations.CreateModel(
            name="AuditoriaConta",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("conta_nome", models.CharField(max_length=120)),
                ("acao", models.CharField(max_length=40)),
                ("antes", models.JSONField(blank=True, default=dict)),
                ("depois", models.JSONField(blank=True, default=dict)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                (
                    "conta",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="auditorias",
                        to="financeiro.conta",
                    ),
                ),
            ],
            options={"db_table": "financeiro_auditoria_conta", "ordering": ["-criado_em", "-id"]},
        ),
    ]
