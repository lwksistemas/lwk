"""Alertas do LWK Saúde: verifica as medições novas e avisa os contatos por WhatsApp e e-mail.

Roda no worker a cada 5 minutos (ensure_lwk_saude_alertas_schedule), só nas contas LWK Saúde.
- FC fora do limite e SpO2 abaixo do mínimo: olha só as medições que chegaram desde a última verificação.
- Sem sinal: celular pareado sem enviar nada há mais de SEM_SINAL.
O mesmo tipo de alerta da mesma pessoa repete no máximo uma vez a cada INTERVALO_REPETICAO.
"""
import logging
from datetime import timedelta

from django.utils import timezone

from .models import NOME_ALERTA, AlertaEnviado, DestinoAlerta, Dispositivo, Medicao, PessoaMonitorada
from .resumo_service import formatar_valor

logger = logging.getLogger(__name__)

SEM_SINAL = timedelta(hours=1)
INTERVALO_REPETICAO = timedelta(minutes=30)
# Só medições feitas na última hora geram alerta.
JANELA_ALERTA = timedelta(hours=1)
AVISO = "Este aviso é automático e não substitui atendimento médico. Em emergência, ligue 192 (SAMU)."


def _hora(instante) -> str:
    return timezone.localtime(instante).strftime("%d/%m às %H:%M") if instante else ""


def montar_mensagem(pessoa: PessoaMonitorada, tipo: str, valor: str = "", medido_em=None, conta: str = "") -> str:
    if tipo == "fc_alta":
        corpo = f"Frequência cardíaca de {pessoa.nome} em {valor} ({_hora(medido_em)}). Limite máximo: {pessoa.fc_maxima} bpm."
    elif tipo == "fc_baixa":
        corpo = f"Frequência cardíaca de {pessoa.nome} em {valor} ({_hora(medido_em)}). Limite mínimo: {pessoa.fc_minima} bpm."
    elif tipo == "spo2_baixa":
        corpo = f"Oxigenação (SpO2) de {pessoa.nome} em {valor} ({_hora(medido_em)}). Mínimo configurado: {pessoa.spo2_minima}%."
    elif tipo == "sem_sinal":
        corpo = (
            f"O celular de {pessoa.nome} não envia dados desde {_hora(medido_em)}. "
            "Pode ser bateria, internet ou o app fechado."
        )
    else:
        corpo = f"Teste de alerta para {pessoa.nome}. Se você recebeu, este contato está configurado corretamente."
    titulo = f"⚠️ LWK Saúde — {NOME_ALERTA.get(tipo, 'Alerta')}"
    rodape = f"Conta: {conta}\n{AVISO}" if conta else AVISO
    return f"{titulo}\n\n{corpo}\n\n{rodape}"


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


def _enviar_email(email: str, assunto: str, mensagem: str) -> tuple[bool, str]:
    try:
        from core.email_delivery import send_system_mail

        send_system_mail(assunto, mensagem, [email], fail_silently=False)
        return True, ""
    except Exception as exc:
        logger.warning("LWK Saúde: e-mail para %s falhou: %s", email, exc)
        return False, "Falha ao enviar o e-mail."


def entregar(loja, destinos, mensagem: str, assunto: str) -> list[dict]:
    """Manda a mensagem para cada destino, em ordem. Devolve o resultado de cada envio."""
    config = None
    envios = []
    for destino in destinos:
        contato = destino.contato
        if not contato.ativo:
            continue
        if destino.por_whatsapp and contato.whatsapp:
            if config is None:
                config = _config_whatsapp(loja) or False
            ok, erro = _enviar_whatsapp(config or None, contato.whatsapp, mensagem)
            envios.append({"contato": contato.nome, "canal": "whatsapp", "ok": ok, "erro": erro})
        if destino.por_email and contato.email:
            ok, erro = _enviar_email(contato.email, assunto, mensagem)
            envios.append({"contato": contato.nome, "canal": "email", "ok": ok, "erro": erro})
    return envios


def _recente(pessoa, tipo, agora) -> bool:
    return AlertaEnviado.objects.filter(pessoa=pessoa, tipo=tipo, criado_em__gte=agora - INTERVALO_REPETICAO).exists()


