from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0009_compras_cartao"),
    ]

    operations = [
        migrations.AddField(
            model_name="faturacartao",
            name="valor_pago",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=14),
        ),
        migrations.AddField(
            model_name="faturacartao",
            name="fechada_em",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name="AuditoriaFatura",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("fatura_rotulo", models.CharField(blank=True, default="", max_length=80)),
                ("acao", models.CharField(max_length=40)),
                ("antes", models.JSONField(blank=True, default=dict)),
                ("depois", models.JSONField(blank=True, default=dict)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("fatura", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="auditorias", to="financeiro.faturacartao")),
            ],
            options={"db_table": "financeiro_auditoria_fatura", "ordering": ["-criado_em", "-id"]},
        ),
    ]
