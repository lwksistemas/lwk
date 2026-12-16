"""Painel SuperAdmin: clientes WhatsApp agrupados (lojas LWK + parceiros)."""
from __future__ import annotations

import hashlib
import logging
import re
import secrets
from collections import defaultdict

from superadmin.models import Loja, WhatsappApiKey, WhatsappCustomer
from whatsapp.evolution_cleanup import loja_id_from_instance_name
from whatsapp.evolution_client import (
    _extract_phone,
    _normalize_evolution_state,
    evolution_configured,
    evolution_target,
    fetch_instances,
    partner_evolution_configured,
)

logger = logging.getLogger(__name__)

API_KEY_PREFIX = "lwk_wh_"
EXT_INSTANCE_RE = re.compile(r"^ext_(\d+)(?:_|$)", re.IGNORECASE)
QUOTA_PARCEIRO_MAX = 500
QUOTA_PARCEIRO_PADRAO = 50


def hash_api_key(raw: str) -> str:
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()


def _somente_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor or "")


def _mod11(base: str, pesos: list[int]) -> int:
    total = sum(int(base[i]) * pesos[i] for i in range(len(pesos)))
    resto = total % 11
    return 0 if resto < 2 else 11 - resto


def documento_parceiro_valido(valor: str) -> str:
    """CPF (11) ou CNPJ (14) com dígitos verificadores. Retorna só números."""
    digits = _somente_digitos(valor)
    if len(digits) == 11:
        if digits == digits[0] * 11:
            raise ValueError("CPF inválido.")
        d1 = _mod11(digits[:9], list(range(10, 1, -1)))
        d2 = _mod11(digits[:10], list(range(11, 1, -1)))
        if digits[-2:] != f"{d1}{d2}":
            raise ValueError("CPF inválido. Verifique os números.")
        return digits
    if len(digits) == 14:
        if digits == digits[0] * 14:
            raise ValueError("CNPJ inválido.")
        w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        w2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        if _mod11(digits[:12], w1) != int(digits[12]) or _mod11(digits[:13], w2) != int(digits[13]):
            raise ValueError("CNPJ inválido. Verifique os números.")
        return digits
    raise ValueError("Informe um CPF (11 dígitos) ou CNPJ (14 dígitos).")


def gerar_chave_api(documento: str = "") -> tuple[str, str]:
    digits = _somente_digitos(documento)
    meio = f"{digits}_" if digits else ""
    raw = f"{API_KEY_PREFIX}{meio}{secrets.token_urlsafe(32)}"
    return raw, hash_api_key(raw)


def snapshot_evolution_item(item: dict) -> dict:
    if not isinstance(item, dict):
        return {"instance_name": "", "status": "disconnected", "telefone": ""}
    inst = item.get("instance") if isinstance(item.get("instance"), dict) else item
    name = (inst.get("instanceName") or inst.get("name") or "").strip()
    # Evolution v2.3.x usa "connectionStatus" (open/connecting/close) no fetchInstances;
    # versões antigas usavam "status"/"state". Lê todos para não quebrar na troca de versão.
    state_raw = (
        inst.get("connectionStatus")
        or inst.get("status")
        or inst.get("state")
        or item.get("connectionStatus")
        or item.get("status")
        or item.get("state")
    )
    return {
        "instance_name": name,
        "status": _normalize_evolution_state(state_raw),
        "telefone": _extract_phone(inst) or _extract_phone(item),
        "raw_state": (state_raw or "").strip(),
        "profile_name": (inst.get("profileName") or item.get("profileName") or "").strip(),
    }


def _motivo_falha(response) -> str:
    """Motivo legível e agrupável a partir do response de um WhatsAppLog com falha."""
    if isinstance(response, dict):
        err = (response.get("error") or response.get("message") or "").strip()
    elif isinstance(response, str):
        err = response.strip()
    else:
        err = ""
    if not err:
        return "Sem detalhe de erro"
    low = err.lower()
    if "não encontrado no whatsapp" in low or "nao encontrado no whatsapp" in low:
        return "Número sem WhatsApp / inválido"
    if "connection closed" in low or "desconect" in low:
        return "WhatsApp Web desconectado no envio"
    if "bad request" in low:
        return "Requisição recusada (Bad Request)"
    if "timeout" in low or "timed out" in low:
        return "Timeout na Evolution"
    if "internal server error" in low:
        return "Erro interno da Evolution"
    return re.sub(r"\s+", " ", err)[:80]


