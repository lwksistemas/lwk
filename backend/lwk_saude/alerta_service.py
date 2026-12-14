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

from .models import AlertaEnviado, DestinoAlerta, Dispositivo, Medicao, PessoaMonitorada
from .resumo_service import formatar_valor, pressao_fora

logger = logging.getLogger(__name__)

SEM_SINAL = timedelta(hours=1)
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


def _enviar_whatsapp(config, telefone: str, mensagem: str) -> tuple[bool, str]:
    if config is None:
        return False, "WhatsApp não conectado. Conecte em Configurações → WhatsApp."
    try:
        from whatsapp.services import send_whatsapp

        ok, erro = send_whatsapp(telefone=telefone, mensagem=mensagem, config=config)
        return bool(ok), erro or ""
    except Exception as exc:
        logger.exception("LWK Saúde: WhatsApp falhou: %s", exc)
        return False, "Falha ao enviar pelo WhatsApp."


def _enviar_email(email: str, assunto: str, mensagem: str, html: str | None = None) -> tuple[bool, str]:
    try:
        from core.email_delivery import send_system_mail

        # Texto do WhatsApp sem os asteriscos como alternativa ao HTML.
        send_system_mail(assunto, mensagem.replace("*", ""), [email], html_message=html, fail_silently=False)
        return True, ""
    except Exception as exc:
        logger.warning("LWK Saúde: e-mail para %s falhou: %s", email, exc)
        return False, "Falha ao enviar o e-mail."


def entregar(loja, destinos, mensagem: str, assunto: str, html: str | None = None) -> list[dict]:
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
            ok, erro = _enviar_whatsapp(config or None, contato.whatsapp, mensagem)
            envios.append({"contato": contato.nome, "canal": "whatsapp", "ok": ok, "erro": erro})
    for destino in ativos:
        contato = destino.contato
        if destino.por_email and contato.email:
            ok, erro = _enviar_email(contato.email, assunto, mensagem, html)
            envios.append({"contato": contato.nome, "canal": "email", "ok": ok, "erro": erro})
    return envios


def _recente(pessoa, tipo, agora) -> bool:
    return AlertaEnviado.objects.filter(pessoa=pessoa, tipo=tipo, criado_em__gte=agora - INTERVALO_REPETICAO).exists()


def disparar(loja, pessoa, tipo, valor="", medido_em=None, destinos=None, recebido_em=None, extra=None) -> AlertaEnviado:
    from .mensagem_service import assunto as assunto_de, construir, html_email, texto_whatsapp

    if destinos is None:
        destinos = list(DestinoAlerta.objects.filter(pessoa=pessoa).select_related("contato"))
    # "texto|link do mapa|endereço": link e endereço vão só na mensagem.
    valor, _, resto = (valor or "").partition("|")
    mapa, _, endereco = resto.partition("|")
    m = construir(pessoa, tipo, valor, medido_em, getattr(loja, "nome", ""), mapa, endereco, extra)
    mensagem = texto_whatsapp(m)
    envios = entregar(loja, destinos, mensagem, assunto_de(m, pessoa.nome), html_email(m))
    alerta = AlertaEnviado(
        pessoa=pessoa, tipo=tipo, valor=valor[:80], medido_em=medido_em, recebido_em=recebido_em, mensagem=mensagem, envios=envios,
    )
    alerta.save()
    return alerta


