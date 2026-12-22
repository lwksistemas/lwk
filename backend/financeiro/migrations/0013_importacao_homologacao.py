from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0012_importacao_fatura"),
    ]

    operations = [
        migrations.AddField(
            model_name="comprovante",
            name="arquivo_url",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.AlterField(
            model_name="comprovante",
            name="conteudo",
            field=models.BinaryField(blank=True, default=b""),
        ),
        migrations.AddField(
            model_name="importacaofatura",
            name="arquivo_url",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.AlterField(
            model_name="importacaofatura",
            name="conteudo",
            field=models.BinaryField(blank=True, default=b""),
        ),
        migrations.CreateModel(
            name="MapeamentoFaturaCsv",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("instituicao_codigo", models.CharField(max_length=40)),
                ("mapeamento", models.JSONField(blank=True, default=dict)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "financeiro_mapeamento_fatura_csv",
            },
        ),
        migrations.AddConstraint(
            model_name="mapeamentofaturacsv",
            constraint=models.UniqueConstraint(fields=("loja_id", "instituicao_codigo"), name="financeiro_mapeamento_csv_instituicao"),
        ),
    ]
