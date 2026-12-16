"""Níveis de aviso de bateria. Preserva o que existe:
- quem tinha o aviso desligado (bateria_minima=0) continua sem aviso aos contatos;
- aparelho que já tinha avisado bateria baixa nesta descarga fica marcado no nível "baixa" (não repete).
"""
from django.db import migrations, models


def preencher(apps, schema_editor):
    from lwk_saude.bateria_service import padrao_para

    Pessoa = apps.get_model("lwk_saude", "PessoaMonitorada")
    Dispositivo = apps.get_model("lwk_saude", "Dispositivo")
    banco = schema_editor.connection.alias
    for p in Pessoa.objects.using(banco).filter(bateria_niveis__isnull=True):
        p.bateria_niveis = padrao_para(p.bateria_minima)
        p.save(update_fields=["bateria_niveis"])
    Dispositivo.objects.using(banco).filter(alerta_bateria_relogio_enviado=True).update(faixa_bateria_relogio=20)
    Dispositivo.objects.using(banco).filter(alerta_bateria_celular_enviado=True).update(faixa_bateria_celular=20)


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0015_relatorio_documento"),
    ]

    operations = [
        migrations.AddField(model_name="pessoamonitorada", name="bateria_niveis", field=models.JSONField(blank=True, null=True)),
        migrations.AddField(model_name="dispositivo", name="faixa_bateria_celular", field=models.PositiveSmallIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="dispositivo", name="faixa_bateria_relogio", field=models.PositiveSmallIntegerField(blank=True, null=True)),
        migrations.RunPython(preencher, migrations.RunPython.noop),
    ]
