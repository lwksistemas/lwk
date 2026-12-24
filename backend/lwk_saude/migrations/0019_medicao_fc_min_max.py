from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0018_frequencia_cardiaca"),
    ]

    operations = [
        migrations.AddField(
            model_name="medicao",
            name="valor_min",
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="medicao",
            name="valor_max",
            field=models.FloatField(blank=True, null=True),
        ),
    ]
