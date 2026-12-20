from django.conf import settings
from django.db import migrations, models
from django.utils import timezone


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("superadmin", "0082_loja_dominio_app"),
    ]

    operations = [
        migrations.CreateModel(
            name="SessaoFinanceiro",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.PositiveIntegerField(db_index=True)),
                ("session_id", models.CharField(db_index=True, max_length=64, unique=True)),
                ("token_hash", models.CharField(max_length=64)),
                ("senha_hash", models.CharField(max_length=256)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("last_activity", models.DateTimeField(default=timezone.now)),
                ("user", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="sessoes_financeiras", to=settings.AUTH_USER_MODEL)),
            ],
            options={"db_table": "financeiro_sessao_aparelho"},
        ),
    ]
