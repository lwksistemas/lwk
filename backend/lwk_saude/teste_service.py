"""Eventos simulados pelo relógio (versão de depuração), para medir o caminho completo sem ocorrência real.

- Só vão para os contatos de teste da conta (LWK_SAUDE_TESTE_CONTATOS="<loja>:<contato>,..."). Sem isso,
  o evento fica só no histórico e nada é enviado.
- A mensagem sai marcada como teste ("não existe ocorrência real").
- FC simulada não vira medição: não entra em gráficos, relatórios nem limites.
"""
from __future__ import annotations

import logging
import os

from django.utils import timezone

logger = logging.getLogger(__name__)


def contatos_de_teste(loja_id: int) -> set[int]:
    bruto = os.getenv("LWK_SAUDE_TESTE_CONTATOS") or ""
    ids = set()
    for parte in bruto.split(","):
        loja, _, contato = parte.strip().partition(":")
        if loja.isdigit() and contato.isdigit() and int(loja) == int(loja_id):
            ids.add(int(contato))
    return ids


def destinos_de_teste(pessoa):
    """Destinos da pessoa limitados aos contatos de teste. None = nenhum configurado (não envia)."""
    from .models import DestinoAlerta

    ids = contatos_de_teste(pessoa.loja_id)
    if not ids:
        return None
    destinos = list(DestinoAlerta.objects.filter(pessoa=pessoa, contato_id__in=ids).select_related("contato"))
    return destinos or None


def tempos_do_aparelho(item: dict) -> dict:
    """Horários que o relógio informou (geração, leitura pelo app, envio). Só ISO, nada mais."""
    return {k: str(item[k])[:40] for k in ("gerado_em", "lido_em", "enfileirado_em", "enviado_em") if item.get(k)}


def rede_do_item(item: dict) -> dict:
    """Rede no instante do evento/leitura e rota do envio, como o relógio informou (só valores conhecidos)."""
    from .estado_relogio import ROTAS

    saida = {}
    for chave_item, chave in (("rede_no_evento", "rede_no_evento"), ("rede_na_leitura", "rede_no_evento"), ("rota_envio", "rota_envio")):
        valor = item.get(chave_item)
        if isinstance(valor, str) and valor in ROTAS and chave not in saida:
            saida[chave] = valor
    if item.get("lido_em"):
        saida["lido_app_em"] = str(item["lido_em"])[:40]
    return saida


def fc_simulada(loja, dispositivo, item: dict, enviado_em) -> dict:
    """FC fora do limite simulada: alerta de teste direto (sem gravar medição)."""
    from .alerta_service import _nome_aparelho, disparar
    from .dispositivo_service import _data

    pessoa = dispositivo.pessoa
    try:
        bpm = float(item.get("valor"))
    except (TypeError, ValueError):
        return {"simulado": False, "motivo": "valor_invalido"}
    em = _data(item.get("inicio")) or timezone.now()
    # Mesma FC simulada reenviada (ex.: dois envios do relógio juntos na volta da internet): um alerta só.
    chave = str(item.get("chave") or "")[:80]
    if chave:
        from django.core.cache import cache

        try:
            if not cache.add(f"lwk_saude:fc_simulada:{dispositivo.id}:{chave}", 1, 24 * 3600):
                return {"simulado": True, "repetido": True}
        except Exception:
            pass  # Redis fora: prefere alertar (pode repetir) a perder o teste.
    tipo = "fc_baixa" if pessoa.fc_minima and bpm < pessoa.fc_minima else "fc_alta"
    destinos = destinos_de_teste(pessoa)
    alerta = disparar(
        loja, pessoa, tipo, f"{int(bpm)} bpm", em, recebido_em=timezone.now(),
        destinos=destinos or [], enviado_aparelho_em=enviado_em, enviar=destinos is not None,
        extra={
            "teste": True, "simulado": True, "dispositivo": _nome_aparelho(dispositivo, "relogio"),
            "dispositivo_ids": [dispositivo.id], "tempos_aparelho": {**tempos_do_aparelho(item), "enviado_em": str(enviado_em or "")},
            **rede_do_item(item),
        },
    )
    logger.info("LWK Saúde: FC simulada loja=%s alerta=%s enviado=%s", loja.id, alerta.id, destinos is not None)
    return {"simulado": True, "alerta": alerta.id, "enviado": destinos is not None}


