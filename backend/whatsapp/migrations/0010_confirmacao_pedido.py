# Pedido de confirmação de agenda: id da mensagem enviada, geração e resultado da resposta.
# Só identificadores e horários; nenhum texto de conversa.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("whatsapp", "0009_whatsappconfig_mensagem_cobranca"),
    ]

    operations = [
        migrations.CreateModel(
            name="WhatsAppConfirmacaoPedido",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("modulo", models.CharField(default="clinica_beleza", max_length=32)),
                ("appointment_id", models.PositiveIntegerField()),
                ("geracao", models.PositiveIntegerField(default=1)),
                ("origem", models.CharField(
                    choices=[
                        ("regra", "Regra de antecedência"),
                        ("reagendamento", "Reagendamento"),
                        ("manual", "Reenvio manual"),
                    ],
                    default="manual",
                    max_length=16,
                )),
                ("instancia", models.CharField(blank=True, default="", max_length=64)),
                ("provedor_id", models.CharField(blank=True, default="", max_length=100)),
                ("enviado_em", models.DateTimeField(auto_now_add=True)),
                ("resposta_acao", models.CharField(blank=True, default="", max_length=16)),
                ("resposta_msg_id", models.CharField(blank=True, default="", max_length=100)),
                ("resposta_original_em", models.DateTimeField(blank=True, null=True)),
                ("resposta_recebida_em", models.DateTimeField(blank=True, null=True)),
                ("resultado", models.CharField(blank=True, default="", max_length=16)),
                ("motivo", models.CharField(blank=True, default="", max_length=40)),
            ],
            options={
                "verbose_name": "Pedido de confirmação de agenda",
                "verbose_name_plural": "Pedidos de confirmação de agenda",
                "indexes": [
                    models.Index(fields=["modulo", "appointment_id"], name="wa_conf_pedido_appt_idx"),
                    models.Index(fields=["provedor_id"], name="wa_conf_pedido_prov_idx"),
                    models.Index(fields=["enviado_em"], name="wa_conf_pedido_env_idx"),
                ],
            },
        ),
    ]
