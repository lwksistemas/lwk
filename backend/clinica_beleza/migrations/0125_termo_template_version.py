import django.db.models.deletion
from django.db import migrations, models


def _backfill_versoes(apps, schema_editor):
    """Versão 1 de cada template existente; documentos com template apontam para ela.

    Documentos sem template (texto legado do procedimento) não têm snapshot de template:
    o texto fica em `conteudo_termo`.
    """
    db = schema_editor.connection.alias
    Template = apps.get_model("clinica_beleza", "TermoConsentimentoTemplate")
    Versao = apps.get_model("clinica_beleza", "TermoConsentimentoTemplateVersion")
    Documento = apps.get_model("clinica_beleza", "ConsultaTermoDocumento")

    for tpl in Template.objects.using(db).all().iterator():
        versao, _created = Versao.objects.using(db).get_or_create(
            template_id=tpl.pk,
            versao=1,
            defaults={
                "loja_id": tpl.loja_id,
                "nome": tpl.nome,
                "tipo": tpl.tipo,
                "introducao": tpl.introducao,
                "conteudo": tpl.conteudo,
                "secoes": tpl.secoes or [],
                "obrigatorio": tpl.obrigatorio,
                "exige_assinatura_paciente": tpl.exige_assinatura_paciente,
                "exige_assinatura_profissional": tpl.exige_assinatura_profissional,
                "momento_bloqueio": tpl.momento_bloqueio,
            },
        )
        Documento.objects.using(db).filter(
            template_id=tpl.pk, template_version__isnull=True,
        ).update(template_version_id=versao.pk)


def _noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0124_termo_interacao_status"),
    ]

    operations = [
        migrations.CreateModel(
            name="TermoConsentimentoTemplateVersion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True)),
                ("versao", models.PositiveIntegerField(verbose_name="Versão")),
                ("nome", models.CharField(max_length=200)),
                (
                    "tipo",
                    models.CharField(
                        choices=[("simples", "Termo simples"), ("interativo", "TCLE Interativo")],
                        default="simples",
                        max_length=20,
                    ),
                ),
                ("introducao", models.TextField(blank=True, default="")),
                ("conteudo", models.TextField(blank=True, default="")),
                ("secoes", models.JSONField(blank=True, default=list)),
                ("obrigatorio", models.BooleanField(default=False)),
                ("exige_assinatura_paciente", models.BooleanField(default=True)),
                ("exige_assinatura_profissional", models.BooleanField(default=True)),
                (
                    "momento_bloqueio",
                    models.CharField(
                        choices=[
                            ("nenhum", "Não bloqueia"),
                            ("realizar_procedimento", "Bloqueia ao realizar o procedimento"),
                        ],
                        default="nenhum",
                        max_length=30,
                    ),
                ),
                ("created_by_id", models.IntegerField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "template",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="versoes",
                        to="clinica_beleza.termoconsentimentotemplate",
                    ),
                ),
            ],
            options={
                "verbose_name": "Versão do template de termo",
                "verbose_name_plural": "Versões do template de termo",
                "db_table": "clinica_beleza_termo_template_version",
                "ordering": ["-versao"],
            },
        ),
        migrations.AddConstraint(
            model_name="termoconsentimentotemplateversion",
            constraint=models.UniqueConstraint(
                fields=("template", "versao"), name="clin_cb_termo_tplver_uniq",
            ),
        ),
        migrations.AddField(
            model_name="consultatermodocumento",
            name="template_version",
            field=models.ForeignKey(
                blank=True,
                help_text="Snapshot do template vigente quando o documento foi criado/enviado.",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="documentos_consulta",
                to="clinica_beleza.termoconsentimentotemplateversion",
                verbose_name="Versão do template",
            ),
        ),
        migrations.RunPython(_backfill_versoes, _noop_reverse),
    ]