def mascarar_telefone(tel: str) -> str:
    d = _somente_digitos(tel)
    return f"…{d[-4:]}" if len(d) >= 4 else ("—" if not d else "…")


def _codigo_falha(motivo: str) -> str:
    m = (motivo or "").lower()
    if "sem whatsapp" in m or "inválido" in m:
        return "sem_whatsapp"
    if "desconect" in m or "não está conectado" in m or "nao esta conectado" in m:
        return "desconectado"
    if "timeout" in m or "incerto" in m:
        return "tempo_esgotado"
    if "bad request" in m:
        return "recusado"
    if "interno" in m:
        return "erro_evolution"
    if "conex" in m:
        return "conexao"
    return "outro"


ANTIGA = 7  # dias: só a idade; a situação final é outra coisa


CATEGORIAS_FALHA = {
    "alerta_prioritario": "Alerta prioritário",
    "aviso_tecnico": "Aviso técnico",
    "mensagem_comum": "Mensagem comum",
    "relatorio": "Relatório",
    "teste_contato": "Teste de contato",
}
# Trechos do texto padrão da mensagem de teste (só para classificar; o texto nunca é exibido).
TEXTOS_TESTE_CONTATO = (
    "teste de notificação", "mensagem de teste do sistema", "teste controlado", "alerta de teste", "teste de alerta",
)


def _categoria_alerta(alerta) -> str:
    """Alerta real por tipo; teste e evento simulado ficam à parte (não contam como alerta real)."""
    from lwk_saude.entrega_service import PRIORITARIOS, grupo_prazo

    if alerta.tipo == "teste" or (alerta.contexto or {}).get("simulado"):
        return "teste_contato"
    if alerta.tipo in PRIORITARIOS:
        return "alerta_prioritario"
    return "aviso_tecnico" if grupo_prazo(alerta.tipo) == "tecnico" else "mensagem_comum"


def _situacao_tarefa(estado: str) -> str:
    if estado in ("entregue", "lido"):
        return "recuperada_entregue"
    if estado == "enviado":
        return "recuperada_aceita"
    if estado in ("aguardando", "enviando"):
        return "pendente"
    return {"incerto": "incerta", "expirado": "expirada"}.get(estado, "definitiva")


def _linha_tarefa(e, categoria: str, falhas: int, agora) -> dict:
    tent = [h for h in (e.historico or []) if "inicio" in h]
    erro = next((h.get("erro") for h in reversed(e.historico or []) if h.get("ok") is False and not h.get("acao")), "") or e.erro
    motivo = _motivo_falha({"error": erro})
    situacao = _situacao_tarefa(e.estado)
    return {
        "data": e.criado_em.isoformat() if hasattr(e, "criado_em") else None,
        "aplicativo": "LWK Saúde",
        "categoria": categoria,
        "categoria_nome": CATEGORIAS_FALHA[categoria],
        "mensagem_id": f"…{e.provedor_id[-6:]}" if e.provedor_id else None,
        "codigo": _codigo_falha(motivo),
        "motivo": motivo,
        "tentativas": e.tentativas or len(tent),
        "tentativas_com_falha": falhas,
        "proxima_tentativa": e.proxima_tentativa_em.isoformat() if e.estado == "aguardando" and e.proxima_tentativa_em else None,
        "situacao": situacao,
        "recuperada": situacao.startswith("recuperada"),
        "entrega_posterior": e.entregue_em.isoformat() if situacao == "recuperada_entregue" and e.entregue_em else None,
        "antiga": (agora - (e.criado_em if hasattr(e, "criado_em") else agora)).days >= ANTIGA,
        "telefone": mascarar_telefone(e.destino),
    }


