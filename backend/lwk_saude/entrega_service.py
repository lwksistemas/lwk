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


# Ordem dos estados: um evento antigo (ou repetido) nunca volta um estado mais avançado.
ORDEM = {"aguardando": 0, "enviando": 1, "incerto": 1, "enviado": 2, "entregue": 3, "lido": 4}
# Status da Evolution (texto ou número do Baileys) -> estado.
STATUS_EVOLUTION = {
    "SERVER_ACK": "enviado", "2": "enviado",
    "DELIVERY_ACK": "entregue", "3": "entregue",
    "READ": "lido", "4": "lido", "PLAYED": "lido", "5": "lido",
}
PRAZO_EXCEDIDO = "Notificação não enviada — prazo de envio excedido."


def rotulo_estado(envio_ou_estado, canal: str = "", tentativas: int = 0, erro: str = "") -> str:
    """Nome da situação para a tela. Fonte única (lista, detalhe e histórico de relatórios)."""
    if not isinstance(envio_ou_estado, str):
        e = envio_ou_estado
        return rotulo_estado(e.estado, e.canal, e.tentativas, e.erro)
    estado = envio_ou_estado
    if estado == "aguardando":
        return "Aguardando nova tentativa" if tentativas else "Aguardando envio"
    if estado == "enviando":
        return "Processando"
    if estado == "enviado":
        # Aceitar não é entregar: no e-mail não há confirmação de caixa de entrada.
        return "Aceito pelo servidor de e-mail" if canal == "email" else "Aceito pelo provedor"
    if estado == "falhou":
        return "Falha definitiva" if canal == "email" else "Falha no envio"
    return {
        "entregue": "Entregue",
        "lido": "Lido",
        "cancelado": "Cancelado",
        "expirado": "Não enviada — prazo de envio excedido",
        "incerto": "Envio incerto",
    }.get(estado, estado)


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
            envio.estado = "expirado" if motivo.startswith("Expirou") else "cancelado"
            if envio.estado == "expirado":
                motivo = PRAZO_EXCEDIDO
            envio.erro, envio.proxima_tentativa_em = motivo[:300], None
            envio.historico = [*envio.historico, {"em": agora.isoformat(), "ok": False, "erro": motivo}]
            envio.save(update_fields=["estado", "erro", "proxima_tentativa_em", "historico"])
            return
        # Marca antes de chamar o provedor: se o servidor cair aqui, fica "enviando" e vira "incerto".
        envio.estado, envio.tentativas, envio.proxima_tentativa_em = "enviando", envio.tentativas + 1, agora
        envio.save(update_fields=["estado", "tentativas", "proxima_tentativa_em", "destino"])
        alerta = envio.alerta
        resposta = None
        if envio.canal == "whatsapp":
            from whatsapp.services import ultima_resposta_evolution

            marca = ultima_resposta_evolution.set(None)
            try:
                ok, erro = _enviar_whatsapp(config, envio.destino, alerta.mensagem)
                resposta = ultima_resposta_evolution.get()
            finally:
                ultima_resposta_evolution.reset(marca)
        else:
            ok, erro = _enviar_email(envio.destino, _assunto(alerta), alerta.mensagem, alerta.mensagem_html or None)
        fim = timezone.now()
        envio.historico = [*envio.historico, {"inicio": agora.isoformat(), "em": fim.isoformat(), "ok": bool(ok), "erro": erro or ""}]
        if ok and resposta:
            chave = (resposta.get("resposta") or {}).get("key") if isinstance(resposta.get("resposta"), dict) else None
            envio.provedor_id = str((chave or {}).get("id") or "")[:120]
            envio.instancia = str(resposta.get("instancia") or "")[:80]
        if ok:
            envio.estado, envio.erro, envio.enviado_em, envio.proxima_tentativa_em = "enviado", "", fim, None
        elif _definitivo(erro) or envio.tentativas > len(ESPERAS):
            envio.estado, envio.erro, envio.proxima_tentativa_em = "falhou", (erro or "Falha no envio.")[:300], None
        else:
            envio.estado, envio.erro = "aguardando", (erro or "Falha temporária.")[:300]
            envio.proxima_tentativa_em = fim + ESPERAS[envio.tentativas - 1]
        envio.save(update_fields=["estado", "erro", "enviado_em", "proxima_tentativa_em", "historico", "provedor_id", "instancia"])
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
            "estado_nome": rotulo_estado(e),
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


# --- Confirmação de entrega (webhook messages.update da Evolution) ---------------------------

def status_whatsapp(loja_id: int, instancia: str, data: dict, data_hora=None) -> bool:
    """Atualiza o envio pelo status que a Evolution mandou. True se mudou algo.

    - Autenticidade: a view do webhook já validou a chave; aqui só aceita contas LWK Saúde.
    - Isolamento: procura o id só dentro da conta da instância (e confere a instância gravada no envio).
    - Duplicado / fora de ordem: só avança (ORDEM); evento igual ou anterior não muda nada.
    """
    from django.utils.dateparse import parse_datetime
    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .permissions import loja_e_saude

    chave = data.get("key") if isinstance(data.get("key"), dict) else {}
    if chave.get("fromMe") is False or data.get("fromMe") is False:
        return False
    msg_id = str(data.get("keyId") or chave.get("id") or data.get("messageId") or "").strip()
    bruto = str(data.get("status") or (data.get("update") or {}).get("status") or "").strip().upper()
    # Sem conteúdo nem telefone: só o fim do id e o status, para diagnosticar se a Evolution está mandando.
    logger.info("LWK Saúde: status WhatsApp loja=%s id=…%s status=%s", loja_id, msg_id[-6:], bruto or "?")
    novo = STATUS_EVOLUTION.get(bruto)
    if not msg_id or not novo and bruto != "ERROR":
        return False
    loja = Loja.objects.select_related("tipo_loja").filter(id=loja_id).first()
    if loja is None or not loja_e_saude(loja):
        return False
    quando = None
    if isinstance(data_hora, str):
        quando = parse_datetime(data_hora)
    quando = quando if quando and abs((timezone.now() - quando).total_seconds()) < 3600 else timezone.now()
    with contexto_da_loja(loja):
        envio = EnvioNotificacao.objects.select_related("alerta").filter(canal="whatsapp", provedor_id=msg_id).first()
        if envio is None or (envio.instancia and instancia and envio.instancia != instancia):
            return False
        registro = {"em": quando.isoformat(), "evento": bruto, "origem": "webhook"}
        if bruto == "ERROR":
            # Erro depois de aceito só vale se ainda não foi entregue.
            if ORDEM.get(envio.estado, 0) >= ORDEM["entregue"]:
                return False
            envio.estado, envio.erro = "falhou", "O WhatsApp informou erro na entrega."
        elif ORDEM[novo] <= ORDEM.get(envio.estado, -1):
            return False
        else:
            envio.estado = novo
            if novo in ("enviado", "entregue", "lido") and not envio.enviado_em:
                envio.enviado_em = quando
            if novo in ("entregue", "lido") and not envio.entregue_em:
                envio.entregue_em = quando
            if novo == "lido":
                envio.lido_em = quando
            if envio.erro and novo in ("entregue", "lido"):
                envio.erro = ""
        envio.historico = [*envio.historico, registro]
        envio.save(update_fields=["estado", "erro", "enviado_em", "entregue_em", "lido_em", "historico"])
        atualizar_resumo(envio.alerta)
        return True
