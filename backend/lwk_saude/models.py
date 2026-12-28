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
    ("calorias", "Calorias"),
    ("calorias_ativas", "Calorias ativas"),
    ("distancia", "Distância"),
    ("andares", "Andares"),
    ("elevacao", "Elevação"),
    ("vo2", "VO₂ máx"),
    ("peso", "Peso"),
    ("gordura", "Gordura corporal"),
    ("metabolismo", "Metabolismo basal"),
    ("glicemia", "Glicemia"),
    ("altura", "Altura"),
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
    "calorias": "kcal",
    "calorias_ativas": "kcal",
    "distancia": "m",
    "andares": "andares",
    "elevacao": "m",
    "vo2": "ml/kg/min",
    "peso": "kg",
    "gordura": "%",
    "metabolismo": "kcal",
    "glicemia": "mg/dL",
    "altura": "cm",
    "sono": "min",
    "exercicio": "min",
}
# Totais do dia e medidas de corpo: entram na tela e no PDF quando houver dado.
TIPOS_SE_HOUVER = frozenset({
    "calorias", "calorias_ativas", "distancia", "andares", "elevacao",
    "vo2", "peso", "gordura", "metabolismo", "glicemia", "altura",
})


# De onde veio a medição (independente do app que gravou no Health Connect).
FONTES = (
    ("health_connect", "Health Connect"),
    ("manual", "Registro manual"),
    ("healthkit", "Apple HealthKit"),
    ("bluetooth", "Aparelho Bluetooth"),
    ("relogio", "Relógio (envio direto)"),
    ("outro", "Outro dispositivo"),
)

TIPOS_DISPOSITIVO = (
    ("celular", "Celular"),
    ("relogio", "Relógio (envio direto)"),
)


