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
    responsavel_usuario_id = models.IntegerField(null=True, blank=True)
    compartilhada = models.BooleanField(default=False)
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
    responsavel_usuario_id = models.IntegerField(null=True, blank=True)
    compartilhado = models.BooleanField(default=False)
    forma = models.CharField(max_length=20, blank=True, default="")
    observacoes = models.TextField(blank=True, default="")
    chave_idempotencia = models.CharField(max_length=64, blank=True, default="")
    identificador_transacao = models.CharField(max_length=80, blank=True, default="", db_index=True)
    valor_desconto = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    valor_juros = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    valor_multa = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    serie = models.ForeignKey(
        "Serie", null=True, blank=True, on_delete=models.SET_NULL, related_name="ocorrencias",
    )
    ocorrencia = models.PositiveIntegerField(null=True, blank=True)
    parcelas = models.PositiveIntegerField(null=True, blank=True)
    suspensa = models.BooleanField(default=False)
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


class Serie(LojaIsolationMixin, models.Model):
    """Modelo da repetição. O saldo nasce só nas ocorrências, que são lançamentos."""

    RECORRENTE = "recorrente"
    PARCELADO = "parcelado"
    FIXO = "fixo"
    VARIAVEL = "variavel"
    SEM_FIM = "sem_fim"
    QUANTIDADE = "quantidade"
    ATE_DATA = "data"
    ATIVA = "ativa"
    PAUSADA = "pausada"
    ENCERRADA = "encerrada"
    modalidade = models.CharField(max_length=20)
    tipo = models.CharField(max_length=20)
    descricao = models.CharField(max_length=200)
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    valor_modo = models.CharField(max_length=20, default=FIXO)
    frequencia = models.CharField(max_length=20)
    intervalo = models.PositiveIntegerField(default=1)
    unidade = models.CharField(max_length=20, blank=True, default="")
    competencia_inicial = models.DateField()
    primeiro_vencimento = models.DateField()
    dia_vencimento = models.PositiveSmallIntegerField(default=1)
    ultimo_dia_mes = models.BooleanField(default=False)
    termino = models.CharField(max_length=20, default=SEM_FIM)
    quantidade = models.PositiveIntegerField(null=True, blank=True)
    data_fim = models.DateField(null=True, blank=True)
    conta = models.ForeignKey(Conta, on_delete=models.PROTECT, related_name="series")
    responsavel_usuario_id = models.IntegerField(null=True, blank=True)
    compartilhado = models.BooleanField(default=False)
    categoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="series",
    )
    subcategoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="series_detalhe",
    )
    forma = models.CharField(max_length=20, blank=True, default="")
    observacoes = models.TextField(blank=True, default="")
    chave_idempotencia = models.CharField(max_length=64, blank=True, default="")
    situacao = models.CharField(max_length=20, default=ATIVA)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_serie"
        ordering = ["descricao", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["loja_id", "chave_idempotencia"],
                condition=~models.Q(chave_idempotencia=""),
                name="financeiro_serie_idempotente",
            ),
        ]