# --- Modo de teste da conta: avisos técnicos só aos contatos de teste, com prazo ---------------

CHAVE_MODO = "lwk_saude:modo_teste:{}:{}"
# Sessão do modo (início, fim, responsável, contatos). Fica depois do fim para a checagem de encerramento.
CHAVE_SESSAO = "lwk_saude:modo_teste_sessao:{}:{}"
MODO_MAXIMO_MIN = 240
# Gravidade dos avisos técnicos durante o modo de teste:
# - GRAVES (o monitoramento fica totalmente comprometido): só ficam retidos se o teste DECLAROU que vai provocar
#   essa falha (falhas_previstas), e no máximo RETENCAO_GRAVE_MIN. Falha grave não prevista vai a todos na hora.
# - LEVES (bateria): retidos no máximo RETENCAO_MAXIMA_MIN.
TECNICOS_GRAVES = frozenset({"sem_comunicacao", "sem_sinal", "relogio_sem_sinal", "celular_sem_sinal", "sem_medicao"})
RETENCAO_GRAVE_MIN = 15
RETENCAO_MAXIMA_MIN = 30


def _auditar(acao: str, loja_id: int, pessoa_id: int, **detalhes) -> None:
    """Registro permanente das ativações e encerramentos (sem dado de saúde: só ids, horários e responsável)."""
    try:
        from superadmin.models import AuditLog

        AuditLog.objects.create(
            acao="outro", usuario_nome=str(detalhes.get("responsavel") or "")[:200],
            descricao=f"LWK Saúde: modo de teste {acao} (loja {loja_id}, pessoa {pessoa_id})"[:500],
            detalhes={"tipo": "lwk_saude_modo_teste", "acao": acao, "loja_id": loja_id, "pessoa_id": pessoa_id, **detalhes},
        )
    except Exception:
        logger.exception("LWK Saúde: auditoria do modo de teste não gravada")


def ativar_modo_teste(loja_id: int, pessoa_id: int, minutos: int = 120, responsavel: str = "", falhas_previstas=None):
    """falhas_previstas: avisos técnicos GRAVES que o teste vai provocar de propósito (ex.: desligar a internet do
    relógio = relogio_sem_sinal). Só esses podem ficar retidos; qualquer outra falha grave vai a todos na hora."""
    from datetime import timedelta

    from django.core.cache import cache

    from .entrega_service import TIPOS_TECNICOS

    minutos = max(1, min(int(minutos), MODO_MAXIMO_MIN))
    agora = timezone.now()
    ate = agora + timedelta(minutes=minutos)
    anterior = sessao_modo_teste(loja_id, pessoa_id) or {}
    previstas = anterior.get("falhas_previstas") or []
    if falhas_previstas is not None:
        previstas = sorted({t for t in falhas_previstas if t in TIPOS_TECNICOS})
    sessao = {
        # Prorrogação mantém o início original (os avisos retidos contam desde lá).
        "inicio": anterior.get("inicio") or agora.isoformat(),
        "ate": ate.isoformat(),
        "responsavel": (responsavel or anterior.get("responsavel") or "manutenção (comando)")[:120],
        "contatos_teste": sorted(contatos_de_teste(loja_id)),
        "falhas_previstas": previstas,
    }
    cache.set(CHAVE_MODO.format(loja_id, pessoa_id), ate.isoformat(), minutos * 60)
    cache.set(CHAVE_SESSAO.format(loja_id, pessoa_id), sessao, (minutos + 7 * 24 * 60) * 60)
    logger.warning("LWK Saúde: MODO DE TESTE ligado loja=%s pessoa=%s até %s", loja_id, pessoa_id, ate.isoformat())
    _auditar("prorrogado" if anterior else "ativado", loja_id, pessoa_id, **sessao)
    return ate


