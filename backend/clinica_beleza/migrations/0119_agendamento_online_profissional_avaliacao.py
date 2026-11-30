from django.db import migrations, models


def migrar_avaliacao_global_para_profissional(apps, schema_editor):
    """Se a clínica tinha avaliação global ligada, libera nos profissionais já liberados no online."""
    Config = apps.get_model("clinica_beleza", "AgendamentoOnlineConfig")
    Prof = apps.get_model("clinica_beleza", "AgendamentoOnlineProfissional")
    for cfg in Config.objects.filter(permitir_consulta_avaliacao=True):
        Prof.objects.filter(loja_id=cfg.loja_id, liberado=True).update(permitir_avaliacao=True)


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0118_agendamento_online_consulta_avaliacao"),
    ]

    operations = [
        migrations.AddField(
            model_name="agendamentoonlineprofissional",
            name="permitir_avaliacao",
            field=models.BooleanField(
                default=False,
                help_text="Se verdadeiro, este profissional aparece na opção Avaliação (sem procedimento) na página pública.",
            ),
        ),
        migrations.RunPython(migrar_avaliacao_global_para_profissional, migrations.RunPython.noop),
    ]
