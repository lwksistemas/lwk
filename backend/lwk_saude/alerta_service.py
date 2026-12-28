"""Alertas do LWK Saúde: verifica as medições novas e avisa os contatos por WhatsApp e e-mail.

Roda no worker a cada minuto (ensure_lwk_saude_alertas_schedule), só nas contas LWK Saúde.
- FC fora do limite e SpO2 abaixo do mínimo: olha só as medições que chegaram desde a última verificação.
- Sem comunicação: cada aparelho (celular, relógio) avisa uma vez; os dois parados viram um aviso só.
- Restabelecimento: comunicação, medições e bateria voltando avisam os contatos (tipos *_ok).
Texto e HTML das mensagens: mensagem_service.
O mesmo tipo de alerta da mesma pessoa repete no máximo uma vez a cada INTERVALO_REPETICAO.
"""
import logging
import time
from contextlib import contextmanager
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .entrega_service import CRITICOS as CRITICOS_TESTE
from .filas import liberando_conexoes
from .models import AlertaEnviado, DestinoAlerta, Dispositivo, Medicao, Ocorrencia, PessoaMonitorada
from .resumo_service import formatar_valor, pressao_fora

logger = logging.getLogger(__name__)

SEM_SINAL = timedelta(hours=1)

# --- Regras de queda (um lugar só; a janela pode ser trocada em settings.LWK_SAUDE_JANELA_QUEDA_HORAS) ---
# Menos que isso: alerta normal. Até a janela: alerta "recebida com atraso". Depois: só histórico.
ATRASO_QUEDA_AVISO = timedelta(minutes=15)
# Alertas em que a mensagem informa atraso e o motivo comprovado (mensagem_service._informar_atraso).
TIPOS_ATRASO_MOTIVO = frozenset({
    "queda", "queda_atrasada", "queda_historica", "fc_alta", "fc_baixa", "spo2_baixa", "pa_alta", "pa_baixa", "fora_area", "parou_fora", "trajeto_fora",
})


def janela_queda_atrasada() -> timedelta:
    from django.conf import settings

    return timedelta(hours=float(getattr(settings, "LWK_SAUDE_JANELA_QUEDA_HORAS", 24)))


# Agravamento antes dos 30 min: critérios por indicador AINDA NÃO DEFINIDOS (dependem de validação com
# profissionais de saúde). Enquanto vazio, vale só o intervalo de 30 min. Formato previsto:
#   {"fc_alta": {"bpm": None, "percentual": None}, "fc_baixa": {...}, "spo2_baixa": {"pontos": None},
#    "pa_alta": {"mmhg": None}, "pa_baixa": {"mmhg": None}}
CRITERIOS_AGRAVAMENTO: dict = {}


def _agravou(pessoa, tipo: str, valor: str, agora) -> bool:
    """Ponto de extensão: True libera um novo aviso antes dos 30 min.
    Sem critério validado por profissional de saúde, nunca libera (vale só a regra dos 30 min)."""
    return False
INTERVALO_REPETICAO = timedelta(minutes=30)
# Só medições feitas na última hora geram alerta.
JANELA_ALERTA = timedelta(hours=1)
def montar_mensagem(
    pessoa: PessoaMonitorada, tipo: str, valor: str = "", medido_em=None, conta: str = "", mapa: str = "", endereco: str = "", extra=None,
) -> str:
    """Texto do WhatsApp (padrão LWK Saúde)."""
    from .mensagem_service import construir, texto_whatsapp

    return texto_whatsapp(construir(pessoa, tipo, valor, medido_em, conta, mapa, endereco, extra))


def _config_whatsapp(loja):
    """Config do WhatsApp da conta, se a tabela existir e estiver ativa."""
    try:
        from whatsapp.models import WhatsAppConfig

        return WhatsAppConfig.objects.filter(loja_id=loja.id).first()
    except Exception:
        return None


def _enviar_whatsapp(config, telefone: str, mensagem: str, *, teste: bool = False) -> tuple[bool, str]:
    if config is None:
        return False, "WhatsApp não conectado. Conecte em Configurações → WhatsApp."
    try:
        from .interativa_service import enviar_whatsapp_saude

        # Envio direto à Evolution (sem a fila do app WhatsApp): o "ok" passa a ser a resposta do provedor.
        return enviar_whatsapp_saude(config, telefone, mensagem, teste=teste)
    except Exception as exc:
        logger.exception("LWK Saúde: WhatsApp falhou: %s", exc)
        return False, "Falha ao enviar pelo WhatsApp."


def _enviar_email(email: str, assunto: str, mensagem: str, html: str | None = None) -> tuple[bool, str]:
    try:
        from core.email_delivery import send_system_mail
        from core.email_sync_context import email_sync_only

        # Envio direto ao provedor (sem a fila de e-mails): o "ok" passa a ser a resposta do provedor.
        marca = email_sync_only.set(True)
        try:
            # Texto do WhatsApp sem os asteriscos como alternativa ao HTML.
            send_system_mail(assunto, mensagem.replace("*", ""), [email], html_message=html, fail_silently=False)
        finally:
            email_sync_only.reset(marca)
        return True, ""
    except Exception as exc:
        import requests

        logger.warning("LWK Saúde: e-mail para %s falhou: %s", email, exc)
        if isinstance(exc, requests.exceptions.ReadTimeout):
            # O provedor pode ter aceitado: não reenviar sozinho (entrega_service.RESULTADO_INCERTO).
            return False, "Tempo esgotado aguardando o provedor de e-mail: resultado incerto."
        return False, "Falha ao enviar o e-mail."


