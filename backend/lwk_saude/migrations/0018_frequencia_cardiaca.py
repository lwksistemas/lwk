from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("lwk_saude", "0017_localizacao_reforcada"),
    ]

    operations = [
        migrations.CreateModel(
            name="SintomaFrequencia",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("momento", models.DateTimeField(db_index=True)),
                ("atividade", models.CharField(choices=[("repouso", "Em repouso"), ("sentado", "Trabalhando sentado"), ("caminhando", "Caminhando"), ("dirigindo", "Dirigindo"), ("exercicio", "Praticando exercício"), ("dormindo", "Dormindo"), ("outra", "Outras atividades")], max_length=20)),
                ("sintomas", models.JSONField(default=list)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("episodio_chave", models.CharField(blank=True, default="", max_length=40)),
                ("origem", models.CharField(default="declarado", max_length=20)),
                ("usuario", models.CharField(blank=True, default="", max_length=150)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("alerta", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="lwk_saude.alertaenviado")),
                ("medicao", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="lwk_saude.medicao")),
                ("pessoa", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="sintomas_fc", to="lwk_saude.pessoamonitorada")),
            ],
            options={"verbose_name": "Sintoma de frequência cardíaca", "ordering": ["-momento"]},
        ),
        migrations.CreateModel(
            name="ExameCardiaco",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("tipo", models.CharField(choices=[("ecg_samsung", "Eletrocardiograma do Samsung Health Monitor"), ("ecg_clinica", "Eletrocardiograma realizado em clínica"), ("holter", "Holter"), ("outro_cardio", "Outros exames cardiológicos"), ("relatorio_medico", "Relatórios médicos")], max_length=20)),
                ("titulo", models.CharField(max_length=160)),
                ("realizado_em", models.DateField(blank=True, null=True)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("documento_url", models.CharField(blank=True, default="", max_length=500)),
                ("documento_sha256", models.CharField(blank=True, db_index=True, default="", max_length=64)),
                ("documento_tamanho", models.PositiveIntegerField(blank=True, null=True)),
                ("nome_arquivo", models.CharField(blank=True, default="", max_length=180)),
                ("usuario", models.CharField(blank=True, default="", max_length=150)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("pessoa", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="exames_cardiacos", to="lwk_saude.pessoamonitorada")),
            ],
            options={"verbose_name": "Exame cardiológico", "ordering": ["-criado_em"]},
        ),
        migrations.CreateModel(
            name="ComparacaoFrequencia",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("momento", models.DateTimeField(db_index=True)),
                ("bpm_relogio", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("bpm_referencia", models.PositiveSmallIntegerField()),
                ("referencia", models.CharField(max_length=80)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("usuario", models.CharField(blank=True, default="", max_length=150)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("pessoa", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="comparacoes_fc", to="lwk_saude.pessoamonitorada")),
            ],
            options={"verbose_name": "Comparação de frequência cardíaca", "ordering": ["-momento"]},
        ),
        migrations.CreateModel(
            name="RelatorioFrequencia",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("tipo", models.CharField(choices=[("resumido", "Relatório resumido da frequência cardíaca"), ("completo", "Relatório completo para avaliação médica"), ("episodios", "Relatório de episódios de frequência alterada"), ("historico", "Histórico detalhado das medições")], max_length=16)),
                ("recorte", models.CharField(blank=True, default="", max_length=20)),
                ("desde", models.DateTimeField()),
                ("ate", models.DateTimeField()),
                ("incluir_exames", models.BooleanField(default=False)),
                ("versao", models.PositiveSmallIntegerField(default=1)),
                ("documento_url", models.CharField(blank=True, default="", max_length=500)),
                ("documento_sha256", models.CharField(blank=True, db_index=True, default="", max_length=64)),
                ("documento_tamanho", models.PositiveIntegerField(blank=True, null=True)),
                ("usuario", models.CharField(blank=True, default="", max_length=150)),
                ("gerado_em", models.DateTimeField(auto_now_add=True)),
                ("pessoa", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="relatorios_fc", to="lwk_saude.pessoamonitorada")),
                ("versao_de", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="versoes", to="lwk_saude.relatoriofrequencia")),
            ],
            options={"verbose_name": "Relatório de frequência cardíaca", "ordering": ["-gerado_em"]},
        ),
    ]