def _falhas_lwk_saude(db_name, desde, agora) -> tuple[list[dict], dict]:
    """Falhas do LWK Saúde por categoria, pelas tarefas de envio (sabem recuperação e entrega).
    Devolve (linhas, conciliação com as tentativas registradas). Sem texto, sem nome, telefone mascarado."""
    from lwk_saude.entrega_service import tentativas_com_falha
    from lwk_saude.models import EnvioNotificacao, RelatorioEnvio
    from whatsapp.models import WhatsAppLog

    linhas: list[dict] = []
    falhas_em_alertas = falhas_em_relatorios = 0
    qs = (
        EnvioNotificacao.objects.filter(canal="whatsapp", criado_em__gte=desde)
        .select_related("alerta").order_by("-criado_em")[:2000]
    )
    for e in qs:
        falhas = tentativas_com_falha(e)
        if not falhas and e.estado not in ("falhou", "incerto", "expirado"):
            continue
        falhas_em_alertas += falhas
        linhas.append(_linha_tarefa(e, _categoria_alerta(e.alerta), falhas, agora))
    for r in RelatorioEnvio.objects.filter(canal="whatsapp", relatorio__gerado_em__gte=desde).select_related("relatorio")[:1000]:
        falhas = tentativas_com_falha(r)
        if not falhas and r.estado not in ("falhou", "incerto", "expirado"):
            continue
        falhas_em_relatorios += falhas
        r.criado_em = r.relatorio.gerado_em
        linhas.append(_linha_tarefa(r, "relatorio", falhas, agora))
    log = WhatsAppLog.objects.using(db_name).filter(status="falhou", created_at__gte=desde)
    total_log = log.count()
    from django.db.models import Q

    filtro_teste = Q()
    for trecho in TEXTOS_TESTE_CONTATO:
        filtro_teste |= Q(mensagem__icontains=trecho)
    testes = list(log.filter(filtro_teste).order_by("-created_at").values("created_at", "telefone", "response"))
    for t in testes:
        motivo = _motivo_falha(t["response"])
        linhas.append({
            "data": t["created_at"].isoformat(), "aplicativo": "LWK Saúde", "categoria": "teste_contato",
            "categoria_nome": CATEGORIAS_FALHA["teste_contato"], "mensagem_id": None, "codigo": _codigo_falha(motivo),
            "motivo": motivo, "tentativas": 1, "tentativas_com_falha": 1, "proxima_tentativa": None,
            "situacao": "definitiva", "recuperada": False, "entrega_posterior": None,
            "antiga": (agora - t["created_at"]).days >= ANTIGA, "telefone": mascarar_telefone(t["telefone"]),
        })
    classificadas = falhas_em_alertas + falhas_em_relatorios + len(testes)
    concilia = {
        "tentativas_com_falha": total_log,
        "em_mensagens_de_alerta": falhas_em_alertas,
        "em_relatorios": falhas_em_relatorios,
        "em_testes_de_contato": len(testes),
        "nao_classificadas": max(0, total_log - classificadas),
    }
    linhas.sort(key=lambda x: x["data"] or "", reverse=True)
    return linhas, concilia