def desativar_modo_teste(loja_id: int, pessoa_id: int, responsavel: str = "") -> None:
    """Encerramento manual. A checagem dos avisos técnicos reais retidos roda na próxima rodada (até 1 min)."""
    from django.core.cache import cache

    cache.delete(CHAVE_MODO.format(loja_id, pessoa_id))
    logger.warning("LWK Saúde: modo de teste desligado loja=%s pessoa=%s", loja_id, pessoa_id)
    _auditar("encerrado_manual", loja_id, pessoa_id, responsavel=responsavel or "manutenção (comando)", em=timezone.now().isoformat())


def sessao_modo_teste(loja_id: int, pessoa_id: int) -> dict | None:
    from django.core.cache import cache

    try:
        s = cache.get(CHAVE_SESSAO.format(loja_id, pessoa_id))
    except Exception:
        return None
    return s if isinstance(s, dict) else None


def modo_teste_ate(loja_id: int, pessoa_id: int):
    from django.core.cache import cache
    from django.utils.dateparse import parse_datetime

    try:
        ate = parse_datetime(cache.get(CHAVE_MODO.format(loja_id, pessoa_id)) or "")
    except Exception:
        return None  # sem Redis: modo desligado (falha para o lado seguro: todos recebem)
    return ate if ate and ate > timezone.now() else None


def situacao_modo_teste(pessoa) -> dict:
    """Para o painel do LWK Saúde: indicador visível, início, fim, responsável e contatos de teste."""
    from .models import ContatoAlerta

    ate = modo_teste_ate(pessoa.loja_id, pessoa.id)
    s = sessao_modo_teste(pessoa.loja_id, pessoa.id) or {}
    if ate is None:
        return {"ativo": False}
    ids = s.get("contatos_teste") or sorted(contatos_de_teste(pessoa.loja_id))
    return {
        "ativo": True, "inicio": s.get("inicio"), "ate": ate.isoformat(), "responsavel": s.get("responsavel") or "",
        "contatos_teste": list(ContatoAlerta.objects.filter(id__in=ids).values_list("nome", flat=True)),
        "falhas_previstas": s.get("falhas_previstas") or [],
        "retencao_maxima_min": RETENCAO_MAXIMA_MIN,
        "retencao_grave_min": RETENCAO_GRAVE_MIN,
    }


def _ainda_ativo(alerta) -> bool:
    """O aviso técnico retido ainda descreve uma situação real em andamento?"""
    from .entrega_service import ORIGINAL_DO_RESTABELECIMENTO, TIPOS_INFORMATIVOS
    from .models import AlertaEnviado

    if alerta.tipo in TIPOS_INFORMATIVOS:
        return False  # "restabelecido" isolado só confunde quem não recebeu o aviso original
    if alerta.ocorrencia_id:
        return alerta.ocorrencia.encerrada_em is None
    restauro = [r for r, originais in ORIGINAL_DO_RESTABELECIMENTO.items() if alerta.tipo in originais]
    return not AlertaEnviado.objects.filter(pessoa_id=alerta.pessoa_id, tipo__in=restauro, criado_em__gt=alerta.criado_em).exists()