def entregar(loja, destinos, mensagem: str, assunto: str, html: str | None = None, *, teste: bool = False) -> list[dict]:
    """Manda a mensagem para cada destino, em ordem. Devolve o resultado de cada envio.
    WhatsApp de todos primeiro (chega na hora); o e-mail é mais lento e vai depois."""
    ativos = [d for d in destinos if d.contato.ativo]
    config = None
    envios = []
    for destino in ativos:
        contato = destino.contato
        if destino.por_whatsapp and contato.whatsapp:
            if config is None:
                config = _config_whatsapp(loja) or False
            ok, erro = _enviar_whatsapp(config or None, contato.whatsapp, mensagem, teste=teste)
            envios.append({"contato": contato.nome, "canal": "whatsapp", "ok": ok, "erro": erro})
    for destino in ativos:
        contato = destino.contato
        if destino.por_email and contato.email:
            ok, erro = _enviar_email(contato.email, assunto, mensagem, html)
            envios.append({"contato": contato.nome, "canal": "email", "ok": ok, "erro": erro})
    return envios


def _recente(pessoa, tipo, agora) -> bool:
    return AlertaEnviado.objects.filter(pessoa=pessoa, tipo=tipo, criado_em__gte=agora - INTERVALO_REPETICAO).exists()


CAMPOS_LIMITE = (
    "fc_maxima", "fc_minima", "spo2_minima", "pa_sistolica_max", "pa_sistolica_min",
    "pa_diastolica_max", "pa_diastolica_min", "bateria_minima", "sem_medicao_horas",
)
CAMPOS_LOCAL = ("mapa", "endereco", "latitude", "longitude", "posicao_em", "precisao_m", "aparelho_local", "posicao_antiga", "posicao_depois")


