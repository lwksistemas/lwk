"""Entrega das notificações do LWK Saúde: uma tarefa por alerta + contato + canal.

- Falha no WhatsApp não segura o e-mail (e vice-versa); falha num contato não segura os outros.
- WhatsApp de todos primeiro (chega mais rápido), depois os e-mails.
- Falha temporária: nova tentativa com espera crescente (ESPERAS). Erro definitivo: não insiste.
- Antes de cada tentativa confere se o contato ainda pode receber (ativo, ligado à pessoa, canal ligado).
- Tarefa parada em "enviando" (servidor caiu no meio): vira "incerto" e NÃO é reenviada sozinha,
  para não mandar a mesma mensagem duas vezes.
- Alerta velho demais na fila é cancelado (não chega como se fosse agora).
- Tudo fica no banco: depois de reiniciar o servidor, reprocessar_pendentes() continua de onde parou.
"""
import logging
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .models import AlertaEnviado, DestinoAlerta, EnvioNotificacao

logger = logging.getLogger(__name__)

# Alertas que saem antes dos outros e expiram mais cedo na fila.
CRITICOS = frozenset({"queda", "queda_atrasada", "queda_local", "fc_alta", "fc_baixa", "spo2_baixa", "pa_alta", "pa_baixa"})
# Espera antes da 2ª, 3ª e 4ª tentativa.
ESPERAS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))
VALIDADE_CRITICO = timedelta(hours=2)
VALIDADE_PADRAO = timedelta(hours=12)
# "enviando" há mais que isso: o servidor parou no meio da chamada ao provedor.
SEM_RESPOSTA = timedelta(minutes=5)
# A tarefa nova espera isso antes de a rodada de reprocesso pegar (o envio imediato vem primeiro).
CARENCIA = timedelta(seconds=45)
# Mensagens de erro que não melhoram tentando de novo.
DEFINITIVOS = ("inválido", "invalido", "plano", "não permite", "sem whatsapp", "sem e-mail")


def _definitivo(erro: str) -> bool:
    texto = (erro or "").lower()
    return any(p in texto for p in DEFINITIVOS)


def _assunto(alerta: AlertaEnviado) -> str:
    # 1ª linha do WhatsApp: "🚨 *LWK Saúde — Possível queda*" -> "LWK Saúde — Possível queda: Nome".
    primeira = (alerta.mensagem or "").split("\n", 1)[0].replace("*", "")
    titulo = primeira.split(" ", 1)[1] if " " in primeira else primeira
    return f"{titulo.strip()}: {alerta.pessoa.nome}"


def criar_envios(alerta: AlertaEnviado, destinos) -> list[EnvioNotificacao]:
    """Uma tarefa por contato ativo e canal escolhido. A restrição única impede duplicar."""
    prioritario = alerta.tipo in CRITICOS
    agora = timezone.now()
    criados = []
    for destino in destinos:
        c = destino.contato
        if not c.ativo:
            continue
        for canal, ligado, endereco in (("whatsapp", destino.por_whatsapp, c.whatsapp), ("email", destino.por_email, c.email)):
            if not ligado or not endereco:
                continue
            envio, novo = EnvioNotificacao.objects.get_or_create(
                alerta=alerta,
                contato=c,
                canal=canal,
                defaults={
                    "contato_nome": c.nome[:120],
                    "destino": endereco[:254],
                    "prioritario": prioritario,
                    "proxima_tentativa_em": agora + CARENCIA,
                    "loja_id": alerta.loja_id,
                },
            )
            if novo:
                criados.append(envio)
    return criados


def _autorizado(envio: EnvioNotificacao) -> str:
    """'' se pode mandar; senão o motivo do cancelamento."""
    c = envio.contato
    if c is None:
        return "Contato excluído."
    c.refresh_from_db(fields=["ativo", "whatsapp", "email"])
    if not c.ativo:
        return "Contato desativado."
    destino = DestinoAlerta.objects.filter(pessoa_id=envio.alerta.pessoa_id, contato=c).first()
    if destino is None:
        return "Contato não recebe mais os alertas desta pessoa."
    if envio.canal == "whatsapp" and not (destino.por_whatsapp and c.whatsapp):
        return "WhatsApp desligado para este contato."
    if envio.canal == "email" and not (destino.por_email and c.email):
        return "E-mail desligado para este contato."
    # O telefone/e-mail pode ter sido corrigido depois: usa o atual.
    envio.destino = (c.whatsapp if envio.canal == "whatsapp" else c.email)[:254]
    return ""


def _expirado(envio: EnvioNotificacao, agora) -> bool:
    validade = VALIDADE_CRITICO if envio.prioritario else VALIDADE_PADRAO
    return agora - envio.alerta.criado_em > validade


