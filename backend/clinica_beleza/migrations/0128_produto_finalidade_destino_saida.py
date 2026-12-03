"""Finalidades do produto de estoque + destino tipado na saída."""

from django.db import migrations, models


def popular_compatibilidade(apps, schema_editor):
    """Existentes: uso em procedimentos ligado; venda preservada; revisão pendente."""
    ProdutoEstoque = apps.get_model("clinica_beleza", "ProdutoEstoque")
    ProdutoEstoque.objects.all().update(
        uso_em_procedimentos=True,
        uso_interno=False,
        finalidade_revisada=False,
    )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0127_documenttemplate_descricao"),
    ]

    operations = [
        migrations.AddField(
            model_name="produtoestoque",
            name="uso_em_procedimentos",
            field=models.BooleanField(
                default=True,
                help_text="Disponível para protocolos e consumo de materiais no atendimento.",
                verbose_name="Uso em procedimentos",
            ),
        ),
        migrations.AddField(
            model_name="produtoestoque",
            name="uso_interno",
            field=models.BooleanField(
                default=False,
                help_text="Permite saídas de consumo interno (sem venda ao paciente).",
                verbose_name="Uso interno da clínica",
            ),
        ),
        migrations.AddField(
            model_name="produtoestoque",
            name="finalidade_revisada",
            field=models.BooleanField(
                default=False,
                help_text="False = classificação ainda precisa de revisão na listagem.",
                verbose_name="Finalidade revisada",
            ),
        ),
        migrations.AddField(
            model_name="movimentacaoestoque",
            name="destino_saida",
            field=models.CharField(
                blank=True,
                choices=[
                    ("", "—"),
                    ("procedimento", "Procedimento"),
                    ("interno", "Uso interno"),
                    ("venda", "Venda ao cliente"),
                ],
                default="",
                help_text="Tipifica a finalidade da baixa; vazio = legado.",
                max_length=20,
                verbose_name="Destino da saída",
            ),
        ),
        migrations.RunPython(popular_compatibilidade, noop_reverse),
    ]
