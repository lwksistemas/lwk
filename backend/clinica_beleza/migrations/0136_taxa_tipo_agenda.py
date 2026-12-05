"""Taxa no tipo de agenda. Não regrava consultas, pagamentos nem locais."""

from decimal import Decimal

from django.db import migrations, models


def copiar_taxas_dos_locais(apps, schema_editor):
    LocalAtendimento = apps.get_model("clinica_beleza", "LocalAtendimento")
    NomeAgenda = apps.get_model("clinica_beleza", "NomeAgenda")
    AgendaRetornoConfig = apps.get_model("clinica_beleza", "AgendaRetornoConfig")
    from clinica_beleza.taxa_tipo import decidir_copia_taxa, valor_unico_dos_locais

    lojas = set(LocalAtendimento.objects.values_list("loja_id", flat=True))
    lojas.update(NomeAgenda.objects.values_list("loja_id", flat=True))
    for loja_id in lojas:
        if not loja_id:
            continue
        valores = LocalAtendimento.objects.filter(loja_id=loja_id, is_active=True).values_list(
            "valor_consulta", flat=True,
        )
        unico = valor_unico_dos_locais(valores)
        if unico is None:
            continue
        config = AgendaRetornoConfig.objects.filter(loja_id=loja_id).first()
        junto = True if config is None else bool(config.cobrar_taxa_com_procedimento)
        taxa_avaliacao = getattr(config, "taxa_avaliacao", None) if config is not None else None
        for nome in NomeAgenda.objects.filter(loja_id=loja_id, is_active=True):
            if nome.cobra_taxa is not None:
                continue
            dados = decidir_copia_taxa(nome.nome, unico, taxa_avaliacao, junto)
            if dados is None:
                continue
            nome.cobra_taxa = dados["cobra_taxa"]
            nome.valor_taxa = Decimal(str(dados["valor_taxa"]))
            nome.cobra_taxa_com_procedimento = dados["cobra_taxa_com_procedimento"]
            nome.save(update_fields=[
                "cobra_taxa", "valor_taxa", "cobra_taxa_com_procedimento", "updated_at",
            ])


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0135_taxa_avaliacao"),
    ]

    operations = [
        migrations.AddField(
            model_name="nomeagenda",
            name="cobra_taxa",
            field=models.BooleanField(
                blank=True,
                help_text="Vazio: agendamento antigo ainda usa o valor do local. Sim ou não vale para agendamentos novos.",
                null=True,
                verbose_name="Cobra taxa de atendimento",
            ),
        ),
        migrations.AddField(
            model_name="nomeagenda",
            name="valor_taxa",
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=10, null=True, verbose_name="Valor da taxa (R$)",
            ),
        ),
        migrations.AddField(
            model_name="nomeagenda",
            name="cobra_taxa_com_procedimento",
            field=models.BooleanField(
                blank=True,
                help_text="Não: a visita com procedimento fica sem a taxa deste tipo. O procedimento continua sendo cobrado.",
                null=True,
                verbose_name="Cobra taxa junto com o procedimento",
            ),
        ),
        migrations.AddField(
            model_name="appointment",
            name="taxa_tipo_aplicada",
            field=models.BooleanField(
                default=False,
                help_text="Marcada só em agendamentos novos. Os anteriores continuam no valor já gravado ou no local.",
                verbose_name="Taxa do tipo aplicada",
            ),
        ),
        migrations.AddField(
            model_name="appointment",
            name="valor_taxa_tipo",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=10,
                null=True,
                verbose_name="Taxa do tipo no agendamento",
            ),
        ),
        migrations.AddField(
            model_name="appointment",
            name="cobra_taxa_junto",
            field=models.BooleanField(
                blank=True, null=True, verbose_name="Cobra a taxa junto com o procedimento",
            ),
        ),
        migrations.RunPython(copiar_taxas_dos_locais, migrations.RunPython.noop),
    ]
