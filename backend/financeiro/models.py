"""Dados do LWK Financeiro. Ficam no schema da loja e não se misturam com clínica, CRM ou Saúde.

Transferência entre contas não é receita nem despesa. Vencido se calcula pela data,
não fica gravado, para um lançamento previsto não mudar de significado sozinho.
"""
from django.db import models

from core.mixins import LojaIsolationManager, LojaIsolationMixin


class Conta(LojaIsolationMixin, models.Model):
    CORRENTE = "corrente"
    POUPANCA = "poupanca"
    DIGITAL = "digital"
    CARTEIRA = "carteira"
    INVESTIMENTO = "investimento"
    OUTROS = "outros"
    BANCO = "banco"
    CAIXA = "caixa"
    CARTAO = "cartao"
    TIPOS = (
        (CORRENTE, "Conta corrente"),
        (POUPANCA, "Conta poupança"),
        (DIGITAL, "Conta digital"),
        (CARTEIRA, "Carteira em dinheiro"),
        (INVESTIMENTO, "Conta de investimentos"),
        (OUTROS, "Outros"),
        (BANCO, "Conta bancária"),
        (CAIXA, "Caixa em dinheiro"),
        (CARTAO, "Cartão de crédito"),
    )

    nome = models.CharField(max_length=120)
    instituicao = models.CharField(max_length=120, blank=True, default="")
    instituicao_codigo = models.CharField(max_length=40, blank=True, default="")
    tipo = models.CharField(max_length=20, choices=TIPOS, default=CORRENTE)
    titular = models.CharField(max_length=120, blank=True, default="")
    agencia = models.CharField(max_length=15, blank=True, default="")
    numero = models.CharField(max_length=20, blank=True, default="")
    saldo_inicial = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    data_saldo = models.DateField(null=True, blank=True)
    cor = models.CharField(max_length=7, default="#0B1F3A")
    icone = models.CharField(max_length=20, default="banco")
    considerar_disponivel = models.BooleanField(default=True)
    observacoes = models.TextField(blank=True, default="")
    ativa = models.BooleanField(default=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_conta"
        ordering = ["nome"]


class AuditoriaConta(LojaIsolationMixin, models.Model):
    """Histórico das contas. O saldo inicial não entra como receita; a mudança fica aqui."""

    conta = models.ForeignKey(Conta, null=True, blank=True, on_delete=models.SET_NULL, related_name="auditorias")
    conta_nome = models.CharField(max_length=120)
    acao = models.CharField(max_length=40)
    antes = models.JSONField(default=dict, blank=True)
    depois = models.JSONField(default=dict, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_auditoria_conta"
        ordering = ["-criado_em", "-id"]


class Categoria(LojaIsolationMixin, models.Model):
    """Categoria principal ou subcategoria. Não existe um terceiro nível."""

    RECEITA = "receita"
    DESPESA = "despesa"
    TIPOS = ((RECEITA, "Receita"), (DESPESA, "Despesa"))

    nome = models.CharField(max_length=80)
    chave = models.CharField(max_length=80, default="", db_index=True)
    tipo = models.CharField(max_length=20, choices=TIPOS)
    cor = models.CharField(max_length=7, blank=True, default="")
    icone = models.CharField(max_length=20, default="doc")
    descricao = models.TextField(blank=True, default="")
    ativa = models.BooleanField(default=True)
    pai = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="subcategorias",
    )
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_categoria"
        ordering = ["nome", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["loja_id", "tipo", "chave"],
                condition=models.Q(pai__isnull=True),
                name="financeiro_categoria_principal_unica",
            ),
            models.UniqueConstraint(
                fields=["loja_id", "pai", "chave"],
                condition=models.Q(pai__isnull=False),
                name="financeiro_subcategoria_unica",
            ),
        ]


class AuditoriaCategoria(LojaIsolationMixin, models.Model):
    """Inclusão, alteração, exclusão, importação, inativação e reativação."""

    categoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.SET_NULL, related_name="auditorias",
    )
    categoria_nome = models.CharField(max_length=80)
    acao = models.CharField(max_length=40)
    antes = models.JSONField(default=dict, blank=True)
    depois = models.JSONField(default=dict, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_auditoria_categoria"
        ordering = ["-criado_em", "-id"]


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
    categoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="lancamentos",
    )
    subcategoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="lancamentos_detalhe",
    )
    conta = models.ForeignKey(Conta, null=True, blank=True, on_delete=models.PROTECT, related_name="lancamentos")
    conta_destino = models.ForeignKey(
        Conta, null=True, blank=True, on_delete=models.PROTECT, related_name="entradas_transferencia",
    )
    forma = models.CharField(max_length=20, blank=True, default="")
    observacoes = models.TextField(blank=True, default="")
    chave_idempotencia = models.CharField(max_length=64, blank=True, default="")
    valor_desconto = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    valor_juros = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    valor_multa = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_lancamento"
        ordering = ["-data_vencimento", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["loja_id", "chave_idempotencia"],
                condition=~models.Q(chave_idempotencia=""),
                name="financeiro_lancamento_idempotente",
            ),
        ]


class Estorno(LojaIsolationMixin, models.Model):
    """Reabre a obrigação original. Não cria outra receita, despesa ou transferência."""

    lancamento = models.ForeignKey(Lancamento, on_delete=models.PROTECT, related_name="estornos")
    motivo = models.TextField()
    data_efetiva = models.DateField()
    efeito_origem = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    efeito_destino = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_estorno"
        ordering = ["-criado_em", "-id"]


class AuditoriaLancamento(LojaIsolationMixin, models.Model):
    lancamento = models.ForeignKey(
        Lancamento, null=True, blank=True, on_delete=models.SET_NULL, related_name="auditorias",
    )
    lancamento_numero = models.IntegerField(null=True, blank=True)
    descricao = models.CharField(max_length=200, blank=True, default="")
    acao = models.CharField(max_length=40)
    antes = models.JSONField(default=dict, blank=True)
    depois = models.JSONField(default=dict, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_auditoria_lancamento"
        ordering = ["-criado_em", "-id"]


class Comprovante(LojaIsolationMixin, models.Model):
    lancamento = models.ForeignKey(Lancamento, on_delete=models.CASCADE, related_name="comprovantes")
    nome = models.CharField(max_length=180)
    tipo = models.CharField(max_length=40)
    conteudo = models.BinaryField()
    tamanho = models.PositiveIntegerField()
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_comprovante"
        ordering = ["id"]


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
