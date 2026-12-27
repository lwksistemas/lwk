from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0023_botao_em_todos_alertas"),
    ]

    operations = [
        migrations.CreateModel(
            name="TransicaoTecnica",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("grupo", models.CharField(db_index=True, max_length=20)),
                ("tipo", models.CharField(max_length=40)),
                ("titulo", models.CharField(max_length=120)),
                ("efetivo_em", models.DateTimeField(blank=True, null=True)),
                ("identificado_em", models.DateTimeField()),
                ("recebido_em", models.DateTimeField()),
                ("origem", models.CharField(blank=True, default="", max_length=80)),
                ("chave", models.CharField(max_length=80)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("dispositivo", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="transicoes_tecnicas", to="lwk_saude.dispositivo")),
                ("pessoa", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="transicoes_tecnicas", to="lwk_saude.pessoamonitorada")),
            ],
            options={
                "verbose_name": "Transição técnica",
                "ordering": ["-recebido_em", "-id"],
            },
        ),
        migrations.AddConstraint(
            model_name="transicaotecnica",
            constraint=models.UniqueConstraint(fields=("loja_id", "pessoa", "chave"), name="saude_transicao_chave_unica"),
        ),
        migrations.AddIndex(
            model_name="transicaotecnica",
            index=models.Index(fields=["pessoa", "recebido_em"], name="saude_transicao_pessoa_rec_idx"),
        ),
    ]
