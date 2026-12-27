"""Entrega das notificações do LWK Saúde: uma tarefa por alerta + contato + canal.

- Falha no WhatsApp não segura o e-mail (e vice-versa); falha num contato não segura os outros.
- Cada envio é uma tarefa na fila do seu tipo (despachar): WhatsApp e e-mail em paralelo, um contato
  não espera o outro. Prioritários têm fila e processos próprios (saude_alertas).
- Falha confirmada: nova tentativa com espera crescente (ESPERAS; prioritários: ESPERAS_PRIORITARIO).
  Tempo esgotado depois do pedido sair: "incerto", sem reenvio automático. Erro definitivo: não insiste.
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

from .filas import liberando_conexoes
from .models import AlertaEnviado, DestinoAlerta, EnvioNotificacao

logger = logging.getLogger(__name__)

# Alertas que saem antes dos outros e expiram mais cedo na fila.
CRITICOS = frozenset({"queda", "queda_atrasada", "queda_local", "fc_alta", "fc_baixa", "spo2_baixa", "pa_alta", "pa_baixa"})
# Segurança: saída da área segura. Filas e tentativas dos prioritários; na rodada saem logo depois dos de saúde.
SEGURANCA = frozenset({"fora_area", "parou_fora", "trajeto_fora"})
PRIORITARIOS = CRITICOS | SEGURANCA
# Espera antes da 2ª, 3ª e 4ª tentativa (falha confirmada: o provedor recusou ou não foi alcançado).
ESPERAS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))
# Prioritários (queda, FC, SpO2, PA): tentativas mais próximas, só depois de falha confirmada.
# A rodada de recuperação dos prioritários olha a cada 5 s, então a espera real fica até +5 s.
ESPERAS_PRIORITARIO = (
    timedelta(seconds=15), timedelta(seconds=30), timedelta(minutes=1),
    timedelta(minutes=2), timedelta(minutes=5), timedelta(minutes=10),
)
# Tempo esgotado depois que o pedido saiu: o provedor pode ter aceitado. Não reenvia sozinho.
RESULTADO_INCERTO = "resultado incerto"


def esperas_do_envio(envio) -> tuple:
    return ESPERAS_PRIORITARIO if envio.prioritario else ESPERAS

# --- Prazo máximo de envio (validade), aprovado em 15/12/2026. Não é espera: o envio continua imediato. ---
# Queda conta do horário ORIGINAL da ocorrência; os demais, da geração do alerta.
TIPOS_QUEDA = frozenset({"queda", "queda_atrasada", "queda_local"})
TIPOS_SAUDE = frozenset({"fc_alta", "fc_baixa", "spo2_baixa", "pa_alta", "pa_baixa"})
TIPOS_TECNICOS = frozenset({
    "celular_sem_sinal", "relogio_sem_sinal", "sem_comunicacao", "sem_sinal", "sem_medicao", "bateria_celular", "bateria_relogio",
    "sem_localizacao",
})
TIPOS_INFORMATIVOS = frozenset({"comunicacao_ok", "medicao_ok", "bateria_ok", "localizacao_ok"})
VALIDADE = {
    "queda": timedelta(hours=24),
    "saude": timedelta(hours=2),
    # Saída da área: 2 h a partir da DETECÇÃO (horário da posição), não da geração do alerta.
    "seguranca": timedelta(hours=2),
    "tecnico": timedelta(hours=6),
    "informativo": timedelta(hours=2),
    # Não definidos no documento: área segura e teste seguem o prazo dos informativos.
    "outro": timedelta(hours=2),
    "relatorio": timedelta(hours=24),
}
# Reenvio manual: a pessoa decidiu mandar agora; vale a partir do pedido.
VALIDADE_REENVIO = timedelta(hours=2)
# Depois disso parado na fila, a mensagem ganha o aviso "enviado com atraso".
AVISO_ATRASO_FILA = timedelta(minutes=10)


def grupo_prazo(tipo: str) -> str:
    if tipo in TIPOS_QUEDA:
        return "queda"
    if tipo in TIPOS_SAUDE:
        return "saude"
    if tipo in SEGURANCA:
        return "seguranca"
    if tipo in TIPOS_TECNICOS:
        return "tecnico"
    if tipo in TIPOS_INFORMATIVOS:
        return "informativo"
    return "outro"


def prazo_final(alerta, envio=None):
    """Até quando o envio ainda vale."""
    if envio is not None and envio.sequencia:
        return envio.criado_em + VALIDADE_REENVIO
    grupo = grupo_prazo(alerta.tipo)
    base = alerta.medido_em if grupo in ("queda", "seguranca") and alerta.medido_em else alerta.criado_em
    return base + VALIDADE[grupo]
# "enviando" há mais que isso: o servidor parou no meio da chamada ao provedor.
SEM_RESPOSTA = timedelta(minutes=5)
# A tarefa nova espera isso antes de a rodada de recuperação pegar (o envio imediato vem primeiro).
CARENCIA = timedelta(seconds=45)
CARENCIA_PRIORITARIO = timedelta(seconds=20)
# Depois de enfileirado, o mesmo envio não volta para a fila antes disso (a fila pode ter perdido a tarefa).
ENFILEIRADO_TTL = 60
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
    prioritario = alerta.tipo in PRIORITARIOS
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
                sequencia=0,
                defaults={
                    "contato_nome": c.nome[:120],
                    "destino": endereco[:254],
                    "prioritario": prioritario,
                    "proxima_tentativa_em": agora + (CARENCIA_PRIORITARIO if prioritario else CARENCIA),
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
    return agora > prazo_final(envio.alerta, envio)


def _situacao_resolvida(envio: EnvioNotificacao) -> str:
    """Alerta técnico/localização que já se resolveu antes do envio: não manda mensagem desatualizada."""
    from .models import Dispositivo

    alerta = envio.alerta
    ids = (alerta.contexto or {}).get("dispositivo_ids") or []
    if alerta.tipo in ("bateria_relogio", "bateria_celular") and ids:
        campo = "alerta_bateria_relogio_enviado" if alerta.tipo == "bateria_relogio" else "alerta_bateria_celular_enviado"
        if not Dispositivo.objects.filter(id__in=ids, **{campo: True}).exists():
            return "A bateria já tinha sido restabelecida antes do envio."
    if alerta.tipo in ("celular_sem_sinal", "relogio_sem_sinal", "sem_comunicacao") and ids:
        if not Dispositivo.objects.filter(id__in=ids, alerta_sem_sinal_enviado=True).exists():
            return "A comunicação já tinha sido restabelecida antes do envio."
    if alerta.tipo == "sem_medicao" and alerta.ocorrencia_id and alerta.ocorrencia.encerrada_em:
        return "As medições já tinham voltado antes do envio."
    if alerta.tipo == "fora_area" and not alerta.pessoa.fora_da_area_desde and not (alerta.contexto or {}).get("atrasada"):
        return "A pessoa já tinha voltado para a área segura antes do envio."
    if alerta.tipo == "trajeto_fora" and not alerta.pessoa.fora_da_area_desde:
        return "A pessoa já tinha voltado para a área segura antes do envio."
    return ""


ORIGINAL_DO_RESTABELECIMENTO = {
    "comunicacao_ok": ("celular_sem_sinal", "relogio_sem_sinal", "sem_comunicacao", "sem_sinal"),
    "medicao_ok": ("sem_medicao",),
    "bateria_ok": ("bateria_relogio", "bateria_celular"),
    "localizacao_ok": ("sem_localizacao",),
}


def _restabelecimento_isolado(envio: EnvioNotificacao) -> str:
    """Não manda "restabelecido" para quem não recebeu o aviso original (confunde o destinatário)."""
    tipos = ORIGINAL_DO_RESTABELECIMENTO.get(envio.alerta.tipo)
    if not tipos:
        return ""
    original = (
        AlertaEnviado.objects.filter(pessoa_id=envio.alerta.pessoa_id, tipo__in=tipos, criado_em__lt=envio.alerta.criado_em)
        .order_by("-criado_em")
        .first()
    )
    # Aviso original de antes do registro por contato (sem tarefas): não dá para saber; manda.
    if original is None or not original.notificacoes.exists():
        return ""
    recebeu = original.notificacoes.filter(contato_id=envio.contato_id, canal=envio.canal, estado__in=("enviado", "entregue", "lido")).exists()
    return "" if recebeu else "O aviso original não chegou a este contato; o restabelecimento não foi enviado sozinho."


def _texto_envio(envio: EnvioNotificacao, agora) -> tuple[str, str]:
    """Texto e HTML deste envio: aviso de reenvio, aviso de atraso na fila e link de confirmação do contato."""
    from .confirmacao_service import TIPOS_COM_CONFIRMACAO, link_confirmacao
    from .mensagem_service import data_hora

    alerta = envio.alerta
    texto, html = alerta.mensagem, alerta.mensagem_html or ""
    topo = []
    if envio.sequencia:
        topo = [
            "🔁 *Mensagem reenviada*",
            f"*Horário original da ocorrência:* {data_hora(alerta.medido_em or alerta.criado_em)}",
            f"*Horário do reenvio:* {data_hora(agora)}",
        ]
        if agora - (alerta.medido_em or alerta.criado_em) > timedelta(hours=1):
            topo.append("⚠️ Esta ocorrência é antiga e pode não representar a situação atual da pessoa monitorada.")
    elif agora - alerta.criado_em >= AVISO_ATRASO_FILA and grupo_prazo(alerta.tipo) in ("queda", "saude", "seguranca"):
        topo = [
            "⚠️ *Aviso enviado com atraso.*",
            f"*Ocorrência / medição:* {data_hora(alerta.medido_em or alerta.criado_em)}",
            f"*Envio desta mensagem:* {data_hora(agora)}",
        ]
    link = ""
    if alerta.tipo in TIPOS_COM_CONFIRMACAO and envio.contato_id:
        link = link_confirmacao(alerta, envio.contato)
    if topo:
        titulo, _, resto = texto.partition("\n")
        texto = titulo + "\n\n" + "\n".join(topo) + "\n" + resto
        bloco = "".join(f"<p style=\"margin:0 0 4px;font-size:14px;color:#92400E\">{_md(t)}</p>" for t in topo)
        html = html.replace("<!--LWK_TOPO-->", f"<div style=\"margin:0 0 16px;padding:10px 14px;background:#FFFBEB;border-radius:8px\">{bloco}</div>", 1)
    if link:
        marca = "\n\n*Conta:*"
        extra = f"\n\n✅ *Confirmar recebimento do alerta:*\n{link}"
        texto = texto.replace(marca, extra + marca, 1) if marca in texto else texto + extra
        html = html.replace(
            "<!--LWK_EXTRA-->",
            f"<p style=\"margin:20px 0 0\"><a href=\"{link}\" style=\"display:inline-block;padding:12px 18px;background:#0F766E;color:#fff;"
            "text-decoration:none;border-radius:8px;font-size:15px;font-weight:bold\">Confirmar recebimento do alerta</a></p>",
            1,
        )
    return texto, html


def _md(texto: str) -> str:
    from .mensagem_service import _md_html

    return _md_html(texto)


def tentativas_com_falha(envio) -> int:
    """Tentativas que falharam antes do resultado atual (histórico novo ou antigo).

    Entradas de reenvio manual não contam. Numa tarefa que acabou aceita/entregue, todo registro
    de falha anterior é uma tentativa (cancelamento e expiração encerram a tarefa).
    """
    n = 0
    for h in envio.historico or []:
        if h.get("acao") or h.get("origem") == "webhook" or h.get("ok") is not False:
            continue
        if "inicio" in h or envio.estado in ("enviado", "entregue", "lido"):
            n += 1
    return n


def _trava(chave: str, ttl: int) -> bool:
    """cache.add que não derruba o envio se o Redis cair: sem Redis, segue (risco de duplicar < risco de não avisar)."""
    from .filas import marcar_falha_redis, redis_em_pausa

    if redis_em_pausa():
        return True
    try:
        return bool(cache.add(chave, 1, ttl))
    except Exception as exc:
        marcar_falha_redis()
        logger.warning("LWK Saúde: cache indisponível (%s); seguindo sem trava %s", exc, chave)
        return True


def _soltar(chave: str) -> None:
    from .filas import redis_em_pausa

    if redis_em_pausa():
        return
    try:
        cache.delete(chave)
    except Exception:
        pass


def _reservar(envio: EnvioNotificacao, agora) -> bool:
    """aguardando -> enviando numa única atualização condicional. False se outro processo pegou antes."""
    from django.db.models import F

    n = EnvioNotificacao.objects.filter(pk=envio.pk, estado="aguardando").update(
        estado="enviando", tentativas=F("tentativas") + 1, proxima_tentativa_em=agora, destino=envio.destino,
    )
    if not n:
        return False
    envio.estado, envio.tentativas, envio.proxima_tentativa_em = "enviando", envio.tentativas + 1, agora
    return True


def _tentar(loja, envio: EnvioNotificacao, config) -> None:
    from .alerta_service import _enviar_email, _enviar_whatsapp

    agora = timezone.now()
    trava = f"lwk_saude:envio:{envio.loja_id}:{envio.id}"
    if not _trava(trava, 300):
        return
    try:
        envio.refresh_from_db()
        if envio.estado != "aguardando":
            return
        expirou = _expirado(envio, agora)
        motivo = PRAZO_EXCEDIDO if expirou else (_autorizado(envio) or _situacao_resolvida(envio) or _restabelecimento_isolado(envio))
        if motivo:
            envio.estado = "expirado" if expirou else "cancelado"
            # Guarda o último erro do provedor no histórico antes de trocar pelo motivo do cancelamento.
            envio.erro, envio.proxima_tentativa_em = motivo[:300], None
            envio.historico = [*envio.historico, {"em": agora.isoformat(), "ok": False, "erro": motivo}]
            envio.save(update_fields=["estado", "erro", "proxima_tentativa_em", "historico"])
            return
        # Reserva no banco antes de chamar o provedor: só um processo passa daqui (vale mesmo sem Redis).
        # Se o servidor cair depois, fica "enviando" e vira "incerto".
        if not _reservar(envio, agora):
            return
        alerta = envio.alerta
        texto, html = _texto_envio(envio, agora)
        envio.mensagem = texto
        resposta = None
        simulacao = (alerta.contexto or {}).get("simulacao")
        if simulacao:
            # Teste de capacidade: provedor simulado, nada sai para fora. Só o comando de teste grava isso.
            ok, erro, resposta = _provedor_simulado(envio, simulacao)
        elif envio.canal == "whatsapp":
            from whatsapp.services import ultima_resposta_evolution

            marca = ultima_resposta_evolution.set(None)
            try:
                teste = bool((alerta.contexto or {}).get("teste")) or alerta.tipo == "teste" or "[TESTE]" in (texto or "")
                ok, erro = _enviar_whatsapp(config, envio.destino, texto, teste=teste)
                resposta = ultima_resposta_evolution.get()
            finally:
                ultima_resposta_evolution.reset(marca)
        else:
            ok, erro = _enviar_email(envio.destino, _assunto(alerta), texto, html or None)
        fim = timezone.now()
        envio.historico = [*envio.historico, {"inicio": agora.isoformat(), "em": fim.isoformat(), "ok": bool(ok), "erro": erro or ""}]
        if ok and resposta:
            chave = (resposta.get("resposta") or {}).get("key") if isinstance(resposta.get("resposta"), dict) else None
            envio.provedor_id = str((chave or {}).get("id") or "")[:120]
            envio.instancia = str(resposta.get("instancia") or "")[:80]
        esperas = esperas_do_envio(envio)
        if ok:
            envio.estado, envio.erro, envio.enviado_em, envio.proxima_tentativa_em = "enviado", "", fim, None
        elif RESULTADO_INCERTO in (erro or "").lower():
            # O pedido saiu e a resposta não voltou: reenviar às cegas pode duplicar. Fica para conferência.
            envio.estado, envio.erro, envio.proxima_tentativa_em = "incerto", (erro or "")[:300], None
        elif _definitivo(erro) or envio.tentativas > len(esperas):
            envio.estado, envio.erro, envio.proxima_tentativa_em = "falhou", (erro or "Falha no envio.")[:300], None
        else:
            envio.estado, envio.erro = "aguardando", (erro or "Falha temporária.")[:300]
            envio.proxima_tentativa_em = fim + esperas[envio.tentativas - 1]
        envio.save(update_fields=["estado", "erro", "enviado_em", "proxima_tentativa_em", "historico", "provedor_id", "instancia", "mensagem"])
    except Exception:
        logger.exception("LWK Saúde: envio %s falhou de forma inesperada", envio.id)
    finally:
        _soltar(trava)


def _provedor_simulado(envio: EnvioNotificacao, sim: dict):
    """Provedor falso do teste de capacidade: latência, falha e indisponibilidade configuráveis."""
    import random
    import time

    canal = envio.canal
    latencia = float((sim.get("latencia_ms") or {}).get(canal, 300)) / 1000
    time.sleep(max(0.0, random.uniform(latencia * 0.7, latencia * 1.3)))
    if canal in (sim.get("indisponivel") or []):
        return False, "Provedor simulado indisponível.", None
    if random.random() < float((sim.get("falha") or {}).get(canal, 0)):
        return False, "Falha simulada do provedor.", None
    resposta = {"instancia": "simulada", "resposta": {"key": {"id": f"SIM{envio.id}"}}} if canal == "whatsapp" else None
    return True, "", resposta


def atualizar_resumo(alerta: AlertaEnviado) -> None:
    """Copia a situação das tarefas para alerta.envios (a lista de alertas lê daqui).

    Os envios do mesmo alerta terminam em paralelo: a trava na linha do alerta faz o último
    a terminar ler todos os estados já gravados.
    """
    from django.db import transaction

    db = alerta._state.db or "default"
    with transaction.atomic(using=db):
        list(AlertaEnviado.objects.using(db).select_for_update().filter(pk=alerta.pk).values_list("pk", flat=True))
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
            for e in EnvioNotificacao.objects.using(db).filter(alerta_id=alerta.pk).order_by("canal", "id")
        ]
        AlertaEnviado.objects.using(db).filter(pk=alerta.pk).update(envios=alerta.envios)


def processar_alerta(loja, alerta: AlertaEnviado, envios=None) -> None:
    """Envio aqui mesmo, um depois do outro (sem fila: dev, testes ou Redis fora do ar)."""
    from .alerta_service import _config_whatsapp

    if envios is None:
        envios = alerta.notificacoes.filter(estado="aguardando").select_related("contato", "alerta__pessoa")
    pendentes = sorted(envios, key=lambda e: (not e.prioritario, e.canal != "whatsapp", e.id))
    config = _config_whatsapp(loja) if any(e.canal == "whatsapp" for e in pendentes) else None
    for envio in pendentes:
        _tentar(loja, envio, config)
    atualizar_resumo(alerta)


# --- Filas: cada envio é uma tarefa própria, na fila do seu tipo -----------------------------

def fila_do_envio(envio: EnvioNotificacao, alerta: AlertaEnviado | None = None) -> str:
    """Prioritário (queda, FC, SpO2, PA) tem filas e processos próprios: um para WhatsApp, outro para e-mail."""
    from .filas import FILA_SAUDE_ALERTAS, FILA_SAUDE_ALERTAS_EMAIL, FILA_SAUDE_EMAIL, FILA_SAUDE_TECNICO, FILA_SAUDE_WHATSAPP

    if envio.prioritario:
        return FILA_SAUDE_ALERTAS_EMAIL if envio.canal == "email" else FILA_SAUDE_ALERTAS
    alerta = alerta or envio.alerta
    if grupo_prazo(alerta.tipo) == "tecnico":
        return FILA_SAUDE_TECNICO
    return FILA_SAUDE_EMAIL if envio.canal == "email" else FILA_SAUDE_WHATSAPP


def _chave_enfileirado(loja_id: int, envio_id: int) -> str:
    return f"lwk_saude:enfileirado:{loja_id}:{envio_id}"


def despachar(loja, alerta: AlertaEnviado, envios=None) -> int:
    """Põe cada envio pendente na sua fila, todos ao mesmo tempo: WhatsApp e e-mail em paralelo e
    um contato não espera o outro. Sem fila disponível, envia aqui mesmo. Devolve quantos foram à fila."""
    from core.task_queue import task_queue_enabled

    from .filas import enfileirar

    if envios is None:
        envios = list(alerta.notificacoes.filter(estado="aguardando"))
    if not envios:
        return 0
    if not task_queue_enabled():
        processar_alerta(loja, alerta, envios)
        return 0
    na_fila = 0
    for envio in envios:
        if not _trava(_chave_enfileirado(loja.id, envio.id), ENFILEIRADO_TTL):
            continue  # já está na fila
        # Se a fila falhar, enfileirar() roda a tarefa aqui mesmo.
        na_fila += enfileirar(
            fila_do_envio(envio, alerta), f"lwk-saude-envio-{loja.id}-{envio.id}",
            "lwk_saude.entrega_service.enviar_tarefa", loja.id, envio.id,
        )
    return na_fila


def enviar_tarefa(loja_id: int, envio_id: int) -> str:
    """Tarefa da fila: um envio (um contato, um canal)."""
    from superadmin.models import Loja

    from .alerta_service import _config_whatsapp
    from .dispositivo_service import contexto_da_loja

    try:
        loja = Loja.objects.filter(id=loja_id).first()
        if loja is None:
            return "sem_loja"
        with contexto_da_loja(loja):
            envio = EnvioNotificacao.objects.select_related("contato", "alerta__pessoa").filter(id=envio_id).first()
            if envio is None:
                return "sem_envio"
            config = _config_whatsapp(loja) if envio.canal == "whatsapp" and not (envio.alerta.contexto or {}).get("simulacao") else None
            _tentar(loja, envio, config)
            atualizar_resumo(envio.alerta)
            return envio.estado
    finally:
        _soltar(_chave_enfileirado(loja_id, envio_id))
        from .filas import liberar_conexoes

        liberar_conexoes()


def _reprocessar_loja(loja, agora) -> int:
    # Servidor caiu no meio de uma chamada: não reenvia às cegas.
    for envio in EnvioNotificacao.objects.filter(estado="enviando", proxima_tentativa_em__lt=agora - SEM_RESPOSTA):
        envio.estado = "incerto"
        envio.erro = "Sem resposta do provedor (servidor interrompido no envio). Confira antes de reenviar."
        envio.historico = [*envio.historico, {"em": agora.isoformat(), "ok": False, "erro": envio.erro}]
        envio.save(update_fields=["estado", "erro", "historico"])
        atualizar_resumo(envio.alerta)
    return _despachar_devidos(loja, agora)


def _despachar_devidos(loja, agora, *, so_prioritarios: bool = False) -> int:
    """Põe na fila as tarefas vencidas (nova tentativa ou que a fila perdeu)."""
    qs = EnvioNotificacao.objects.filter(estado="aguardando", proxima_tentativa_em__lte=agora)
    if so_prioritarios:
        qs = qs.filter(prioritario=True)
    devidos = list(qs.select_related("alerta__pessoa").order_by("-prioritario", "id")[:200])
    por_alerta: dict = {}
    for e in devidos:
        por_alerta.setdefault(e.alerta_id, (e.alerta, []))[1].append(e)
    for alerta, envios in por_alerta.values():
        despachar(loja, alerta, envios)
    return len(devidos)


# Rodada rápida dos prioritários: uma tarefa por minuto que olha a cada 5 s por ~50 s.
RODADA_PRIORITARIA_S = 50
INTERVALO_PRIORITARIO_S = 5


@liberando_conexoes
def recuperar_prioritarios() -> int:
    """Tarefa da fila de alertas (a cada minuto): novas tentativas rápidas e tarefas perdidas dos
    prioritários. É a rede de segurança; o envio normal começa na hora, sem esperar por ela."""
    import time

    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .permissions import loja_e_saude

    if not _trava("lwk_saude:rodada_prioritaria", RODADA_PRIORITARIA_S + 15):
        return 0
    total = 0
    try:
        lojas = [lj for lj in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja") if loja_e_saude(lj)]
        fim = time.monotonic() + RODADA_PRIORITARIA_S
        while True:
            for loja in lojas:
                try:
                    with contexto_da_loja(loja):
                        total += _despachar_devidos(loja, timezone.now(), so_prioritarios=True)
                except Exception:
                    logger.exception("LWK Saúde: rodada prioritária falhou na loja %s", loja.id)
            if time.monotonic() + INTERVALO_PRIORITARIO_S > fim:
                break
            time.sleep(INTERVALO_PRIORITARIO_S)
    finally:
        _soltar("lwk_saude:rodada_prioritaria")
    return total


@liberando_conexoes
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


# --- Reenvio manual ----------------------------------------------------------------------------

class ErroReenvio(Exception):
    def __init__(self, mensagem: str, codigo: str = "invalido"):
        super().__init__(mensagem)
        self.codigo = codigo


def reenviar(loja, alerta: AlertaEnviado, contato_id, canais, motivo: str, usuario: str, aceitar_risco: bool = False) -> list[EnvioNotificacao]:
    """Novo envio do mesmo alerta para um contato (não cria ocorrência nova).

    - Confere de novo se o contato pode receber (ativo, ligado à pessoa, canal ligado).
    - Envio anterior ainda em andamento: recusa. Envio "incerto": só com aceitar_risco (pode duplicar;
      a Evolution desta instalação não guarda as mensagens, então não dá para consultar o provedor).
    """
    try:
        contato_id = int(contato_id)
    except (TypeError, ValueError) as exc:
        raise ErroReenvio("Escolha o contato.") from exc
    canais = [c for c in (canais or []) if c in ("whatsapp", "email")]
    if not canais:
        raise ErroReenvio("Escolha WhatsApp, e-mail ou os dois.")
    motivo = (motivo or "").strip()[:300]
    if len(motivo) < 3:
        raise ErroReenvio("Informe o motivo do reenvio.")
    destino = DestinoAlerta.objects.select_related("contato").filter(pessoa_id=alerta.pessoa_id, contato_id=contato_id).first()
    if destino is None or not destino.contato.ativo:
        raise ErroReenvio("Este contato não está autorizado a receber os alertas desta pessoa.")
    c = destino.contato
    for canal in canais:
        if canal == "whatsapp" and not (destino.por_whatsapp and c.whatsapp):
            raise ErroReenvio(f"O WhatsApp está desligado ou sem número para {c.nome}.")
        if canal == "email" and not (destino.por_email and c.email):
            raise ErroReenvio(f"O e-mail está desligado ou sem endereço para {c.nome}.")
    anteriores = EnvioNotificacao.objects.filter(alerta=alerta, contato=c, canal__in=canais)
    if anteriores.filter(estado__in=("aguardando", "enviando")).exists():
        raise ErroReenvio("Ainda há um envio deste alerta em andamento para este contato. Aguarde o resultado.", "em_andamento")
    if anteriores.filter(estado="incerto").exists() and not aceitar_risco:
        raise ErroReenvio(
            "O envio anterior ficou incerto: a mensagem pode ter chegado. Reenviar pode duplicar. Confirme para continuar.",
            "incerto",
        )
    agora = timezone.now()
    criados = []
    for canal in canais:
        seq = (EnvioNotificacao.objects.filter(alerta=alerta, contato=c, canal=canal).order_by("-sequencia").values_list("sequencia", flat=True).first() or 0) + 1
        criados.append(EnvioNotificacao.objects.create(
            alerta=alerta, contato=c, canal=canal, sequencia=seq,
            contato_nome=c.nome[:120], destino=(c.whatsapp if canal == "whatsapp" else c.email)[:254],
            prioritario=alerta.tipo in PRIORITARIOS, proxima_tentativa_em=agora,
            reenvio_por=(usuario or "")[:150], motivo_reenvio=motivo,
            historico=[{"em": agora.isoformat(), "acao": "reenvio solicitado", "por": usuario, "motivo": motivo}],
            loja_id=alerta.loja_id,
        ))
    # Reenvio manual: a pessoa está olhando a tela; envia já e mostra o resultado.
    processar_alerta(loja, alerta, criados)
    for e in criados:
        e.refresh_from_db()
    return criados
