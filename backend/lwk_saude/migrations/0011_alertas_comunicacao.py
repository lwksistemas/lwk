from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0010_envio_relatorio"),
    ]

    operations = [
        migrations.AddField(
            model_name="dispositivo",
            name="alerta_sem_sinal_enviado",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="dispositivo",
            name="sem_sinal_desde",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="alertaenviado",
            name="tipo",
            field=models.CharField(
                choices=[
                    ("queda", "Possível queda"),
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
                ],
                max_length=20,
            ),
        ),
    ]