def _json(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


def _contexto(pessoa, extra: dict, ocorrencia) -> dict:
    """Foto do momento: limites vigentes, aparelho de origem e localização. Não muda depois."""
    origem = extra.get("dispositivo_origem") or extra.get("dispositivo") or ""
    if not origem and ocorrencia is not None and ocorrencia.dados.get("dispositivo_id"):
        d = Dispositivo.objects.filter(id=ocorrencia.dados["dispositivo_id"]).first()
        if d is not None:
            origem = d.relogio_nome or d.nome or d.modelo or ""
    return {
        "limites": {c: getattr(pessoa, c, None) for c in CAMPOS_LIMITE},
        "dispositivo": origem,
        "localizacao": {c: _json(extra[c]) for c in CAMPOS_LOCAL if extra.get(c) not in (None, "")},
        "dispositivo_ids": list(extra.get("dispositivo_ids") or []),
        "teste": bool(extra.get("teste")),
        # Evento simulado pelo relógio (versão de depuração): separado dos reais nas medições de tempo.
        **({"simulado": True} if extra.get("simulado") else {}),
        **({"modo_teste": True} if extra.get("modo_teste") else {}),
        # Por que ficou (ou não) retido no modo de teste: grave_prevista, grave_nao_prevista, leve, informativo...
        **({"modo_teste_classe": str(extra["modo_teste_classe"])[:40]} if extra.get("modo_teste_classe") else {}),
        **({"tempos_aparelho": extra["tempos_aparelho"]} if isinstance(extra.get("tempos_aparelho"), dict) else {}),
        # Diagnóstico de comunicação informado pelo relógio (rota usada, rede no instante do evento) e motivo comprovado.
        **({"rede": {k: str(extra[k])[:40] for k in ("rede_no_evento", "rota_envio") if extra.get(k)}}
           if any(extra.get(k) for k in ("rede_no_evento", "rota_envio")) else {}),
        **({"motivo_atraso": extra["motivo_atraso"]} if extra.get("motivo_atraso") else {}),
        **({"medicao_id": extra["medicao_id"]} if extra.get("medicao_id") else {}),
        **({"medicao_chave": extra["medicao_chave"]} if extra.get("medicao_chave") else {}),
        **({"valor_min": extra["valor_min"]} if extra.get("valor_min") is not None else {}),
        **({"valor_max": extra["valor_max"]} if extra.get("valor_max") is not None else {}),
        **({"qualidade": extra["qualidade"]} if extra.get("qualidade") else {}),
        # Saída percebida só quando a posição chegou atrasada: o envio não pode ser cancelado
        # só porque a pessoa já voltou para a área.
        **({"atrasada": True} if extra.get("atrasada") else {}),
        **({"ja_voltou": True} if extra.get("ja_voltou") else {}),
        # Só o comando lwk_saude_teste_capacidade grava isto: provedor simulado, nada sai para fora.
        **({"simulacao": extra["simulacao"]} if isinstance(extra.get("simulacao"), dict) else {}),
    }


def disparar(
    loja, pessoa, tipo, valor="", medido_em=None, destinos=None, recebido_em=None, extra=None,
    ocorrencia=None, enviado_aparelho_em=None, enviar=True,
) -> AlertaEnviado:
    """Registra o alerta e cria uma tarefa por contato e canal (entrega_service), enviadas na hora.
    enviar=False: só histórico (ex.: queda antiga demais)."""
    from .entrega_service import criar_envios, despachar
    from .mensagem_service import construir, html_email, texto_whatsapp

    extra = dict(extra or {})
    filtro_bateria = extra.pop("filtro_bateria", None)
    if destinos is None:
        destinos = list(DestinoAlerta.objects.filter(pessoa=pessoa).select_related("contato"))
    # Alerta real (não simulado nem teste de contato): vale para a lista completa, venha ela pronta
    # (rodada de 1 min) ou buscada aqui. Antes isso só valia quando destinos=None (a rodada nunca passava).
    if not extra.get("teste"):
        if filtro_bateria:
            # Nível de bateria: só os contatos e canais configurados para ele.
            from .bateria_service import filtrar_destinos

            destinos = filtrar_destinos(destinos, filtro_bateria)
        # Modo de teste (temporário e visível): SÓ avisos técnicos e informativos vão primeiro aos contatos de teste.
        # Saúde (queda, FC, SpO2, PA) e segurança (área segura) nunca são limitados. Aviso técnico real que
        # continua ativo é liberado a todos depois do prazo ou no fim do modo (revisar_modo_teste).
        from .entrega_service import TIPOS_INFORMATIVOS, TIPOS_TECNICOS

        if tipo in TIPOS_TECNICOS or tipo in TIPOS_INFORMATIVOS:
            from .teste_service import retencao_do_aviso

            # Falha grave não prevista pelo teste e "restabelecido" de aviso já enviado vão a todos na hora.
            limitado, classe = retencao_do_aviso(pessoa, tipo)
            if limitado:
                destinos = limitado
                extra["modo_teste"] = True
            if classe:
                extra["modo_teste_classe"] = classe
    # "texto|link do mapa|endereço": link e endereço vão só na mensagem.
    valor, _, resto = (valor or "").partition("|")
    mapa, _, endereco = resto.partition("|")
    extra = {**(extra or {}), **({"recebido_em": recebido_em} if recebido_em and "recebido_em" not in (extra or {}) else {})}
    if tipo in TIPOS_ATRASO_MOTIVO and medido_em and extra.get("recebido_em") and "motivo_atraso" not in extra:
        from .estado_relogio import motivo_atraso

        try:
            extra["motivo_atraso"] = motivo_atraso(
                pessoa, medido_em, extra["recebido_em"], extra.get("rede_no_evento"), extra.get("lido_app_em"),
                extra.get("enviado_aparelho_em") or enviado_aparelho_em,
            )
        except Exception:
            logger.exception("LWK Saúde: motivo do atraso")
            extra["motivo_atraso"] = ""
    m = construir(pessoa, tipo, valor, medido_em, getattr(loja, "nome", ""), mapa, endereco, extra)
    alerta = AlertaEnviado(
        pessoa=pessoa, tipo=tipo, valor=valor[:80], medido_em=medido_em, recebido_em=recebido_em,
        mensagem=texto_whatsapp(m), mensagem_html=html_email(m), envios=[],
        ocorrencia=ocorrencia, enviado_aparelho_em=enviado_aparelho_em, loja_id=pessoa.loja_id,
        contexto=_contexto(pessoa, extra, ocorrencia),
    )
    from .atomicidade import apos_commit, atomic_loja

    with atomic_loja(pessoa):
        alerta.save()
        envios = criar_envios(alerta, destinos) if enviar else []
    if enviar:
        # A fila só começa depois da confirmação no schema da loja.
        apos_commit(lambda: despachar(loja, alerta, envios), alerta)
    return alerta


def _pior(medicoes, chave, reverso=False):
    return sorted(medicoes, key=chave, reverse=reverso)[0] if medicoes else None


# Qualidade oficial que indica ausência de contato. Não é percentual clínico.
QUALIDADE_SEM_CONTATO = frozenset({
    "NO_CONTACT", "UNRELIABLE", "OFF_BODY", "DATA_TYPE_NO_CONTACT",
    "ACCURACY_LOW_NO_CONTACT",
})


def fc_confirmada(valor, qualidade="") -> bool:
    """bpm maior que zero. Qualidade sem contato não confirma a medição."""
    try:
        bpm = float(valor)
    except (TypeError, ValueError):
        return False
    if bpm <= 0:
        return False
    marca = str(qualidade or "").strip().upper()
    return marca not in QUALIDADE_SEM_CONTATO


def _qualidade_do_valor(medicao, valor) -> str:
    """Qualidade gravada na medição, só quando o bpm avaliado é o valor dessa linha.

    O agrupamento por minuto guarda a qualidade da batida escolhida, não a de cada
    extremo. A última qualidade do relógio (diagnóstico) não entra aqui.
    """
    if valor is None:
        return ""
    representativo = getattr(medicao, "valor", None)
    try:
        if representativo is None or float(valor) != float(representativo):
            return ""
    except (TypeError, ValueError):
        return ""
    return getattr(medicao, "detalhe", "") or ""


def extremos_fc_validos(medicao) -> tuple[float | None, float | None, float | None]:
    """Valor representativo, mínima e máxima válidos. Extremo inválido não entra."""
    valor = getattr(medicao, "valor", None)
    vmin = getattr(medicao, "valor_min", None)
    vmax = getattr(medicao, "valor_max", None)
    return (
        float(valor) if fc_confirmada(valor, _qualidade_do_valor(medicao, valor)) else None,
        float(vmin) if vmin is not None and fc_confirmada(vmin, _qualidade_do_valor(medicao, vmin)) else None,
        float(vmax) if vmax is not None and fc_confirmada(vmax, _qualidade_do_valor(medicao, vmax)) else None,
    )


def candidatos_fc(pessoa, medicoes) -> list[tuple]:
    """Alerta cardíaco pelos limites da pessoa, usando valor, mínima e máxima válidos.

    O agrupamento por minuto continua nos relatórios. Aqui um pico ou uma queda
    registrados só no extremo do minuto também geram candidato. O horário usado
    continua o da linha gravada: o extremo não traz horário próprio.
    """
    altas = []
    baixas = []
    for m in medicoes:
        valor, vmin, vmax = extremos_fc_validos(m)
        altos = [v for v in (valor, vmax) if v is not None and v > pessoa.fc_maxima]
        baixos = [v for v in (valor, vmin) if v is not None and v < pessoa.fc_minima]
        if altos:
            altas.append((m, max(altos)))
        if baixos:
            baixas.append((m, min(baixos)))
    alta = _pior(altas, lambda par: par[1], reverso=True)
    baixa = _pior(baixas, lambda par: par[1])
    saida = []
    if alta:
        saida.append(("fc_alta", alta[0], alta[1]))
    if baixa:
        saida.append(("fc_baixa", baixa[0], baixa[1]))
    return saida


REPETE_A_CADA_30_MIN = frozenset({"fc_alta", "fc_baixa", "spo2_baixa", "pa_alta", "pa_baixa"})
# Leitura de bateria mais velha que isso não dispara (o relógio pode ter morrido: quem avisa é "sem medir").
BATERIA_VALIDA = timedelta(hours=1)
# Volta a avisar só depois que a bateria subir esta margem acima do mínimo (evita aviso indo e voltando em 9-10%).
MARGEM_BATERIA = 5


def _alertas_bateria(pessoa, agora):
    """Devolve ([(tipo, valor, em)], [(dispositivo, campos)]).

    Um aviso por descarga: depois de avisar, só avisa de novo quando a bateria subir
    MARGEM_BATERIA acima do mínimo (aí sai também o "bateria restabelecida").
    """
    from .bateria_service import faixa, limite_recuperacao, niveis

    alertas, salvar = [], []
    lista = niveis(pessoa)
    recuperada_em = limite_recuperacao(lista, MARGEM_BATERIA)
    if recuperada_em is None:
        return alertas, salvar  # nenhum nível avisa os contatos
    dispositivos = list(Dispositivo.objects.filter(pessoa=pessoa, revogado_em__isnull=True))
    # Com relógio direto, a bateria dele vem dele mesmo; a cópia que passa pelo celular não avisa de novo.
    tem_relogio_direto = any(d.tipo == "relogio" for d in dispositivos)
    for d in dispositivos:
        mudou = []
        for tipo, nivel, carregando, em, flag, campo_faixa in (
            ("bateria_relogio", d.bateria_relogio, d.relogio_carregando, d.bateria_relogio_em, "alerta_bateria_relogio_enviado", "faixa_bateria_relogio"),
            ("bateria_celular", d.bateria_celular, d.celular_carregando, d.bateria_celular_em, "alerta_bateria_celular_enviado", "faixa_bateria_celular"),
        ):
            if nivel is None or em is None:
                continue
            if tipo == "bateria_relogio" and tem_relogio_direto and d.tipo != "relogio":
                continue
            if tipo == "bateria_celular" and d.tipo == "relogio":
                continue
            avisada = getattr(d, campo_faixa)  # % do nível mais grave já avisado nesta descarga
            if avisada is None and getattr(d, flag):
                avisada = 20  # aviso antigo (antes dos níveis) conta como "baixa"
            extra = {"dispositivo": _nome_aparelho(d, "relogio" if tipo == "bateria_relogio" else "celular"), "dispositivo_ids": [d.id]}
            recente = agora - em <= BATERIA_VALIDA
            atual = faixa(lista, nivel)
            if avisada is not None and nivel >= recuperada_em:
                # Subiu acima do maior nível com margem: avisa que normalizou (carregador ligado sozinho não basta).
                setattr(d, campo_faixa, None)
                setattr(d, flag, False)
                mudou += [campo_faixa, flag]
                if recente:
                    alertas.append(("bateria_ok", f"{nivel}%", em, None, extra))
            elif atual is not None and not carregando and recente and (avisada is None or atual["pct"] < avisada):
                # Faixa nova e mais grave: um aviso só, da mais grave (pulou faixas = não manda as intermediárias).
                setattr(d, campo_faixa, atual["pct"])
                setattr(d, flag, True)
                mudou += [campo_faixa, flag]
                alertas.append((tipo, f"{nivel}%", em, None, {
                    **extra, "nivel_bateria": atual["nome"], "limite_bateria": atual["pct"], "filtro_bateria": atual,
                }))
        if mudou:
            salvar.append((d, list(dict.fromkeys(mudou))))
    return alertas, salvar


def _nome_aparelho(d: Dispositivo, qual: str) -> str:
    """Nome para a mensagem: o do aparelho ou, no relógio que passa pelo celular, o do relógio."""
    if qual == "relogio" and d.tipo != "relogio":
        return d.relogio_nome or "relógio"
    return d.nome or d.modelo or ("relógio" if qual == "relogio" else "celular")


def _situacao(d: Dispositivo | None, agora) -> str:
    from .mensagem_service import data_hora

    if d is None:
        return "não pareado"
    if d.ultimo_contato_em and agora - d.ultimo_contato_em <= SEM_SINAL:
        return f"comunicando normalmente (última comunicação {data_hora(d.ultimo_contato_em)})"
    return f"também sem comunicação desde {data_hora(d.ultimo_contato_em)}"


def _ultima_posicao_extra(pessoa, agora) -> dict:
    """Último ponto já gravado, para o aviso de relógio sem comunicação."""
    if not getattr(pessoa, "localizacao_ativa", False):
        return {}
    from .localizacao_service import dados_posicao, ultima

    pos = ultima(pessoa)
    if pos is None:
        return {}
    return dados_posicao(pos, agora, buscar_endereco=False)


def _alertas_comunicacao(pessoa, agora):
    """Devolve ([candidatos], [(dispositivo, campos)]).

    Um aviso por aparelho que parou; se todos os aparelhos pararam, um aviso só ("sem_comunicacao").
    Quando o aparelho volta, sai "comunicacao_ok" com o tempo total sem comunicação.
    """
    from .mensagem_service import data_hora

    dispositivos = list(Dispositivo.objects.filter(pessoa=pessoa, revogado_em__isnull=True).exclude(ultimo_contato_em__isnull=True))
    alertas, salvar = [], []
    celular = next((d for d in dispositivos if d.tipo != "relogio"), None)
    relogio = next((d for d in dispositivos if d.tipo == "relogio"), None)
    parados = [d for d in dispositivos if agora - d.ultimo_contato_em > SEM_SINAL]
    for d in dispositivos:
        if d.alerta_sem_sinal_enviado and d not in parados:
            qual = "relogio" if d.tipo == "relogio" else "celular"
            alertas.append((
                "comunicacao_ok", qual, d.ultimo_contato_em, None,
                {"aparelho": "relógio" if qual == "relogio" else "celular", "desde": d.sem_sinal_desde, "dispositivo_ids": [d.id]},
            ))
            d.alerta_sem_sinal_enviado = False
            d.sem_sinal_desde = None
            salvar.append((d, ["alerta_sem_sinal_enviado", "sem_sinal_desde"]))
    novos = [d for d in parados if not d.alerta_sem_sinal_enviado]
    if not novos:
        return alertas, salvar
    if len(dispositivos) > 1 and len(parados) == len(dispositivos):
        alertas.append((
            "sem_comunicacao", "", max(d.ultimo_contato_em for d in dispositivos), None,
            {
                "celular_em": celular.ultimo_contato_em if celular else None,
                "relogio_em": relogio.ultimo_contato_em if relogio else None,
                "dispositivo_ids": [d.id for d in dispositivos],
                **_ultima_posicao_extra(pessoa, agora),
            },
        ))
    else:
        for d in novos:
            if d.tipo == "relogio":
                bateria = f"{d.bateria_relogio}% em {data_hora(d.bateria_relogio_em)}" if d.bateria_relogio is not None else ""
                alertas.append(("relogio_sem_sinal", "", d.ultimo_contato_em, None, {
                    "bateria": bateria, "outro": _situacao(celular, agora), "dispositivo_ids": [d.id],
                    **_ultima_posicao_extra(pessoa, agora),
                }))
            else:
                alertas.append(("celular_sem_sinal", "", d.ultimo_contato_em, None, {"outro": _situacao(relogio, agora) if relogio else "", "dispositivo_ids": [d.id]}))
    for d in novos:
        d.alerta_sem_sinal_enviado = True
        d.sem_sinal_desde = d.ultimo_contato_em
        salvar.append((d, ["alerta_sem_sinal_enviado", "sem_sinal_desde"]))
    return alertas, salvar


def _limite_pressao(pessoa, tipo, sistolica, diastolica) -> str:
    partes = []
    if tipo == "pa_alta":
        if pessoa.pa_sistolica_max and sistolica > pessoa.pa_sistolica_max:
            partes.append(f"sistólica acima de {pessoa.pa_sistolica_max} mmHg")
        if pessoa.pa_diastolica_max and diastolica and diastolica > pessoa.pa_diastolica_max:
            partes.append(f"diastólica acima de {pessoa.pa_diastolica_max} mmHg")
    else:
        if pessoa.pa_sistolica_min and sistolica < pessoa.pa_sistolica_min:
            partes.append(f"sistólica abaixo de {pessoa.pa_sistolica_min} mmHg")
        if pessoa.pa_diastolica_min and diastolica and diastolica < pessoa.pa_diastolica_min:
            partes.append(f"diastólica abaixo de {pessoa.pa_diastolica_min} mmHg")
    texto = " e ".join(partes)
    return texto[:1].upper() + texto[1:]


def _janela_sem_medicao(relogios, ultima, agora):
    """None = não abre: o relógio está carregando ou fora do pulso. Senão, o instante de onde conta o prazo.

    Sair do carregador ou voltar ao pulso recomeça a contagem. O prazo não usa a frequência antiga de antes disso.
    """
    from .dispositivo_service import ultimo_carregador
    from .estado_relogio import RELATO_VALIDO, _no_pulso

    for d in relogios:
        if d.relogio_carregando and d.bateria_relogio_em and agora - d.bateria_relogio_em <= timedelta(hours=2):
            return None
        pulso = _no_pulso(d.id)
        if pulso and pulso["valor"] is False and pulso["em"] and agora - pulso["em"] <= RELATO_VALIDO:
            return None
        saiu = ultimo_carregador(d.id)
        if saiu is not None and saiu > ultima:
            ultima = saiu
        if pulso and pulso["valor"] is True and pulso.get("desde") and pulso["desde"] > ultima:
            ultima = pulso["desde"]
    return ultima


def _ocorrencia_sem_medicao(pessoa, agora, celular_vivo: bool) -> list:
    """Relógio sem frequência cardíaca como ocorrência ativa/resolvida.

    Com relógio direto, só a frequência do app do relógio abre e encerra. A cópia do Samsung Health
    (Health Connect) fica no histórico e não prova que o app está medindo.
    Sem relógio direto, vale a medição que chega pelo celular.
    Não abre com o relógio calado (já existe aviso de sem comunicação), no carregador ou fora do pulso.
    Encerra só com medição feita DEPOIS da abertura e dentro da janela (sem_medicao_horas).
    """
    from .resumo_service import _do_relogio

    relogios = list(Dispositivo.objects.filter(pessoa=pessoa, tipo="relogio", revogado_em__isnull=True))
    base = Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", importacao=False, momento__lte=agora)
    validas = base.filter(fonte="relogio") if relogios else _do_relogio(base)
    extra_app = {"app_relogio": True} if relogios else {}
    ativa = Ocorrencia.objects.filter(pessoa=pessoa, tipo="sem_medicao", encerrada_em__isnull=True).first()
    if ativa:
        if not pessoa.sem_medicao_horas:
            # Desligaram o aviso: encerra sem mandar "restabelecida" (não houve medição nova).
            ativa.encerrada_em = agora
            ativa.dados = {**ativa.dados, "encerrada_por_configuracao": True}
            ativa.save(update_fields=["encerrada_em", "dados"])
            return []
        janela = timedelta(hours=pessoa.sem_medicao_horas)
        nova = validas.filter(momento__gt=ativa.aberta_em, momento__gte=agora - janela).order_by("-momento").first()
        if nova is None:
            return []
        ativa.encerrada_em = agora
        ativa.encerrada_por = nova
        ativa.save(update_fields=["encerrada_em", "encerrada_por"])
        return [("medicao_ok", formatar_valor("frequencia_cardiaca", nova.valor), nova.momento, nova.recebido_em, {"desde": ativa.referencia_em, **extra_app}, ativa)]
    if not pessoa.sem_medicao_horas:
        return []
    if relogios:
        # Relógio calado: o aviso de sem comunicação já cobre. Este aviso é para quando ele fala e não mede.
        if not any(d.ultimo_contato_em and agora - d.ultimo_contato_em <= SEM_SINAL for d in relogios):
            return []
    elif not celular_vivo:
        return []
    ultima = validas.order_by("-momento").values_list("momento", flat=True).first()
    # Sem nenhuma medição ainda: o relógio nem começou; não incomoda os contatos.
    if ultima is None:
        return []
    if relogios:
        ultima = _janela_sem_medicao(relogios, ultima, agora)
        if ultima is None:
            return []
    if agora - ultima < timedelta(hours=pessoa.sem_medicao_horas):
        return []
    ocorrencia = Ocorrencia.objects.create(
        pessoa=pessoa, tipo="sem_medicao", chave=agora.strftime("%Y%m%d%H%M%S%f"), aberta_em=agora, referencia_em=ultima, loja_id=pessoa.loja_id,
    )
    return [("sem_medicao", "", ultima, None, extra_app or None, ocorrencia)]


def verificar_pessoa(loja, pessoa: PessoaMonitorada, agora=None, enviado_aparelho_em=None) -> list[AlertaEnviado]:
    agora = agora or timezone.now()
    desde = pessoa.alertas_verificados_ate
    gerados = []
    if desde is None:
        # Primeira verificação: não alerta sobre o histórico, só daqui para a frente.
        pessoa.alertas_verificados_ate = agora
        pessoa.save(update_fields=["alertas_verificados_ate"])
        return gerados

    recebidas = Medicao.objects.filter(pessoa=pessoa, recebido_em__gt=desde, recebido_em__lte=agora)
    # Histórico importado no pareamento ou medição antiga que chegou atrasada não vira alerta:
    # a mensagem daria a entender que está acontecendo agora.
    novas = list(
        recebidas.filter(
            tipo__in=("frequencia_cardiaca", "spo2", "pressao"),
            importacao=False,
            momento__gte=agora - JANELA_ALERTA,
        ).only(
            "tipo", "valor", "valor2", "valor_min", "valor_max", "detalhe",
            "id", "chave", "momento", "recebido_em", "origem", "aparelho", "lido_em", "fonte",
        ),
    )
    recebidas.filter(verificado_em__isnull=True).update(verificado_em=agora)
    fc = [m for m in novas if m.tipo == "frequencia_cardiaca"]
    spo2 = [m for m in novas if m.tipo == "spo2"]
    candidatos = []
    def origem(m):
        # lido_app_em: quando o app recebeu a medição do sistema do relógio (explica atraso de lote).
        return {
            "dispositivo_origem": m.aparelho or m.origem,
            **({"lido_app_em": m.lido_em} if m.lido_em else {}),
            **({"medicao_id": m.id} if getattr(m, "id", None) else {}),
            **({"medicao_chave": m.chave} if getattr(m, "chave", None) else {}),
            **({"valor_min": m.valor_min} if getattr(m, "valor_min", None) is not None else {}),
            **({"valor_max": m.valor_max} if getattr(m, "valor_max", None) is not None else {}),
            **({"qualidade": m.detalhe} if getattr(m, "detalhe", None) else {}),
        }

    for tipo_fc, medicao, bpm in candidatos_fc(pessoa, fc):
        candidatos.append((tipo_fc, formatar_valor("frequencia_cardiaca", bpm), medicao.momento, medicao.recebido_em, origem(medicao)))
    oxi = _pior([m for m in spo2 if m.valor < pessoa.spo2_minima], lambda m: m.valor)
    if oxi:
        candidatos.append(("spo2_baixa", formatar_valor("spo2", oxi.valor), oxi.momento, oxi.recebido_em, origem(oxi)))
    for m in sorted((m for m in novas if m.tipo == "pressao"), key=lambda m: m.valor, reverse=True):
        tipo_pa = pressao_fora(pessoa, m.valor, m.valor2)
        if tipo_pa and not any(c[0] == tipo_pa for c in candidatos):
            extra = {"limite": _limite_pressao(pessoa, tipo_pa, m.valor, m.valor2), "origem": m.origem, "dispositivo_origem": m.aparelho or m.origem}
            candidatos.append((tipo_pa, formatar_valor("pressao", m.valor, m.valor2), m.momento, m.recebido_em, extra))

    alertas_comunicacao, dispositivos_salvar = _alertas_comunicacao(pessoa, agora)
    candidatos += alertas_comunicacao
    ultimo = (
        Dispositivo.objects.filter(pessoa=pessoa, revogado_em__isnull=True)
        .exclude(ultimo_contato_em__isnull=True)
        .order_by("-ultimo_contato_em")
        .values_list("ultimo_contato_em", flat=True)
        .first()
    )

    celular_vivo = bool(ultimo and agora - ultimo <= SEM_SINAL)
    alertas_bateria, salvar_bateria = _alertas_bateria(pessoa, agora)
    candidatos += alertas_bateria
    dispositivos_salvar += salvar_bateria
    candidatos += _ocorrencia_sem_medicao(pessoa, agora, celular_vivo)

    from .area_service import sem_localizacao
    from .localizacao_service import verificar_areas

    candidatos += verificar_areas(pessoa, agora)
    candidatos += sem_localizacao(pessoa, agora)

    if candidatos:
        destinos = list(DestinoAlerta.objects.filter(pessoa=pessoa).select_related("contato"))
        from .entrega_service import CRITICOS, SEGURANCA

        # Saúde (queda, FC, SpO2, pressão) primeiro, depois segurança (saída da área), depois o resto.
        candidatos.sort(key=lambda c: 0 if c[0] in CRITICOS else 1 if c[0] in SEGURANCA else 2)
        # (tipo, valor, medido_em[, recebido_em[, extra[, ocorrencia]]])
        for tipo, valor, medido_em, *resto in candidatos:
            if tipo in REPETE_A_CADA_30_MIN and _recente(pessoa, tipo, agora) and not _agravou(pessoa, tipo, valor, agora):
                continue
            recebido_em = resto[0] if resto else None
            extra = resto[1] if len(resto) > 1 else None
            ocorrencia = resto[2] if len(resto) > 2 else None
            extra = {**(extra or {}), **({"enviado_aparelho_em": enviado_aparelho_em} if enviado_aparelho_em else {})}
            gerados.append(disparar(
                loja, pessoa, tipo, valor, medido_em, destinos, recebido_em, extra, ocorrencia, enviado_aparelho_em,
            ))
    for dispositivo, campos in dispositivos_salvar:
        dispositivo.save(update_fields=campos)

    pessoa.alertas_verificados_ate = agora
    pessoa.save(update_fields=["alertas_verificados_ate"])
    return gerados


def verificar_loja(loja) -> int:
    from .localizacao_service import limpar_antigas

    total = 0
    try:
        limpar_antigas(timezone.now())
    except Exception:
        logger.exception("LWK Saúde: limpeza de localizações falhou loja=%s", loja.id)
    for pessoa in PessoaMonitorada.objects.filter(ativo=True):
        try:
            with _trava_pessoa(loja.id, pessoa.id) as livre:
                if livre:
                    # A lista foi lida antes da trava: a verificação imediata pode ter mudado a pessoa nesse meio-tempo
                    # (fora_da_area_desde, alertas_verificados_ate). Sem recarregar, a rodada repetia o alerta
                    # (ex.: saída de área 382 e 383 com a mesma posição, 15/12).
                    pessoa.refresh_from_db()
                    if not pessoa.ativo:
                        continue
                    total += len(verificar_pessoa(loja, pessoa))
        except Exception:
            logger.exception("LWK Saúde: verificação de alertas falhou loja=%s pessoa=%s", loja.id, pessoa.id)
        try:
            # Modo de teste: falha técnica real prolongada ou ainda ativa no fim do modo vai a todos os contatos.
            from .teste_service import revisar_modo_teste

            total += revisar_modo_teste(loja, pessoa)
        except Exception:
            logger.exception("LWK Saúde: revisão do modo de teste falhou loja=%s pessoa=%s", loja.id, pessoa.id)
    return total


@liberando_conexoes
def verificar_todas() -> int:
    """Tarefa do worker: percorre só as contas LWK Saúde."""
    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .permissions import loja_e_saude

    total = 0
    for loja in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja"):
        if not loja_e_saude(loja):
            continue
        try:
            with contexto_da_loja(loja):
                total += verificar_loja(loja)
        except Exception:
            logger.exception("LWK Saúde: alertas falharam na loja %s", loja.id)
    if total:
        logger.info("LWK Saúde: %d alerta(s) enviados", total)
    return total


# --- Verificação imediata (medição nova) -----------------------------------------------

TRAVA_SEGUNDOS = 120


@contextmanager
def _trava_pessoa(loja_id: int, pessoa_id: int, esperar: float = 0):
    """Uma verificação por pessoa de cada vez: a imediata e a rodada de 1 min não podem enviar o mesmo alerta duas vezes.
    Entrega True se pegou a trava."""
    chave = f"lwk_saude:verificando:{loja_id}:{pessoa_id}"
    limite = time.monotonic() + esperar
    pegou = cache.add(chave, 1, TRAVA_SEGUNDOS)
    while not pegou and time.monotonic() < limite:
        time.sleep(0.5)
        pegou = cache.add(chave, 1, TRAVA_SEGUNDOS)
    try:
        yield pegou
    finally:
        if pegou:
            cache.delete(chave)


def verificar_pessoa_agora(loja_id: int, pessoa_id: int, enviado_aparelho_em: str | None = None) -> int:
    """Tarefa da fila: verifica uma pessoa logo após chegar medição (pressão manual, relógio, celular)."""
    from .filas import liberar_conexoes

    try:
        return _verificar_pessoa_agora(loja_id, pessoa_id, enviado_aparelho_em)
    finally:
        liberar_conexoes()


def _verificar_pessoa_agora(loja_id: int, pessoa_id: int, enviado_aparelho_em: str | None = None) -> int:
    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja

    loja = Loja.objects.filter(id=loja_id).first()
    if loja is None:
        return 0
    with contexto_da_loja(loja):
        pessoa = PessoaMonitorada.objects.filter(id=pessoa_id, ativo=True).first()
        if pessoa is None:
            return 0
        # Se a rodada de 1 min está verificando esta pessoa, espera ela acabar e verifica de novo.
        # Espera curta: se a rodada está nesta pessoa, ela mesma verifica; prende um processo da fila de alertas.
        with _trava_pessoa(loja_id, pessoa_id, esperar=20) as livre:
            if not livre:
                logger.warning("LWK Saúde: verificação imediata sem trava loja=%s pessoa=%s", loja_id, pessoa_id)
                return 0
            # Pode ter esperado a rodada terminar: lê o estado atual (senão repete o alerta que ela acabou de mandar).
            pessoa.refresh_from_db()
            from django.utils.dateparse import parse_datetime

            enviado = parse_datetime(enviado_aparelho_em) if enviado_aparelho_em else None
            return len(verificar_pessoa(loja, pessoa, enviado_aparelho_em=enviado))


def agendar_verificacao(pessoa: PessoaMonitorada, enviado_aparelho_em=None) -> None:
    """Chama ao gravar medição: não espera a rodada de 1 min para avisar os contatos."""
    from .atomicidade import apos_commit
    from .filas import FILA_SAUDE_ALERTAS, enfileirar

    def _enfileirar():
        try:
            enfileirar(
                FILA_SAUDE_ALERTAS,
                f"lwk-saude-alerta-{pessoa.loja_id}-{pessoa.id}",
                "lwk_saude.alerta_service.verificar_pessoa_agora",
                pessoa.loja_id,
                pessoa.id,
                enviado_aparelho_em.isoformat() if enviado_aparelho_em else None,
            )
        except Exception:
            # A rodada de 1 min continua cobrindo; a medição já está gravada.
            logger.exception("LWK Saúde: não enfileirou verificação imediata pessoa=%s", pessoa.id)

    apos_commit(_enfileirar, pessoa)
