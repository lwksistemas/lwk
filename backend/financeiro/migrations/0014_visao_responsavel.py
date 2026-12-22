from django.db import migrations, models


def _liberar_gestao(apps, schema_editor):
    PermissaoUsuario = apps.get_model("financeiro", "PermissaoUsuario")
    campos = {
        "ver_proprios": True,
        "ver_outros": True,
        "ver_compartilhados": True,
        "ver_global": True,
        "editar_outros": True,
        "ver_contas_outros": True,
        "ver_cartoes_outros": True,
        "transferir_responsaveis": True,
        "importar_faturas": True,
        "ver_consolidado": True,
    }
    PermissaoUsuario.objects.filter(perfil__in=["administrador", "gestor"]).update(**campos)


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0013_importacao_homologacao"),
    ]

    operations = [
        migrations.AddField(model_name="conta", name="responsavel_usuario_id", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="conta", name="compartilhada", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="lancamento", name="responsavel_usuario_id", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="lancamento", name="compartilhado", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="serie", name="responsavel_usuario_id", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="serie", name="compartilhado", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="cartao", name="responsavel_usuario_id", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="cartao", name="compartilhado", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="compracartao", name="responsavel_usuario_id", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="compracartao", name="compartilhado", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="comprarecorrente", name="responsavel_usuario_id", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="comprarecorrente", name="compartilhado", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="avisopreferencia", name="usuario_id", field=models.IntegerField(blank=True, null=True)),
        migrations.AddField(model_name="aviso", name="usuario_id", field=models.IntegerField(blank=True, null=True)),
        migrations.RemoveConstraint(model_name="aviso", name="financeiro_aviso_unico"),
        migrations.AddConstraint(
            model_name="aviso",
            constraint=models.UniqueConstraint(
                fields=("loja_id", "usuario_id", "lancamento", "dias_antes", "vencimento"),
                name="financeiro_aviso_unico",
            ),
        ),
        migrations.AddField(model_name="permissaousuario", name="ver_proprios", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="permissaousuario", name="ver_outros", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_compartilhados", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_global", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="editar_outros", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_contas_outros", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_cartoes_outros", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="transferir_responsaveis", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="importar_faturas", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="permissaousuario", name="ver_consolidado", field=models.BooleanField(default=False)),
        migrations.RunPython(_liberar_gestao, migrations.RunPython.noop),
    ]
