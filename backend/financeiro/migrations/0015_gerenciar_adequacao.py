from django.db import migrations, models


def _liberar_administrador(apps, schema_editor):
    PermissaoUsuario = apps.get_model("financeiro", "PermissaoUsuario")
    PermissaoUsuario.objects.filter(perfil="administrador").update(gerenciar_adequacao=True)


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0014_visao_responsavel"),
    ]

    operations = [
        migrations.AddField(
            model_name="permissaousuario",
            name="gerenciar_adequacao",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(_liberar_administrador, migrations.RunPython.noop),
    ]
