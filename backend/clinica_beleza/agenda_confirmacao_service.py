"""Confirmação/cancelamento de agendamento pelo paciente (link WhatsApp ou resposta).
"""
import logging
import re
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import quote

from django.core.signing import BadSignature, dumps, loads
from django.utils import timezone

from core.assinatura_service import normalizar_token_url

from .agenda_display import format_agenda_data, format_agenda_hora

logger = logging.getLogger(__name__)

TOKEN_EXPIRACAO_DIAS = 14
ACOES_VALIDAS = frozenset({"confirmar", "cancelar"})
STATUS_ACIONAVEIS = frozenset({"SCHEDULED", "PENDING"})
CODIGO_LINK_SUBSTITUIDO = "link_substituido"
MSG_LINK_SUBSTITUIDO = (
    "Este agendamento foi alterado. Confirme pelo link atualizado enviado no WhatsApp."
)


@dataclass
class RespostaConfirmacao:
    ok: bool
    message: str
    status: str | None = None
    appointment_id: int | None = None
    already_done: bool = False
    codigo: str | None = None


def geracao_do_payload(payload: dict | None) -> int:
    if not payload:
        return 1
    try:
        return max(1, int(payload.get("g") or 1))
    except (TypeError, ValueError):
        return 1


def geracao_do_agendamento(appointment) -> int:
    try:
        return max(1, int(getattr(appointment, "confirmacao_generation", 1) or 1))
    except (TypeError, ValueError):
        return 1


def token_confirmacao_desatualizado(payload: dict | None, appointment) -> bool:
    return geracao_do_payload(payload) != geracao_do_agendamento(appointment)


def gerar_token_confirmacao(
    loja_id: int,
    appointment_id: int,
    *,
    modulo: str = "clinica_beleza",
    generation: int | None = None,
) -> str:
    try:
        geracao = max(1, int(generation)) if generation is not None else 1
    except (TypeError, ValueError):
        geracao = 1
    payload = {
        "doc_type": "agendamento",
        "doc_id": int(appointment_id),
        "loja_id": int(loja_id),
        "modulo": (modulo or "clinica_beleza").strip() or "clinica_beleza",
        "exp": int((timezone.now() + timedelta(days=TOKEN_EXPIRACAO_DIAS)).timestamp()),
        "g": geracao,
    }
    return dumps(payload)


def decodificar_token_confirmacao(token: str) -> dict | None:
    token = normalizar_token_url(token)
    if not token:
        return None
    try:
        payload = loads(token)
    except (BadSignature, Exception):
        return None
    if payload.get("doc_type") != "agendamento":
        return None
    exp = payload.get("exp")
    if exp and int(exp) < int(timezone.now().timestamp()):
        return None
    return payload


def url_confirmacao_frontend(token: str, loja=None, *, loja_id: int | None = None) -> str:
    from core.loja_public_url import loja_public_base_url

    resolved_loja_id = loja_id
    if resolved_loja_id is None and loja is not None:
        resolved_loja_id = getattr(loja, "id", None) or getattr(loja, "pk", None)
    if resolved_loja_id is None:
        payload = decodificar_token_confirmacao(token)
        if payload:
            resolved_loja_id = payload.get("loja_id")
    base = loja_public_base_url(loja, loja_id=resolved_loja_id)
    token_encoded = quote(token, safe="")
    full_url = f"{base}/confirmar-agendamento/{token_encoded}"
    # Encurtar para WhatsApp (evita URL enorme)
    try:
        from core.short_link import build_short_url
        return build_short_url(full_url, ttl_days=TOKEN_EXPIRACAO_DIAS)
    except Exception:
        return full_url


