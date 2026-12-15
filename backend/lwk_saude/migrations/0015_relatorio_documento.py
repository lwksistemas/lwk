import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0014_reenvio_confirmacao_relatorios"),
    ]

    operations = [
        migrations.AddField(model_name="relatorioenviado", name="versao", field=models.PositiveSmallIntegerField(default=1)),
        migrations.AddField(
            model_name="relatorioenviado",
            name="versao_de",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="versoes", to="lwk_saude.relatorioenviado",
            ),
        ),
        migrations.AddField(model_name="relatorioenviado", name="documento_url", field=models.CharField(blank=True, default="", max_length=500)),
        migrations.AddField(
            model_name="relatorioenviado", name="documento_sha256", field=models.CharField(blank=True, db_index=True, default="", max_length=64),
        ),
        migrations.AddField(model_name="relatorioenviado", name="documento_tamanho", field=models.PositiveIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="relatorioenviado", name="documento_gerado_em", field=models.DateTimeField(blank=True, null=True)),
    ]
