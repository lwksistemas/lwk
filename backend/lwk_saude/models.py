"""LWK Saúde: pessoas monitoradas, celulares pareados e medições do relógio.

Tudo fica no schema da conta (loja_<cpf_cnpj>). O celular da pessoa não tem login:
ele é pareado por QR code e recebe um token próprio, guardado só como hash.
"""
from django.db import models

from core.mixins import LojaIsolationManager, LojaIsolationMixin

# Mesmas chaves do app Android (TiposSaude.kt).
TIPOS_MEDICAO = (
    ("frequencia_cardiaca", "Frequência cardíaca"),
    ("fc_repouso", "Frequência cardíaca em repouso"),
    ("spo2", "Oxigenação (SpO2)"),
    ("pressao", "Pressão arterial"),
    ("respiracao", "Frequência respiratória"),
    ("hrv", "Variabilidade da FC (HRV)"),
    ("temp_pele", "Temperatura da pele"),
    ("temp_corporal", "Temperatura corporal"),
    ("passos", "Passos"),
    ("sono", "Sono"),
    ("exercicio", "Exercício"),
)
CHAVES_TIPO = frozenset(chave for chave, _ in TIPOS_MEDICAO)
NOME_TIPO = dict(TIPOS_MEDICAO)

UNIDADE_TIPO = {
    "frequencia_cardiaca": "bpm",
    "fc_repouso": "bpm",
    "spo2": "%",
    "pressao": "mmHg",
    "respiracao": "rpm",
    "hrv": "ms",
    "temp_pele": "°C",
    "temp_corporal": "°C",
    "passos": "passos",
    "sono": "min",
    "exercicio": "min",
}


class PessoaMonitorada(LojaIsolationMixin, models.Model):
    """Quem usa o relógio. Não tem login; os limites valem para os alertas."""

    nome = models.CharField(max_length=120)
    nascimento = models.DateField(null=True, blank=True)
    observacoes = models.TextField(blank=True, default="")
    fc_maxima = models.PositiveSmallIntegerField(default=120)
    fc_minima = models.PositiveSmallIntegerField(default=45)
    spo2_minima = models.PositiveSmallIntegerField(default=92)
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Pessoa monitorada"
        ordering = ["nome"]
        indexes = [models.Index(fields=["loja_id", "ativo"], name="saude_pessoa_ativo_idx")]

    def __str__(self):
        return self.nome


class Dispositivo(LojaIsolationMixin, models.Model):
    """Celular pareado. O token só existe no celular; aqui fica o SHA-256."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="dispositivos")
    nome = models.CharField(max_length=120, blank=True, default="")
    versao_app = models.CharField(max_length=20, blank=True, default="")
    token_hash = models.CharField(max_length=64, unique=True)
    pareado_em = models.DateTimeField(auto_now_add=True)
    ultimo_contato_em = models.DateTimeField(null=True, blank=True)
    ultima_medicao_em = models.DateTimeField(null=True, blank=True)
    revogado_em = models.DateTimeField(null=True, blank=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Celular pareado"
        ordering = ["-pareado_em"]

    @property
    def ativo(self) -> bool:
        return self.revogado_em is None


class CodigoPareamento(LojaIsolationMixin, models.Model):
    """Código do QR. Vale poucos minutos e uma única vez."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="codigos_pareamento")
    codigo_hash = models.CharField(max_length=64, unique=True)
    expira_em = models.DateTimeField()
    usado_em = models.DateTimeField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Código de pareamento"


class Medicao(LojaIsolationMixin, models.Model):
    """Uma medição vinda do Health Connect.

    `chave` é o id do registro no Health Connect (frequência cardíaca leva também o
    horário da amostra). Com ela o mesmo dado enviado duas vezes não duplica.
    """

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="medicoes")
    dispositivo = models.ForeignKey(Dispositivo, on_delete=models.SET_NULL, null=True, blank=True, related_name="medicoes")
    tipo = models.CharField(max_length=30, choices=TIPOS_MEDICAO)
    chave = models.CharField(max_length=160)
    inicio = models.DateTimeField()
    fim = models.DateTimeField()
    # bpm, %, sistólica, rpm, ms, °C, passos ou minutos (sono/exercício).
    valor = models.FloatField()
    # Diastólica (pressão). Vazio nos outros tipos.
    valor2 = models.FloatField(null=True, blank=True)
    detalhe = models.CharField(max_length=120, blank=True, default="")
    origem = models.CharField(max_length=80, blank=True, default="")
    aparelho = models.CharField(max_length=120, blank=True, default="")
    gravado_no_hc = models.DateTimeField(null=True, blank=True)
    recebido_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Medição"
        constraints = [
            models.UniqueConstraint(fields=["pessoa", "tipo", "chave"], name="saude_medicao_unica"),
        ]
        indexes = [models.Index(fields=["pessoa", "tipo", "fim"], name="saude_medicao_tipo_fim_idx")]
