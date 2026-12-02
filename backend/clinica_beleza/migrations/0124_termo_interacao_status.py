import django.db.models.deletion
from django.db import migrations, models

STATUS_CHOICES = [
    ("rascunho", "Rascunho"),
    ("aguardando_paciente", "Aguardando Paciente"),
    ("aguardando_profissional", "Aguardando Profissional"),
    ("duvidas", "Paciente com dúvidas"),
    ("esclarecido", "Dúvida esclarecida"),
    ("recusado", "Recusado pelo paciente"),
    ("concluido", "Concluído"),
]


def _status_field():
    return models.CharField(
        choices=STATUS_CHOICES,
        default="rascunho",
        max_length=30,
        verbose_name="Status assinatura",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0123_termo_multi_proc_documento"),
    ]

    operations = [
        migrations.AlterField(
            model_name="consulta",
            name="status_assinatura_termo",
            field=models.CharField(
                choices=STATUS_CHOICES,
                default="rascunho",
                max_length=30,
                verbose_name="Status assinatura termo",
            ),
        ),
        migrations.AlterField(
            model_name="consultatermodocumento",
            name="status_assinatura_termo",
            field=_status_field(),
        ),
        migrations.AlterField(
            model_name="consultatermoprocedimento",
            name="status_assinatura_termo",
            field=_status_field(),
        ),
        migrations.CreateModel(
            name="ConsultaTermoInteracao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True)),
                (
                    "tipo",
                    models.CharField(
                        choices=[
                            ("duvida_paciente", "Dúvida do paciente"),
                            ("esclarecimento_profissional", "Esclarecimento do profissional"),
                            ("recusa", "Recusa"),
                        ],
                        max_length=30,
                    ),
                ),
                ("texto", models.TextField(blank=True, default="")),
                ("autor_nome", models.CharField(blank=True, default="", max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "documento",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="interacoes",
                        to="clinica_beleza.consultatermodocumento",
                    ),
                ),
                (
                    "termo_procedimento",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="interacoes",
                        to="clinica_beleza.consultatermoprocedimento",
                    ),
                ),
            ],
            options={
                "verbose_name": "Interação do termo",
                "verbose_name_plural": "Interações do termo",
                "db_table": "clinica_beleza_consulta_termo_interacao",
                "ordering": ["created_at", "id"],
            },
        ),
        migrations.AddIndex(
            model_name="consultatermointeracao",
            index=models.Index(fields=["documento", "created_at"], name="clin_cb_termoint_doc_idx"),
        ),
    ]
