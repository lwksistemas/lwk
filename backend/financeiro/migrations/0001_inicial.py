from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Conta",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("nome", models.CharField(max_length=120)),
                ("instituicao", models.CharField(blank=True, max_length=80)),
                ("tipo", models.CharField(choices=[("banco", "Conta bancária"), ("digital", "Conta digital"), ("caixa", "Caixa em dinheiro"), ("carteira", "Carteira"), ("cartao", "Cartão de crédito")], default="banco", max_length=20)),
                ("saldo_inicial", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("ativa", models.BooleanField(default=True)),
            ],
            options={"db_table": "financeiro_conta", "ordering": ["nome"]},
        ),
        migrations.CreateModel(
            name="Categoria",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("nome", models.CharField(max_length=80)),
                ("tipo", models.CharField(choices=[("receita", "Receita"), ("despesa", "Despesa")], max_length=20)),
                ("cor", models.CharField(blank=True, max_length=7)),
            ],
            options={"db_table": "financeiro_categoria", "ordering": ["nome"]},
        ),
        migrations.CreateModel(
            name="Lancamento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("tipo", models.CharField(choices=[("receita", "Receita"), ("despesa", "Despesa"), ("transferencia", "Transferência")], max_length=20)),
                ("status", models.CharField(choices=[("previsto", "Previsto"), ("realizado", "Realizado"), ("cancelado", "Cancelado")], default="previsto", max_length=20)),
                ("descricao", models.CharField(max_length=200)),
                ("valor", models.DecimalField(decimal_places=2, max_digits=14)),
                ("valor_pago", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("data_competencia", models.DateField()),
                ("data_vencimento", models.DateField()),
                ("data_pagamento", models.DateField(blank=True, null=True)),
                ("categoria_nome", models.CharField(blank=True, max_length=80)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("conta", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="lancamentos", to="financeiro.conta")),
                ("conta_destino", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="entradas_transferencia", to="financeiro.conta")),
            ],
            options={"db_table": "financeiro_lancamento", "ordering": ["data_vencimento", "id"]},
        ),
        migrations.CreateModel(
            name="PermissaoUsuario",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("user_id", models.IntegerField()),
                ("ver_painel", models.BooleanField(default=False)),
                ("ver_lancamentos", models.BooleanField(default=False)),
                ("lancar", models.BooleanField(default=False)),
                ("ver_relatorios", models.BooleanField(default=False)),
                ("configurar", models.BooleanField(default=False)),
            ],
            options={"db_table": "financeiro_permissao"},
        ),
        migrations.AddConstraint(
            model_name="permissaousuario",
            constraint=models.UniqueConstraint(fields=("loja_id", "user_id"), name="financeiro_permissao_usuario"),
        ),
    ]
