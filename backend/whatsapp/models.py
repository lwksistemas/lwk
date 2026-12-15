"""Modelos para WhatsApp (ETAPA 4): auditoria e configuração por loja.
"""
from django.conf import settings
from django.db import models

User = settings.AUTH_USER_MODEL


def default_confirmacao_antecedencias():
    """1 dia antes — o link não sai na criação do agendamento."""
    return [1]


class WhatsAppConfig(models.Model):
    """Configuração de envio WhatsApp por loja (1 número + 1 conexão por clínica).
    Meta Cloud API: phone_number_id + token.
    Evolution (WhatsApp Web): QR code por loja — risco de ban; uso por conta e risco da loja.
    LGPD: opt-out por paciente = allow_whatsapp no Patient.
    """

    PROVIDER_META = "meta"
    PROVIDER_EVOLUTION = "evolution"
    PROVIDER_CHOICES = [
        (PROVIDER_META, "Meta Cloud API"),
        (PROVIDER_EVOLUTION, "WhatsApp Web (Evolution)"),
    ]
    CONNECTION_DISCONNECTED = "disconnected"
    CONNECTION_QR_PENDING = "qr_pending"
    CONNECTION_CONNECTED = "connected"
    CONNECTION_ERROR = "error"
    CONNECTION_STATUS_CHOICES = [
        (CONNECTION_DISCONNECTED, "Desconectado"),
        (CONNECTION_QR_PENDING, "Aguardando QR"),
        (CONNECTION_CONNECTED, "Conectado"),
        (CONNECTION_ERROR, "Erro"),
    ]

    loja = models.OneToOneField(
        "superadmin.Loja",
        on_delete=models.CASCADE,
        related_name="whatsapp_config",
    )
    whatsapp_provider = models.CharField(
        max_length=20,
        choices=PROVIDER_CHOICES,
        default=PROVIDER_META,
        verbose_name="Provedor WhatsApp",
    )
    evolution_instance_name = models.CharField(max_length=64, blank=True, verbose_name="Instância Evolution")
    whatsapp_connection_status = models.CharField(
        max_length=20,
        choices=CONNECTION_STATUS_CHOICES,
        default=CONNECTION_DISCONNECTED,
        verbose_name="Status da conexão (WhatsApp Web)",
    )
    whatsapp_connected_phone = models.CharField(
        max_length=32, blank=True, verbose_name="Número conectado (WhatsApp Web)",
    )
    whatsapp_connected_at = models.DateTimeField(
        null=True, blank=True, verbose_name="Conectado em (WhatsApp Web)",
    )
    # Conexão por loja (multi-tenant)
    whatsapp_numero = models.CharField(max_length=20, blank=True, verbose_name="Número WhatsApp (ex: 5511999999999)")
    whatsapp_phone_id = models.CharField(max_length=64, blank=True, verbose_name="Phone Number ID (Cloud API)")
    whatsapp_token = models.CharField(max_length=512, blank=True, verbose_name="Token de acesso (Cloud API)")
    whatsapp_ativo = models.BooleanField(default=False, verbose_name="WhatsApp ativo para esta loja")
    # Regras de envio
    enviar_confirmacao = models.BooleanField(default=True, verbose_name="Enviar confirmação de agendamento")
    confirmacao_antecedencias_dias = models.JSONField(
        default=default_confirmacao_antecedencias,
        blank=True,
        verbose_name="Dias de antecedência do link de confirmação",
        help_text=(
            "Lista de dias antes da consulta para enviar o link. "
            "Ex.: [3, 1] envia 3 dias antes e de novo 1 dia antes. "
            "O link não é enviado na criação do agendamento."
        ),
    )
    enviar_lembrete_24h = models.BooleanField(default=True, verbose_name="Enviar lembrete 24h antes")
    enviar_lembrete_2h = models.BooleanField(default=True, verbose_name="Enviar lembrete 2h antes")
    enviar_cobranca = models.BooleanField(default=True, verbose_name="Enviar cobrança financeiro")
    enviar_lembrete_tarefas = models.BooleanField(
        default=True,
        verbose_name="Enviar lembrete de tarefas do calendário (CRM)",
        help_text="Lembretes de atividades do CRM nas próximas 24h",
    )
    enviar_proposta_whatsapp = models.BooleanField(
        default=True,
        verbose_name="Permitir envio de proposta por WhatsApp (CRM)",
    )
    enviar_contrato_whatsapp = models.BooleanField(
        default=True,
        verbose_name="Permitir envio de contrato por WhatsApp (CRM)",
    )
    enviar_termo_consentimento_whatsapp = models.BooleanField(
        default=True,
        verbose_name="Permitir envio de termo de consentimento por WhatsApp",
    )
    mensagem_confirmacao_agenda = models.TextField(
        blank=True,
        default="",
        verbose_name="Mensagem personalizada de confirmação de agendamento",
        help_text=(
            "Placeholders: {nome}, {data}, {hora}, {procedimento}, {profissional}, {link}. "
            "Deixe em branco para usar a mensagem padrão."
        ),
    )
    mensagem_cobranca = models.TextField(
        blank=True,
        default="",
        verbose_name="Mensagem personalizada de cobrança",
        help_text=(
            "Placeholders: {nome}, {valor}, {vencimento}, {dias_atraso}, {clinica}. "
            "Deixe em branco para usar a mensagem padrão."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "whatsapp"
        verbose_name = "Configuração WhatsApp"
        verbose_name_plural = "Configurações WhatsApp"

    def __str__(self):
        return f"WhatsApp config - {self.loja.nome}"


class WhatsAppConfirmacaoEnvio(models.Model):
    """Controle de envio do link de confirmação por regra (dia de antecedência)."""

    MODULO_CLINICA = "clinica_beleza"

    appointment_id = models.PositiveIntegerField()
    modulo = models.CharField(max_length=32, default=MODULO_CLINICA)
    regra_dias = models.PositiveSmallIntegerField()
    enviado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "whatsapp"
        verbose_name = "Envio de confirmação de agenda"
        verbose_name_plural = "Envios de confirmação de agenda"
        constraints = [
            models.UniqueConstraint(
                fields=["modulo", "appointment_id", "regra_dias"],
                name="whatsapp_confirmacao_envio_unico",
            ),
        ]
        indexes = [
            models.Index(fields=["modulo", "appointment_id"], name="wa_conf_envio_appt_idx"),
        ]

    def __str__(self):
        return f"{self.modulo} #{self.appointment_id} {self.regra_dias}d"


class WhatsAppConfirmacaoPedido(models.Model):
    """Cada pedido de confirmação enviado e o que aconteceu com a resposta.

    Guarda só identificadores e horários, nunca o texto da conversa. A resposta
    automática só vale para o pedido certo (id da mensagem citada, geração do
    agendamento e horário original da resposta).
    """

    ORIGEM_REGRA = "regra"
    ORIGEM_REAGENDAMENTO = "reagendamento"
    ORIGEM_MANUAL = "manual"
    ORIGEM_CHOICES = [
        (ORIGEM_REGRA, "Regra de antecedência"),
        (ORIGEM_REAGENDAMENTO, "Reagendamento"),
        (ORIGEM_MANUAL, "Reenvio manual"),
    ]
    RESULTADO_APLICADA = "aplicada"
    RESULTADO_IGNORADA = "ignorada"

    modulo = models.CharField(max_length=32, default="clinica_beleza")
    appointment_id = models.PositiveIntegerField()
    geracao = models.PositiveIntegerField(default=1)
    origem = models.CharField(max_length=16, choices=ORIGEM_CHOICES, default=ORIGEM_MANUAL)
    instancia = models.CharField(max_length=64, blank=True, default="")
    provedor_id = models.CharField(max_length=100, blank=True, default="")
    enviado_em = models.DateTimeField(auto_now_add=True)
    resposta_acao = models.CharField(max_length=16, blank=True, default="")
    resposta_msg_id = models.CharField(max_length=100, blank=True, default="")
    resposta_original_em = models.DateTimeField(null=True, blank=True)
    resposta_recebida_em = models.DateTimeField(null=True, blank=True)
    resultado = models.CharField(max_length=16, blank=True, default="")
    motivo = models.CharField(max_length=40, blank=True, default="")

    class Meta:
        app_label = "whatsapp"
        verbose_name = "Pedido de confirmação de agenda"
        verbose_name_plural = "Pedidos de confirmação de agenda"
        indexes = [
            models.Index(fields=["modulo", "appointment_id"], name="wa_conf_pedido_appt_idx"),
            models.Index(fields=["provedor_id"], name="wa_conf_pedido_prov_idx"),
            models.Index(fields=["enviado_em"], name="wa_conf_pedido_env_idx"),
        ]

    def __str__(self):
        return f"{self.modulo} #{self.appointment_id} g{self.geracao} {self.origem}"


class WhatsAppLog(models.Model):
    """Log de cada mensagem enviada via WhatsApp (LGPD / auditoria), por loja."""

    STATUS_CHOICES = [
        ("enviado", "Enviado"),
        ("falhou", "Falhou"),
    ]

    loja = models.ForeignKey(
        "superadmin.Loja",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="whatsapp_logs",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="whatsapp_logs",
    )
    telefone = models.CharField(max_length=20)
    mensagem = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    response = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "whatsapp"
        ordering = ["-created_at"]
        verbose_name = "Log WhatsApp"
        verbose_name_plural = "Logs WhatsApp"

    def __str__(self):
        return f"{self.telefone} - {self.status} - {self.created_at}"
