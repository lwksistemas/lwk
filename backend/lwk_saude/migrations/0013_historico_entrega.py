from django.db import migrations, models

ESTADOS = [
    ("aguardando", "Aguardando envio"),
    ("enviando", "Enviando"),
    ("enviado", "Enviado ao provedor"),
    ("entregue", "Entregue"),
    ("lido", "Lido"),
    ("falhou", "Falha no envio"),
    ("incerto", "Resposta incerta do provedor"),
    ("cancelado", "Cancelado"),
    ("expirado", "Não enviada — prazo de envio excedido"),
]


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0012_ocorrencias_envios"),
    ]

    operations = [
        migrations.AddField(model_name="alertaenviado", name="contexto", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(
            model_name="envionotificacao", name="provedor_id", field=models.CharField(blank=True, db_index=True, default="", max_length=120),
        ),
        migrations.AddField(model_name="envionotificacao", name="instancia", field=models.CharField(blank=True, default="", max_length=80)),
        migrations.AlterField(
            model_name="envionotificacao",
            name="estado",
            field=models.CharField(choices=ESTADOS, db_index=True, default="aguardando", max_length=10),
        ),
    ]
