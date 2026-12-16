"""Localização: modo de frequência, estado da área com horário, acompanhamento reforçado, campos por área.
Preserva o que existe:
- todas as pessoas ficam no modo "econômico" (15 min), o mesmo intervalo de antes;
- quem estava fora da área continua "fora" (não repete o aviso);
- áreas existentes mantêm raio e passam a valer 24 h, com aviso de saída e de retorno (como antes).
"""
import django.db.models.deletion
from django.db import migrations, models

TIPOS_ALERTA_0017 = [
    ("queda", "Possível queda"), ("queda_atrasada", "Possível queda recebida com atraso"),
    ("queda_historica", "Possível queda antiga (só registro)"), ("queda_local", "Localização da possível queda"),
    ("fc_alta", "Frequência cardíaca alta"), ("fc_baixa", "Frequência cardíaca baixa"),
    ("spo2_baixa", "Oxigenação abaixo do limite"), ("pa_alta", "Pressão arterial alta"), ("pa_baixa", "Pressão arterial baixa"),
    ("celular_sem_sinal", "Celular sem comunicação"), ("relogio_sem_sinal", "Relógio sem comunicação"),
    ("sem_comunicacao", "Monitoramento sem comunicação"), ("sem_sinal", "Sem comunicação"),
    ("sem_medicao", "Relógio sem medições"), ("bateria_celular", "Bateria baixa do celular"),
    ("bateria_relogio", "Bateria baixa do relógio"), ("fora_area", "Saída da área segura"),
    ("voltou_area", "Retorno à área segura"), ("sem_localizacao", "Localização indisponível"),
    ("localizacao_ok", "Localização restabelecida"), ("comunicacao_ok", "Comunicação restabelecida"),
    ("medicao_ok", "Medições restabelecidas"), ("bateria_ok", "Bateria restabelecida"), ("teste", "Mensagem de teste"),
]


def preencher(apps, schema_editor):
    Pessoa = apps.get_model("lwk_saude", "PessoaMonitorada")
    banco = schema_editor.connection.alias
    for p in Pessoa.objects.using(banco).filter(fora_da_area_desde__isnull=False):
        p.area_estado = "fora"
        p.area_estado_em = p.fora_da_area_desde
        p.save(update_fields=["area_estado", "area_estado_em"])


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0016_bateria_niveis"),
    ]

    operations = [
        migrations.AddField(model_name="pessoamonitorada", name="localizacao_modo", field=models.CharField(default="economico", max_length=12)),
        migrations.AddField(model_name="pessoamonitorada", name="aviso_sem_localizacao", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="pessoamonitorada", name="sem_localizacao_avisado_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="pessoamonitorada", name="reforco_ligado", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="pessoamonitorada", name="reforco_intervalo_s", field=models.PositiveSmallIntegerField(default=30)),
        migrations.AddField(model_name="pessoamonitorada", name="reforco_duracao_min", field=models.PositiveSmallIntegerField(default=30)),
        migrations.AddField(model_name="pessoamonitorada", name="reforco_desde", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="pessoamonitorada", name="reforco_ate", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="pessoamonitorada", name="reforco_motivo", field=models.CharField(blank=True, default="", max_length=120)),
        migrations.AddField(model_name="pessoamonitorada", name="area_estado", field=models.CharField(blank=True, default="", max_length=8)),
        migrations.AddField(model_name="pessoamonitorada", name="area_estado_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(
            model_name="pessoamonitorada", name="area_atual",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="lwk_saude.areasegura"),
        ),
        migrations.AddField(model_name="areasegura", name="atualizado_em", field=models.DateTimeField(auto_now=True, null=True)),
        migrations.AddField(model_name="areasegura", name="avisar_saida", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="areasegura", name="avisar_retorno", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="areasegura", name="saida_individual", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="areasegura", name="dias", field=models.JSONField(blank=True, null=True)),
        migrations.AddField(model_name="areasegura", name="hora_inicio", field=models.TimeField(blank=True, null=True)),
        migrations.AddField(model_name="areasegura", name="hora_fim", field=models.TimeField(blank=True, null=True)),
        migrations.AddField(model_name="areasegura", name="reforco", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="areasegura", name="dentro_desde", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="dispositivo", name="config_local_aplicada", field=models.JSONField(blank=True, null=True)),
        migrations.AlterField(
            model_name="alertaenviado", name="tipo",
            # Mesma lista do modelo naquele momento (inclui sem_localizacao e localizacao_ok).
            field=models.CharField(choices=TIPOS_ALERTA_0017, max_length=20),
        ),
        migrations.RunPython(preencher, migrations.RunPython.noop),
    ]
