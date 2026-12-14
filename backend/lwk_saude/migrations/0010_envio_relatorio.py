import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0009_permissao_localizacao"),
    ]

    operations = [
        migrations.CreateModel(
            name="EnvioRelatorio",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("ativo", models.BooleanField(default=True)),
                (
                    "periodicidade",
                    models.CharField(
                        choices=[("diario", "Diário"), ("semanal", "Semanal"), ("mensal", "Mensal")],
                        default="semanal",
                        max_length=10,
                    ),
                ),
                ("dia_semana", models.PositiveSmallIntegerField(default=0)),
                ("dia_mes", models.PositiveSmallIntegerField(default=1)),
                ("hora", models.TimeField()),
                ("contatos", models.JSONField(blank=True, default=list)),
                ("por_whatsapp", models.BooleanField(default=True)),
                ("por_email", models.BooleanField(default=True)),
                ("indicadores", models.JSONField(blank=True, default=list)),
                ("proximo_envio", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("ultimo_envio", models.DateTimeField(blank=True, null=True)),
                ("ultimo_resultado", models.JSONField(blank=True, default=list)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                (
                    "pessoa",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="envios_relatorio",
                        to="lwk_saude.pessoamonitorada",
                    ),
                ),
            ],
            options={
                "verbose_name": "Envio automático de relatório",
                "ordering": ["id"],
            },
        ),
    ]
