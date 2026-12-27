from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0021_frequencia_ajustes_finais"),
    ]

    operations = [
        migrations.CreateModel(
            name="ConfiguracaoMensagem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("mensagens_interativas", models.BooleanField(default=True)),
                ("banner", models.BooleanField(default=True)),
                ("somente_teste", models.BooleanField(default=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "Configuração de mensagem",
            },
        ),
        migrations.AddConstraint(
            model_name="configuracaomensagem",
            constraint=models.UniqueConstraint(fields=("loja_id",), name="lwk_saude_config_mensagem_loja"),
        ),
    ]
