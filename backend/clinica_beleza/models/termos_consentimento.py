"""Templates de Termo de Consentimento — simples ou TCLE Interativo."""
from django.db import models

from core.mixins import LojaIsolationManager, LojaIsolationMixin

TIPO_SIMPLES = "simples"
TIPO_INTERATIVO = "interativo"
TIPO_CHOICES = (
    (TIPO_SIMPLES, "Termo simples"),
    (TIPO_INTERATIVO, "TCLE Interativo"),
)

PDF_CABECALHO_LOGO = "logo"
PDF_CABECALHO_TIMBRADO = "timbrado"
PDF_CABECALHO_CHOICES = (
    (PDF_CABECALHO_LOGO, "Logomarca da clínica"),
    (PDF_CABECALHO_TIMBRADO, "Papel timbrado"),
)

SECAO_SIM_NAO = "sim_nao"
SECAO_ASSINATURA = "assinatura"
SECAO_GRAVIDEZ = "gravidez"
SECAO_FOTOS = "fotos"
SECAO_CONSINTO = "consinto"
SECAO_PROFISSIONAL = "profissional"
SECAO_TIPO_CHOICES = (
    (SECAO_SIM_NAO, "Leitura + SIM/NÃO + dúvidas"),
    (SECAO_ASSINATURA, "Somente ciência"),
    (SECAO_GRAVIDEZ, "Risco de gravidez"),
    (SECAO_FOTOS, "Fotos, som e imagem"),
    (SECAO_CONSINTO, "Consentimento ou recusa"),
    (SECAO_PROFISSIONAL, "Declaração do profissional"),
)

MOMENTO_BLOQUEIO_NENHUM = "nenhum"
MOMENTO_BLOQUEIO_REALIZAR_PROCEDIMENTO = "realizar_procedimento"
MOMENTO_BLOQUEIO_CHOICES = (
    (MOMENTO_BLOQUEIO_NENHUM, "Não bloqueia"),
    (MOMENTO_BLOQUEIO_REALIZAR_PROCEDIMENTO, "Bloqueia ao realizar o procedimento"),
)


class TermoConsentimentoTemplate(LojaIsolationMixin, models.Model):
    """Biblioteca de termos da clínica. Cada procedimento escolhe um template."""

    nome = models.CharField(max_length=200, verbose_name="Nome")
    tipo = models.CharField(
        max_length=20, choices=TIPO_CHOICES, default=TIPO_SIMPLES, verbose_name="Tipo",
    )
    introducao = models.TextField(
        blank=True, default="",
        verbose_name="Introdução",
        help_text="Texto inicial. Não inclua dados de paciente/profissional — o sistema preenche.",
    )
    conteudo = models.TextField(
        blank=True, default="",
        verbose_name="Texto do termo simples",
        help_text="Use {paciente_nome}, {paciente_cpf}, {profissional_nome}, {profissional_conselho}, "
                  "{clinica_nome}, {procedimentos}, {data}.",
    )
    secoes = models.JSONField(
        default=list, blank=True, verbose_name="Seções do TCLE Interativo",
    )
    obrigatorio = models.BooleanField(default=False, verbose_name="Obrigatório")
    exige_assinatura_paciente = models.BooleanField(
        default=True, verbose_name="Exige assinatura do paciente",
    )
    exige_assinatura_profissional = models.BooleanField(
        default=True, verbose_name="Exige assinatura do profissional",
    )
    momento_bloqueio = models.CharField(
        max_length=30,
        choices=MOMENTO_BLOQUEIO_CHOICES,
        default=MOMENTO_BLOQUEIO_NENHUM,
        verbose_name="Momento do bloqueio",
    )
    is_active = models.BooleanField(default=True, verbose_name="Ativo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = LojaIsolationManager()

    class Meta:
        app_label = "clinica_beleza"
        db_table = "clinica_beleza_termo_template"
        ordering = ["nome"]
        verbose_name = "Template de termo de consentimento"
        verbose_name_plural = "Templates de termo de consentimento"

    def __str__(self):
        return f"{self.nome} ({self.get_tipo_display()})"

    @property
    def is_interativo(self) -> bool:
        return self.tipo == TIPO_INTERATIVO


class TermoConsentimentoTemplateVersion(LojaIsolationMixin, models.Model):
    """Snapshot imutável do template a cada alteração de conteúdo/regras (Fase D)."""

    template = models.ForeignKey(
        TermoConsentimentoTemplate, on_delete=models.CASCADE, related_name="versoes",
    )
    versao = models.PositiveIntegerField(verbose_name="Versão")
    nome = models.CharField(max_length=200)
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, default=TIPO_SIMPLES)
    introducao = models.TextField(blank=True, default="")
    conteudo = models.TextField(blank=True, default="")
    secoes = models.JSONField(default=list, blank=True)
    obrigatorio = models.BooleanField(default=False)
    exige_assinatura_paciente = models.BooleanField(default=True)
    exige_assinatura_profissional = models.BooleanField(default=True)
    momento_bloqueio = models.CharField(
        max_length=30, choices=MOMENTO_BLOQUEIO_CHOICES, default=MOMENTO_BLOQUEIO_NENHUM,
    )
    created_by_id = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        app_label = "clinica_beleza"
        db_table = "clinica_beleza_termo_template_version"
        ordering = ["-versao"]
        verbose_name = "Versão do template de termo"
        verbose_name_plural = "Versões do template de termo"
        constraints = [
            models.UniqueConstraint(fields=["template", "versao"], name="clin_cb_termo_tplver_uniq"),
        ]

    def __str__(self):
        return f"{self.nome} v{self.versao}"

    @property
    def is_interativo(self) -> bool:
        return self.tipo == TIPO_INTERATIVO


class TermoConsentimentoConfig(LojaIsolationMixin, models.Model):
    """Opções da clínica para PDF de termo (uma linha por loja)."""

    pdf_cabecalho = models.CharField(
        max_length=20,
        choices=PDF_CABECALHO_CHOICES,
        default=PDF_CABECALHO_LOGO,
        verbose_name="Cabeçalho do PDF",
    )
    logo_assinatura_tamanho = models.PositiveSmallIntegerField(
        default=100,
        verbose_name="Tamanho da logo na assinatura",
        help_text="Percentual do quadro. 100 mantém o tamanho atual.",
    )
    logo_assinatura_intensidade = models.PositiveSmallIntegerField(
        default=55,
        verbose_name="Intensidade da logo na assinatura",
        help_text="Opacidade da logo atrás dos dados do paciente e do profissional.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    objects = LojaIsolationManager()

    class Meta:
        app_label = "clinica_beleza"
        db_table = "clinica_beleza_termo_config"
        verbose_name = "Configuração de termo de consentimento"
        verbose_name_plural = "Configurações de termo de consentimento"

    def __str__(self):
        return self.get_pdf_cabecalho_display()