def _pior(medicoes, chave, reverso=False):
    return sorted(medicoes, key=chave, reverse=reverso)[0] if medicoes else None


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
    alertas, salvar = [], []
    if not pessoa.bateria_minima:
        return alertas, salvar
    dispositivos = list(Dispositivo.objects.filter(pessoa=pessoa, revogado_em__isnull=True))
    # Com relógio direto, a bateria dele vem dele mesmo; a cópia que passa pelo celular não avisa de novo.
    tem_relogio_direto = any(d.tipo == "relogio" for d in dispositivos)
    for d in dispositivos:
        mudou = []
        for tipo, nivel, carregando, em, flag in (
            ("bateria_relogio", d.bateria_relogio, d.relogio_carregando, d.bateria_relogio_em, "alerta_bateria_relogio_enviado"),
            ("bateria_celular", d.bateria_celular, d.celular_carregando, d.bateria_celular_em, "alerta_bateria_celular_enviado"),
        ):
            if nivel is None or em is None:
                continue
            if tipo == "bateria_relogio" and tem_relogio_direto and d.tipo != "relogio":
                continue
            if tipo == "bateria_celular" and d.tipo == "relogio":
                continue
            ja_avisou = getattr(d, flag)
            extra = {"dispositivo": _nome_aparelho(d, "relogio" if tipo == "bateria_relogio" else "celular")}
            recente = agora - em <= BATERIA_VALIDA
            if ja_avisou and nivel >= pessoa.bateria_minima + MARGEM_BATERIA:
                # Voltou acima do limite (com margem): avisa que normalizou.
                setattr(d, flag, False)
                mudou.append(flag)
                if recente:
                    alertas.append(("bateria_ok", f"{nivel}%", em, None, extra))
            elif not ja_avisou and not carregando and nivel < pessoa.bateria_minima and recente:
                setattr(d, flag, True)
                mudou.append(flag)
                alertas.append((tipo, f"{nivel}%", em, None, extra))
        if mudou:
            salvar.append((d, mudou))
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
                {"aparelho": "relógio" if qual == "relogio" else "celular", "desde": d.sem_sinal_desde},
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
            {"celular_em": celular.ultimo_contato_em if celular else None, "relogio_em": relogio.ultimo_contato_em if relogio else None},
        ))
    else:
        for d in novos:
            if d.tipo == "relogio":
                bateria = f"{d.bateria_relogio}% em {data_hora(d.bateria_relogio_em)}" if d.bateria_relogio is not None else ""
                alertas.append(("relogio_sem_sinal", "", d.ultimo_contato_em, None, {"bateria": bateria, "outro": _situacao(celular, agora)}))
            else:
                alertas.append(("celular_sem_sinal", "", d.ultimo_contato_em, None, {"outro": _situacao(relogio, agora) if relogio else ""}))
    for d in novos:
        d.alerta_sem_sinal_enviado = True
        d.sem_sinal_desde = d.ultimo_contato_em
        salvar.append((d, ["alerta_sem_sinal_enviado", "sem_sinal_desde"]))
    return alertas, salvar


def _medicao_restabelecida(pessoa):
    """("medicao_ok", ...) quando chega frequência depois de um aviso "relógio sem medições"."""
    aviso = AlertaEnviado.objects.filter(pessoa=pessoa, tipo="sem_medicao").order_by("-criado_em").first()
    if aviso is None or AlertaEnviado.objects.filter(pessoa=pessoa, tipo="medicao_ok", criado_em__gt=aviso.criado_em).exists():
        return None
    nova = (
        Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", recebido_em__gt=aviso.criado_em)
        .order_by("-momento")
        .first()
    )
    if nova is None:
        return None
    return ("medicao_ok", formatar_valor("frequencia_cardiaca", nova.valor), nova.momento, nova.recebido_em, {"desde": aviso.medido_em})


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


def _relogio_sem_medir(pessoa, agora):
    """("sem_medicao", "", última) se o relógio parou de medir há mais de sem_medicao_horas."""
    if not pessoa.sem_medicao_horas:
        return None
    ultima = (
        Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", momento__lte=agora)
        .order_by("-momento")
        .values_list("momento", flat=True)
        .first()
    )
    # Sem nenhuma medição ainda: o relógio nem começou; não incomoda os contatos.
    if ultima is None or agora - ultima < timedelta(hours=pessoa.sem_medicao_horas):
        return None
    if AlertaEnviado.objects.filter(pessoa=pessoa, tipo="sem_medicao", criado_em__gte=ultima).exists():
        return None
    return ("sem_medicao", "", ultima)


