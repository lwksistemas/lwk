"""Modalidade do contrato e produto por sessão. Não reescreve contratos já gravados."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0133_equipamento_situacao_disponivel"),
    ]

    operations = [
        migrations.AddField(
            model_name="protocolocontrato",
            name="modalidade",
            field=models.CharField(
                choices=[
                    ("protocolo", "Protocolo de tratamento"),
                    ("pacote", "Pacote de procedimentos"),
                ],
                default="protocolo",
                max_length=20,
                verbose_name="Modalidade",
            ),
        ),
        migrations.AlterField(
            model_name="protocolocontrato",
            name="sessoes",
            field=models.PositiveIntegerField(blank=True, null=True, verbose_name="Sessões"),
        ),
        migrations.CreateModel(
            name="ProtocoloContratoProdutoSessao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True)),
                ("sessao_numero", models.PositiveIntegerField(verbose_name="Número da sessão")),
                ("quantidade", models.DecimalField(decimal_places=2, max_digits=10, verbose_name="Quantidade nesta sessão")),
                (
                    "contrato",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="produtos_por_sessao",
                        to="clinica_beleza.protocolocontrato",
                        verbose_name="Contrato",
                    ),
                ),
                (
                    "produto",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="protocolos_por_sessao",
                        to="clinica_beleza.produtoestoque",
                        verbose_name="Produto",
                    ),
                ),
            ],
            options={
                "verbose_name": "Produto por sessão do protocolo",
                "verbose_name_plural": "Produtos por sessão do protocolo",
                "db_table": "clinica_beleza_protocolo_contrato_produto_sessao",
            },
        ),
        migrations.AddConstraint(
            model_name="protocolocontratoprodutosessao",
            constraint=models.UniqueConstraint(
                fields=("contrato", "produto", "sessao_numero"),
                name="cb_protocolo_contrato_produto_sessao_uniq",
            ),
        ),
    ]