def relatorio_falhas_loja(loja, *, dias: int = 30, limite_lista: int = 50) -> dict:
    """Falhas de envio de uma loja, só dados técnicos (sem texto, telefone mascarado).

    LWK Saúde: pela tarefa de envio (sabe recuperação e entrega). Demais apps: pelo WhatsAppLog,
    que registra cada tentativa; recuperação e entrega ficam "Não informado".
    """
    from datetime import timedelta

    from django.utils import timezone

    from core.db_config import ensure_loja_database_config
    from whatsapp.models import WhatsAppLog

    vazio = {"total": 0, "dias": dias, "por_situacao": {}, "por_categoria": {}, "conciliacao": None, "por_motivo": [], "recentes": [], "fonte": None}
    db_name = getattr(loja, "database_name", None)
    if not db_name or not ensure_loja_database_config(db_name, conn_max_age=0):
        return vazio
    agora = timezone.now()
    desde = agora - timedelta(days=dias)
    from collections import Counter

    try:
        if _e_saude(loja):
            from lwk_saude.dispositivo_service import contexto_da_loja

            with contexto_da_loja(loja):
                linhas, conciliacao = _falhas_lwk_saude(db_name, desde, agora)
            fonte = "tarefas_de_envio"
        else:
            fonte = "tentativas"
            conciliacao = None
            linhas = []
            for f in (
                WhatsAppLog.objects.using(db_name)
                .filter(loja_id=loja.id, status="falhou", created_at__gte=desde)
                .order_by("-created_at")
                .values("created_at", "telefone", "response")[:1000]
            ):
                motivo = _motivo_falha(f["response"])
                linhas.append({
                    "data": f["created_at"].isoformat(),
                    "aplicativo": getattr(loja.tipo_loja, "nome", "") if loja.tipo_loja_id else "",
                    "categoria": None,
                    "mensagem_id": None,
                    "codigo": _codigo_falha(motivo),
                    "motivo": motivo,
                    "tentativas": 1,
                    "proxima_tentativa": None,
                    "situacao": "nao_informado",
                    "recuperada": None,
                    "entrega_posterior": None,
                    "antiga": (agora - f["created_at"]).days >= ANTIGA,
                    "telefone": mascarar_telefone(f["telefone"]),
                })
    except Exception as exc:
        logger.warning("Painel WhatsApp: falhas da loja %s indisponíveis: %s", loja.id, exc)
        return vazio
    return {
        "total": len(linhas),
        "dias": dias,
        "fonte": fonte,
        "por_situacao": dict(Counter(lin["situacao"] for lin in linhas)),
        "por_categoria": dict(Counter(lin.get("categoria") or "outros" for lin in linhas)),
        "conciliacao": conciliacao,
        "antigas": sum(1 for lin in linhas if lin["antiga"]),
        "por_motivo": [{"motivo": m, "qtd": q} for m, q in Counter(lin["motivo"] for lin in linhas).most_common()],
        "recentes": linhas[:limite_lista],
    }


def _e_saude(loja) -> bool:
    try:
        from lwk_saude.permissions import loja_e_saude

        return bool(loja_e_saude(loja))
    except Exception:
        return False


def _qualidade_lwk_saude(db_name, desde) -> dict:
    """Mensagens únicas e situação final pelas tarefas do LWK Saúde (há recibo de entrega/leitura)."""
    from django.db.models import Count, Q

    from lwk_saude.entrega_service import tentativas_com_falha
    from lwk_saude.models import EnvioNotificacao
    from lwk_saude.monitor_service import _percentis

    todos = EnvioNotificacao.objects.filter(canal="whatsapp", criado_em__gte=desde)
    # Alertas reais separados de testes e eventos simulados: os testes não entram na confiabilidade real.
    qs = todos.exclude(alerta__tipo="teste").exclude(alerta__contexto__has_key="simulado")
    testes = todos.count() - qs.count()
    agg = qs.aggregate(
        unicas=Count("id"),
        entregues=Count("id", filter=Q(estado__in=("entregue", "lido"))),
        lidas=Count("id", filter=Q(estado="lido")),
        pendentes=Count("id", filter=Q(estado__in=("aguardando", "enviando"), tentativas=0)),
        nova_tentativa=Count("id", filter=Q(estado="aguardando", tentativas__gt=0)),
        incertas=Count("id", filter=Q(estado="incerto")),
        definitivas=Count("id", filter=Q(estado="falhou")),
        expiradas=Count("id", filter=Q(estado="expirado")),
    )
    aceite, entrega = [], []
    rec_aceitas = rec_entregues = 0
    for e in qs.filter(estado__in=("enviado", "entregue", "lido")).only("criado_em", "enviado_em", "entregue_em", "historico", "estado"):
        if e.enviado_em:
            aceite.append(max(0.0, (e.enviado_em - e.criado_em).total_seconds()))
        if e.entregue_em:
            entrega.append(max(0.0, (e.entregue_em - e.criado_em).total_seconds()))
        if tentativas_com_falha(e):
            if e.estado in ("entregue", "lido"):
                rec_entregues += 1
            else:
                rec_aceitas += 1
    return {
        **{k: v or 0 for k, v in agg.items()},
        "recuperadas_aceitas": rec_aceitas,
        "recuperadas_entregues": rec_entregues,
        "testes_fora_da_conta": testes,
        "aceite": _percentis(aceite),
        "entrega": _percentis(entrega),
        "com_recibo": True,
    }