def url_comprovante_agendamento_online(loja, token: str) -> str:
    """Link curto para consultar o comprovante do agendamento online (tela ?c=)."""
    from core.loja_public_url import loja_public_base_url, loja_usa_dominio_customizado, path_agendamento_online

    if not token:
        return ""
    if loja_usa_dominio_customizado(loja):
        full_url = f"{loja_public_base_url(loja)}/agendamento-online?c={quote(token, safe='')}"
    else:
        path = path_agendamento_online(loja)
        if not path:
            return ""
        full_url = f"{loja_public_base_url(loja)}{path}?c={quote(token, safe='')}"
    try:
        from core.short_link import build_short_url
        return build_short_url(full_url, ttl_days=TOKEN_EXPIRACAO_DIAS)
    except Exception:
        return full_url


def _configurar_tenant(loja_id: int) -> str | None:
    from core.db_config import ensure_loja_database_config
    from superadmin.models import Loja
    from tenants.middleware import set_current_loja_id, set_current_tenant_db

    loja = Loja.objects.using("default").filter(id=loja_id, is_active=True).first()
    if not loja:
        return "Loja não encontrada."
    db_name = loja.database_name
    if not ensure_loja_database_config(db_name):
        return "Banco da loja indisponível."
    set_current_tenant_db(db_name)
    set_current_loja_id(loja_id)
    return None


def _loja_elegivel_confirmacao_agenda(loja_id: int) -> bool:
    """Clínica da Beleza com banco criado."""
    from superadmin.models import Loja

    loja = (
        Loja.objects.using("default")
        .select_related("tipo_loja")
        .filter(id=loja_id, is_active=True, database_created=True)
        .first()
    )
    if not loja or not loja.tipo_loja:
        return False
    slug = (loja.tipo_loja.slug or "").strip().lower()
    nome = (loja.tipo_loja.nome or "").strip().lower()
    if slug in ("clinica-beleza", "clinica-da-beleza", "clinica-estetica", "clinica-de-estetica"):
        return True
    if "beleza" in nome or "estetica" in nome or "estética" in nome:
        return "clinica" in nome
    return False


def _procedure_label(appointment) -> str:
    if appointment.procedures.exists():
        return ", ".join(appointment.procedures.values_list("nome", flat=True))
    if appointment.procedure_id and appointment.procedure:
        return appointment.procedure.nome
    if getattr(appointment, "origem", None) == "online":
        return "Avaliação"
    return "Atendimento"


def serializar_agendamento_publico(appointment, loja_nome: str = "") -> dict:
    pode_responder = appointment.status in STATUS_ACIONAVEIS
    motivo_bloqueio = None
    if not pode_responder:
        if appointment.status in ("CLIENT_CONFIRMED", "PHONE_CONFIRMED", "CONFIRMED"):
            motivo_bloqueio = "confirmado"
        elif appointment.status == "CANCELLED":
            motivo_bloqueio = "cancelado"
        else:
            motivo_bloqueio = "indisponivel"
    return {
        "appointment_id": appointment.id,
        "paciente_nome": getattr(appointment.patient, "name", "") or getattr(appointment.patient, "nome", ""),
        "profissional_nome": getattr(appointment.professional, "nome", "") if appointment.professional else "",
        "procedimento": _procedure_label(appointment),
        "servico_label": "Procedimento",
        "data": format_agenda_data(appointment),
        "hora": format_agenda_hora(appointment),
        "status": appointment.status,
        "status_display": appointment.get_status_display(),
        "clinica_nome": loja_nome,
        "loja_nome": loja_nome,
        "modulo": "clinica_beleza",
        "pode_responder": pode_responder,
        "motivo_bloqueio": motivo_bloqueio,
    }


def obter_dados_confirmacao(token: str) -> tuple[dict | None, str | None, int | None]:
    payload = decodificar_token_confirmacao(token)
    if not payload:
        return None, "Link inválido ou expirado.", None

    loja_id = payload.get("loja_id")
    appointment_id = payload.get("doc_id")
    if not loja_id or not appointment_id:
        return None, "Link inválido.", None

    err = _configurar_tenant(loja_id)
    if err:
        return None, err, None

    from superadmin.models import Loja
    loja = Loja.objects.using("default").filter(id=loja_id).first()
    loja_nome = loja.nome if loja else ""
    from .models import Appointment

    appointment = (
        Appointment.objects
        .select_related("patient", "professional", "procedure")
        .prefetch_related("procedures")
        .filter(pk=appointment_id)
        .first()
    )
    if not appointment:
        return None, "Agendamento não encontrado.", loja_id

    if token_confirmacao_desatualizado(payload, appointment):
        return None, MSG_LINK_SUBSTITUIDO, loja_id

    return serializar_agendamento_publico(appointment, loja_nome), None, loja_id