def verificar_pessoa(loja, pessoa: PessoaMonitorada, agora=None) -> list[AlertaEnviado]:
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
        ).only("tipo", "valor", "valor2", "momento", "recebido_em", "origem"),
    )
    recebidas.filter(verificado_em__isnull=True).update(verificado_em=agora)
    fc = [m for m in novas if m.tipo == "frequencia_cardiaca"]
    spo2 = [m for m in novas if m.tipo == "spo2"]
    candidatos = []
    alta = _pior([m for m in fc if m.valor > pessoa.fc_maxima], lambda m: m.valor, reverso=True)
    if alta:
        candidatos.append(("fc_alta", formatar_valor("frequencia_cardiaca", alta.valor), alta.momento, alta.recebido_em))
    baixa = _pior([m for m in fc if m.valor < pessoa.fc_minima], lambda m: m.valor)
    if baixa:
        candidatos.append(("fc_baixa", formatar_valor("frequencia_cardiaca", baixa.valor), baixa.momento, baixa.recebido_em))
    oxi = _pior([m for m in spo2 if m.valor < pessoa.spo2_minima], lambda m: m.valor)
    if oxi:
        candidatos.append(("spo2_baixa", formatar_valor("spo2", oxi.valor), oxi.momento, oxi.recebido_em))
    for m in sorted((m for m in novas if m.tipo == "pressao"), key=lambda m: m.valor, reverse=True):
        tipo_pa = pressao_fora(pessoa, m.valor, m.valor2)
        if tipo_pa and not any(c[0] == tipo_pa for c in candidatos):
            extra = {"limite": _limite_pressao(pessoa, tipo_pa, m.valor, m.valor2), "origem": m.origem}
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
    if celular_vivo:
        parado = _relogio_sem_medir(pessoa, agora)
        if parado:
            candidatos.append(parado)
    voltou = _medicao_restabelecida(pessoa)
    if voltou:
        candidatos.append(voltou)

    from .localizacao_service import verificar_areas

    area = verificar_areas(pessoa, agora)
    if area:
        candidatos.append(area)

    if candidatos:
        destinos = list(DestinoAlerta.objects.filter(pessoa=pessoa).select_related("contato"))
        # (tipo, valor, medido_em[, recebido_em[, extra]])
        for tipo, valor, medido_em, *resto in candidatos:
            if tipo in REPETE_A_CADA_30_MIN and _recente(pessoa, tipo, agora):
                continue
            recebido_em = resto[0] if resto else None
            extra = resto[1] if len(resto) > 1 else None
            gerados.append(disparar(loja, pessoa, tipo, valor, medido_em, destinos, recebido_em, extra))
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
                    total += len(verificar_pessoa(loja, pessoa))
        except Exception:
            logger.exception("LWK Saúde: verificação de alertas falhou loja=%s pessoa=%s", loja.id, pessoa.id)
    return total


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


def verificar_pessoa_agora(loja_id: int, pessoa_id: int) -> int:
    """Tarefa da fila: verifica uma pessoa logo após chegar medição (pressão manual, relógio, celular)."""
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
        with _trava_pessoa(loja_id, pessoa_id, esperar=60) as livre:
            if not livre:
                logger.warning("LWK Saúde: verificação imediata sem trava loja=%s pessoa=%s", loja_id, pessoa_id)
                return 0
            return len(verificar_pessoa(loja, pessoa))


def agendar_verificacao(pessoa: PessoaMonitorada) -> None:
    """Chama ao gravar medição: não espera a rodada de 1 min para avisar os contatos."""
    from core.task_queue import enqueue_task

    try:
        enqueue_task(
            f"lwk-saude-alerta-{pessoa.loja_id}-{pessoa.id}",
            "lwk_saude.alerta_service.verificar_pessoa_agora",
            pessoa.loja_id,
            pessoa.id,
        )
    except Exception:
        # A rodada de 1 min continua cobrindo; a medição já está gravada.
        logger.exception("LWK Saúde: não enfileirou verificação imediata pessoa=%s", pessoa.id)