def _metricas_mensagens_loja(loja, *, dias: int = 7) -> dict:
    """Números de envio da loja no período (WhatsAppLog: uma linha por TENTATIVA).

    tentativas = aceitas + com_falha. 24 h e 7 dias são janelas fixas (rotuladas assim no painel).
    LWK Saúde acrescenta mensagens únicas, entrega, leitura e situação final (tarefas de envio).
    """
    from datetime import timedelta

    from django.db.models import Count, Max, Q
    from django.utils import timezone

    from core.db_config import ensure_loja_database_config
    from whatsapp.models import WhatsAppLog

    vazio = {
        "dias": dias, "tentativas": 0, "aceitas": 0, "com_falha": 0, "fixo_24h": 0, "fixo_7d": 0,
        "ultimo_envio_aceito": None, "ultima_tentativa": None, "qualidade": None,
        # nomes antigos (compatibilidade com a tela atual)
        "total": 0, "enviadas": 0, "falhas": 0, "ultimas_24h": 0, "ultimos_7d": 0, "ultimo_envio": None,
    }
    db_name = getattr(loja, "database_name", None)
    if not db_name or not ensure_loja_database_config(db_name, conn_max_age=0):
        return vazio
    try:
        agora = timezone.now()
        desde = agora - timedelta(days=dias)
        base = WhatsAppLog.objects.using(db_name).filter(loja_id=loja.id)
        agg = base.filter(created_at__gte=desde).aggregate(
            tentativas=Count("id"),
            aceitas=Count("id", filter=Q(status="enviado")),
            com_falha=Count("id", filter=Q(status="falhou")),
            ultima_tentativa=Max("created_at"),
        )
        fixo = base.aggregate(
            fixo_24h=Count("id", filter=Q(created_at__gte=agora - timedelta(hours=24))),
            fixo_7d=Count("id", filter=Q(created_at__gte=agora - timedelta(days=7))),
            ultimo_aceito=Max("created_at", filter=Q(status="enviado")),
        )
        qualidade = None
        if _e_saude(loja):
            try:
                from lwk_saude.dispositivo_service import contexto_da_loja

                with contexto_da_loja(loja):
                    qualidade = _qualidade_lwk_saude(db_name, desde)
            except Exception as exc:
                logger.warning("Painel WhatsApp: qualidade LWK Saúde loja %s: %s", loja.id, exc)
        iso = lambda v: v.isoformat() if v else None  # noqa: E731
        out = {
            "dias": dias,
            "tentativas": agg["tentativas"] or 0,
            "aceitas": agg["aceitas"] or 0,
            "com_falha": agg["com_falha"] or 0,
            "fixo_24h": fixo["fixo_24h"] or 0,
            "fixo_7d": fixo["fixo_7d"] or 0,
            "ultimo_envio_aceito": iso(fixo["ultimo_aceito"]),
            "ultima_tentativa": iso(agg["ultima_tentativa"]),
            "qualidade": qualidade,
        }
        out.update({
            "total": out["tentativas"], "enviadas": out["aceitas"], "falhas": out["com_falha"],
            "ultimas_24h": out["fixo_24h"], "ultimos_7d": out["fixo_7d"], "ultimo_envio": out["ultimo_envio_aceito"],
        })
        return out
    except Exception as exc:
        logger.warning("Painel WhatsApp: métricas da loja %s indisponíveis: %s", loja.id, exc)
        return vazio


