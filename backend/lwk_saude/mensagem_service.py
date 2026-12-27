"""Mensagens do LWK Saúde (WhatsApp e e-mail) num padrão só.

Cada tipo de aviso vira uma `Mensagem` (título, campos, orientação, localização, conta, rodapé).
A mesma mensagem é desenhada em texto com *negrito* do WhatsApp e em HTML para o e-mail.
Nada fixo no código: nome, valores, endereço, horários e conta vêm dos dados.
"""
from dataclasses import dataclass, field
from html import escape

from django.utils import timezone
from django.utils.dateparse import parse_datetime

COR_SAUDE = "#0F766E"
# Grupo do aviso -> cor de destaque no e-mail.
CORES_GRUPO = {"saude": "#B91C1C", "tecnico": "#B45309", "localizacao": "#0369A1", "informativo": "#15803D"}

GRUPO = {
    "queda": "saude",
    "queda_atrasada": "saude",
    "queda_historica": "saude",
    "queda_local": "saude",
    "fc_alta": "saude",
    "fc_baixa": "saude",
    "spo2_baixa": "saude",
    "pa_alta": "saude",
    "pa_baixa": "saude",
    "celular_sem_sinal": "tecnico",
    "relogio_sem_sinal": "tecnico",
    "sem_comunicacao": "tecnico",
    "sem_sinal": "tecnico",
    "sem_medicao": "tecnico",
    "bateria_celular": "tecnico",
    "bateria_relogio": "tecnico",
    "fora_area": "localizacao",
    "parou_fora": "localizacao",
    "trajeto_fora": "localizacao",
    "voltou_area": "localizacao",
    "sem_localizacao": "tecnico",
    "localizacao_ok": "informativo",
    "comunicacao_ok": "informativo",
    "medicao_ok": "informativo",
    "bateria_ok": "informativo",
    "relatorio": "informativo",
    "teste": "informativo",
}

EMERGENCIA = "Em caso de emergência, ligue *192 (SAMU)*."
RODAPE_SAUDE = "Mensagem automática do LWK Saúde. Este serviço não substitui atendimento médico ou de emergência."
RODAPE = "Mensagem automática do LWK Saúde."
RODAPE_SEM_DADOS = "Mensagem automática do LWK Saúde. A ausência de dados não significa ausência de alterações de saúde."


@dataclass
class Mensagem:
    tipo: str
    icone: str
    titulo: str
    intro: str
    campos: list[tuple[str, str]] = field(default_factory=list)
    # Listas com título (ex.: "Possíveis causas").
    listas: list[tuple[str, list[str]]] = field(default_factory=list)
    # Campos que vêm depois das listas (ex.: "Situação do relógio").
    campos_depois: list[tuple[str, str]] = field(default_factory=list)
    endereco: str = ""
    mapa: str = ""
    # "Localização aproximada" ou "Última localização conhecida" (posição antiga não passa por atual).
    rotulo_local: str = "Localização aproximada"
    campos_local: list[tuple[str, str]] = field(default_factory=list)
    saudacao: str = ""
    aviso_teste: str = ""
    # (rótulo, texto): "Orientação" ou "Atenção".
    orientacao: tuple[str, str] | None = None
    nota: str = ""
    emergencia: bool = False
    conta: str = ""
    rodape: str = RODAPE

    @property
    def grupo(self) -> str:
        return GRUPO.get(self.tipo, "tecnico")


# --- Formatação ----------------------------------------------------------------------------

def _instante(valor):
    if isinstance(valor, str):
        valor = parse_datetime(valor)
    return timezone.localtime(valor) if valor else None


def data(valor) -> str:
    v = _instante(valor)
    return v.strftime("%d/%m/%Y") if v else "—"


def hora(valor) -> str:
    v = _instante(valor)
    return v.strftime("%H:%M") if v else "—"


def data_hora(valor) -> str:
    v = _instante(valor)
    return v.strftime("%d/%m/%Y às %H:%M") if v else "—"


def hora_seg(valor) -> str:
    v = _instante(valor)
    return v.strftime("%H:%M:%S") if v else "—"


def data_hora_seg(valor) -> str:
    v = _instante(valor)
    return v.strftime("%d/%m/%Y às %H:%M:%S") if v else "—"


def duracao_seg(inicio, fim) -> str:
    """Atraso com segundos quando curto: '45 s', '3 min 25 s', '1 h 20 min'."""
    a, b = _instante(inicio), _instante(fim)
    if not a or not b:
        return "—"
    s = max(0, int((b - a).total_seconds()))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        minutos, seg = divmod(s, 60)
        return f"{minutos} min {seg} s" if seg else f"{minutos} min"
    return duracao(a, b)


