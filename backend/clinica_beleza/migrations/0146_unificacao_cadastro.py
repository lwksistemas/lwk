"""Unificação manual: o cadastro de origem aponta para o principal e o código antigo permanece."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0145_dados_cadastro_paciente"),
    ]

    operations = [
        migrations.AddField(
            model_name="patient",
            name="unificado_em",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.deletion.PROTECT,
                related_name="cadastros_unificados",
                to="clinica_beleza.patient",
                verbose_name="Cadastro principal",
            ),
        ),
        migrations.AddField(
            model_name="patient",
            name="unificado_em_data",
            field=models.DateTimeField(blank=True, null=True, verbose_name="Unificado em"),
        ),
        migrations.CreateModel(
            name="PermissaoUnificacao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True)),
                ("user_id", models.IntegerField(db_index=True)),
                ("pode_unificar", models.BooleanField(default=False)),
                ("pode_reverter", models.BooleanField(default=False)),
            ],
            options={
                "db_table": "clinica_beleza_permissao_unificacao",
            },
        ),
        migrations.AddConstraint(
            model_name="permissaounificacao",
            constraint=models.UniqueConstraint(fields=("loja_id", "user_id"), name="uniq_permissao_unificacao_loja_user"),
        ),
        migrations.CreateModel(
            name="UnificacaoCadastro",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True)),
                ("origem_id", models.IntegerField(verbose_name="Cadastro de origem")),
                ("principal_id", models.IntegerField(verbose_name="Cadastro principal")),
                ("origem_codigo", models.CharField(max_length=20)),
                ("principal_codigo", models.CharField(max_length=20)),
                ("motivo", models.CharField(max_length=500)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("usuario_nome", models.CharField(blank=True, default="", max_length=150)),
                ("situacao", models.CharField(choices=[("concluida", "Concluída"), ("revertida", "Revertida")], default="concluida", max_length=20)),
                ("dados_antes", models.JSONField(blank=True, default=dict)),
                ("dados_depois", models.JSONField(blank=True, default=dict)),
                ("vinculos", models.JSONField(blank=True, default=dict)),
                ("quantidades", models.JSONField(blank=True, default=dict)),
                ("financeiro_antes", models.JSONField(blank=True, default=dict)),
                ("financeiro_depois", models.JSONField(blank=True, default=dict)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("revertida_em", models.DateTimeField(blank=True, null=True)),
                ("revertida_por_id", models.IntegerField(blank=True, null=True)),
                ("revertida_por_nome", models.CharField(blank=True, default="", max_length=150)),
                ("motivo_reversao", models.CharField(blank=True, default="", max_length=500)),
            ],
            options={
                "db_table": "clinica_beleza_unificacao_cadastro",
                "ordering": ["-criado_em"],
            },
        ),
        migrations.AddIndex(
            model_name="unificacaocadastro",
            index=models.Index(fields=["loja_id", "origem_id"], name="cb_unif_origem_idx"),
        ),
        migrations.AddIndex(
            model_name="unificacaocadastro",
            index=models.Index(fields=["loja_id", "principal_id"], name="cb_unif_principal_idx"),
        ),
    ]