def disparar(loja, pessoa, tipo, valor="", medido_em=None, destinos=None) -> AlertaEnviado:
    if destinos is None:
        destinos = list(DestinoAlerta.objects.filter(pessoa=pessoa).select_related("contato"))
    mensagem = montar_mensagem(pessoa, tipo, valor, medido_em, getattr(loja, "nome", ""))
    assunto = f"LWK Saúde — {NOME_ALERTA.get(tipo, 'Alerta')}: {pessoa.nome}"
    envios = entregar(loja, destinos, mensagem, assunto)
    alerta = AlertaEnviado(pessoa=pessoa, tipo=tipo, valor=valor, medido_em=medido_em, mensagem=mensagem, envios=envios)
    alerta.save()
    return alerta


def _pior(medicoes, chave, reverso=False):
    return sorted(medicoes, key=chave, reverse=reverso)[0] if medicoes else None


def verificar_pessoa(loja, pessoa: PessoaMonitorada, agora=None) -> list[AlertaEnviado]:
    agora = agora or timezone.now()
    desde = pessoa.alertas_verificados_ate
    gerados = []
    if desde is None:
        # Primeira verificação: não alerta sobre o histórico, só daqui para a frente.
        pessoa.alertas_verificados_ate = agora
        pessoa.save(update_fields=["alertas_verificados_ate"])
        return gerados

    # Histórico que chega atrasado (ex.: os 7 dias enviados no pareamento) não vira alerta.
    novas = list(
        Medicao.objects.filter(
            pessoa=pessoa,
            tipo__in=("frequencia_cardiaca", "spo2"),
            recebido_em__gt=desde,
            recebido_em__lte=agora,
            fim__gte=agora - JANELA_ALERTA,
        ).only("tipo", "valor", "fim"),
    )
    fc = [m for m in novas if m.tipo == "frequencia_cardiaca"]
    spo2 = [m for m in novas if m.tipo == "spo2"]
    candidatos = []
    alta = _pior([m for m in fc if m.valor > pessoa.fc_maxima], lambda m: m.valor, reverso=True)
    if alta:
        candidatos.append(("fc_alta", formatar_valor("frequencia_cardiaca", alta.valor), alta.fim))
    baixa = _pior([m for m in fc if m.valor < pessoa.fc_minima], lambda m: m.valor)
    if baixa:
        candidatos.append(("fc_baixa", formatar_valor("frequencia_cardiaca", baixa.valor), baixa.fim))
    oxi = _pior([m for m in spo2 if m.valor < pessoa.spo2_minima], lambda m: m.valor)
    if oxi:
        candidatos.append(("spo2_baixa", formatar_valor("spo2", oxi.valor), oxi.fim))

    ultimo = (
        Dispositivo.objects.filter(pessoa=pessoa, revogado_em__isnull=True)
        .exclude(ultimo_contato_em__isnull=True)
        .order_by("-ultimo_contato_em")
        .values_list("ultimo_contato_em", flat=True)
        .first()
    )
    if ultimo and agora - ultimo > SEM_SINAL:
        # Um aviso por "queda": só repete se o celular voltou e caiu de novo.
        ja_avisado = AlertaEnviado.objects.filter(pessoa=pessoa, tipo="sem_sinal", criado_em__gte=ultimo).exists()
        if not ja_avisado:
            candidatos.append(("sem_sinal", "", ultimo))

    if candidatos:
        destinos = list(DestinoAlerta.objects.filter(pessoa=pessoa).select_related("contato"))
        for tipo, valor, medido_em in candidatos:
            if tipo != "sem_sinal" and _recente(pessoa, tipo, agora):
                continue
            gerados.append(disparar(loja, pessoa, tipo, valor, medido_em, destinos))

    pessoa.alertas_verificados_ate = agora
    pessoa.save(update_fields=["alertas_verificados_ate"])
    return gerados


def verificar_loja(loja) -> int:
    total = 0
    for pessoa in PessoaMonitorada.objects.filter(ativo=True):
        try:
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