def processar_resposta_confirmacao(token: str, acao: str) -> RespostaConfirmacao:
    acao = (acao or "").strip().lower()
    if acao not in ACOES_VALIDAS:
        return RespostaConfirmacao(False, "Ação inválida.")

    payload = decodificar_token_confirmacao(token)
    if not payload:
        return RespostaConfirmacao(False, "Link inválido ou expirado.")

    loja_id = payload.get("loja_id")
    appointment_id = payload.get("doc_id")
    if not loja_id or not appointment_id:
        return RespostaConfirmacao(False, "Link inválido.")

    err = _configurar_tenant(loja_id)
    if err:
        return RespostaConfirmacao(False, err)

    from .models import Appointment

    appointment = (
        Appointment.objects
        .select_related("patient", "professional", "procedure")
        .filter(pk=appointment_id)
        .first()
    )
    if not appointment:
        return RespostaConfirmacao(False, "Agendamento não encontrado.")

    if token_confirmacao_desatualizado(payload, appointment):
        return RespostaConfirmacao(
            False,
            MSG_LINK_SUBSTITUIDO,
            appointment_id=appointment.id,
            codigo=CODIGO_LINK_SUBSTITUIDO,
        )

    novo_status = "CLIENT_CONFIRMED" if acao == "confirmar" else "CANCELLED"

    if appointment.status == novo_status:
        label = "confirmado" if novo_status == "CLIENT_CONFIRMED" else "cancelado"
        return RespostaConfirmacao(
            True,
            f"Este agendamento já estava {label}.",
            status=appointment.status,
            appointment_id=appointment.id,
            already_done=True,
        )

    if appointment.status not in STATUS_ACIONAVEIS:
        return RespostaConfirmacao(
            False,
            f"Não é possível alterar: status atual é {appointment.get_status_display()}.",
            status=appointment.status,
            appointment_id=appointment.id,
        )

    from .agenda_service import atualizar_agendamento

    try:
        result = atualizar_agendamento(appointment, new_status=novo_status, user=None, request=None)
    except Exception as exc:
        logger.exception("Erro ao atualizar agendamento %s via confirmação: %s", appointment_id, exc)
        return RespostaConfirmacao(False, "Erro ao registrar sua resposta. Tente novamente.")

    msg = (
        "Agendamento confirmado! Aguardamos você no horário marcado."
        if novo_status == "CLIENT_CONFIRMED"
        else "Agendamento cancelado. Se precisar remarcar, entre em contato conosco."
    )
    return RespostaConfirmacao(
        True,
        msg,
        status=result.appointment.status,
        appointment_id=result.appointment.id,
    )


def _normalize_phone_digits(telefone: str) -> str:
    return re.sub(r"\D", "", str(telefone or ""))


def _phones_match(a: str, b: str) -> bool:
    da, db = _normalize_phone_digits(a), _normalize_phone_digits(b)
    if not da or not db:
        return False
    if da == db:
        return True
    # BR: comparar últimos 10–11 dígitos (DDD + número)
    return da[-11:] == db[-11:] or da[-10:] == db[-10:]


def _normalize_reply_text(texto: str) -> str:
    t = re.sub(r"[^\w\sáàâãéèêíìîóòôõúùûç]", "", (texto or "").strip().lower())
    return re.sub(r"\s+", " ", t).strip()


