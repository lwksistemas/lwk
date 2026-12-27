from django.db import migrations, models


def liberar_botao_nos_alertas(apps, schema_editor):
    ConfiguracaoMensagem = apps.get_model("lwk_saude", "ConfiguracaoMensagem")
    ConfiguracaoMensagem.objects.filter(somente_teste=True).update(somente_teste=False)


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0022_configuracao_mensagem"),
    ]

    operations = [
        migrations.AlterField(
            model_name="configuracaomensagem",
            name="somente_teste",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(liberar_botao_nos_alertas, migrations.RunPython.noop),
    ]
