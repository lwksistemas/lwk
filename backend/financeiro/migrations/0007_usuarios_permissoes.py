from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0006_series_idempotencia_baixas_comprovantes"),
    ]

    operations = [
        migrations.AddField(model_name="permissaousuario", name="perfil", field=models.CharField(blank=True, default="", max_length=20)),
        migrations.AddField(model_name="permissaousuario", name="ativo", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="permissaousuario", name="celular", field=models.CharField(blank=True, default="", max_length=20)),
        migrations.AddField(model_name="permissaousuario", name="ver_dashboard", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_saldos", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="cadastrar_receitas", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="cadastrar_despesas", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="editar_lancamentos", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="transferir", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="confirmar_pagamentos", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="confirmar_recebimentos", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="baixas_parciais", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="cancelar", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="estornar", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="gerenciar_series", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="gerenciar_contas", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="gerenciar_categorias", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_calendario", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_comprovantes", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="anexar_comprovantes", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="gerenciar_usuarios", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="acessar_configuracoes", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="cartoes", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="investimentos", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="relatorios", field=models.BooleanField(default=False)),
        migrations.CreateModel(
            name="AuditoriaAcesso",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("usuario_alvo_id", models.IntegerField(blank=True, null=True)),
                ("acao", models.CharField(max_length=40)),
                ("antes", models.JSONField(blank=True, default=dict)),
                ("depois", models.JSONField(blank=True, default=dict)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
            ],
            options={"db_table": "financeiro_auditoria_acesso", "ordering": ["-criado_em", "-id"]},
        ),
    ]
