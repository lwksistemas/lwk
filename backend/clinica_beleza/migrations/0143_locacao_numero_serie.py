"""A série fica na locação. Alterar a ficha da máquina não reescreve o histórico."""

from django.db import migrations, models


def copiar_serie(apps, schema_editor):
    Locacao = apps.get_model("clinica_beleza", "LocacaoEquipamento")
    Equipamento = apps.get_model("clinica_beleza", "EquipamentoClinica")
    for locacao in Locacao.objects.all().iterator():
        equipamento = Equipamento.objects.filter(pk=locacao.equipamento_id).first()
        if equipamento is None or locacao.numero_serie:
            continue
        locacao.numero_serie = (equipamento.numero_serie or "")[:80]
        locacao.save(update_fields=["numero_serie"])


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0142_devolucao_locacao"),
    ]

    operations = [
        migrations.AddField(
            model_name="locacaoequipamento",
            name="numero_serie",
            field=models.CharField(blank=True, default="", max_length=80),
        ),
        migrations.RunPython(copiar_serie, migrations.RunPython.noop),
    ]