def _parse_acao_texto(texto: str) -> str | None:
    t = _normalize_reply_text(texto)
    if not t:
        return None
    if t in ("confirmar", "confirmo", "sim", "1", "ok", "confirmado", "confirm"):
        return "confirmar"
    if t in ("cancelar", "cancelo", "nao", "não", "2", "cancelado", "cancel"):
        return "cancelar"
    if t.startswith("confirm") or " confirm" in f" {t} ":
        return "confirmar"
    if t.startswith("cancel") or " cancel" in f" {t} ":
        return "cancelar"
    return None


def _parse_acao_botao(button_id: str) -> tuple[str | None, int | None]:
    raw = (button_id or "").strip().lower()
    m = re.match(r"^ag_(confirm|cancel)_(\d+)$", raw)
    if m:
        acao = "confirmar" if m.group(1) == "confirm" else "cancelar"
        return acao, int(m.group(2))
    # Fallback: id genérico ou displayText repassado como id
    if raw in ("confirmar", "confirm", "1"):
        return "confirmar", None
    if raw in ("cancelar", "cancel", "2"):
        return "cancelar", None
    return None, None


def processar_resposta_whatsapp(
    loja_id: int,
    msg,
    *,
    texto: str | None = None,
    button_id: str | None = None,
) -> RespostaConfirmacao | None:
    """Processa resposta via WhatsApp (texto ou botão).

    `msg` é um whatsapp.mensagem_recebida.MensagemRecebida (id, horário original,
    mensagem citada, telefone). Retorna None se o texto não for confirmação.

    Só confirma ou cancela quando dá para ligar a resposta, com segurança, ao
    pedido de confirmação daquele agendamento. Na dúvida o agendamento fica
    aguardando e a secretária confere no WhatsApp. Nada é enviado ao paciente.
    """
    acao = None
    appointment_id = None

    if button_id:
        acao, appointment_id = _parse_acao_botao(button_id)

    if not acao and texto:
        acao = _parse_acao_texto(texto)

    if not acao:
        return None

    if not _loja_elegivel_confirmacao_agenda(loja_id):
        return None

    if msg.original_em is None:
        return _resposta_ignorada(loja_id, msg, MOTIVO_HORARIO)
    if msg.atrasada(atraso_maximo_resposta()):
        return _resposta_ignorada(loja_id, msg, MOTIVO_ATRASADA)
    if not msg.telefone:
        return _resposta_ignorada(loja_id, msg, MOTIVO_SEM_TELEFONE)

    err = _configurar_tenant(loja_id)
    if err:
        return RespostaConfirmacao(False, err)

    if not _instancia_da_loja(loja_id, msg.instancia):
        return _resposta_ignorada(loja_id, msg, MOTIVO_INSTANCIA)

    from whatsapp.mensagem_recebida import primeira_vez

    if not primeira_vez(msg, "agenda"):
        return _resposta_ignorada(loja_id, msg, MOTIVO_DUPLICADA)

    from django.db.utils import ProgrammingError

    try:
        alvo, motivo, pedido_citado = _pedido_da_resposta(msg, appointment_id)
    except ProgrammingError as exc:
        logger.warning("processar_resposta_whatsapp: erro de schema loja %s: %s", loja_id, exc)
        return None

    if alvo is None:
        return _resposta_ignorada(loja_id, msg, motivo, pedido_citado, acao)

    appointment, pedido = alvo
    geracao = pedido.geracao if pedido.geracao else geracao_do_agendamento(appointment)
    token = gerar_token_confirmacao(loja_id, appointment.id, generation=geracao)
    resultado = processar_resposta_confirmacao(token, acao)
    _anotar_pedido(
        pedido.registro, msg, acao,
        "aplicada" if resultado.ok and not resultado.already_done else "ignorada",
        "" if resultado.ok else (resultado.codigo or "nao_alterado"),
    )
    return resultado


# --- Validação da resposta pelo WhatsApp -------------------------------------

