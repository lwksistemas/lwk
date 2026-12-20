"""Dados do LWK Financeiro. Ficam no schema da loja e não se misturam com clínica, CRM ou Saúde.

Transferência entre contas não é receita nem despesa. Vencido se calcula pela data,
não fica gravado, para um lançamento previsto não mudar de significado sozinho.
"""
from django.db import models

from core.mixins import LojaIsolationManager, LojaIsolationMixin


class Conta(LojaIsolationMixin, models.Model):
    BANCO = "banco"
    DIGITAL = "digital"
    CAIXA = "caixa"
    CARTEIRA = "carteira"
    CARTAO = "cartao"
    TIPOS = (
        (BANCO, "Conta bancária"),
        (DIGITAL, "Conta digital"),
        (CAIXA, "Caixa em dinheiro"),
        (CARTEIRA, "Carteira"),
        (CARTAO, "Cartão de crédito"),
    )

    nome = models.CharField(max_length=120)
    instituicao = models.CharField(max_length=80, blank=True)
    tipo = models.CharField(max_length=20, choices=TIPOS, default=BANCO)
    saldo_inicial = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    ativa = models.BooleanField(default=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_conta"
        ordering = ["nome"]


class Categoria(LojaIsolationMixin, models.Model):
    RECEITA = "receita"
    DESPESA = "despesa"
    TIPOS = ((RECEITA, "Receita"), (DESPESA, "Despesa"))

    nome = models.CharField(max_length=80)
    tipo = models.CharField(max_length=20, choices=TIPOS)
    cor = models.CharField(max_length=7, blank=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_categoria"
        ordering = ["nome"]


class Lancamento(LojaIsolationMixin, models.Model):
    RECEITA = "receita"
    DESPESA = "despesa"
    TRANSFERENCIA = "transferencia"
    TIPOS = (
        (RECEITA, "Receita"),
        (DESPESA, "Despesa"),
        (TRANSFERENCIA, "Transferência"),
    )
    PREVISTO = "previsto"
    REALIZADO = "realizado"
    CANCELADO = "cancelado"
    STATUS = (
        (PREVISTO, "Previsto"),
        (REALIZADO, "Realizado"),
        (CANCELADO, "Cancelado"),
    )

    tipo = models.CharField(max_length=20, choices=TIPOS)
    status = models.CharField(max_length=20, choices=STATUS, default=PREVISTO)
    descricao = models.CharField(max_length=200)
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    valor_pago = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    data_competencia = models.DateField()
    data_vencimento = models.DateField()
    data_pagamento = models.DateField(null=True, blank=True)
    categoria_nome = models.CharField(max_length=80, blank=True)
    conta = models.ForeignKey(Conta, null=True, blank=True, on_delete=models.PROTECT, related_name="lancamentos")
    conta_destino = models.ForeignKey(
        Conta, null=True, blank=True, on_delete=models.PROTECT, related_name="entradas_transferencia",
    )
    usuario_id = models.IntegerField(null=True, blank=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_lancamento"
        ordering = ["data_vencimento", "id"]


class PermissaoUsuario(LojaIsolationMixin, models.Model):
    """Quem não é dono nem administrador da loja só entra com uma destas marcas."""

    user_id = models.IntegerField()
    ver_painel = models.BooleanField(default=False)
    ver_lancamentos = models.BooleanField(default=False)
    lancar = models.BooleanField(default=False)
    ver_relatorios = models.BooleanField(default=False)
    configurar = models.BooleanField(default=False)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_permissao"
        constraints = [
            models.UniqueConstraint(fields=["loja_id", "user_id"], name="financeiro_permissao_usuario"),
        ]
