from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0024_transicao_tecnica"),
    ]

    operations = [
        migrations.AddField(model_name="medicao", name="primeiro_lido_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="ultimo_lido_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="primeira_captura_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="ultima_captura_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="captura_representativa_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="primeiro_callback_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="ultimo_callback_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="primeira_entrada_fila_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="revisao_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="primeira_tentativa_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="ultima_tentativa_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="primeira_aceitacao_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="aceitacao_revisao_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="medicao", name="rota_primeira", field=models.CharField(blank=True, max_length=20, null=True)),
        migrations.AddField(model_name="medicao", name="rota_ultima", field=models.CharField(blank=True, max_length=20, null=True)),
        migrations.AddField(model_name="medicao", name="rota_revisao", field=models.CharField(blank=True, max_length=20, null=True)),
        migrations.AddField(model_name="medicao", name="rotas_alternativas", field=models.CharField(blank=True, max_length=80, null=True)),
        migrations.AddField(model_name="medicao", name="revisao_atual", field=models.CharField(blank=True, max_length=80, null=True)),
    ]
