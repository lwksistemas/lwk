from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0016_lancamentos_inteligentes"),
    ]

    operations = [
        migrations.AddField(model_name="importacaofatura", name="instituicao_lida", field=models.CharField(blank=True, default="", max_length=120)),
        migrations.AddField(model_name="importacaofatura", name="cartao_final_lido", field=models.CharField(blank=True, default="", max_length=4)),
        migrations.AddField(model_name="importacaofatura", name="cartao_sugerido_id", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="importacaofatura", name="aviso_cartao", field=models.CharField(blank=True, default="", max_length=240)),
        migrations.AddField(model_name="importacaofatura", name="paginas", field=models.PositiveIntegerField(default=0)),
        migrations.AddField(model_name="importacaofatura", name="custo_ia", field=models.DecimalField(decimal_places=6, default=0, max_digits=10)),
        migrations.AddField(model_name="importacaofaturaitem", name="estabelecimento", field=models.CharField(blank=True, default="", max_length=160)),
        migrations.AddField(model_name="importacaofaturaitem", name="subcategoria_sugerida", field=models.CharField(blank=True, default="", max_length=80)),
        migrations.AddField(model_name="importacaofaturaitem", name="categoria_id_sugerida", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="importacaofaturaitem", name="subcategoria_id_sugerida", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="importacaofaturaitem", name="justificativa", field=models.CharField(blank=True, default="", max_length=240)),
        migrations.AddField(model_name="importacaofaturaitem", name="revisao_feita", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="importacaofaturaitem", name="candidatas", field=models.JSONField(blank=True, default=list)),
        migrations.AddField(model_name="importacaofaturaitem", name="despesas_parecidas", field=models.JSONField(blank=True, default=list)),
        migrations.AlterField(
            model_name="usoiafinanceiro",
            name="tipo",
            field=models.CharField(choices=[("comprovante", "Comprovante"), ("voz", "Voz"), ("interpretacao", "Interpretação"), ("fatura", "Fatura")], max_length=20),
        ),
    ]
