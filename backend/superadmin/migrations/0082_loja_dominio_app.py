from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("superadmin", "0081_plano_agendamento_online_completo"),
    ]

    operations = [
        migrations.AddField(
            model_name="loja",
            name="dominio_app",
            field=models.CharField(
                blank=True,
                help_text="Host do login/ERP (ex.: app.clinicaharmonis.com.br). Plano Completo.",
                max_length=255,
                null=True,
                unique=True,
            ),
        ),
        migrations.AlterField(
            model_name="loja",
            name="dominio_customizado",
            field=models.CharField(
                blank=True,
                help_text="Host das páginas públicas (ex.: agenda.clinicaharmonis.com.br).",
                max_length=255,
                null=True,
                unique=True,
            ),
        ),
    ]
