from django.db import migrations, models
import django.db.models.deletion


def _backfill_quantidade_e_grade(apps, schema_editor):
    """Pacotes antigos: 1 aplicação por sessão em todas as sessões. Não mexe em valores."""
    ProtocoloContrato = apps.get_model("clinica_beleza", "ProtocoloContrato")
    ProtocoloContratoProcedimento = apps.get_model("clinica_beleza", "ProtocoloContratoProcedimento")
    ProtocoloContratoSessaoProcedimento = apps.get_model(
        "clinica_beleza", "ProtocoloContratoSessaoProcedimento",
    )
    for contrato in ProtocoloContrato.objects.filter(protocol_id__isnull=True).iterator():
        sessoes = max(1, int(contrato.sessoes or 1))
        linhas = list(ProtocoloContratoProcedimento.objects.filter(contrato_id=contrato.id))
        for linha in linhas:
            if int(getattr(linha, "quantidade", 1) or 1) != sessoes:
                linha.quantidade = sessoes
                linha.save(update_fields=["quantidade"])
            for sessao in range(1, sessoes + 1):
                ProtocoloContratoSessaoProcedimento.objects.get_or_create(
                    contrato_id=contrato.id,
                    procedure_id=linha.procedure_id,
                    sessao_numero=sessao,
                    defaults={
                        "quantidade": 1,
                        "loja_id": contrato.loja_id,
                    },
                )


def _noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0121_novidade_categoria_slug"),
    ]

    operations = [
        migrations.AddField(
            model_name="protocolocontrato",
            name="composicao_version",
            field=models.PositiveSmallIntegerField(
                default=1,
                help_text="1=legado uniforme migrado; 2=quantidade/grade por sessão",
                verbose_name="Versão da composição",
            ),
        ),
        migrations.AddField(
            model_name="protocolocontratoprocedimento",
            name="quantidade",
            field=models.PositiveIntegerField(
                default=1,
                help_text="Total de aplicações no pacote (independente do número de sessões).",
                verbose_name="Quantidade de aplicações",
            ),
        ),
        migrations.AddField(
            model_name="appointmentprocedure",
            name="quantidade",
            field=models.PositiveIntegerField(
                default=1,
                help_text="Aplicações deste procedimento nesta sessão (protocolo personalizado).",
                verbose_name="Quantidade de aplicações",
            ),
        ),
        migrations.CreateModel(
            name="ProtocoloContratoSessaoProcedimento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True)),
                ("sessao_numero", models.PositiveIntegerField(verbose_name="Número da sessão")),
                ("quantidade", models.PositiveIntegerField(default=1, verbose_name="Aplicações nesta sessão")),
                (
                    "contrato",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="distribuicao_sessoes",
                        to="clinica_beleza.protocolocontrato",
                        verbose_name="Contrato",
                    ),
                ),
                (
                    "procedure",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="protocolos_personalizados_sessoes",
                        to="clinica_beleza.procedure",
                        verbose_name="Procedimento",
                    ),
                ),
            ],
            options={
                "verbose_name": "Procedimento por sessão do protocolo",
                "verbose_name_plural": "Procedimentos por sessão do protocolo",
                "db_table": "clinica_beleza_protocolo_contrato_sessao_proc",
            },
        ),
        migrations.AddConstraint(
            model_name="protocolocontratosessaoprocedimento",
            constraint=models.UniqueConstraint(
                fields=("contrato", "sessao_numero", "procedure"),
                name="cb_protocolo_contrato_sessao_proc_uniq",
            ),
        ),
        migrations.RunPython(_backfill_quantidade_e_grade, _noop_reverse),
    ]
