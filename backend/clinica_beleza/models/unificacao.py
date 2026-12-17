"""Unificação manual de cadastros. Não roda sozinha e não apaga o cadastro de origem."""

from django.db import models

from core.mixins import LojaIsolationManager, LojaIsolationMixin


class PermissaoUnificacao(models.Model):
    """Registro antigo. A autorização vigente é o perfil Administrador da loja, não esta tabela."""

    loja_id = models.IntegerField(db_index=True)
    user_id = models.IntegerField(db_index=True)
    pode_unificar = models.BooleanField(default=False)
    pode_reverter = models.BooleanField(default=False)

    class Meta:
        app_label = "clinica_beleza"
        db_table = "clinica_beleza_permissao_unificacao"
        constraints = [
            models.UniqueConstraint(fields=["loja_id", "user_id"], name="uniq_permissao_unificacao_loja_user"),
        ]


class UnificacaoCadastro(LojaIsolationMixin, models.Model):
    """Registro auditável de uma unificação manual."""

    SITUACAO_CONCLUIDA = "concluida"
    SITUACAO_REVERTIDA = "revertida"
    SITUACAO_CHOICES = [
        (SITUACAO_CONCLUIDA, "Concluída"),
        (SITUACAO_REVERTIDA, "Revertida"),
    ]

    origem_id = models.IntegerField(verbose_name="Cadastro de origem")
    principal_id = models.IntegerField(verbose_name="Cadastro principal")
    origem_codigo = models.CharField(max_length=20)
    principal_codigo = models.CharField(max_length=20)
    motivo = models.CharField(max_length=500)
    usuario_id = models.IntegerField(null=True, blank=True)
    usuario_nome = models.CharField(max_length=150, blank=True, default="")
    situacao = models.CharField(max_length=20, choices=SITUACAO_CHOICES, default=SITUACAO_CONCLUIDA)
    dados_antes = models.JSONField(default=dict, blank=True)
    dados_depois = models.JSONField(default=dict, blank=True)
    vinculos = models.JSONField(default=dict, blank=True)
    quantidades = models.JSONField(default=dict, blank=True)
    financeiro_antes = models.JSONField(default=dict, blank=True)
    financeiro_depois = models.JSONField(default=dict, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    revertida_em = models.DateTimeField(null=True, blank=True)
    revertida_por_id = models.IntegerField(null=True, blank=True)
    revertida_por_nome = models.CharField(max_length=150, blank=True, default="")
    motivo_reversao = models.CharField(max_length=500, blank=True, default="")

    objects = LojaIsolationManager()

    class Meta:
        app_label = "clinica_beleza"
        db_table = "clinica_beleza_unificacao_cadastro"
        ordering = ["-criado_em"]
        indexes = [
            models.Index(fields=["loja_id", "origem_id"], name="cb_unif_origem_idx"),
            models.Index(fields=["loja_id", "principal_id"], name="cb_unif_principal_idx"),
        ]