def _conexao_loja(loja) -> dict:
    """Lê status/telefone/conectado_desde do WhatsAppConfig da loja (schema da loja)."""
    from core.db_config import ensure_loja_database_config
    from whatsapp.models import WhatsAppConfig

    vazio = {"conectado_desde": None, "numero_salvo": "", "status_atualizado_em": None, "ativo": None, "instancia": ""}
    db_name = getattr(loja, "database_name", None)
    if not db_name or not ensure_loja_database_config(db_name, conn_max_age=0):
        return vazio
    try:
        cfg = WhatsAppConfig.objects.using(db_name).filter(loja_id=loja.id).first()
        if not cfg:
            return vazio
        return {
            "conectado_desde": cfg.whatsapp_connected_at.isoformat() if cfg.whatsapp_connected_at else None,
            "numero_salvo": (cfg.whatsapp_connected_phone or "").strip(),
            "status_atualizado_em": cfg.updated_at,
            # Desligado pela loja (intencional) ≠ caiu sozinho.
            "ativo": bool(getattr(cfg, "whatsapp_ativo", False)),
            "instancia": (getattr(cfg, "evolution_instance_name", "") or "").strip(),
        }
    except Exception as exc:
        logger.warning("Painel WhatsApp: conexão da loja %s indisponível: %s", loja.id, exc)
        return vazio


def _chave_publica(key: WhatsappApiKey) -> dict:
    return {
        "id": key.id,
        "nome": key.nome,
        "prefixo": key.prefixo,
        "revogada": bool(key.revoked_at),
        "ultimo_uso": key.last_used_at.isoformat() if key.last_used_at else None,
        "criada_em": key.created_at.isoformat() if key.created_at else None,
    }


def criar_parceiro(*, nome: str, documento: str, quota_numeros: int = QUOTA_PARCEIRO_PADRAO, webhook_url: str = "") -> WhatsappCustomer:
    nome_limpo = (nome or "").strip()
    if not nome_limpo:
        raise ValueError("Informe o nome do parceiro.")
    doc = documento_parceiro_valido(documento)
    if WhatsappCustomer.objects.filter(tipo=WhatsappCustomer.TIPO_PARCEIRO, documento=doc).exists():
        raise ValueError("Já existe um parceiro com este CPF/CNPJ.")
    try:
        quota = max(1, min(int(quota_numeros or QUOTA_PARCEIRO_PADRAO), QUOTA_PARCEIRO_MAX))
    except (TypeError, ValueError):
        quota = QUOTA_PARCEIRO_PADRAO
    return WhatsappCustomer.objects.create(
        tipo=WhatsappCustomer.TIPO_PARCEIRO,
        nome=nome_limpo,
        documento=doc,
        quota_numeros=quota,
        webhook_url=(webhook_url or "").strip(),
        is_active=True,
    )


def emitir_chave(customer: WhatsappCustomer, nome: str = "padrão") -> tuple[WhatsappApiKey, str]:
    if customer.tipo != WhatsappCustomer.TIPO_PARCEIRO:
        raise ValueError("Chave de API só é emitida para parceiros.")
    if not customer.is_active:
        raise ValueError("Parceiro inativo.")
    raw, digest = gerar_chave_api(customer.documento)
    digits = _somente_digitos(customer.documento)
    prefixo = (f"{API_KEY_PREFIX}{digits}" if digits else raw)[:40]
    key = WhatsappApiKey.objects.create(
        customer=customer,
        nome=(nome or "padrão").strip() or "padrão",
        prefixo=prefixo,
        key_hash=digest,
    )
    return key, raw


def buscar_chave(raw: str) -> WhatsappApiKey | None:
    token = (raw or "").strip()
    if not token.startswith(API_KEY_PREFIX):
        return None
    return (
        WhatsappApiKey.objects.select_related("customer")
        .filter(key_hash=hash_api_key(token), revoked_at__isnull=True, customer__is_active=True)
        .first()
    )