def revisar_modo_teste(loja, pessoa) -> int:
    """Rodada de 1 min (dentro da conta). Libera para TODOS os contatos os avisos técnicos REAIS retidos que:
    - continuam ativos há mais de RETENCAO_MAXIMA_MIN (falha prolongada não fica oculta), ou
    - continuam ativos quando o modo termina (manual ou por expiração).
    Devolve quantos avisos foram liberados."""
    from datetime import timedelta

    from django.core.cache import cache
    from django.db.models import Q

    from .entrega_service import criar_envios, despachar
    from .models import AlertaEnviado, DestinoAlerta

    sessao = sessao_modo_teste(loja.id, pessoa.id)
    if not sessao:
        return 0
    agora = timezone.now()
    ativo = modo_teste_ate(loja.id, pessoa.id) is not None
    inicio = sessao.get("inicio") or agora.isoformat()
    retidos = (
        AlertaEnviado.objects.filter(pessoa=pessoa, criado_em__gte=inicio)
        .filter(contexto__contains={"modo_teste": True})
        .exclude(contexto__has_key="modo_teste_liberado")
        .exclude(Q(contexto__has_key="simulado") | Q(tipo="teste"))
        .select_related("ocorrencia")
        .order_by("criado_em")
    )
    liberados = resolvidos = 0
    for alerta in retidos:
        if ativo and agora - alerta.criado_em < timedelta(minutes=_prazo_retencao(alerta)):
            continue
        if _ainda_ativo(alerta):
            destinos = list(DestinoAlerta.objects.filter(pessoa=pessoa).select_related("contato"))
            novos = criar_envios(alerta, destinos)  # só cria o que falta (quem já recebeu não recebe de novo)
            if novos:
                despachar(loja, alerta, novos)
            alerta.contexto = {**(alerta.contexto or {}), "modo_teste_liberado": {"em": agora.isoformat(), "envios": len(novos)}}
            liberados += 1
        else:
            alerta.contexto = {**(alerta.contexto or {}), "modo_teste_liberado": {"em": agora.isoformat(), "resolvido": True}}
            resolvidos += 1
        alerta.save(update_fields=["contexto"])
    if not ativo:
        cache.delete(CHAVE_SESSAO.format(loja.id, pessoa.id))
        _auditar("checagem_de_encerramento", loja.id, pessoa.id, inicio=inicio, fim=sessao.get("ate"),
                 avisos_liberados=liberados, avisos_ja_resolvidos=resolvidos, em=agora.isoformat())
    elif liberados:
        _auditar("aviso_prolongado_liberado", loja.id, pessoa.id, avisos_liberados=liberados, em=agora.isoformat())
    if liberados:
        logger.warning("LWK Saúde: modo de teste liberou %s aviso(s) técnico(s) real(is) loja=%s pessoa=%s", liberados, loja.id, pessoa.id)
    return liberados


def destinos_em_modo_teste(pessoa):
    """None = modo desligado (envia a todos). Lista (pode ser vazia) = só estes contatos de teste."""
    if modo_teste_ate(pessoa.loja_id, pessoa.id) is None:
        return None
    return destinos_de_teste(pessoa) or []


def retencao_do_aviso(pessoa, tipo: str) -> tuple[list | None, str]:
    """Decide se um aviso técnico/informativo REAL fica retido no modo de teste.
    Devolve (destinos_de_teste | None, classe). None = vai a todos os contatos agora."""
    from .entrega_service import ORIGINAL_DO_RESTABELECIMENTO, TIPOS_INFORMATIVOS
    from .models import AlertaEnviado

    limitado = destinos_em_modo_teste(pessoa)
    if not limitado:
        return None, ""  # modo desligado ou sem contato de teste: ninguém fica sem aviso
    sessao = sessao_modo_teste(pessoa.loja_id, pessoa.id) or {}
    if tipo in TECNICOS_GRAVES:
        if tipo not in (sessao.get("falhas_previstas") or []):
            return None, "grave_nao_prevista"  # falha real inesperada: nunca fica oculta
        return limitado, "grave_prevista"
    if tipo in TIPOS_INFORMATIVOS:
        # "Restabelecido": segue o aviso original. Se o original foi a todos (ou foi liberado), este também vai.
        originais = ORIGINAL_DO_RESTABELECIMENTO.get(tipo, ())
        original = AlertaEnviado.objects.filter(pessoa=pessoa, tipo__in=originais).order_by("-criado_em").only("contexto").first()
        ctx = (original.contexto or {}) if original is not None else {}
        if original is None or not ctx.get("modo_teste") or ctx.get("modo_teste_liberado"):
            return None, "informativo_de_aviso_enviado"
        return limitado, "informativo"
    return limitado, "leve"


def _prazo_retencao(alerta) -> int:
    classe = (alerta.contexto or {}).get("modo_teste_classe")
    return RETENCAO_GRAVE_MIN if classe == "grave_prevista" or alerta.tipo in TECNICOS_GRAVES else RETENCAO_MAXIMA_MIN