MOTIVO_HORARIO = "horario_nao_confiavel"
MOTIVO_ATRASADA = "resposta_atrasada"
MOTIVO_SEM_TELEFONE = "remetente_sem_telefone"
MOTIVO_INSTANCIA = "instancia_divergente"
MOTIVO_DUPLICADA = "mensagem_duplicada"
MOTIVO_CITOU_OUTRA = "citou_outra_mensagem"
MOTIVO_SEM_PEDIDO = "sem_pedido_do_paciente"
MOTIVO_ANTERIOR = "anterior_ao_pedido"
MOTIVO_SUBSTITUIDO = "pedido_substituido"
MOTIVO_ENCERRADO = "agendamento_ja_resolvido"
MOTIVO_VARIOS = "varios_agendamentos"
MOTIVO_OUTRO_PEDIDO = "ultimo_pedido_de_outro_agendamento"

MSG_AGUARDANDO = "Resposta não aplicada automaticamente; agendamento segue aguardando confirmação."

# Relógio do servidor x horário do WhatsApp: o pedido pode constar até 1 min depois da resposta.
TOLERANCIA_PEDIDO = timedelta(minutes=1)
LIMITE_PEDIDOS = 2000


def atraso_maximo_resposta() -> timedelta:
    """Atraso máximo entre o envio da resposta pelo paciente e a chegada no sistema."""
    from django.conf import settings

    horas = getattr(settings, "CONFIRMACAO_AGENDA_ATRASO_MAX_HORAS", 6)
    return timedelta(hours=float(horas))


@dataclass
class _Pedido:
    appointment_id: int
    enviado_em: object
    geracao: int | None
    registro: object | None  # WhatsAppConfirmacaoPedido; None para envio antigo (sem registro)


def _instancia_da_loja(loja_id: int, instancia: str) -> bool:
    """A instância que entregou a mensagem é a configurada nesta loja."""
    try:
        from whatsapp.models import WhatsAppConfig

        config = WhatsAppConfig.objects.filter(loja_id=loja_id).only("evolution_instance_name").first()
    except Exception:
        return False
    esperado = (getattr(config, "evolution_instance_name", "") or "").strip()
    return bool(esperado) and esperado == (instancia or "").strip()


def _pedidos_recentes(msg, appointment_id: int | None) -> list[_Pedido]:
    from whatsapp.models import WhatsAppConfirmacaoEnvio, WhatsAppConfirmacaoPedido

    desde = msg.original_em - timedelta(days=TOKEN_EXPIRACAO_DIAS)
    qs = WhatsAppConfirmacaoPedido.objects.filter(modulo="clinica_beleza", enviado_em__gte=desde)
    legado = WhatsAppConfirmacaoEnvio.objects.filter(modulo="clinica_beleza", enviado_em__gte=desde)
    if appointment_id:
        qs = qs.filter(appointment_id=appointment_id)
        legado = legado.filter(appointment_id=appointment_id)
    pedidos = [
        _Pedido(p.appointment_id, p.enviado_em, p.geracao, p)
        for p in qs.order_by("-enviado_em")[:LIMITE_PEDIDOS]
    ]
    # Envios anteriores ao registro de pedidos: o reagendamento apaga essas linhas,
    # então as que existem são da geração atual.
    pedidos += [
        _Pedido(e.appointment_id, e.enviado_em, None, None)
        for e in legado.order_by("-enviado_em")[:LIMITE_PEDIDOS]
    ]
    return pedidos


def _pedido_citado(citada_id: str):
    from whatsapp.models import WhatsAppConfirmacaoPedido

    return (
        WhatsAppConfirmacaoPedido.objects
        .filter(modulo="clinica_beleza", provedor_id=citada_id)
        .order_by("-enviado_em")
        .first()
    )


def _carregar_agendamentos(ids: set[int]) -> dict:
    from .models import Appointment

    if not ids:
        return {}
    return {ag.id: ag for ag in Appointment.objects.select_related("patient").filter(pk__in=ids)}


