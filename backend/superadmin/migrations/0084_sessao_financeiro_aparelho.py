from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("superadmin", "0083_sessao_financeiro"),
    ]

    operations = [
        migrations.AddField(
            model_name="sessaofinanceiro",
            name="dispositivo",
            field=models.CharField(blank=True, default="", max_length=32),
        ),
        migrations.AddField(
            model_name="sessaofinanceiro",
            name="sistema",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.AddField(
            model_name="sessaofinanceiro",
            name="navegador",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
    ]
