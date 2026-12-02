import django.db.models.deletion
from django.db import migrations, models


def _backfill_documentos(apps, schema_editor):
    """Cria um documento por ConsultaTermoProcedimento existente e liga assinaturas."""
    db = schema_editor.connection.alias
    Termo = apps.get_model("clinica_beleza", "ConsultaTermoProcedimento")
    Documento = apps.get_model("clinica_beleza", "ConsultaTermoDocumento")
    Vinculo = apps.get_model("clinica_beleza", "ConsultaTermoDocumentoProcedimento")
    Assinatura = apps.get_model("clinica_beleza", "ConsultaAssinaturaTermo")

    qs = Termo.objects.using(db).filter(documento__isnull=True).select_related("procedure")
    for termo in qs.iterator():
        doc = Documento.objects.using(db).create(
            loja_id=termo.loja_id,
            consulta_id=termo.consulta_id,
            template_id=getattr(termo.procedure, "termo_template_id", None),
            conteudo_termo=termo.conteudo_termo,
            respostas_interativo=termo.respostas_interativo or {},
            status_assinatura_termo=termo.status_assinatura_termo,
        )
        Vinculo.objects.using(db).create(
            loja_id=termo.loja_id, documento_id=doc.id, procedure_id=termo.procedure_id,
        )
        Termo.objects.using(db).filter(pk=termo.pk).update(documento_id=doc.id)
        Assinatura.objects.using(db).filter(termo_procedimento_id=termo.pk).update(
            termo_documento_id=doc.id,
        )


def _noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0122_protocolo_quantidade_sessoes"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="procedure",
            name="clin_cb_proc_termo_tpl_uniq",
        ),
        migrations.AddField(
            model_name="termoconsentimentotemplate",
            name="obrigatorio",
            field=models.BooleanField(default=False, verbose_name="Obrigatório"),
        ),
        migrations.AddField(
            model_name="termoconsentimentotemplate",
            name="exige_assinatura_paciente",
            field=models.BooleanField(default=True, verbose_name="Exige assinatura do paciente"),
        ),
        migrations.AddField(
            model_name="termoconsentimentotemplate",
            name="exige_assinatura_profissional",
            field=models.BooleanField(default=True, verbose_name="Exige assinatura do profissional"),
        ),
        migrations.AddField(
            model_name="termoconsentimentotemplate",
            name="momento_bloqueio",
            field=models.CharField(
                choices=[
                    ("nenhum", "Não bloqueia"),
                    ("realizar_procedimento", "Bloqueia ao realizar o procedimento"),
                ],
                default="nenhum",
                max_length=30,
                verbose_name="Momento do bloqueio",
            ),
        ),
        migrations.CreateModel(
            name="ConsultaTermoDocumento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True)),
                ("conteudo_termo", models.TextField(blank=True, default="", verbose_name="Conteúdo do termo")),
                (
                    "respostas_interativo",
                    models.JSONField(blank=True, default=dict, verbose_name="Respostas do TCLE Interativo"),
                ),
                (
                    "status_assinatura_termo",
                    models.CharField(
                        choices=[
                            ("rascunho", "Rascunho"),
                            ("aguardando_paciente", "Aguardando Paciente"),
                            ("aguardando_profissional", "Aguardando Profissional"),
                            ("concluido", "Concluído"),
                        ],
                        default="rascunho",
                        max_length=30,
                        verbose_name="Status assinatura",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "consulta",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="termos_documentos",
                        to="clinica_beleza.consulta",
                    ),
                ),
                (
                    "template",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="documentos_consulta",
                        to="clinica_beleza.termoconsentimentotemplate",
                    ),
                ),
            ],
            options={
                "verbose_name": "Documento de termo da consulta",
                "verbose_name_plural": "Documentos de termo da consulta",
                "db_table": "clinica_beleza_consulta_termo_documento",
                "ordering": ["id"],
            },
        ),
        migrations.AddIndex(
            model_name="consultatermodocumento",
            index=models.Index(
                fields=["consulta", "status_assinatura_termo"], name="clin_cb_termodoc_cons_st_idx",
            ),
        ),
        migrations.CreateModel(
            name="ConsultaTermoDocumentoProcedimento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True)),
                (
                    "documento",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="procedimentos_vinculos",
                        to="clinica_beleza.consultatermodocumento",
                    ),
                ),
                (
                    "procedure",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="termos_documento_vinculos",
                        to="clinica_beleza.procedure",
                    ),
                ),
            ],
            options={
                "verbose_name": "Procedimento do documento de termo",
                "verbose_name_plural": "Procedimentos do documento de termo",
                "db_table": "clinica_beleza_consulta_termo_doc_proc",
            },
        ),
        migrations.AddConstraint(
            model_name="consultatermodocumentoprocedimento",
            constraint=models.UniqueConstraint(
                fields=("documento", "procedure"), name="clin_cb_termodoc_proc_uniq",
            ),
        ),
        migrations.AddField(
            model_name="consultatermoprocedimento",
            name="documento",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="termos_legado",
                to="clinica_beleza.consultatermodocumento",
            ),
        ),
        migrations.AddField(
            model_name="consultaassinaturatermo",
            name="termo_documento",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="assinaturas",
                to="clinica_beleza.consultatermodocumento",
            ),
        ),
        migrations.RunPython(_backfill_documentos, _noop_reverse),
    ]