AVISO_DESLOCAMENTO = "a localização foi obtida depois da ocorrência; a pessoa pode ter se deslocado e este não é necessariamente o local da queda"
AVISO_ANTERIOR = "a localização foi registrada antes da ocorrência; a pessoa pode ter se deslocado e este não é necessariamente o local da queda"
SEM_LOCALIZACAO = "não disponível para esta ocorrência"
SEM_LOCALIZACAO_AINDA = "ainda não disponível; se o relógio obtiver a posição, ela será enviada em uma mensagem separada"


def diferenca_local(ocorrencia, posicao) -> str:
    """Tempo entre a ocorrência e a captura da localização: 'X depois da ocorrência' / 'X antes da ocorrência'."""
    a, b = _instante(ocorrencia), _instante(posicao)
    if not a or not b:
        return "—"
    s = (b - a).total_seconds()
    if abs(s) < 1:
        return "no momento da ocorrência"
    return f"{duracao_seg(a, b)} depois da ocorrência" if s > 0 else f"{duracao_seg(b, a)} antes da ocorrência"


def duracao(inicio, fim=None) -> str:
    """'45 min', '1 h 20 min', '2 dias e 3 h'."""
    a, b = _instante(inicio), _instante(fim) if fim else timezone.localtime()
    if not a or not b:
        return "—"
    minutos = max(0, int((b - a).total_seconds() // 60))
    if minutos < 60:
        return f"{minutos} min"
    horas, resto = divmod(minutos, 60)
    if horas < 24:
        return f"{horas} h {resto} min" if resto else f"{horas} h"
    dias, horas = divmod(horas, 24)
    return f"{dias} {'dia' if dias == 1 else 'dias'}" + (f" e {horas} h" if horas else "")


def _num(v) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v or "")
    return str(int(f)) if f == int(f) else f"{f:.1f}".replace(".", ",")


# --- Atraso (padrão único para WhatsApp e e-mail) -------------------------------------------

# A partir disso a mensagem mostra horário original, recebimento, atraso e motivo (só informa;
# a validade de cada ocorrência continua nas regras de alerta_service / entrega_service).
ATRASO_INFORMAR_S = 120
TIPOS_COM_ATRASO = ("queda", "fc_alta", "fc_baixa", "spo2_baixa", "pa_alta", "pa_baixa", "fora_area", "parou_fora")
SEM_MOTIVO = "não identificado"


def _informar_atraso(m: "Mensagem", tipo: str, medido_em, x: dict) -> None:
    recebido = _instante(x.get("recebido_em"))
    inicio = _instante(medido_em)
    if not recebido or not inicio:
        return
    motivo = x.get("motivo_atraso") or SEM_MOTIVO
    if tipo in ("queda_atrasada", "queda_historica"):
        # Já trazem horário e atraso nos campos: completa com segundos e motivo.
        m.campos = [c for c in m.campos if c[0] not in ("Horário da ocorrência", "Recebido pelo sistema", "Atraso")] + [
            ("Horário da ocorrência", data_hora_seg(inicio)),
            ("Recebido pelo servidor", data_hora_seg(recebido)),
            ("Atraso", duracao_seg(inicio, recebido)),
            ("Motivo do atraso", motivo),
        ]
        return
    if tipo not in TIPOS_COM_ATRASO or (recebido - inicio).total_seconds() < ATRASO_INFORMAR_S:
        return
    rotulo = {"queda": "Horário da ocorrência", "fora_area": "Horário da detecção"}.get(tipo, "Horário da medição")
    titulo = {"queda": "Alerta recebido", "fora_area": "Posição recebida"}.get(tipo, "Medição recebida")
    bloco = (
        f"⚠️ *{titulo} com atraso.*\n"
        f"*{rotulo}:* {data_hora_seg(inicio)}\n"
        f"*Recebido pelo servidor:* {data_hora_seg(recebido)}\n"
        f"*Atraso:* {duracao_seg(inicio, recebido)}\n"
        f"*Motivo:* {motivo}"
    )
    m.nota = f"{bloco}\n\n{m.nota}" if m.nota else bloco


# --- Montagem por tipo ---------------------------------------------------------------------

def construir(pessoa, tipo: str, valor: str = "", medido_em=None, conta: str = "", mapa: str = "", endereco: str = "", extra=None) -> Mensagem:
    """Monta a mensagem do tipo de aviso. `extra` traz o que não cabe em `valor` (limites, área, aparelho...)."""
    x = extra or {}
    nome = pessoa.nome
    pessoa_campo = ("Pessoa", nome)
    medicao = ("Data e horário da medição", data_hora(medido_em))
    m = None

    if tipo == "queda_atrasada":
        m = Mensagem(
            tipo, "🚨", "Possível queda recebida com atraso", "O sistema recebeu um registro de possível queda ocorrido anteriormente.",
            [
                pessoa_campo,
                ("Horário da ocorrência", data_hora(medido_em)),
                ("Recebido pelo sistema", data_hora(x.get("recebido_em"))),
                ("Atraso", duracao(medido_em, x.get("recebido_em"))),
            ],
            nota="⚠️ Esta ocorrência foi recebida com atraso e pode não representar a situação atual da pessoa monitorada.\n\n"
            "Entre em contato com a pessoa para verificar sua situação.",
            emergencia=True, rodape=RODAPE_SAUDE,
        )
    elif tipo == "queda_historica":
        m = Mensagem(
            tipo, "🗂️", "Possível queda antiga registrada",
            "O sistema recebeu um registro antigo de possível queda. Ficou só no histórico: não representa a situação atual.",
            [
                pessoa_campo,
                ("Horário da ocorrência", data_hora(medido_em)),
                ("Recebido pelo sistema", data_hora(x.get("recebido_em"))),
                ("Atraso", duracao(medido_em, x.get("recebido_em"))),
            ],
            rodape=RODAPE_SAUDE,
        )
    elif tipo == "queda_local":
        m = Mensagem(
            tipo, "📍", "Localização da possível queda", "Localização obtida depois do alerta de possível queda.",
            [pessoa_campo, ("Horário da ocorrência", data_hora_seg(medido_em))],
        )
    elif tipo == "queda":
        m = Mensagem(
            tipo, "🚨", "Possível queda", "O relógio identificou uma possível queda da pessoa monitorada.",
            [pessoa_campo, ("Data", data(medido_em)), ("Horário", hora(medido_em))],
            orientacao=("Atenção", "tente entrar em contato imediatamente com a pessoa monitorada para verificar sua situação."),
            emergencia=True, rodape=RODAPE_SAUDE,
        )
    elif tipo in ("fc_alta", "fc_baixa"):
        alta = tipo == "fc_alta"
        m = Mensagem(
            tipo, "❤️", f"Frequência cardíaca {'alta' if alta else 'baixa'}",
            f"Foi registrada uma frequência cardíaca {'acima' if alta else 'abaixo'} do limite configurado.",
            [
                pessoa_campo,
                ("Frequência cardíaca", valor or "—"),
                (f"Limite {'máximo' if alta else 'mínimo'} configurado", f"{pessoa.fc_maxima if alta else pessoa.fc_minima} bpm"),
                medicao,
            ],
            orientacao=("Orientação", "entre em contato com a pessoa monitorada para verificar como ela está se sentindo."),
            emergencia=True, rodape=RODAPE_SAUDE,
        )
    elif tipo == "spo2_baixa":
        m = Mensagem(
            tipo, "🫁", "Oxigenação abaixo do limite", "Foi registrada uma medição de oxigenação abaixo do limite configurado.",
            [pessoa_campo, ("Oxigenação (SpO2)", valor or "—"), ("Limite mínimo configurado", f"{pessoa.spo2_minima}%"), medicao],
            orientacao=(
                "Orientação",
                "entre em contato com a pessoa monitorada, verifique como ela está se sentindo e procure orientação médica, se necessário.",
            ),
            emergencia=True, rodape=RODAPE_SAUDE,
        )
    elif tipo in ("pa_alta", "pa_baixa"):
        campos = [pessoa_campo, ("Pressão arterial", valor or "—")]
        if x.get("limite"):
            campos.append(("Limite ultrapassado", x["limite"]))
        campos.append(medicao)
        if x.get("origem"):
            campos.append(("Origem", x["origem"]))
        m = Mensagem(
            tipo, "🩺", f"Pressão arterial {'alta' if tipo == 'pa_alta' else 'baixa'}",
            "Foi registrada uma pressão arterial fora dos limites configurados.", campos,
            orientacao=(
                "Orientação",
                "entre em contato com a pessoa monitorada para verificar como ela está se sentindo e procure orientação médica, se necessário.",
            ),
            emergencia=True, rodape=RODAPE_SAUDE,
        )
    elif tipo == "celular_sem_sinal":
        m = Mensagem(
            tipo, "📱", "Celular sem comunicação", "O celular da pessoa monitorada deixou de enviar dados ao sistema.",
            [pessoa_campo, ("Última comunicação", data_hora(medido_em)), ("Tempo sem comunicação", duracao(medido_em))],
            listas=[("Possíveis causas", [
                "Celular desligado ou sem bateria.",
                "Falta de conexão com a internet.",
                "Aplicativo com execução interrompida.",
            ])],
            campos_depois=[("Situação do relógio", x["outro"])] if x.get("outro") else [],
            orientacao=("Orientação", "verifique o celular e a conexão com a internet."),
        )
    elif tipo == "relogio_sem_sinal":
        campos = [pessoa_campo, ("Última comunicação", data_hora(medido_em)), ("Tempo sem comunicação", duracao(medido_em))]
        if x.get("bateria"):
            campos.append(("Última bateria registrada", x["bateria"]))
        m = Mensagem(
            tipo, "⌚", "Relógio sem comunicação", "O relógio da pessoa monitorada deixou de se comunicar com o sistema.", campos,
            campos_depois=[("Situação do celular", x["outro"])] if x.get("outro") else [],
            orientacao=(
                "Orientação",
                "verifique se o relógio está ligado, carregado e conectado à internet ou ao celular, conforme o modo de comunicação utilizado.",
            ),
        )
    elif tipo in ("sem_comunicacao", "sem_sinal"):
        m = Mensagem(
            tipo, "📡", "Monitoramento sem comunicação",
            "O celular e o relógio da pessoa monitorada estão sem comunicação com o sistema."
            if x.get("celular_em") and x.get("relogio_em")
            else "Os dispositivos da pessoa monitorada estão sem comunicação com o sistema.",
            [pessoa_campo]
            + ([("Última comunicação do celular", data_hora(x["celular_em"]))] if x.get("celular_em") else [])
            + ([("Última comunicação do relógio", data_hora(x["relogio_em"]))] if x.get("relogio_em") else [])
            + ([] if x else [("Última comunicação", data_hora(medido_em))]),
            nota="*Atenção:* o sistema não está recebendo novas informações dos dispositivos neste momento.",
            orientacao=("Orientação", "entre em contato com a pessoa monitorada e verifique a situação dos equipamentos."),
            rodape=RODAPE_SEM_DADOS,
        )
    elif tipo == "sem_medicao":
        if x.get("app_relogio"):
            m = Mensagem(
                tipo, "⌚", "Relógio sem medir a frequência",
                "O app do relógio parou de enviar a frequência cardíaca. O relógio continua se comunicando.",
                [
                    pessoa_campo,
                    ("Última frequência do app do relógio", data_hora(medido_em)),
                    ("Tempo sem essa medição", duracao(medido_em)),
                ],
                listas=[("Possíveis causas", [
                    "Sensor de frequência parado.",
                    "Permissão do sensor retirada no relógio.",
                    "Medição interrompida.",
                ])],
                nota="A frequência que chega pelo celular não substitui a medição do app do relógio.",
                orientacao=("Orientação", "abra o app LWK Saúde no relógio e confira se a medição de frequência está liberada."),
            )
        else:
            m = Mensagem(
                tipo, "⌚", "Relógio sem medições", "O sistema não está recebendo novas medições de frequência cardíaca do relógio.",
                [pessoa_campo, ("Última medição", data_hora(medido_em)), ("Tempo sem novas medições", duracao(medido_em))],
                listas=[("Possíveis causas", [
                    "Relógio fora do pulso.",
                    "Bateria descarregada.",
                    "Medição interrompida.",
                    "Falha de comunicação.",
                ])],
                orientacao=("Orientação", "verifique se a pessoa está utilizando o relógio e se o equipamento está funcionando corretamente."),
            )
    elif tipo in ("bateria_relogio", "bateria_celular"):
        aparelho = "relógio" if tipo == "bateria_relogio" else "celular"
        nivel = x.get("nivel_bateria") or "baixa"
        titulos = {
            "baixa": (f"Bateria baixa do {aparelho}", "O dispositivo da pessoa monitorada está com bateria baixa.",
                      "coloque o dispositivo para carregar assim que possível, evitando a interrupção do monitoramento."),
            "critica": (f"Bateria crítica do {aparelho}", "A bateria do dispositivo da pessoa monitorada está crítica.",
                        "coloque o dispositivo para carregar agora: o monitoramento pode ser interrompido em breve."),
            "desligamento": (f"Risco de desligamento do {aparelho}", "O dispositivo da pessoa monitorada pode desligar a qualquer momento.",
                             "coloque o dispositivo para carregar imediatamente. Se ele desligar, o monitoramento fica interrompido até ser ligado de novo."),
        }
        titulo, intro, orientacao = titulos.get(nivel, titulos["baixa"])
        limite = x.get("limite_bateria") or pessoa.bateria_minima
        m = Mensagem(
            tipo, "🔋", titulo, intro,
            [pessoa_campo]
            + ([("Dispositivo", x["dispositivo"])] if x.get("dispositivo") else [])
            + [("Bateria", valor or "—"), ("Nível do aviso", f"{limite}% ou menos"), ("Data e horário da leitura", data_hora(medido_em))],
            orientacao=("Orientação", orientacao),
        )
    elif tipo == "fora_area":
        campos = [pessoa_campo]
        if x.get("area"):
            campos.append(("Área segura", x["area"]))
        campos.append(("Horário da detecção", data_hora_seg(medido_em)))
        if x.get("distancia"):
            campos.append(("Distância do centro da área", x["distancia"]))
        if x.get("limite"):
            campos.append(("Limite configurado", x["limite"]))
        campos_depois = []
        if x.get("reforco_ate"):
            campos_depois.append(("Acompanhamento reforçado", f"ativado até {hora(x['reforco_ate'])}"))
        m = Mensagem(
            tipo, "📍", "Saída da área segura",
            "A pessoa monitorada foi identificada fora da área segura cadastrada."
            + (" Aviso desta área, mesmo com a pessoa em outra área segura." if x.get("individual") else ""),
            campos, campos_depois=campos_depois,
            orientacao=("Orientação", "verifique se o deslocamento da pessoa monitorada era esperado."),
        )
        if x.get("atrasada"):
            nota = "Esta posição chegou atrasada. O horário da detecção é o da saída, não o horário de agora."
            if x.get("ja_voltou"):
                nota += " Uma posição mais recente já indicou retorno à área segura."
            m.nota = nota
    elif tipo == "parou_fora":
        m = Mensagem(
            tipo, "📍", "Parada fora da área segura",
            "A pessoa monitorada saiu da área segura e permaneceu parada em outro endereço.",
            [
                pessoa_campo,
                ("Área de referência", x.get("area") or valor or "—"),
                ("Distância da área", x.get("distancia") or "—"),
                ("Permaneceu parada", f"cerca de {x.get('parado_min') or '—'} min"),
                ("Horário da posição", data_hora_seg(medido_em)),
            ],
            orientacao=("Orientação", "confira no mapa se esse endereço era esperado."),
        )
    elif tipo == "trajeto_fora":
        m = Mensagem(
            tipo, "📍", "Ainda fora da área segura",
            "A pessoa monitorada continua fora da área segura. Esta é a posição mais recente do trajeto.",
            [
                pessoa_campo,
                ("Área de referência", x.get("area") or valor or "—"),
                ("Distância da área", x.get("distancia") or "—"),
                ("Horário da posição", data_hora_seg(medido_em)),
            ],
            orientacao=("Orientação", "confira no mapa se esse deslocamento era esperado."),
        )
    elif tipo == "voltou_area":
        m = Mensagem(
            tipo, "🏠", "Retorno à área segura",
            "A localização registrada indica que a pessoa monitorada retornou à área segura configurada.",
            [pessoa_campo, ("Área segura", x.get("area") or valor or "—"), ("Horário da detecção", data_hora_seg(medido_em))],
        )
    elif tipo == "sem_localizacao":
        causas = x.get("causas") or []
        m = Mensagem(
            tipo, "📡", "Localização indisponível",
            "O relógio continua comunicando, mas não enviou a localização dentro do prazo configurado.",
            [pessoa_campo, ("Última localização recebida", data_hora_seg(x.get("desde"))),
             ("Prazo configurado", f"{x.get('prazo_min')} min ({x.get('modo', '')})"),
             ("Última comunicação do relógio", data_hora_seg(x.get("ultimo_contato")))],
            listas=[("Causa informada pelo relógio", causas)] if causas else [("Possíveis causas", [
                "Sem sinal de GPS (ambiente fechado).", "Permissão de localização desligada no relógio.",
                "Economia de energia ou restrição do sistema do relógio.",
            ])],
            nota="⚠️ A ausência de localização não confirma que a pessoa continua dentro da área segura.",
            orientacao=("Orientação", "verifique com a pessoa monitorada onde ela está."),
        )
    elif tipo == "localizacao_ok":
        m = Mensagem(
            tipo, "📡", "Localização restabelecida", "O relógio voltou a enviar a localização.",
            [pessoa_campo, ("Indisponível desde", data_hora_seg(x.get("desde"))), ("Nova localização", data_hora_seg(medido_em))],
        )
    elif tipo == "comunicacao_ok":
        aparelho = x.get("aparelho") or "dispositivo"
        campos = [pessoa_campo, ("Comunicação restabelecida em", data_hora(medido_em))]
        if x.get("desde"):
            campos.append(("Tempo total sem comunicação", duracao(x["desde"], medido_em)))
        m = Mensagem(
            tipo, "✅", "Comunicação restabelecida", f"O {aparelho} da pessoa monitorada voltou a se comunicar com o sistema.", campos,
            nota="O recebimento de informações do dispositivo foi restabelecido.",
        )
    elif tipo == "medicao_ok":
        m = Mensagem(
            tipo, "✅", "Medições restabelecidas",
            "O app do relógio voltou a enviar a frequência cardíaca." if x.get("app_relogio") else "O relógio voltou a enviar novas medições de frequência cardíaca.",
            [pessoa_campo, ("Última medição", valor or "—"), ("Data e horário", data_hora(medido_em))],
            nota="O recebimento de medições foi restabelecido.",
        )
    elif tipo == "bateria_ok":
        m = Mensagem(
            tipo, "🔋", "Bateria restabelecida", "A bateria do dispositivo voltou a ficar acima do limite configurado.",
            [pessoa_campo]
            + ([("Dispositivo", x["dispositivo"])] if x.get("dispositivo") else [])
            + [("Bateria atual", valor or "—"), ("Data e horário", data_hora(medido_em))],
        )
    elif tipo == "relatorio":
        m = Mensagem(
            tipo, "📊", "Relatório de acompanhamento", "O relatório de acompanhamento da pessoa monitorada está disponível.",
            [pessoa_campo, ("Tipo de relatório", x.get("tipo_relatorio") or "—"), ("Período", x.get("periodo") or "—")],
            nota="O relatório apresenta os indicadores registrados pelo sistema durante o período selecionado.\n\n"
            "📎 Consulte o relatório em PDF anexado a esta mensagem.",
            rodape="LWK Saúde — Acompanhamento e cuidado.\n\nEste relatório é informativo e não substitui avaliação médica.",
        )
    else:
        m = Mensagem(
            "teste", "🧪", "Teste de notificação",
            "Esta é uma mensagem de teste do sistema LWK Saúde.\n\nVocê está cadastrado como contato de alerta de:",
            [("Pessoa monitorada", nome), ("Data e horário do teste", data_hora(timezone.now()))],
            nota="Esta mensagem serve exclusivamente para verificar o funcionamento do canal de comunicação.\n\n"
            "*Não existe uma ocorrência de emergência associada a este teste.*",
        )

    _informar_atraso(m, tipo, medido_em, x)
    # Localização só onde é relevante: queda e área segura.
    if tipo in (
        "queda", "queda_atrasada", "queda_historica", "queda_local", "fora_area", "parou_fora", "trajeto_fora",
        "voltou_area", "sem_localizacao", "localizacao_ok", "relogio_sem_sinal", "sem_comunicacao", "teste",
    ):
        m.endereco, m.mapa = endereco or x.get("endereco", ""), mapa or x.get("mapa", "")
        if not (m.endereco or m.mapa) and tipo in ("queda", "queda_atrasada", "queda_historica"):
            # Sem posição: diz claramente (não deixa a família supor um local).
            if getattr(pessoa, "localizacao_ativa", True) is False:
                m.campos.append(("Localização", "desativada nas configurações desta pessoa"))
            elif tipo == "queda_historica":
                m.campos.append(("Localização", SEM_LOCALIZACAO))
            else:
                m.campos.append(("Localização", SEM_LOCALIZACAO_AINDA))
        if m.endereco or m.mapa:
            antiga = bool(x.get("posicao_antiga"))
            depois = bool(x.get("posicao_depois")) and not antiga
            m.rotulo_local = (
                "Última localização conhecida" if antiga
                else "Localização obtida depois da ocorrência" if depois
                else "Localização aproximada"
            )
            queda = tipo.startswith("queda")
            if x.get("posicao_em"):
                # Horário da ocorrência junto da localização (se a mensagem ainda não mostra com segundos).
                ja_mostra = any(r == "Horário da ocorrência" for r, _ in m.campos) or "Horário da ocorrência:" in (m.nota or "")
                if medido_em and queda and not ja_mostra:
                    m.campos_local.append(("Horário da ocorrência", data_hora_seg(medido_em)))
                m.campos_local.append(("Horário da captura da localização", data_hora_seg(x["posicao_em"])))
                if medido_em and queda:
                    m.campos_local.append(("Diferença", diferenca_local(medido_em, x["posicao_em"])))
                if depois and queda:
                    m.campos_local.append(("Atenção", AVISO_DESLOCAMENTO))
                elif antiga and queda:
                    m.campos_local.append(("Atenção", AVISO_ANTERIOR))
            if x.get("precisao_m") is not None:
                m.campos_local.append(("Precisão estimada", f"cerca de {int(round(float(x['precisao_m'])))} m"))
            elif tipo != "teste":
                m.campos_local.append(("Precisão estimada", "não informada pelo dispositivo"))
            if not m.endereco and x.get("latitude") is not None and x.get("longitude") is not None:
                # Endereço ainda não identificado: as coordenadas vão no texto (o alerta não espera o endereço).
                m.campos_local.append(("Coordenadas", f"{x['latitude']:.6f}, {x['longitude']:.6f}"))
            if x.get("aparelho_local"):
                m.campos_local.append(("Dispositivo da localização", x["aparelho_local"]))
    if tipo == "teste" and not m.mapa:
        m.campos.append(("Localização", "nenhuma posição recebida do relógio"))
    if x.get("contato"):
        m.saudacao = f"Olá, {x['contato']}!"
    if x.get("teste"):
        # Teste controlado (validação): ninguém pode confundir com uma ocorrência real.
        m.titulo = f"[TESTE] {m.titulo}"
        m.aviso_teste = "🧪 *Teste controlado do LWK Saúde: não existe ocorrência real.*"
    m.conta = conta
    return m


# --- WhatsApp --------------------------------------------------------------------------------

def _negrito_wa(texto: str) -> str:
    # O WhatsApp quebra o negrito se o valor tiver asterisco.
    return texto.replace("*", "")


def texto_whatsapp(m: Mensagem) -> str:
    linhas = [f"{m.icone} *LWK Saúde — {m.titulo}*", ""]
    if m.aviso_teste:
        linhas += [m.aviso_teste, ""]
    if m.saudacao:
        linhas += [m.saudacao, ""]
    linhas += [m.intro, ""]
    linhas += [f"*{rot}:* {_negrito_wa(str(val))}" for rot, val in m.campos]
    if m.endereco or m.mapa:
        linhas.append("")
        if m.endereco:
            linhas += [f"📍 *{m.rotulo_local}:*", m.endereco]
        else:
            linhas.append(f"📍 *{m.rotulo_local}:* endereço ainda não identificado")
        linhas += [f"*{rot}:* {_negrito_wa(str(val))}" for rot, val in m.campos_local]
        if m.mapa:
            linhas += ["", "*Visualizar no mapa:*", m.mapa]
    for titulo, itens in m.listas:
        linhas += ["", f"*{titulo}:*"] + [f"- {i}" for i in itens]
    if m.campos_depois:
        linhas.append("")
        linhas += [f"*{rot}:* {_negrito_wa(str(val))}" for rot, val in m.campos_depois]
    if m.nota:
        linhas += ["", m.nota]
    if m.orientacao:
        linhas += ["", f"*{m.orientacao[0]}:* {m.orientacao[1]}"]
    if m.emergencia:
        linhas += ["", EMERGENCIA]
    if m.conta:
        linhas += ["", f"*Conta:* {m.conta}"]
    linhas += ["", m.rodape]
    return "\n".join(linhas)


# --- E-mail (HTML) ---------------------------------------------------------------------------

def _e(texto) -> str:
    return escape("" if texto is None else str(texto), quote=True)


def _br(texto: str) -> str:
    return texto.replace("\n", "<br>")


def _md_html(texto: str) -> str:
    """*negrito* do WhatsApp -> <b> no e-mail (o resto escapado)."""
    partes = _e(texto).split("*")
    return "".join(f"<b>{p}</b>" if i % 2 else p for i, p in enumerate(partes))


def _linhas_html(campos) -> str:
    return "".join(
        f'<tr><td style="padding:6px 0;color:#6B7280;font-size:14px;width:44%;vertical-align:top">{_e(rot)}</td>'
        f'<td style="padding:6px 0;color:#111827;font-size:14px;font-weight:bold;vertical-align:top">{_e(val)}</td></tr>'
        for rot, val in campos
    )


def html_email(m: Mensagem) -> str:
    cor = CORES_GRUPO.get(m.grupo, COR_SAUDE)
    partes = []
    if m.aviso_teste:
        partes.append(
            '<p style="margin:0 0 16px;padding:10px 14px;background:#EEF2FF;border-radius:8px;font-size:14px;color:#3730A3">'
            f"{_md_html(m.aviso_teste)}</p>"
        )
    if m.saudacao:
        partes.append(f'<p style="margin:0 0 12px;font-size:15px;color:#1F2937">{_e(m.saudacao)}</p>')
    partes += [
        f'<p style="margin:0 0 16px;font-size:15px;color:#1F2937">{_br(_e(m.intro))}</p>',
        f'<table role="presentation" style="width:100%;border-collapse:collapse">{_linhas_html(m.campos)}</table>',
    ]
    if m.endereco or m.mapa:
        bloco = '<div style="margin:16px 0;padding:14px 16px;background:#F0F9FF;border-radius:10px;border:1px solid #BAE6FD">'
        texto_end = _e(m.endereco) if m.endereco else "endereço ainda não identificado"
        bloco += f'<p style="margin:0 0 8px;font-size:14px;color:#0C4A6E"><b>📍 {_e(m.rotulo_local)}</b><br>{texto_end}</p>'
        if m.campos_local:
            bloco += f'<table role="presentation" style="width:100%;border-collapse:collapse;margin-bottom:8px">{_linhas_html(m.campos_local)}</table>'
        if m.mapa:
            bloco += (
                f'<a href="{_e(m.mapa)}" style="display:inline-block;padding:10px 16px;background:{COR_SAUDE};color:#fff;'
                'text-decoration:none;border-radius:8px;font-size:14px;font-weight:bold">Visualizar no mapa</a>'
            )
        partes.append(bloco + "</div>")
    for titulo, itens in m.listas:
        lis = "".join(f'<li style="margin:2px 0">{_e(i)}</li>' for i in itens)
        partes.append(f'<p style="margin:16px 0 4px;font-size:14px;font-weight:bold;color:#111827">{_e(titulo)}</p>'
                      f'<ul style="margin:0;padding-left:20px;font-size:14px;color:#374151">{lis}</ul>')
    if m.campos_depois:
        partes.append(f'<table role="presentation" style="width:100%;border-collapse:collapse;margin-top:12px">{_linhas_html(m.campos_depois)}</table>')
    if m.nota:
        partes.append(f'<p style="margin:16px 0 0;font-size:14px;color:#374151">{_br(_md_html(m.nota))}</p>')
    if m.orientacao:
        partes.append(
            f'<div style="margin:16px 0 0;padding:12px 16px;background:#FFFBEB;border-left:4px solid {cor};border-radius:6px;'
            f'font-size:14px;color:#1F2937"><b>{_e(m.orientacao[0])}:</b> {_e(m.orientacao[1])}</div>'
        )
    if m.emergencia:
        partes.append('<p style="margin:16px 0 0;font-size:15px;color:#B91C1C">Em caso de emergência, ligue <b>192 (SAMU)</b>.</p>')
    conta = f'<b>Conta:</b> {_e(m.conta)}<br>' if m.conta else ""
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#F3F6F8;font-family:Arial,Helvetica,sans-serif">
<table role="presentation" style="width:100%;border-collapse:collapse;background:#F3F6F8"><tr><td style="padding:24px 12px">
<table role="presentation" style="max-width:600px;width:100%;margin:0 auto;border-collapse:collapse;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E2E8EC">
<tr><td style="background:{COR_SAUDE};padding:18px 24px;border-bottom:4px solid {cor}">
<p style="margin:0;color:#CCFBF1;font-size:13px;letter-spacing:.5px">LWK SAÚDE</p>
<p style="margin:4px 0 0;color:#fff;font-size:20px;font-weight:bold">{_e(m.icone)} {_e(m.titulo)}</p>
</td></tr>
<tr><td style="padding:20px 24px"><!--LWK_TOPO-->{"".join(partes)}<!--LWK_EXTRA--></td></tr>
<tr><td style="padding:14px 24px;background:#F9FAFB;border-top:1px solid #E2E8EC;font-size:12px;color:#6B7280">
{conta}{_br(_e(m.rodape))}<br><a href="https://lwksistemas.com.br" style="color:{COR_SAUDE}">lwksistemas.com.br</a>
</td></tr></table></td></tr></table></body></html>"""


def assunto(m: Mensagem, pessoa_nome: str) -> str:
    return f"LWK Saúde — {m.titulo}: {pessoa_nome}"