class Baixa(LojaIsolationMixin, models.Model):
    """Parte liquidada de um lançamento. Não cria outra receita ou despesa."""

    lancamento = models.ForeignKey(Lancamento, on_delete=models.PROTECT, related_name="baixas")
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    data_efetiva = models.DateField()
    conta = models.ForeignKey(Conta, on_delete=models.PROTECT, related_name="baixas")
    forma = models.CharField(max_length=20, blank=True, default="")
    estornada = models.BooleanField(default=False)
    motivo_estorno = models.TextField(blank=True, default="")
    estornado_em = models.DateTimeField(null=True, blank=True)
    usuario_estorno_id = models.IntegerField(null=True, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_baixa"
        ordering = ["data_efetiva", "id"]


class AvisoPreferencia(LojaIsolationMixin, models.Model):
    usuario_id = models.IntegerField(null=True, blank=True)
    ativo = models.BooleanField(default=True)
    no_dia = models.BooleanField(default=True)
    um_dia = models.BooleanField(default=False)
    tres_dias = models.BooleanField(default=False)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_aviso_preferencia"


class Aviso(LojaIsolationMixin, models.Model):
    lancamento = models.ForeignKey(Lancamento, on_delete=models.CASCADE, related_name="avisos")
    usuario_id = models.IntegerField(null=True, blank=True)
    dias_antes = models.PositiveSmallIntegerField()
    vencimento = models.DateField()
    lido = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_aviso"
        constraints = [
            models.UniqueConstraint(
                fields=["loja_id", "usuario_id", "lancamento", "dias_antes", "vencimento"],
                name="financeiro_aviso_unico",
            ),
        ]


class AuditoriaSerie(LojaIsolationMixin, models.Model):
    """Operação sobre a série. O histórico de cada ocorrência continua no lançamento."""

    serie = models.ForeignKey(Serie, null=True, blank=True, on_delete=models.SET_NULL, related_name="auditorias")
    serie_numero = models.IntegerField(null=True, blank=True)
    acao = models.CharField(max_length=40)
    alcance = models.CharField(max_length=20, blank=True, default="")
    antes = models.JSONField(default=dict, blank=True)
    depois = models.JSONField(default=dict, blank=True)
    afetadas = models.JSONField(default=list, blank=True)
    preservadas = models.JSONField(default=list, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_auditoria_serie"
        ordering = ["-criado_em", "-id"]


class GeracaoRecorrencia(LojaIsolationMixin, models.Model):
    """Resultado de uma execução da janela móvel. Não é um lançamento."""

    iniciado_em = models.DateTimeField()
    concluido_em = models.DateTimeField(auto_now_add=True)
    situacao = models.CharField(max_length=20)
    criadas = models.PositiveIntegerField(default=0)
    detalhe = models.TextField(blank=True, default="")
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_geracao_recorrencia"
        ordering = ["-iniciado_em", "-id"]


class GeracaoFechamento(LojaIsolationMixin, models.Model):
    """Resultado de uma execução do fechamento automático de faturas. Não altera fatura fechada."""

    iniciado_em = models.DateTimeField()
    concluido_em = models.DateTimeField(auto_now_add=True)
    situacao = models.CharField(max_length=20)
    fechadas = models.PositiveIntegerField(default=0)
    detalhe = models.TextField(blank=True, default="")
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_geracao_fechamento"
        ordering = ["-iniciado_em", "-id"]


class AuditoriaAcesso(LojaIsolationMixin, models.Model):
    """Alteração de usuário, perfil ou permissão. Não é um lançamento."""

    usuario_alvo_id = models.IntegerField(null=True, blank=True)
    acao = models.CharField(max_length=40)
    antes = models.JSONField(default=dict, blank=True)
    depois = models.JSONField(default=dict, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_auditoria_acesso"
        ordering = ["-criado_em", "-id"]


class Comprovante(LojaIsolationMixin, models.Model):
    lancamento = models.ForeignKey(Lancamento, on_delete=models.CASCADE, related_name="comprovantes")
    baixa = models.ForeignKey(
        Baixa, null=True, blank=True, on_delete=models.PROTECT, related_name="comprovantes",
    )
    nome = models.CharField(max_length=180)
    tipo = models.CharField(max_length=40)
    conteudo = models.BinaryField(blank=True, default=b"")
    arquivo_url = models.CharField(max_length=500, blank=True, default="")
    tamanho = models.PositiveIntegerField()
    hash_arquivo = models.CharField(max_length=64, blank=True, default="", db_index=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_comprovante"
        ordering = ["id"]


class Cartao(LojaIsolationMixin, models.Model):
    """Cartão de crédito da loja. Não guarda número completo, CVV nem senha."""

    PRINCIPAL = "principal"
    ADICIONAL = "adicional"
    VIRTUAL = "virtual"
    TIPOS = (
        (PRINCIPAL, "Principal"),
        (ADICIONAL, "Adicional"),
        (VIRTUAL, "Virtual"),
    )
    INDIVIDUAL = "individual"
    COMPARTILHADO = "compartilhado"
    LIMITES = (
        (INDIVIDUAL, "Individual"),
        (COMPARTILHADO, "Compartilhado"),
    )
    BANDEIRAS = (
        ("visa", "Visa"),
        ("mastercard", "Mastercard"),
        ("elo", "Elo"),
        ("amex", "American Express"),
        ("hipercard", "Hipercard"),
        ("outras", "Outras"),
    )

    nome = models.CharField(max_length=120)
    instituicao = models.CharField(max_length=120, blank=True, default="")
    instituicao_codigo = models.CharField(max_length=40, blank=True, default="")
    bandeira = models.CharField(max_length=20, default="mastercard")
    titular = models.CharField(max_length=120)
    titular_usuario_id = models.IntegerField(null=True, blank=True)
    responsavel_usuario_id = models.IntegerField(null=True, blank=True)
    compartilhado = models.BooleanField(default=False)
    final = models.CharField(max_length=4)
    tipo = models.CharField(max_length=20, choices=TIPOS, default=PRINCIPAL)
    principal = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="vinculados",
    )
    limite_modo = models.CharField(max_length=20, choices=LIMITES, default=INDIVIDUAL)
    limite = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sublimite = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    dia_fechamento = models.PositiveSmallIntegerField()
    dia_vencimento = models.PositiveSmallIntegerField()
    conta_pagamento = models.ForeignKey(
        Conta, null=True, blank=True, on_delete=models.PROTECT, related_name="cartoes_pagamento",
    )
    cor = models.CharField(max_length=7, default="#0B1F3A")
    observacoes = models.TextField(blank=True, default="")
    ativo = models.BooleanField(default=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_cartao"
        ordering = ["nome", "id"]


class FaturaCartao(LojaIsolationMixin, models.Model):
    """Fatura do cartão de cobrança. Em 4B nasce aberta; fechamento e pagamento entram depois."""

    ABERTA = "aberta"
    FECHADA = "fechada"
    PARCIAL = "parcial"
    PAGA = "paga"
    SITUACOES = (
        (ABERTA, "Aberta"),
        (FECHADA, "Fechada"),
        (PARCIAL, "Parcialmente paga"),
        (PAGA, "Paga"),
    )

    cartao = models.ForeignKey(Cartao, on_delete=models.PROTECT, related_name="faturas")
    competencia = models.DateField()
    fechamento = models.DateField()
    vencimento = models.DateField()
    situacao = models.CharField(max_length=20, choices=SITUACOES, default=ABERTA)
    valor_pago = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    fechada_em = models.DateTimeField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_fatura_cartao"
        ordering = ["-competencia", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["loja_id", "cartao", "competencia"], name="financeiro_fatura_cartao_unica"),
        ]


class CompraRecorrente(LojaIsolationMixin, models.Model):
    """Assinatura no cartão. Só a ocorrência já realizada compromete o limite atual."""

    cartao = models.ForeignKey(Cartao, on_delete=models.PROTECT, related_name="recorrencias")
    responsavel_usuario_id = models.IntegerField(null=True, blank=True)
    compartilhado = models.BooleanField(default=False)
    descricao = models.CharField(max_length=200)
    estabelecimento = models.CharField(max_length=160, blank=True, default="")
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    categoria = models.ForeignKey(Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="compras_recorrentes")
    subcategoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="compras_recorrentes_detalhe",
    )
    dia = models.PositiveSmallIntegerField(default=1)
    ativa = models.BooleanField(default=True)
    observacoes = models.TextField(blank=True, default="")
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_compra_recorrente"
        ordering = ["descricao", "id"]


class CompraCartao(LojaIsolationMixin, models.Model):
    """Compra no cartão. A origem prepara a importação futura sem criar outro fluxo financeiro."""

    AVISTA = "avista"
    PARCELADA = "parcelada"
    RECORRENTE = "recorrente"
    TIPOS = (
        (AVISTA, "À vista"),
        (PARCELADA, "Parcelada"),
        (RECORRENTE, "Recorrente"),
    )
    MANUAL = "manual"
    IMPORTACAO = "importacao"
    EXTERNO = "externo"
    ORIGENS = (
        (MANUAL, "Manual"),
        (IMPORTACAO, "Importação"),
        (EXTERNO, "Externo"),
    )
    PENDENTE = "pendente"
    CONCILIADA = "conciliada"
    DIVERGENTE = "divergente"

    cartao = models.ForeignKey(Cartao, on_delete=models.PROTECT, related_name="compras")
    responsavel_usuario_id = models.IntegerField(null=True, blank=True)
    compartilhado = models.BooleanField(default=False)
    descricao = models.CharField(max_length=200)
    estabelecimento = models.CharField(max_length=160, blank=True, default="")
    data_compra = models.DateField()
    data_original = models.DateField(null=True, blank=True)
    competencia = models.DateField()
    valor_total = models.DecimalField(max_digits=14, decimal_places=2)
    valor_informado = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    categoria = models.ForeignKey(Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="compras_cartao")
    subcategoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="compras_cartao_detalhe",
    )
    tipo = models.CharField(max_length=20, choices=TIPOS, default=AVISTA)
    parcelas_qtd = models.PositiveIntegerField(default=1)
    observacoes = models.TextField(blank=True, default="")
    origem = models.CharField(max_length=20, choices=ORIGENS, default=MANUAL)
    identificacao_externa = models.CharField(max_length=80, blank=True, default="")
    conciliacao = models.CharField(max_length=20, default=PENDENTE)
    compra_manual = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="importadas",
    )
    recorrencia = models.ForeignKey(
        CompraRecorrente, null=True, blank=True, on_delete=models.SET_NULL, related_name="ocorrencias",
    )
    realizada = models.BooleanField(default=True)
    chave_idempotencia = models.CharField(max_length=64, blank=True, default="")
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_compra_cartao"
        ordering = ["-data_compra", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["loja_id", "chave_idempotencia"],
                condition=~models.Q(chave_idempotencia=""),
                name="financeiro_compra_cartao_idempotente",
            ),
            models.UniqueConstraint(
                fields=["loja_id", "cartao", "identificacao_externa"],
                condition=~models.Q(identificacao_externa=""),
                name="financeiro_compra_cartao_externa",
            ),
        ]