class PessoaMonitorada(LojaIsolationMixin, models.Model):
    """Quem usa o relógio. Não tem login; os limites valem para os alertas."""

    nome = models.CharField(max_length=120)
    nascimento = models.DateField(null=True, blank=True)
    observacoes = models.TextField(blank=True, default="")
    fc_maxima = models.PositiveSmallIntegerField(default=120)
    fc_minima = models.PositiveSmallIntegerField(default=45)
    # A partir deste instante os relatórios médicos consideram uso exclusivo do relógio.
    # As medições originais permanecem gravadas.
    uso_exclusivo_desde = models.DateTimeField(null=True, blank=True)
    spo2_minima = models.PositiveSmallIntegerField(default=92)
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    # Até onde (recebido_em das medições) a verificação de alertas já olhou.
    alertas_verificados_ate = models.DateTimeField(null=True, blank=True)
    # Legado (antes dos níveis): 0 = aviso desligado. Mantido para preservar a escolha de quem desligou.
    bateria_minima = models.PositiveSmallIntegerField(default=10)
    # Níveis de aviso de bateria (bateria_service): percentual, se avisa os contatos, canais e contatos.
    # Vazio = padrão aprovado (30/20/10/5).
    bateria_niveis = models.JSONField(null=True, blank=True)
    # Horas sem nenhuma frequência cardíaca do relógio para avisar (relógio descarregado ou fora do pulso). 0 desliga.
    sem_medicao_horas = models.PositiveSmallIntegerField(default=2)
    # Limites de pressão (mmHg). Vazio = sem alerta: o responsável define com o médico.
    pa_sistolica_max = models.PositiveSmallIntegerField(null=True, blank=True)
    pa_sistolica_min = models.PositiveSmallIntegerField(null=True, blank=True)
    pa_diastolica_max = models.PositiveSmallIntegerField(null=True, blank=True)
    pa_diastolica_min = models.PositiveSmallIntegerField(null=True, blank=True)
    # Localização: desligada até o responsável autorizar no painel (LGPD; criança exige o responsável legal).
    localizacao_ativa = models.BooleanField(default=False)
    localizacao_autorizada_em = models.DateTimeField(null=True, blank=True)
    localizacao_autorizada_por = models.CharField(max_length=150, blank=True, default="")
    # Estado do aviso de área: preenchido quando saiu de todas as áreas seguras.
    fora_da_area_desde = models.DateTimeField(null=True, blank=True)
    # Frequência de localização (localizacao_service.MODOS). Existentes ficam no econômico (15 min, como antes).
    localizacao_modo = models.CharField(max_length=12, default="economico")
    # Avisar os contatos quando o relógio comunica mas não manda posição por um tempo (prazo por modo).
    aviso_sem_localizacao = models.BooleanField(default=False)
    sem_localizacao_avisado_em = models.DateTimeField(null=True, blank=True)
    # Acompanhamento reforçado depois da saída: intervalo (s) e duração (min); ativo até reforco_ate.
    reforco_ligado = models.BooleanField(default=False)
    reforco_intervalo_s = models.PositiveSmallIntegerField(default=30)
    reforco_duracao_min = models.PositiveSmallIntegerField(default=30)
    reforco_desde = models.DateTimeField(null=True, blank=True)
    reforco_ate = models.DateTimeField(null=True, blank=True)
    reforco_motivo = models.CharField(max_length=120, blank=True, default="")
    # Estado da área: "" (ainda não decidido), dentro, fora, neutro (área deixou de valer: horário, pausa, edição).
    # area_estado_em = horário da POSIÇÃO que decidiu; posição mais velha não muda o estado.
    area_estado = models.CharField(max_length=8, blank=True, default="")
    area_estado_em = models.DateTimeField(null=True, blank=True)
    area_atual = models.ForeignKey("AreaSegura", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Pessoa monitorada"
        ordering = ["nome"]
        indexes = [models.Index(fields=["loja_id", "ativo"], name="saude_pessoa_ativo_idx")]

    def __str__(self):
        return self.nome


class Dispositivo(LojaIsolationMixin, models.Model):
    """Celular ou relógio pareado. O token só existe no aparelho; aqui fica o SHA-256."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="dispositivos")
    # celular: lê o Health Connect. relogio: o app do relógio mede e envia direto pelo Wi-Fi/4G.
    tipo = models.CharField(max_length=10, choices=TIPOS_DISPOSITIVO, default="celular")
    # Nome do aparelho definido no celular (ex.: "Galaxy S26 Ultra"); o modelo técnico fica à parte.
    nome = models.CharField(max_length=120, blank=True, default="")
    modelo = models.CharField(max_length=60, blank=True, default="")
    versao_app = models.CharField(max_length=20, blank=True, default="")
    token_hash = models.CharField(max_length=64, unique=True)
    pareado_em = models.DateTimeField(auto_now_add=True)
    ultimo_contato_em = models.DateTimeField(null=True, blank=True)
    ultima_medicao_em = models.DateTimeField(null=True, blank=True)
    revogado_em = models.DateTimeField(null=True, blank=True)
    # Bateria enviada pelo app (celular) e pelo app do relógio (via celular).
    bateria_celular = models.PositiveSmallIntegerField(null=True, blank=True)
    celular_carregando = models.BooleanField(default=False)
    bateria_celular_em = models.DateTimeField(null=True, blank=True)
    bateria_relogio = models.PositiveSmallIntegerField(null=True, blank=True)
    relogio_carregando = models.BooleanField(default=False)
    bateria_relogio_em = models.DateTimeField(null=True, blank=True)
    relogio_nome = models.CharField(max_length=80, blank=True, default="")
    # Relógio direto informa se a pessoa liberou a localização no relógio (None = não informou).
    localizacao_permitida = models.BooleanField(null=True, blank=True)
    # Configuração de localização que o relógio confirmou ter aplicado: {versao, modo, intervalo_s, areas, em}.
    config_local_aplicada = models.JSONField(null=True, blank=True)
    # Último diagnóstico enviado pelo app do relógio: fila, última FC no aparelho, permissões e leituras descartadas.
    diagnostico_fc = models.JSONField(null=True, blank=True)
    # Um aviso por descarga: volta a valer quando a bateria sobe ou começa a carregar.
    alerta_bateria_celular_enviado = models.BooleanField(default=False)
    alerta_bateria_relogio_enviado = models.BooleanField(default=False)
    # Percentual do nível mais grave já avisado aos contatos nesta descarga (None = nenhum).
    faixa_bateria_celular = models.PositiveSmallIntegerField(null=True, blank=True)
    faixa_bateria_relogio = models.PositiveSmallIntegerField(null=True, blank=True)
    # Um aviso de "sem comunicação" por parada; volta a valer quando o aparelho fala de novo.
    alerta_sem_sinal_enviado = models.BooleanField(default=False)
    sem_sinal_desde = models.DateTimeField(null=True, blank=True)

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
    # Mínima e máxima do minuto, quando o relógio resume várias batidas numa linha.
    valor_min = models.FloatField(null=True, blank=True)
    valor_max = models.FloatField(null=True, blank=True)
    detalhe = models.CharField(max_length=120, blank=True, default="")
    origem = models.CharField(max_length=80, blank=True, default="")
    aparelho = models.CharField(max_length=120, blank=True, default="")
    gravado_no_hc = models.DateTimeField(null=True, blank=True)
    # Momento real da medição: para intervalos agregados (passos do dia termina 23:59)
    # é o menor entre o fim e a gravação no Health Connect. Usado em "última medição" e alertas.
    momento = models.DateTimeField(null=True, blank=True, db_index=True)
    # Linha do tempo da sincronização (cada etapa, quando o app informa).
    lido_em = models.DateTimeField(null=True, blank=True)
    enviado_em = models.DateTimeField(null=True, blank=True)
    recebido_em = models.DateTimeField(auto_now_add=True)
    # Rastreio 0.4.17: nulo = desconhecido. Não se preenche com valor presumido.
    primeiro_lido_em = models.DateTimeField(null=True, blank=True)
    ultimo_lido_em = models.DateTimeField(null=True, blank=True)
    primeira_captura_em = models.DateTimeField(null=True, blank=True)
    ultima_captura_em = models.DateTimeField(null=True, blank=True)
    captura_representativa_em = models.DateTimeField(null=True, blank=True)
    primeiro_callback_em = models.DateTimeField(null=True, blank=True)
    ultimo_callback_em = models.DateTimeField(null=True, blank=True)
    primeira_entrada_fila_em = models.DateTimeField(null=True, blank=True)
    revisao_em = models.DateTimeField(null=True, blank=True)
    primeira_tentativa_em = models.DateTimeField(null=True, blank=True)
    ultima_tentativa_em = models.DateTimeField(null=True, blank=True)
    primeira_aceitacao_em = models.DateTimeField(null=True, blank=True)
    aceitacao_revisao_em = models.DateTimeField(null=True, blank=True)
    rota_primeira = models.CharField(max_length=20, blank=True, null=True)
    rota_ultima = models.CharField(max_length=20, blank=True, null=True)
    rota_revisao = models.CharField(max_length=20, blank=True, null=True)
    rotas_alternativas = models.CharField(max_length=80, blank=True, null=True)
    revisao_atual = models.CharField(max_length=80, blank=True, null=True)
    verificado_em = models.DateTimeField(null=True, blank=True)
    # Histórico importado no pareamento: não conta para a velocidade normal nem gera alerta.
    importacao = models.BooleanField(default=False)
    fonte = models.CharField(max_length=20, choices=FONTES, default="health_connect")
    observacao = models.CharField(max_length=300, blank=True, default="")

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Medição"
        constraints = [
            models.UniqueConstraint(fields=["pessoa", "tipo", "chave"], name="saude_medicao_unica"),
        ]
        indexes = [models.Index(fields=["pessoa", "tipo", "fim"], name="saude_medicao_tipo_fim_idx")]

    def save(self, *args, **kwargs):
        if self.momento is None and self.fim is not None:
            referencia = self.gravado_no_hc
            self.momento = min(self.fim, referencia) if referencia else self.fim
        super().save(*args, **kwargs)


TIPOS_ALERTA = (
    # Saúde e segurança
    ("queda", "Possível queda"),
    ("queda_atrasada", "Possível queda recebida com atraso"),
    ("queda_historica", "Possível queda antiga (só registro)"),
    ("queda_local", "Localização da possível queda"),
    ("fc_alta", "Frequência cardíaca alta"),
    ("fc_baixa", "Frequência cardíaca baixa"),
    ("spo2_baixa", "Oxigenação abaixo do limite"),
    ("pa_alta", "Pressão arterial alta"),
    ("pa_baixa", "Pressão arterial baixa"),
    # Técnicos
    ("celular_sem_sinal", "Celular sem comunicação"),
    ("relogio_sem_sinal", "Relógio sem comunicação"),
    ("sem_comunicacao", "Monitoramento sem comunicação"),
    ("sem_sinal", "Sem comunicação"),  # alertas antigos (antes de separar celular e relógio)
    ("sem_medicao", "Relógio sem medições"),
    ("bateria_celular", "Bateria baixa do celular"),
    ("bateria_relogio", "Bateria baixa do relógio"),
    # Localização
    ("fora_area", "Saída da área segura"),
    ("parou_fora", "Parada fora da área segura"),
    ("trajeto_fora", "Localização no trajeto"),
    ("voltou_area", "Retorno à área segura"),
    ("sem_localizacao", "Localização indisponível"),
    ("localizacao_ok", "Localização restabelecida"),
    # Informativos
    ("comunicacao_ok", "Comunicação restabelecida"),
    ("medicao_ok", "Medições restabelecidas"),
    ("bateria_ok", "Bateria restabelecida"),
    ("teste", "Mensagem de teste"),
)
NOME_ALERTA = dict(TIPOS_ALERTA)


class Localizacao(LojaIsolationMixin, models.Model):
    """Posição enviada pelo relógio. Guardada por DIAS_LOCALIZACAO e só com a localização autorizada."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="localizacoes")
    dispositivo = models.ForeignKey(Dispositivo, on_delete=models.SET_NULL, null=True, blank=True, related_name="localizacoes")
    latitude = models.FloatField()
    longitude = models.FloatField()
    precisao_m = models.FloatField(null=True, blank=True)
    momento = models.DateTimeField()
    recebido_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Localização"
        ordering = ["-momento"]
        indexes = [models.Index(fields=["pessoa", "momento"], name="saude_local_pessoa_idx")]


class AreaSegura(LojaIsolationMixin, models.Model):
    """Endereço onde a pessoa deve estar (casa, escola). Sair de todas avisa os contatos."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="areas")
    nome = models.CharField(max_length=60)
    endereco = models.CharField(max_length=300, blank=True, default="")
    latitude = models.FloatField()
    longitude = models.FloatField()
    raio_m = models.PositiveIntegerField(default=1000)
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True, null=True)
    avisar_saida = models.BooleanField(default=True)
    avisar_retorno = models.BooleanField(default=True)
    # Avisa a saída DESTA área mesmo com a pessoa dentro de outra (ex.: escola no horário de aula).
    saida_individual = models.BooleanField(default=False)
    # Quando vale: dias (0=segunda ... 6=domingo; vazio = todos) e horário (vazio = 24 h). Fim do horário não é saída.
    dias = models.JSONField(null=True, blank=True)
    hora_inicio = models.TimeField(null=True, blank=True)
    hora_fim = models.TimeField(null=True, blank=True)
    # Saída desta área liga o acompanhamento reforçado (se a pessoa tiver o reforço configurado).
    reforco = models.BooleanField(default=False)
    # Estado individual (saida_individual): desde quando a pessoa está dentro desta área.
    dentro_desde = models.DateTimeField(null=True, blank=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Área segura"
        ordering = ["nome"]


class ContatoAlerta(LojaIsolationMixin, models.Model):
    """Quem recebe alertas. Não tem login; cadastrado pelo dono da conta."""

    nome = models.CharField(max_length=120)
    whatsapp = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    observacoes = models.CharField(max_length=200, blank=True, default="")
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Contato de alerta"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class DestinoAlerta(LojaIsolationMixin, models.Model):
    """Contato X pessoa monitorada: canais e ordem de aviso."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="destinos")
    contato = models.ForeignKey(ContatoAlerta, on_delete=models.CASCADE, related_name="destinos")
    ordem = models.PositiveSmallIntegerField(default=1)
    por_whatsapp = models.BooleanField(default=True)
    por_email = models.BooleanField(default=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Destino de alerta"
        ordering = ["ordem", "id"]
        constraints = [models.UniqueConstraint(fields=["pessoa", "contato"], name="saude_destino_unico")]


class AlertaEnviado(LojaIsolationMixin, models.Model):
    """Histórico: o que disparou e como foi cada envio."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="alertas")
    tipo = models.CharField(max_length=20, choices=TIPOS_ALERTA)
    valor = models.CharField(max_length=80, blank=True, default="")
    medido_em = models.DateTimeField(null=True, blank=True)
    # Quando a medição que disparou chegou ao servidor (separa "medido" de "recebido" e de "alertado").
    recebido_em = models.DateTimeField(null=True, blank=True)
    mensagem = models.TextField()
    mensagem_html = models.TextField(blank=True, default="")
    # Resumo para a lista (copiado de EnvioNotificacao): [{"contato", "canal", "ok", "erro", "estado"}, ...]
    envios = models.JSONField(default=list)
    criado_em = models.DateTimeField(auto_now_add=True)
    # Quando o aparelho mandou o dado ao servidor (linha do tempo do alerta).
    enviado_aparelho_em = models.DateTimeField(null=True, blank=True)
    ocorrencia = models.ForeignKey("Ocorrencia", on_delete=models.SET_NULL, null=True, blank=True, related_name="alertas")
    # Foto do momento do alerta: limites vigentes, aparelho de origem e localização (não muda depois).
    contexto = models.JSONField(default=dict, blank=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Alerta enviado"
        ordering = ["-criado_em"]
        indexes = [models.Index(fields=["pessoa", "tipo", "criado_em"], name="saude_alerta_tipo_idx")]


class AuditoriaMedicao(LojaIsolationMixin, models.Model):
    """Histórico de correções e exclusões de registros manuais (quem, quando, antes e depois)."""

    medicao_id = models.BigIntegerField(db_index=True)
    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="auditorias")
    acao = models.CharField(max_length=20)  # criado, editado, excluido
    antes = models.JSONField(default=dict)
    depois = models.JSONField(default=dict)
    usuario_id = models.IntegerField(null=True, blank=True)
    usuario_nome = models.CharField(max_length=150, blank=True, default="")
    em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Auditoria de medição"
        ordering = ["-em"]


PERIODICIDADES = (
    ("diario", "Diário"),
    ("semanal", "Semanal"),
    ("mensal", "Mensal"),
)


class EnvioRelatorio(LojaIsolationMixin, models.Model):
    """Envio automático do relatório de uma pessoa para contatos dela (WhatsApp com link, e-mail com PDF)."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="envios_relatorio")
    ativo = models.BooleanField(default=True)
    periodicidade = models.CharField(max_length=10, choices=PERIODICIDADES, default="semanal")
    # 0 = segunda ... 6 = domingo (semanal). 1 a 28 (mensal; 28 para valer em fevereiro).
    dia_semana = models.PositiveSmallIntegerField(default=0)
    dia_mes = models.PositiveSmallIntegerField(default=1)
    hora = models.TimeField()
    # IDs de ContatoAlerta ligados à pessoa.
    contatos = models.JSONField(default=list, blank=True)
    por_whatsapp = models.BooleanField(default=True)
    por_email = models.BooleanField(default=True)
    # Tipos de medição no relatório (vazio = todos).
    indicadores = models.JSONField(default=list, blank=True)
    proximo_envio = models.DateTimeField(null=True, blank=True, db_index=True)
    ultimo_envio = models.DateTimeField(null=True, blank=True)
    ultimo_resultado = models.JSONField(default=list, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Envio automático de relatório"
        ordering = ["id"]


class Ocorrencia(LojaIsolationMixin, models.Model):
    """Situação que abre e fecha: relógio sem medições, possível queda (com a localização que chega depois)."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="ocorrencias")
    tipo = models.CharField(max_length=20)
    # Identificador da ocorrência (queda: id gerado no relógio). Evita duplicar.
    chave = models.CharField(max_length=64)
    aberta_em = models.DateTimeField()
    # sem_medicao: última medição válida antes de abrir. queda: horário da queda no relógio.
    referencia_em = models.DateTimeField(null=True, blank=True)
    encerrada_em = models.DateTimeField(null=True, blank=True)
    # Medição que encerrou (sem_medicao).
    encerrada_por = models.ForeignKey(Medicao, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    dados = models.JSONField(default=dict, blank=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Ocorrência"
        ordering = ["-aberta_em"]
        constraints = [models.UniqueConstraint(fields=["pessoa", "tipo", "chave"], name="saude_ocorrencia_unica")]
        indexes = [models.Index(fields=["pessoa", "tipo", "encerrada_em"], name="saude_ocorrencia_ativa_idx")]


ESTADOS_ENVIO = (
    ("aguardando", "Aguardando envio"),
    ("enviando", "Enviando"),
    ("enviado", "Enviado ao provedor"),
    ("entregue", "Entregue"),
    ("lido", "Lido"),
    ("falhou", "Falha no envio"),
    ("incerto", "Resposta incerta do provedor"),
    ("cancelado", "Cancelado"),
    ("expirado", "Não enviada — prazo de envio excedido"),
)


class EnvioNotificacao(LojaIsolationMixin, models.Model):
    """Uma tarefa por alerta + contato + canal: falha num não segura os outros; tenta de novo com espera crescente."""

    alerta = models.ForeignKey(AlertaEnviado, on_delete=models.CASCADE, related_name="notificacoes")
    contato = models.ForeignKey(ContatoAlerta, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    contato_nome = models.CharField(max_length=120)
    canal = models.CharField(max_length=10)
    # Telefone ou e-mail no momento do envio.
    destino = models.CharField(max_length=254)
    estado = models.CharField(max_length=10, choices=ESTADOS_ENVIO, default="aguardando", db_index=True)
    prioritario = models.BooleanField(default=False)
    tentativas = models.PositiveSmallIntegerField(default=0)
    # [{"em": iso, "ok": bool, "erro": str}]
    historico = models.JSONField(default=list, blank=True)
    erro = models.CharField(max_length=300, blank=True, default="")
    # Id da mensagem no provedor (WhatsApp: key.id da Evolution) e instância que enviou.
    provedor_id = models.CharField(max_length=120, blank=True, default="", db_index=True)
    instancia = models.CharField(max_length=80, blank=True, default="")
    # 0 = envio original; 1, 2... = reenvios manuais do mesmo alerta para o mesmo contato e canal.
    sequencia = models.PositiveSmallIntegerField(default=0)
    reenvio_por = models.CharField(max_length=150, blank=True, default="")
    motivo_reenvio = models.CharField(max_length=300, blank=True, default="")
    # Texto realmente enviado (com link de confirmação, aviso de atraso ou de reenvio).
    mensagem = models.TextField(blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)
    proxima_tentativa_em = models.DateTimeField(null=True, blank=True, db_index=True)
    enviado_em = models.DateTimeField(null=True, blank=True)
    entregue_em = models.DateTimeField(null=True, blank=True)
    lido_em = models.DateTimeField(null=True, blank=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Envio de notificação"
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["alerta", "contato", "canal", "sequencia"], name="saude_envio_unico_seq")]


ACOES_CONFIRMACAO = (
    ("recebido", "Confirmou o recebimento"),
    ("contato", "Está tentando entrar em contato"),
    ("assistencia", "Está prestando assistência"),
)


class ConfirmacaoLink(LojaIsolationMixin, models.Model):
    """Link individual (alerta + contato) para o familiar confirmar que recebeu. Guarda só o hash do token."""

    alerta = models.ForeignKey(AlertaEnviado, on_delete=models.CASCADE, related_name="confirmacoes")
    contato = models.ForeignKey(ContatoAlerta, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    contato_nome = models.CharField(max_length=120)
    token_hash = models.CharField(max_length=64, unique=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    expira_em = models.DateTimeField()
    revogado_em = models.DateTimeField(null=True, blank=True)
    revogado_motivo = models.CharField(max_length=200, blank=True, default="")

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Link de confirmação"
        constraints = [models.UniqueConstraint(fields=["alerta", "contato"], name="saude_confirmacao_unica")]


class ConfirmacaoAcao(LojaIsolationMixin, models.Model):
    """Cada ação escolhida no link (o mesmo familiar pode registrar mais de uma)."""

    link = models.ForeignKey(ConfirmacaoLink, on_delete=models.CASCADE, related_name="acoes")
    acao = models.CharField(max_length=12, choices=ACOES_CONFIRMACAO)
    em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Ação de confirmação"
        ordering = ["em"]


ORIGENS_RELATORIO = (("automatico", "Automático"), ("manual", "Enviar agora"), ("reenvio", "Reenvio"))


class RelatorioEnviado(LojaIsolationMixin, models.Model):
    """Histórico de cada relatório enviado. O PDF não fica guardado: é gerado de novo com o mesmo período e indicadores."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="relatorios_enviados")
    agendamento = models.ForeignKey(EnvioRelatorio, on_delete=models.SET_NULL, null=True, blank=True, related_name="historico")
    origem = models.CharField(max_length=10, choices=ORIGENS_RELATORIO, default="automatico")
    periodicidade = models.CharField(max_length=10, choices=PERIODICIDADES)
    desde = models.DateTimeField()
    ate = models.DateTimeField()
    indicadores = models.JSONField(default=list, blank=True)
    gerado_em = models.DateTimeField(auto_now_add=True)
    usuario = models.CharField(max_length=150, blank=True, default="")
    reenvio_de = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    teste = models.BooleanField(default=False)
    # Documento original (servidor de mídia, pasta privada da conta). Vazio = registros antigos (antes de 15/12/2026).
    versao = models.PositiveSmallIntegerField(default=1)
    versao_de = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="versoes")
    documento_url = models.CharField(max_length=500, blank=True, default="")
    documento_sha256 = models.CharField(max_length=64, blank=True, default="", db_index=True)
    documento_tamanho = models.PositiveIntegerField(null=True, blank=True)
    documento_gerado_em = models.DateTimeField(null=True, blank=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Relatório enviado"
        ordering = ["-gerado_em"]


class RelatorioEnvio(LojaIsolationMixin, models.Model):
    """Uma tarefa por relatório + contato + canal (mesma lógica dos alertas, em fila própria)."""

    relatorio = models.ForeignKey(RelatorioEnviado, on_delete=models.CASCADE, related_name="itens")
    contato = models.ForeignKey(ContatoAlerta, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    contato_nome = models.CharField(max_length=120)
    canal = models.CharField(max_length=10)
    destino = models.CharField(max_length=254)
    estado = models.CharField(max_length=10, choices=ESTADOS_ENVIO, default="aguardando", db_index=True)
    tentativas = models.PositiveSmallIntegerField(default=0)
    historico = models.JSONField(default=list, blank=True)
    erro = models.CharField(max_length=300, blank=True, default="")
    proxima_tentativa_em = models.DateTimeField(null=True, blank=True, db_index=True)
    enviado_em = models.DateTimeField(null=True, blank=True)
    provedor_id = models.CharField(max_length=120, blank=True, default="")

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Envio de relatório"
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["relatorio", "contato", "canal"], name="saude_relatorio_envio_unico")]


ATIVIDADES_FC = (
    ("nao_informada", "Não informada"),
    ("repouso", "Em repouso"),
    ("sentado", "Sentado"),
    ("deitado", "Deitado"),
    ("caminhando", "Caminhando"),
    ("trabalhando", "Trabalhando"),
    ("dirigindo", "Dirigindo"),
    ("exercicio", "Praticando exercício"),
    ("dormindo", "Dormindo"),
    ("outra", "Outras atividades"),
)
MOTIVOS_EXCLUSAO_FC = (
    ("outra_pessoa", "Outra pessoa utilizou o dispositivo"),
    ("nao_identificado", "Não foi possível identificar quem utilizava o relógio"),
)
SINTOMAS_FC = (
    ("palpitacoes", "Palpitações"),
    ("tontura", "Tontura"),
    ("falta_de_ar", "Falta de ar"),
    ("dor_peito", "Dor no peito"),
    ("cansaco", "Cansaço"),
    ("sem_sintomas", "Sem sintomas"),
    ("outros", "Outros sintomas"),
)
TIPOS_EXAME_FC = (
    ("ecg_samsung", "Eletrocardiograma do Samsung Health Monitor"),
    ("ecg_clinica", "Eletrocardiograma realizado em clínica"),
    ("holter", "Holter"),
    ("outro_cardio", "Outros exames cardiológicos"),
    ("relatorio_medico", "Relatórios médicos"),
)
TIPOS_RELATORIO_FC = (
    ("resumido", "Relatório resumido da frequência cardíaca"),
    ("completo", "Relatório completo para avaliação médica"),
    ("episodios", "Relatório de episódios de frequência alterada"),
    ("historico", "Histórico detalhado das medições"),
)


class SintomaFrequencia(LojaIsolationMixin, models.Model):
    """Sintoma declarado pela pessoa ou pelo responsável. Não é identificação automática."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="sintomas_fc")
    momento = models.DateTimeField(db_index=True)
    atividade = models.CharField(max_length=20, choices=ATIVIDADES_FC)
    sintomas = models.JSONField(default=list)
    observacoes = models.TextField(blank=True, default="")
    medicao = models.ForeignKey(Medicao, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    alerta = models.ForeignKey(AlertaEnviado, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    episodio_chave = models.CharField(max_length=40, blank=True, default="")
    origem = models.CharField(max_length=20, default="declarado")
    usuario = models.CharField(max_length=150, blank=True, default="")
    duracao_minutos = models.PositiveSmallIntegerField(null=True, blank=True)
    historico = models.JSONField(default=list, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Sintoma de frequência cardíaca"
        ordering = ["-momento"]


class ExameCardiaco(LojaIsolationMixin, models.Model):
    """PDF de exame anexado manualmente. O arquivo fica na pasta privada da conta."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="exames_cardiacos")
    tipo = models.CharField(max_length=20, choices=TIPOS_EXAME_FC)
    titulo = models.CharField(max_length=160)
    realizado_em = models.DateField(null=True, blank=True)
    observacoes = models.TextField(blank=True, default="")
    documento_url = models.CharField(max_length=500, blank=True, default="")
    documento_sha256 = models.CharField(max_length=64, blank=True, default="", db_index=True)
    documento_tamanho = models.PositiveIntegerField(null=True, blank=True)
    nome_arquivo = models.CharField(max_length=180, blank=True, default="")
    usuario = models.CharField(max_length=150, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Exame cardiológico"
        ordering = ["-criado_em"]


class ComparacaoFrequencia(LojaIsolationMixin, models.Model):
    """Registro comparativo com medição manual ou aparelho médico. Não é validação clínica formal."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="comparacoes_fc")
    momento = models.DateTimeField(db_index=True)
    bpm_relogio = models.PositiveSmallIntegerField(null=True, blank=True)
    bpm_referencia = models.PositiveSmallIntegerField()
    referencia = models.CharField(max_length=80)
    tipo_aparelho = models.CharField(max_length=80, blank=True, default="")
    observacoes = models.TextField(blank=True, default="")
    usuario = models.CharField(max_length=150, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Comparação de frequência cardíaca"
        ordering = ["-momento"]


class RelatorioFrequencia(LojaIsolationMixin, models.Model):
    """PDF de frequência cardíaca guardado na pasta privada, com versão e hash."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="relatorios_fc")
    tipo = models.CharField(max_length=16, choices=TIPOS_RELATORIO_FC)
    recorte = models.CharField(max_length=20, blank=True, default="")
    desde = models.DateTimeField()
    ate = models.DateTimeField()
    incluir_exames = models.BooleanField(default=False)
    versao = models.PositiveSmallIntegerField(default=1)
    versao_de = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="versoes")
    documento_url = models.CharField(max_length=500, blank=True, default="")
    documento_sha256 = models.CharField(max_length=64, blank=True, default="", db_index=True)
    documento_tamanho = models.PositiveIntegerField(null=True, blank=True)
    usuario = models.CharField(max_length=150, blank=True, default="")
    gerado_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Relatório de frequência cardíaca"
        ordering = ["-gerado_em"]


class PeriodoExcluidoRelatorio(LojaIsolationMixin, models.Model):
    """Janela excluída só dos relatórios médicos. Não apaga nem altera medições."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="periodos_excluidos_fc")
    inicio = models.DateTimeField(db_index=True)
    fim = models.DateTimeField()
    motivo = models.CharField(max_length=24, choices=MOTIVOS_EXCLUSAO_FC)
    observacoes = models.TextField(blank=True, default="")
    usuario = models.CharField(max_length=150, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)
    desfeito_em = models.DateTimeField(null=True, blank=True)
    desfeito_por = models.CharField(max_length=150, blank=True, default="")

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Período excluído do relatório de frequência"
        ordering = ["-inicio"]


class ConfiguracaoMensagem(LojaIsolationMixin, models.Model):
    """Como o WhatsApp da conta envia alertas. O botão vale para os alertas e para o teste."""

    mensagens_interativas = models.BooleanField(default=True)
    banner = models.BooleanField(default=True)
    # True = só a mensagem de teste usa botão; os alertas reais seguem com o link visível.
    somente_teste = models.BooleanField(default=False)
    atualizado_em = models.DateTimeField(auto_now=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Configuração de mensagem"
        constraints = [
            models.UniqueConstraint(fields=["loja_id"], name="lwk_saude_config_mensagem_loja"),
        ]


class TransicaoTecnica(LojaIsolationMixin, models.Model):
    """Mudança efetiva de estado técnico. Retenção de 90 dias. Não guarda cada comunicação."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="transicoes_tecnicas")
    dispositivo = models.ForeignKey(Dispositivo, on_delete=models.SET_NULL, null=True, blank=True, related_name="transicoes_tecnicas")
    grupo = models.CharField(max_length=20, db_index=True)
    tipo = models.CharField(max_length=40)
    titulo = models.CharField(max_length=120)
    efetivo_em = models.DateTimeField(null=True, blank=True)
    identificado_em = models.DateTimeField()
    recebido_em = models.DateTimeField()
    origem = models.CharField(max_length=80, blank=True, default="")
    chave = models.CharField(max_length=80)
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Transição técnica"
        ordering = ["-recebido_em", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["loja_id", "pessoa", "chave"], name="saude_transicao_chave_unica"),
        ]
        indexes = [
            models.Index(fields=["pessoa", "recebido_em"], name="saude_transicao_pessoa_rec_idx"),
        ]


class AtividadeDeclarada(LojaIsolationMixin, models.Model):
    """Atividade informada depois do episódio. Não altera os dados originais do dispositivo."""

    pessoa = models.ForeignKey(PessoaMonitorada, on_delete=models.CASCADE, related_name="atividades_fc")
    episodio_chave = models.CharField(max_length=40, db_index=True)
    momento = models.DateTimeField()
    atividade = models.CharField(max_length=20, choices=ATIVIDADES_FC)
    observacoes = models.TextField(blank=True, default="")
    usuario = models.CharField(max_length=150, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = LojaIsolationManager()

    class Meta:
        verbose_name = "Atividade declarada no episódio"
        ordering = ["-criado_em"]
