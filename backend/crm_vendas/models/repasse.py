from django.db import models

from core.mixins import LojaIsolationManager, LojaIsolationMixin

from .contas import Conta


class RepassePrestadora(LojaIsolationMixin, models.Model):
    """Demonstrativo de repasse importado na emissão da NFS-e.

    Os beneficiários ficam neste registro. Não são clientes da loja.
    """

    prestadora = models.ForeignKey(
        Conta,
        on_delete=models.PROTECT,
        related_name="repasses",
    )
    numero = models.CharField(max_length=30)
    competencia = models.CharField(max_length=7)
    periodo_inicio = models.DateField(null=True, blank=True)
    periodo_fim = models.DateField(null=True, blank=True)
    pedido = models.CharField(max_length=30, blank=True)
    valor_total = models.DecimalField(max_digits=12, decimal_places=2)
    beneficiarios = models.JSONField(default=list)
    arquivo = models.BinaryField()
    arquivo_nome = models.CharField(max_length=180, blank=True)
    nfse_id = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = LojaIsolationManager()

    class Meta:
        db_table = "crm_repasse_prestadora"
        constraints = [
            models.UniqueConstraint(
                fields=["loja_id", "prestadora", "numero"],
                name="repasse_loja_prestadora_numero",
            ),
        ]

    def __str__(self):
        return f"Repasse {self.numero} · {self.competencia}"
