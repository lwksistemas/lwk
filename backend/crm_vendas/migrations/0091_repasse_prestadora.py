from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("crm_vendas", "0090_proposta_validade_comercial"),
    ]

    operations = [
        migrations.CreateModel(
            name="RepassePrestadora",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("numero", models.CharField(max_length=30)),
                ("competencia", models.CharField(max_length=7)),
                ("periodo_inicio", models.DateField(blank=True, null=True)),
                ("periodo_fim", models.DateField(blank=True, null=True)),
                ("pedido", models.CharField(blank=True, max_length=30)),
                ("valor_total", models.DecimalField(decimal_places=2, max_digits=12)),
                ("beneficiarios", models.JSONField(default=list)),
                ("arquivo", models.BinaryField()),
                ("arquivo_nome", models.CharField(blank=True, max_length=180)),
                ("nfse_id", models.IntegerField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "prestadora",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="repasses",
                        to="crm_vendas.conta",
                    ),
                ),
            ],
            options={
                "db_table": "crm_repasse_prestadora",
            },
        ),
        migrations.AddConstraint(
            model_name="repasseprestadora",
            constraint=models.UniqueConstraint(
                fields=("loja_id", "prestadora", "numero"),
                name="repasse_loja_prestadora_numero",
            ),
        ),
    ]