def montar_painel(dias: int = 7) -> dict:
    from whatsapp.evolution_client import saude_evolution_configured

    evolution = {
        "configured": evolution_configured(), "ok": False, "error": None, "parceiro_ok": False,
        "saude_configurada": saude_evolution_configured(), "saude_ok": False,
    }
    snapshots: list[dict] = []
    if evolution["configured"]:
        try:
            with evolution_target("comercial"):
                snapshots = [{**snapshot_evolution_item(item), "evolution": "comercial"} for item in fetch_instances()]
            snapshots = [s for s in snapshots if s.get("instance_name")]
            evolution["ok"] = True
        except Exception as exc:
            logger.warning("Painel WhatsApp: falha ao listar Evolution: %s", exc)
            evolution["error"] = str(exc)
    else:
        evolution["error"] = "Evolution API não configurada neste ambiente."
    if evolution["saude_configurada"]:
        try:
            with evolution_target("saude"):
                saude_snaps = [{**snapshot_evolution_item(item), "evolution": "saude"} for item in fetch_instances()]
            snapshots.extend([s for s in saude_snaps if s.get("instance_name")])
            evolution["saude_ok"] = True
        except Exception as exc:
            logger.warning("Painel WhatsApp: falha Evolution Saúde: %s", exc)
            extra = f"Evolution Saúde: {exc}"
            evolution["error"] = f"{evolution['error']} | {extra}" if evolution["error"] else extra

    if partner_evolution_configured():
        try:
            with evolution_target("parceiro"):
                partner_snaps = [{**snapshot_evolution_item(item), "evolution": "parceiro"} for item in fetch_instances()]
            snapshots.extend([s for s in partner_snaps if s.get("instance_name")])
            evolution["parceiro_ok"] = True
        except Exception as exc:
            logger.warning("Painel WhatsApp: falha Evolution parceiro: %s", exc)
            extra = f"Parceiro: {exc}"
            evolution["error"] = f"{evolution['error']} | {extra}" if evolution["error"] else extra

    lojas = {
        loja.id: loja
        for loja in Loja.objects.select_related("tipo_loja", "plano")
    }
    by_loja: dict[int, list[dict]] = defaultdict(list)
    by_parceiro: dict[int, list[dict]] = defaultdict(list)
    orfas: list[dict] = []

    for snap in snapshots:
        name = snap["instance_name"]
        lid = loja_id_from_instance_name(name)
        ext = EXT_INSTANCE_RE.match(name)
        numero = {
            "instance_name": name,
            "telefone": snap["telefone"],
            "status": snap["status"],
            "rotulo": "",
            "profile_name": snap.get("profile_name", ""),
            "evolution": snap.get("evolution", "comercial"),
        }
        if lid is not None and lid in lojas:
            by_loja[lid].append(numero)
        elif ext:
            by_parceiro[int(ext.group(1))].append(numero)
        elif lid is not None:
            orfas.append({**numero, "loja_id": lid})
        else:
            orfas.append(numero)

    from datetime import timedelta

    from django.utils import timezone

    limite_oculto = timezone.now() - timedelta(days=2)

    clientes: list[dict] = []
    for lid, numeros in sorted(by_loja.items(), key=lambda kv: lojas[kv[0]].nome.lower()):
        loja = lojas[lid]
        conexao = _conexao_loja(loja)
        # Oculta lojas 100% desconectadas há mais de 2 dias (nenhum número conectado/em QR
        # e o status não muda há >2 dias). Mantém as que têm atividade recente.
        algum_ativo = any(n["status"] in ("connected", "qr_pending") for n in numeros)
        atualizado = conexao.get("status_atualizado_em")
        if not algum_ativo and atualizado and atualizado < limite_oculto:
            continue
        metricas = _metricas_mensagens_loja(loja, dias=dias)
        for n in numeros:
            n["conectado_desde"] = conexao["conectado_desde"] if n["status"] == "connected" else None
            # Instância em uso pela loja; outra (ex.: a antiga, mantida na migração) é só contingência.
            n["em_uso"] = not conexao["instancia"] or n["instance_name"] == conexao["instancia"]
            if n["status"] != "connected":
                n["desconexao"] = "desativado" if conexao["ativo"] is False else "inesperada"
        clientes.append(
            {
                "id": None,
                "tipo": WhatsappCustomer.TIPO_LWK,
                "loja_id": loja.id,
                "nome": loja.nome,
                "slug": loja.slug,
                "documento": loja.cpf_cnpj or "",
                "ativo": loja.is_active,
                "quota_numeros": 1,
                "app": getattr(loja.tipo_loja, "nome", "") if loja.tipo_loja_id else "",
                "chaves": [],
                "numeros": numeros,
                "mensagens": metricas,
                "evolution": next((n["evolution"] for n in numeros if n.get("em_uso")), numeros[0]["evolution"] if numeros else None),
                "whatsapp_ativo": conexao["ativo"],
            }
        )

    parceiros = WhatsappCustomer.objects.filter(tipo=WhatsappCustomer.TIPO_PARCEIRO).prefetch_related("api_keys")
    vistos = set()
    for p in parceiros:
        vistos.add(p.id)
        numeros_parceiro = by_parceiro.get(p.id, [])
        # Oculta parceiros sem nenhum número conectado/em QR (ex.: 0/0 "Nenhum número").
        if not any(n["status"] in ("connected", "qr_pending") for n in numeros_parceiro):
            continue
        clientes.append(
            {
                "id": p.id,
                "tipo": p.tipo,
                "loja_id": None,
                "nome": p.nome,
                "slug": None,
                "documento": p.documento,
                "ativo": p.is_active,
                "quota_numeros": p.quota_numeros,
                "app": "API parceiro",
                "webhook_url": p.webhook_url,
                "chaves": [_chave_publica(k) for k in p.api_keys.all()],
                "numeros": numeros_parceiro,
            }
        )
    for cid, numeros in by_parceiro.items():
        if cid in vistos:
            continue
        clientes.append(
            {
                "id": cid,
                "tipo": WhatsappCustomer.TIPO_PARCEIRO,
                "loja_id": None,
                "nome": f"Parceiro #{cid} (não cadastrado)",
                "slug": None,
                "documento": "",
                "ativo": False,
                "quota_numeros": 0,
                "app": "API parceiro",
                "chaves": [],
                "numeros": numeros,
            }
        )

    if orfas:
        clientes.append(
            {
                "id": None,
                "tipo": "orfao",
                "loja_id": None,
                "nome": "Instâncias sem cliente",
                "slug": None,
                "documento": "",
                "ativo": False,
                "quota_numeros": 0,
                "app": "",
                "chaves": [],
                "numeros": orfas,
            }
        )

    conectados = qr = off = desativados = 0
    msgs_total = msgs_24h = msgs_7d = msgs_falhas = msgs_aceitas = 0
    qualidade_total: dict = {}
    for c in clientes:
        for n in c["numeros"]:
            if n["status"] == "connected":
                conectados += 1
            elif n["status"] == "qr_pending":
                qr += 1
            elif n.get("desconexao") == "desativado":
                desativados += 1
            else:
                off += 1
        m = c.get("mensagens")
        if m:
            msgs_total += m.get("tentativas", 0)
            msgs_aceitas += m.get("aceitas", 0)
            msgs_24h += m.get("fixo_24h", 0)
            msgs_7d += m.get("fixo_7d", 0)
            msgs_falhas += m.get("com_falha", 0)
            for k, v in (m.get("qualidade") or {}).items():
                if isinstance(v, int) and not isinstance(v, bool):
                    qualidade_total[k] = qualidade_total.get(k, 0) + v

    return {
        "evolution": evolution,
        "resumo": {
            "clientes": len([c for c in clientes if c["tipo"] != "orfao"]),
            "conectados": conectados,
            "aguardando_qr": qr,
            "desconectados": off,
            "desativados": desativados,
            "periodo_dias": dias,
            "tentativas": msgs_total,
            "tentativas_aceitas": msgs_aceitas,
            "tentativas_com_falha": msgs_falhas,
            "fixo_24h": msgs_24h,
            "fixo_7d": msgs_7d,
            # Só onde há recibo (LWK Saúde). Fora disso: sem confirmação.
            "qualidade_com_recibo": qualidade_total or None,
            "parceiros": len([c for c in clientes if c["tipo"] == WhatsappCustomer.TIPO_PARCEIRO]),
            "mensagens_total": msgs_total,
            "mensagens_24h": msgs_24h,
            "mensagens_7d": msgs_7d,
            "mensagens_falhas": msgs_falhas,
        },
        "clientes": clientes,
    }
