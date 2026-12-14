import django.db.models.deletion
from django.db import migrations, models

TIPOS = [
    ("queda", "Possível queda"),
    ("queda_atrasada", "Possível queda recebida com atraso"),
    ("queda_historica", "Possível queda antiga (só registro)"),
    ("queda_local", "Localização da possível queda"),
    ("fc_alta", "Frequência cardíaca alta"),
    ("fc_baixa", "Frequência cardíaca baixa"),
    ("spo2_baixa", "Oxigenação abaixo do limite"),
    ("pa_alta", "Pressão arterial alta"),
    ("pa_baixa", "Pressão arterial baixa"),
    ("celular_sem_sinal", "Celular sem comunicação"),
    ("relogio_sem_sinal", "Relógio sem comunicação"),
    ("sem_comunicacao", "Monitoramento sem comunicação"),
    ("sem_sinal", "Sem comunicação"),
    ("sem_medicao", "Relógio sem medições"),
    ("bateria_celular", "Bateria baixa do celular"),
    ("bateria_relogio", "Bateria baixa do relógio"),
    ("fora_area", "Saída da área segura"),
    ("voltou_area", "Retorno à área segura"),
    ("comunicacao_ok", "Comunicação restabelecida"),
    ("medicao_ok", "Medições restabelecidas"),
    ("bateria_ok", "Bateria restabelecida"),
    ("teste", "Mensagem de teste"),
]


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0011_alertas_comunicacao"),
    ]

    operations = [
        migrations.CreateModel(
            name="Ocorrencia",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("tipo", models.CharField(max_length=20)),
                ("chave", models.CharField(max_length=64)),
                ("aberta_em", models.DateTimeField()),
                ("referencia_em", models.DateTimeField(blank=True, null=True)),
                ("encerrada_em", models.DateTimeField(blank=True, null=True)),
                ("dados", models.JSONField(blank=True, default=dict)),
                (
                    "encerrada_por",
                    models.ForeignKey(
                        blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="lwk_saude.medicao",
                    ),
                ),
                (
                    "pessoa",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="ocorrencias", to="lwk_saude.pessoamonitorada"),
                ),
            ],
            options={
                "verbose_name": "Ocorrência",
                "ordering": ["-aberta_em"],
                "indexes": [models.Index(fields=["pessoa", "tipo", "encerrada_em"], name="saude_ocorrencia_ativa_idx")],
                "constraints": [models.UniqueConstraint(fields=("pessoa", "tipo", "chave"), name="saude_ocorrencia_unica")],
            },
        ),
        migrations.AddField(model_name="alertaenviado", name="mensagem_html", field=models.TextField(blank=True, default="")),
        migrations.AddField(model_name="alertaenviado", name="enviado_aparelho_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(
            model_name="alertaenviado",
            name="ocorrencia",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="alertas", to="lwk_saude.ocorrencia",
            ),
        ),
        migrations.AlterField(model_name="alertaenviado", name="tipo", field=models.CharField(choices=TIPOS, max_length=20)),
        migrations.CreateModel(
            name="EnvioNotificacao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("contato_nome", models.CharField(max_length=120)),
                ("canal", models.CharField(max_length=10)),
                ("destino", models.CharField(max_length=254)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("aguardando", "Aguardando envio"),
                            ("enviando", "Enviando"),
                            ("enviado", "Enviado ao provedor"),
                            ("entregue", "Entregue"),
                            ("lido", "Lido"),
                            ("falhou", "Falha no envio"),
                            ("incerto", "Resposta incerta do provedor"),
                            ("cancelado", "Cancelado"),
                        ],
                        db_index=True,
                        default="aguardando",
                        max_length=10,
                    ),
                ),
                ("prioritario", models.BooleanField(default=False)),
                ("tentativas", models.PositiveSmallIntegerField(default=0)),
                ("historico", models.JSONField(blank=True, default=list)),
                ("erro", models.CharField(blank=True, default="", max_length=300)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("proxima_tentativa_em", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("enviado_em", models.DateTimeField(blank=True, null=True)),
                ("entregue_em", models.DateTimeField(blank=True, null=True)),
                ("lido_em", models.DateTimeField(blank=True, null=True)),
                (
                    "alerta",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notificacoes", to="lwk_saude.alertaenviado"),
                ),
                (
                    "contato",
                    models.ForeignKey(
                        blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="lwk_saude.contatoalerta",
                    ),
                ),
            ],
            options={
                "verbose_name": "Envio de notificação",
                "ordering": ["id"],
                "constraints": [models.UniqueConstraint(fields=("alerta", "contato", "canal"), name="saude_envio_unico")],
            },
        ),
    ]