class ParcelaCompra(LojaIsolationMixin, models.Model):
    """Parcela com identidade própria, para competência, fatura e conciliação futura."""

    compra = models.ForeignKey(CompraCartao, on_delete=models.CASCADE, related_name="parcelas")
    fatura = models.ForeignKey(FaturaCartao, on_delete=models.PROTECT, related_name="parcelas")
    lancamento = models.ForeignKey(
        Lancamento, null=True, blank=True, on_delete=models.SET_NULL, related_name="parcelas_cartao",
    )
    numero = models.PositiveIntegerField()
    total = models.PositiveIntegerField()
    competencia = models.DateField()
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    valor_informado = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    identificacao_externa = models.CharField(max_length=80, blank=True, default="")
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_parcela_compra"
        ordering = ["numero", "id"]
        constraints = [
            models.UniqueConstraint(fields=["loja_id", "compra", "numero"], name="financeiro_parcela_compra_unica"),
        ]


class AuditoriaFatura(LojaIsolationMixin, models.Model):
    fatura = models.ForeignKey(FaturaCartao, null=True, blank=True, on_delete=models.SET_NULL, related_name="auditorias")
    fatura_rotulo = models.CharField(max_length=80, blank=True, default="")
    acao = models.CharField(max_length=40)
    antes = models.JSONField(default=dict, blank=True)
    depois = models.JSONField(default=dict, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_auditoria_fatura"
        ordering = ["-criado_em", "-id"]


class ImportacaoFatura(LojaIsolationMixin, models.Model):
    """Arquivo da instituição. A prévia não grava compra; a confirmação respeita a fatura escolhida."""

    PREVIA = "previa"
    CONFIRMADA = "confirmada"
    DESFEITA = "desfeita"
    SITUACOES = (
        (PREVIA, "Prévia"),
        (CONFIRMADA, "Confirmada"),
        (DESFEITA, "Desfeita"),
    )

    cartao = models.ForeignKey(Cartao, on_delete=models.PROTECT, related_name="importacoes")
    fatura = models.ForeignKey(FaturaCartao, null=True, blank=True, on_delete=models.PROTECT, related_name="importacoes")
    competencia = models.DateField()
    fechamento = models.DateField()
    vencimento = models.DateField()
    formato = models.CharField(max_length=10)
    nome_arquivo = models.CharField(max_length=180)
    hash_arquivo = models.CharField(max_length=64, db_index=True)
    conteudo = models.BinaryField(blank=True, default=b"")
    arquivo_url = models.CharField(max_length=500, blank=True, default="")
    tamanho = models.PositiveIntegerField(default=0)
    situacao = models.CharField(max_length=20, choices=SITUACOES, default=PREVIA)
    valor_informado = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    totais = models.JSONField(default=dict, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    confirmado_em = models.DateTimeField(null=True, blank=True)
    desfeito_em = models.DateTimeField(null=True, blank=True)
    detalhe = models.TextField(blank=True, default="")
    instituicao_lida = models.CharField(max_length=120, blank=True, default="")
    cartao_final_lido = models.CharField(max_length=4, blank=True, default="")
    cartao_sugerido_id = models.IntegerField(null=True, blank=True)
    aviso_cartao = models.CharField(max_length=240, blank=True, default="")
    paginas = models.PositiveIntegerField(default=0)
    custo_ia = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_importacao_fatura"
        ordering = ["-criado_em", "-id"]


class ImportacaoFaturaItem(LojaIsolationMixin, models.Model):
    """Linha lida do arquivo. A conferência decide criar, conciliar ou ignorar."""

    NOVA = "nova"
    EXISTENTE = "existente"
    POSSIVEL = "possivel_duplicata"
    REVISAO = "revisao_necessaria"
    IGNORADA = "ignorada"
    CONCILIADA = "conciliada"
    CRIADA = "criada"

    importacao = models.ForeignKey(ImportacaoFatura, on_delete=models.CASCADE, related_name="itens")
    linha = models.PositiveIntegerField(default=1)
    data_compra = models.DateField()
    descricao = models.CharField(max_length=200)
    estabelecimento = models.CharField(max_length=160, blank=True, default="")
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    natureza = models.CharField(max_length=20, default="compra")
    parcela_numero = models.PositiveIntegerField(default=1)
    parcela_total = models.PositiveIntegerField(default=1)
    cartao_final = models.CharField(max_length=4, blank=True, default="")
    cartao = models.ForeignKey(Cartao, null=True, blank=True, on_delete=models.PROTECT, related_name="itens_importados")
    identificacao_externa = models.CharField(max_length=80, blank=True, default="")
    categoria_sugerida = models.CharField(max_length=80, blank=True, default="")
    subcategoria_sugerida = models.CharField(max_length=80, blank=True, default="")
    categoria_id_sugerida = models.IntegerField(null=True, blank=True)
    subcategoria_id_sugerida = models.IntegerField(null=True, blank=True)
    situacao = models.CharField(max_length=24, default=NOVA)
    acao = models.CharField(max_length=20, default="criar")
    justificativa = models.CharField(max_length=240, blank=True, default="")
    revisao_feita = models.BooleanField(default=False)
    candidatas = models.JSONField(default=list, blank=True)
    despesas_parecidas = models.JSONField(default=list, blank=True)
    compra = models.ForeignKey(CompraCartao, null=True, blank=True, on_delete=models.SET_NULL, related_name="itens_importacao")
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_importacao_fatura_item"
        ordering = ["linha", "id"]


class MapeamentoFaturaCsv(LojaIsolationMixin, models.Model):
    """Padrão de colunas CSV salvo por instituição da loja."""

    instituicao_codigo = models.CharField(max_length=40)
    mapeamento = models.JSONField(default=dict, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_mapeamento_fatura_csv"
        constraints = [
            models.UniqueConstraint(fields=["loja_id", "instituicao_codigo"], name="financeiro_mapeamento_csv_instituicao"),
        ]


class AuditoriaCompra(LojaIsolationMixin, models.Model):
    compra = models.ForeignKey(CompraCartao, null=True, blank=True, on_delete=models.SET_NULL, related_name="auditorias")
    compra_descricao = models.CharField(max_length=200, blank=True, default="")
    acao = models.CharField(max_length=40)
    antes = models.JSONField(default=dict, blank=True)
    depois = models.JSONField(default=dict, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_auditoria_compra"
        ordering = ["-criado_em", "-id"]


class AuditoriaCartao(LojaIsolationMixin, models.Model):
    cartao = models.ForeignKey(Cartao, null=True, blank=True, on_delete=models.SET_NULL, related_name="auditorias")
    cartao_nome = models.CharField(max_length=120)
    acao = models.CharField(max_length=40)
    antes = models.JSONField(default=dict, blank=True)
    depois = models.JSONField(default=dict, blank=True)
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_auditoria_cartao"
        ordering = ["-criado_em", "-id"]


class PermissaoUsuario(LojaIsolationMixin, models.Model):
    """Quem não é dono entra com um perfil desta loja. A loja continua sendo a mesma."""

    PERFIS = (
        ("proprietario", "Proprietário"),
        ("administrador", "Administrador"),
        ("gestor", "Gestor financeiro"),
        ("operador", "Operador"),
        ("consulta", "Somente consulta"),
        ("personalizado", "Personalizado"),
    )

    user_id = models.IntegerField()
    perfil = models.CharField(max_length=20, blank=True, default="")
    ativo = models.BooleanField(default=True)
    celular = models.CharField(max_length=20, blank=True, default="")
    ver_painel = models.BooleanField(default=False)
    ver_lancamentos = models.BooleanField(default=False)
    lancar = models.BooleanField(default=False)
    ver_relatorios = models.BooleanField(default=False)
    configurar = models.BooleanField(default=False)
    ver_dashboard = models.BooleanField(default=False)
    ver_saldos = models.BooleanField(default=False)
    cadastrar_receitas = models.BooleanField(default=False)
    cadastrar_despesas = models.BooleanField(default=False)
    editar_lancamentos = models.BooleanField(default=False)
    transferir = models.BooleanField(default=False)
    confirmar_pagamentos = models.BooleanField(default=False)
    confirmar_recebimentos = models.BooleanField(default=False)
    baixas_parciais = models.BooleanField(default=False)
    cancelar = models.BooleanField(default=False)
    estornar = models.BooleanField(default=False)
    gerenciar_series = models.BooleanField(default=False)
    gerenciar_contas = models.BooleanField(default=False)
    gerenciar_categorias = models.BooleanField(default=False)
    ver_calendario = models.BooleanField(default=False)
    ver_comprovantes = models.BooleanField(default=False)
    anexar_comprovantes = models.BooleanField(default=False)
    gerenciar_usuarios = models.BooleanField(default=False)
    acessar_configuracoes = models.BooleanField(default=False)
    gerenciar_adequacao = models.BooleanField(default=False)
    cartoes = models.BooleanField(default=False)
    investimentos = models.BooleanField(default=False)
    relatorios = models.BooleanField(default=False)
    ver_cartoes = models.BooleanField(default=False)
    ver_limites = models.BooleanField(default=False)
    gerenciar_cartoes = models.BooleanField(default=False)
    registrar_compras = models.BooleanField(default=False)
    editar_compras = models.BooleanField(default=False)
    ver_faturas = models.BooleanField(default=False)
    fechar_faturas = models.BooleanField(default=False)
    pagar_faturas = models.BooleanField(default=False)
    estornar_cartoes = models.BooleanField(default=False)
    ver_historico_cartoes = models.BooleanField(default=False)
    ver_proprios = models.BooleanField(default=True)
    ver_outros = models.BooleanField(default=False)
    ver_compartilhados = models.BooleanField(default=False)
    ver_global = models.BooleanField(default=False)
    editar_outros = models.BooleanField(default=False)
    ver_contas_outros = models.BooleanField(default=False)
    ver_cartoes_outros = models.BooleanField(default=False)
    transferir_responsaveis = models.BooleanField(default=False)
    importar_faturas = models.BooleanField(default=False)
    ver_consolidado = models.BooleanField(default=False)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_permissao"
        constraints = [
            models.UniqueConstraint(fields=["loja_id", "user_id"], name="financeiro_permissao_usuario"),
        ]


class MemoriaClassificacao(LojaIsolationMixin, models.Model):
    """Preferência de categoria da loja. Não sai para outra loja."""

    chave = models.CharField(max_length=120)
    tipo = models.CharField(max_length=20)
    categoria = models.ForeignKey(Categoria, on_delete=models.CASCADE, related_name="memorias")
    subcategoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.CASCADE, related_name="memorias_detalhe",
    )
    responsavel_usuario_id = models.IntegerField(null=True, blank=True)
    usos = models.PositiveIntegerField(default=1)
    atualizado_em = models.DateTimeField(auto_now=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_memoria_classificacao"
        constraints = [
            models.UniqueConstraint(
                fields=["loja_id", "chave", "tipo", "responsavel_usuario_id"],
                name="financeiro_memoria_classificacao_unica",
            ),
        ]


class UsoIaFinanceiro(LojaIsolationMixin, models.Model):
    """Contagem de uso da IA. Não guarda o comprovante, o áudio nem o texto lido."""

    COMPROVANTE = "comprovante"
    VOZ = "voz"
    INTERPRETACAO = "interpretacao"
    FATURA = "fatura"
    TIPOS = (
        (COMPROVANTE, "Comprovante"),
        (VOZ, "Voz"),
        (INTERPRETACAO, "Interpretação"),
        (FATURA, "Fatura"),
    )

    tipo = models.CharField(max_length=20, choices=TIPOS)
    modelo = models.CharField(max_length=80, blank=True, default="")
    sucesso = models.BooleanField(default=False)
    tokens_entrada = models.PositiveIntegerField(default=0)
    tokens_saida = models.PositiveIntegerField(default=0)
    segundos_audio = models.PositiveIntegerField(default=0)
    custo_estimado = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    falha = models.CharField(max_length=40, blank=True, default="")
    usuario_id = models.IntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    objects = LojaIsolationManager()

    class Meta:
        db_table = "financeiro_uso_ia"
        ordering = ["-criado_em", "-id"]
