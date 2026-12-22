from django.db import migrations, models
import django.db.models.deletion


GESTOR = {
    "ver_cartoes": True,
    "ver_limites": True,
    "gerenciar_cartoes": True,
    "registrar_compras": True,
    "editar_compras": True,
    "ver_faturas": True,
    "fechar_faturas": True,
    "pagar_faturas": True,
    "estornar_cartoes": True,
    "ver_historico_cartoes": True,
}
OPERADOR = {
    "ver_cartoes": True,
    "ver_limites": True,
    "registrar_compras": True,
    "editar_compras": True,
    "ver_faturas": True,
    "ver_historico_cartoes": True,
}
CONSULTA = {
    "ver_cartoes": True,
    "ver_limites": True,
    "ver_faturas": True,
    "ver_historico_cartoes": True,
}


def preencher_perfis(apps, schema_editor):
    PermissaoUsuario = apps.get_model("financeiro", "PermissaoUsuario")
    for marca in PermissaoUsuario.objects.all():
        perfil = (marca.perfil or "").strip()
        if perfil in {"administrador", "gestor"}:
            marcas = GESTOR
        elif perfil == "operador":
            marcas = OPERADOR
        elif perfil == "consulta":
            marcas = CONSULTA
        else:
            continue
        for campo, valor in marcas.items():
            setattr(marca, campo, valor)
        marca.save(update_fields=list(marcas))


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0007_usuarios_permissoes"),
    ]

    operations = [
        migrations.CreateModel(
            name="Cartao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("nome", models.CharField(max_length=120)),
                ("instituicao", models.CharField(blank=True, default="", max_length=120)),
                ("instituicao_codigo", models.CharField(blank=True, default="", max_length=40)),
                ("bandeira", models.CharField(default="mastercard", max_length=20)),
                ("titular", models.CharField(max_length=120)),
                ("titular_usuario_id", models.IntegerField(blank=True, null=True)),
                ("final", models.CharField(max_length=4)),
                ("tipo", models.CharField(choices=[("principal", "Principal"), ("adicional", "Adicional"), ("virtual", "Virtual")], default="principal", max_length=20)),
                ("limite_modo", models.CharField(choices=[("individual", "Individual"), ("compartilhado", "Compartilhado")], default="individual", max_length=20)),
                ("limite", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("sublimite", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("dia_fechamento", models.PositiveSmallIntegerField()),
                ("dia_vencimento", models.PositiveSmallIntegerField()),
                ("cor", models.CharField(default="#0B1F3A", max_length=7)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("ativo", models.BooleanField(default=True)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("conta_pagamento", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="cartoes_pagamento", to="financeiro.conta")),
                ("principal", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="vinculados", to="financeiro.cartao")),
            ],
            options={"db_table": "financeiro_cartao", "ordering": ["nome", "id"]},
        ),
        migrations.CreateModel(
            name="AuditoriaCartao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("cartao_nome", models.CharField(max_length=120)),
                ("acao", models.CharField(max_length=40)),
                ("antes", models.JSONField(blank=True, default=dict)),
                ("depois", models.JSONField(blank=True, default=dict)),
                ("usuario_id", models.IntegerField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("cartao", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="auditorias", to="financeiro.cartao")),
            ],
            options={"db_table": "financeiro_auditoria_cartao", "ordering": ["-criado_em", "-id"]},
        ),
        migrations.AddField(model_name="permissaousuario", name="ver_cartoes", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_limites", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="gerenciar_cartoes", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="registrar_compras", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="editar_compras", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_faturas", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="fechar_faturas", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="pagar_faturas", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="estornar_cartoes", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_historico_cartoes", field=models.BooleanField(default=False)),
        migrations.RunPython(preencher_perfis, migrations.RunPython.noop),
    ]
