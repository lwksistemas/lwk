"""Configuração do cadastro de clientes, por loja."""

from django.db import models

from core.mixins import LojaIsolationManager, LojaIsolationMixin


class ClinicaCadastroConfig(LojaIsolationMixin, models.Model):
    """Regras de prevenção de cadastro duplicado. CPF obrigatório começa desligado."""

    exigir_cpf_novos_clientes = models.BooleanField(
        default=False,
        verbose_name="Exigir CPF no cadastro de novos clientes",
    )

    objects = LojaIsolationManager()

    class Meta:
        app_label = "clinica_beleza"
        db_table = "clinica_beleza_cadastro_config"
        verbose_name = "Configuração de cadastro"
        constraints = [
            models.UniqueConstraint(fields=["loja_id"], name="uniq_cb_cadastro_config_loja"),
        ]

    def __str__(self):
        return f"Cadastro loja {self.loja_id}"
