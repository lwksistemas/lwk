"""Ficha de equipamento. Não altera produtos, saldos nem custos já gravados."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0130_produto_finalidade_sem_padrao"),
    ]

    operations = [
        migrations.AddField(
            model_name="notaentradanfe",
            name="operacao_confirmada",
            field=models.CharField(
                blank=True,
                default="",
                help_text="mercadoria, equipamento ou remessa. Vazio nas notas antigas.",
                max_length=20,
                verbose_name="Operação confirmada",
            ),
        ),
        migrations.CreateModel(
            name="EquipamentoClinica",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("nome", models.CharField(max_length=200, verbose_name="Nome")),
                ("propriedade", models.CharField(choices=[("proprio", "Próprio da clínica"), ("alugado", "Alugado / locado"), ("comodato", "Comodato"), ("emprestado", "Emprestado")], max_length=20)),
                ("marca", models.CharField(blank=True, default="", max_length=100)),
                ("modelo", models.CharField(blank=True, default="", max_length=100)),
                ("numero_serie", models.CharField(blank=True, default="", max_length=80)),
                ("proprietario_nome", models.CharField(blank=True, default="", max_length=200)),
                ("proprietario_documento", models.CharField(blank=True, default="", max_length=20)),
                ("data_entrada", models.DateField(blank=True, null=True)),
                ("previsao_devolucao", models.DateField(blank=True, null=True)),
                ("data_devolucao", models.DateField(blank=True, null=True)),
                ("valor", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("modalidade_locacao", models.CharField(blank=True, choices=[("", "—"), ("mensal", "Mensal"), ("periodo", "Por período"), ("por_uso", "Por uso")], default="", max_length=20)),
                ("situacao", models.CharField(choices=[("em_uso", "Em uso"), ("manutencao", "Em manutenção"), ("a_devolver", "A devolver"), ("devolvido", "Devolvido"), ("baixado", "Baixado")], default="em_uso", max_length=20)),
                ("documento_tipo", models.CharField(blank=True, default="", max_length=20)),
                ("chave_nfe", models.CharField(blank=True, default="", max_length=44)),
                ("numero_nota", models.CharField(blank=True, default="", max_length=20)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("fornecedor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="equipamentos", to="clinica_beleza.fornecedor")),
                ("produto", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="equipamentos", to="clinica_beleza.produtoestoque")),
            ],
            options={"ordering": ["nome", "numero_serie"]},
        ),
        migrations.CreateModel(
            name="EquipamentoAnexo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("nome", models.CharField(max_length=200)),
                ("tipo", models.CharField(default="outro", max_length=20)),
                ("arquivo", models.FileField(upload_to="clinica/equipamentos/%Y/%m/")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("equipamento", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="anexos", to="clinica_beleza.equipamentoclinica")),
            ],
        ),
        migrations.CreateModel(
            name="UsoEquipamento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("inicio", models.DateTimeField(auto_now_add=True)),
                ("observacao", models.CharField(blank=True, default="", max_length=200)),
                ("appointment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="usos_equipamento", to="clinica_beleza.appointment")),
                ("consulta", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="usos_equipamento", to="clinica_beleza.consulta")),
                ("equipamento", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="usos", to="clinica_beleza.equipamentoclinica")),
                ("profissional", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="usos_equipamento", to="clinica_beleza.professional")),
            ],
            options={"ordering": ["-inicio"]},
        ),
        migrations.AddConstraint(
            model_name="usoequipamento",
            constraint=models.UniqueConstraint(condition=models.Q(("consulta__isnull", False)), fields=("equipamento", "consulta"), name="cb_uso_equip_consulta_uniq"),
        ),
    ]
