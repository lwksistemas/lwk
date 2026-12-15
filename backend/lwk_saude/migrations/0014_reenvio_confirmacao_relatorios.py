import django.db.models.deletion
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
LOJA = ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro"))


def _id():
    return ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID"))


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0013_historico_entrega"),
    ]

    operations = [
        migrations.AddField(model_name="envionotificacao", name="sequencia", field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name="envionotificacao", name="reenvio_por", field=models.CharField(blank=True, default="", max_length=150)),
        migrations.AddField(model_name="envionotificacao", name="motivo_reenvio", field=models.CharField(blank=True, default="", max_length=300)),
        migrations.AddField(model_name="envionotificacao", name="mensagem", field=models.TextField(blank=True, default="")),
        migrations.RemoveConstraint(model_name="envionotificacao", name="saude_envio_unico"),
        migrations.AddConstraint(
            model_name="envionotificacao",
            constraint=models.UniqueConstraint(fields=("alerta", "contato", "canal", "sequencia"), name="saude_envio_unico_seq"),
        ),
        migrations.CreateModel(
            name="ConfirmacaoLink",
            fields=[
                _id(), LOJA,
                ("contato_nome", models.CharField(max_length=120)),
                ("token_hash", models.CharField(max_length=64, unique=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("expira_em", models.DateTimeField()),
                ("revogado_em", models.DateTimeField(blank=True, null=True)),
                ("revogado_motivo", models.CharField(blank=True, default="", max_length=200)),
                ("alerta", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="confirmacoes", to="lwk_saude.alertaenviado")),
                ("contato", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="lwk_saude.contatoalerta")),
            ],
            options={
                "verbose_name": "Link de confirmação",
                "constraints": [models.UniqueConstraint(fields=("alerta", "contato"), name="saude_confirmacao_unica")],
            },
        ),
        migrations.CreateModel(
            name="ConfirmacaoAcao",
            fields=[
                _id(), LOJA,
                ("acao", models.CharField(choices=[("recebido", "Confirmou o recebimento"), ("contato", "Está tentando entrar em contato"), ("assistencia", "Está prestando assistência")], max_length=12)),
                ("em", models.DateTimeField(auto_now_add=True)),
                ("link", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="acoes", to="lwk_saude.confirmacaolink")),
            ],
            options={"verbose_name": "Ação de confirmação", "ordering": ["em"]},
        ),
        migrations.CreateModel(
            name="RelatorioEnviado",
            fields=[
                _id(), LOJA,
                ("origem", models.CharField(choices=[("automatico", "Automático"), ("manual", "Enviar agora"), ("reenvio", "Reenvio")], default="automatico", max_length=10)),
                ("periodicidade", models.CharField(choices=[("diario", "Diário"), ("semanal", "Semanal"), ("mensal", "Mensal")], max_length=10)),
                ("desde", models.DateTimeField()),
                ("ate", models.DateTimeField()),
                ("indicadores", models.JSONField(blank=True, default=list)),
                ("gerado_em", models.DateTimeField(auto_now_add=True)),
                ("usuario", models.CharField(blank=True, default="", max_length=150)),
                ("teste", models.BooleanField(default=False)),
                ("agendamento", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="historico", to="lwk_saude.enviorelatorio")),
                ("pessoa", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="relatorios_enviados", to="lwk_saude.pessoamonitorada")),
                ("reenvio_de", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="lwk_saude.relatorioenviado")),
            ],
            options={"verbose_name": "Relatório enviado", "ordering": ["-gerado_em"]},
        ),
        migrations.CreateModel(
            name="RelatorioEnvio",
            fields=[
                _id(), LOJA,
                ("contato_nome", models.CharField(max_length=120)),
                ("canal", models.CharField(max_length=10)),
                ("destino", models.CharField(max_length=254)),
                ("estado", models.CharField(choices=ESTADOS, db_index=True, default="aguardando", max_length=10)),
                ("tentativas", models.PositiveSmallIntegerField(default=0)),
                ("historico", models.JSONField(blank=True, default=list)),
                ("erro", models.CharField(blank=True, default="", max_length=300)),
                ("proxima_tentativa_em", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("enviado_em", models.DateTimeField(blank=True, null=True)),
                ("provedor_id", models.CharField(blank=True, default="", max_length=120)),
                ("contato", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="lwk_saude.contatoalerta")),
                ("relatorio", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="itens", to="lwk_saude.relatorioenviado")),
            ],
            options={
                "verbose_name": "Envio de relatório",
                "ordering": ["id"],
                "constraints": [models.UniqueConstraint(fields=("relatorio", "contato", "canal"), name="saude_relatorio_envio_unico")],
            },
        ),
    ]