def _pedido_da_resposta(msg, appointment_id: int | None):
    """(appointment, pedido) da resposta, ou (None, motivo, pedido_citado)."""
    citado = None
    if msg.citada_id:
        citado = _pedido_citado(msg.citada_id)
        if citado is None:
            return None, MOTIVO_CITOU_OUTRA, None
        pedidos = [_Pedido(citado.appointment_id, citado.enviado_em, citado.geracao, citado)]
    else:
        pedidos = _pedidos_recentes(msg, appointment_id)

    agendamentos = _carregar_agendamentos({p.appointment_id for p in pedidos})

    def do_paciente(ag) -> bool:
        pt = getattr(ag.patient, "telefone", "") or getattr(ag.patient, "phone", "")
        return _phones_match(msg.telefone, pt)

    pedidos = [p for p in pedidos if p.appointment_id in agendamentos and do_paciente(agendamentos[p.appointment_id])]
    if not pedidos:
        # Não anota o pedido citado: a resposta não veio do paciente dele.
        return None, MOTIVO_SEM_PEDIDO, None

    anteriores = [p for p in pedidos if p.enviado_em <= msg.original_em + TOLERANCIA_PEDIDO]
    if not anteriores:
        return None, MOTIVO_ANTERIOR, citado

    # Pedido a anotar quando a resposta não for aplicada: o citado ou o último antes dela.
    ultimo = max(anteriores, key=lambda p: (p.enviado_em, p.registro is not None))
    anotar = citado if citado is not None else ultimo.registro

    agora = timezone.now()
    validos = [
        p for p in anteriores
        if (p.geracao is None or p.geracao == geracao_do_agendamento(agendamentos[p.appointment_id]))
        and agendamentos[p.appointment_id].status in STATUS_ACIONAVEIS
        and agendamentos[p.appointment_id].date >= agora
    ]
    if not validos:
        substituido = any(
            p.geracao is not None and p.geracao != geracao_do_agendamento(agendamentos[p.appointment_id])
            for p in anteriores
        )
        return None, MOTIVO_SUBSTITUIDO if substituido else MOTIVO_ENCERRADO, anotar

    if len({p.appointment_id for p in validos}) > 1:
        return None, MOTIVO_VARIOS, anotar

    escolhido = max(validos, key=lambda p: (p.enviado_em, p.registro is not None))
    # Sem citação, a resposta vale para o último pedido que o paciente recebeu antes dela.
    if citado is None and ultimo.appointment_id != escolhido.appointment_id:
        return None, MOTIVO_OUTRO_PEDIDO, anotar
    return (agendamentos[escolhido.appointment_id], escolhido), "", citado


def _anotar_pedido(registro, msg, acao: str, resultado: str, motivo: str) -> None:
    if registro is None:
        return
    try:
        registro.resposta_acao = acao or ""
        registro.resposta_msg_id = msg.msg_id
        registro.resposta_original_em = msg.original_em
        registro.resposta_recebida_em = msg.recebida_em
        registro.resultado = resultado
        registro.motivo = (motivo or "")[:40]
        registro.save(update_fields=[
            "resposta_acao", "resposta_msg_id", "resposta_original_em",
            "resposta_recebida_em", "resultado", "motivo",
        ])
    except Exception as exc:
        logger.warning("Pedido de confirmação %s não anotado: %s", getattr(registro, "pk", "?"), exc)


def _resposta_ignorada(loja_id, msg, motivo: str, registro=None, acao: str = "") -> RespostaConfirmacao:
    atraso = msg.atraso
    logger.info(
        "Confirmação WhatsApp não aplicada loja=%s tel=…%s msg=…%s motivo=%s atraso_min=%s",
        loja_id, (msg.telefone or "")[-4:], (msg.msg_id or "")[-6:], motivo,
        int(atraso.total_seconds() // 60) if atraso is not None else "?",
    )
    _anotar_pedido(registro, msg, acao, "ignorada", motivo)
    return RespostaConfirmacao(False, MSG_AGUARDANDO, codigo=motivo)