def _tentar(loja, envio: EnvioNotificacao, config) -> None:
    from .alerta_service import _enviar_email, _enviar_whatsapp

    agora = timezone.now()
    trava = f"lwk_saude:envio:{envio.loja_id}:{envio.id}"
    if not cache.add(trava, 1, 300):
        return
    try:
        envio.refresh_from_db()
        if envio.estado != "aguardando":
            return
        motivo = "Expirou na fila: o alerta ficou antigo demais para ser enviado." if _expirado(envio, agora) else _autorizado(envio)
        if motivo:
            envio.estado, envio.erro, envio.proxima_tentativa_em = "cancelado", motivo[:300], None
            envio.historico = [*envio.historico, {"em": agora.isoformat(), "ok": False, "erro": motivo}]
            envio.save(update_fields=["estado", "erro", "proxima_tentativa_em", "historico"])
            return
        # Marca antes de chamar o provedor: se o servidor cair aqui, fica "enviando" e vira "incerto".
        envio.estado, envio.tentativas, envio.proxima_tentativa_em = "enviando", envio.tentativas + 1, agora
        envio.save(update_fields=["estado", "tentativas", "proxima_tentativa_em", "destino"])
        alerta = envio.alerta
        if envio.canal == "whatsapp":
            ok, erro = _enviar_whatsapp(config, envio.destino, alerta.mensagem)
        else:
            ok, erro = _enviar_email(envio.destino, _assunto(alerta), alerta.mensagem, alerta.mensagem_html or None)
        fim = timezone.now()
        envio.historico = [*envio.historico, {"em": fim.isoformat(), "ok": bool(ok), "erro": erro or ""}]
        if ok:
            envio.estado, envio.erro, envio.enviado_em, envio.proxima_tentativa_em = "enviado", "", fim, None
        elif _definitivo(erro) or envio.tentativas > len(ESPERAS):
            envio.estado, envio.erro, envio.proxima_tentativa_em = "falhou", (erro or "Falha no envio.")[:300], None
        else:
            envio.estado, envio.erro = "aguardando", (erro or "Falha temporária.")[:300]
            envio.proxima_tentativa_em = fim + ESPERAS[envio.tentativas - 1]
        envio.save(update_fields=["estado", "erro", "enviado_em", "proxima_tentativa_em", "historico"])
    except Exception:
        logger.exception("LWK Saúde: envio %s falhou de forma inesperada", envio.id)
    finally:
        cache.delete(trava)


def atualizar_resumo(alerta: AlertaEnviado) -> None:
    """Copia a situação das tarefas para alerta.envios (a lista de alertas lê daqui)."""
    alerta.envios = [
        {
            "contato": e.contato_nome,
            "canal": e.canal,
            "ok": e.estado in ("enviado", "entregue", "lido"),
            "erro": e.erro,
            "estado": e.estado,
            "tentativas": e.tentativas,
        }
        for e in alerta.notificacoes.order_by("canal", "id")
    ]
    alerta.save(update_fields=["envios"])


def processar_alerta(loja, alerta: AlertaEnviado) -> None:
    """Envio imediato das tarefas que aguardam: WhatsApp de todos primeiro, depois os e-mails."""
    from .alerta_service import _config_whatsapp

    pendentes = list(alerta.notificacoes.filter(estado="aguardando").select_related("contato", "alerta__pessoa"))
    pendentes.sort(key=lambda e: (e.canal != "whatsapp", e.id))
    config = _config_whatsapp(loja) if any(e.canal == "whatsapp" for e in pendentes) else None
    for envio in pendentes:
        _tentar(loja, envio, config)
    atualizar_resumo(alerta)


def _reprocessar_loja(loja, agora) -> int:
    # Servidor caiu no meio de uma chamada: não reenvia às cegas.
    for envio in EnvioNotificacao.objects.filter(estado="enviando", proxima_tentativa_em__lt=agora - SEM_RESPOSTA):
        envio.estado = "incerto"
        envio.erro = "Sem resposta do provedor (servidor interrompido no envio). Confira antes de reenviar."
        envio.historico = [*envio.historico, {"em": agora.isoformat(), "ok": False, "erro": envio.erro}]
        envio.save(update_fields=["estado", "erro", "historico"])
        atualizar_resumo(envio.alerta)
    devidos = list(
        EnvioNotificacao.objects.filter(estado="aguardando", proxima_tentativa_em__lte=agora)
        .select_related("contato", "alerta__pessoa")
        .order_by("-prioritario", "id")[:200]
    )
    alertas = {e.alerta_id: e.alerta for e in devidos}
    for alerta in alertas.values():
        processar_alerta(loja, alerta)
    return len(devidos)


def reprocessar_pendentes() -> int:
    """Tarefa do worker (a cada minuto): novas tentativas e tarefas que ficaram para trás após reinício."""
    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .permissions import loja_e_saude

    agora = timezone.now()
    total = 0
    for loja in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja"):
        if not loja_e_saude(loja):
            continue
        try:
            with contexto_da_loja(loja):
                total += _reprocessar_loja(loja, agora)
        except Exception:
            logger.exception("LWK Saúde: reprocesso de envios falhou na loja %s", loja.id)
    return total
