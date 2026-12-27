"""Áreas seguras: decisão dentro/fora, horários, acompanhamento reforçado e configuração do relógio.

Regras:
- Saída "de todas as áreas" (regra original): avisa quando a pessoa estava dentro (ou ainda indefinido)
  e uma posição mostra, COM CERTEZA, que está fora de todas as áreas vigentes (distância − precisão > raio).
- Saída "desta área" (saida_individual): avisa ao sair dela mesmo estando dentro de outra.
- Fim do horário, pausa, edição ou exclusão da área NÃO é saída: o estado vira "neutro" sem aviso.
- Posição mais velha que a que decidiu o estado não muda o estado. Se ela prova uma saída ainda não avisada, o contato é avisado mesmo assim.
- Transições gravadas com UPDATE condicional: dois processos nunca avisam a mesma saída (atômico no banco).
- Posição imprecisa: se for claramente fora, decide; se ficar em dúvida, pede posição nova ao relógio.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .models import AreaSegura, PessoaMonitorada

logger = logging.getLogger(__name__)

# Frequência de localização por pessoa. "aviso" = prazo proposto do aviso de localização indisponível.
MODOS = {
    "economico": {"intervalo_s": 15 * 60, "aviso_min": 30, "nome": "Econômico"},
    "padrao": {"intervalo_s": 5 * 60, "aviso_min": 10, "nome": "Padrão"},
    "reforcado": {"intervalo_s": 60, "aviso_min": 3, "nome": "Segurança reforçada"},
}
REFORCO_INTERVALOS = (15, 30, 60)
REFORCO_DURACOES = (15, 30, 60)
CHAVE_PEDIR_POSICAO = "lwk_saude:pedir_posicao:{}:{}"


def modo(pessoa) -> dict:
    return MODOS.get(getattr(pessoa, "localizacao_modo", "") or "economico", MODOS["economico"])


# --- Horário de cada área -----------------------------------------------------------------

def vigente(area: AreaSegura, agora=None) -> bool:
    """A área vale agora? (ativa, dia da semana e horário; horário que vira a meia-noite é aceito)."""
    if not area.ativo:
        return False
    local = timezone.localtime(agora or timezone.now())
    if area.dias and local.weekday() not in area.dias:
        # Horário que começou ontem e vira a meia-noite ainda vale hoje cedo.
        if not (area.hora_inicio and area.hora_fim and area.hora_fim < area.hora_inicio
                and (local.weekday() - 1) % 7 in area.dias and local.time() < area.hora_fim):
            return False
    if area.hora_inicio and area.hora_fim:
        t = local.time()
        if area.hora_inicio <= area.hora_fim:
            return area.hora_inicio <= t < area.hora_fim
        return t >= area.hora_inicio or t < area.hora_fim
    return True


# --- Decisão --------------------------------------------------------------------------------

def _mudar_estado(pessoa, de: tuple, para: dict) -> bool:
    """UPDATE condicional: só um processo muda o estado (e só ele avisa)."""
    estado, em = de
    n = PessoaMonitorada.objects.filter(id=pessoa.id, area_estado=estado, area_estado_em=em).update(**para)
    if n:
        for k, v in para.items():
            setattr(pessoa, k, v)
    return bool(n)


def neutralizar(pessoa, motivo: str) -> None:
    """Área deixou de valer (horário, pausa, edição, exclusão): sem aviso de saída."""
    if pessoa.area_estado in ("dentro", "fora"):
        _mudar_estado(pessoa, (pessoa.area_estado, pessoa.area_estado_em), {
            "area_estado": "neutro", "area_atual": None, "fora_da_area_desde": None,
        })
        logger.info("LWK Saúde: estado da área neutro pessoa=%s motivo=%s", pessoa.id, motivo)


def area_alterada(area: AreaSegura) -> None:
    """Chamada ao editar, pausar ou excluir uma área: zera o estado ligado a ela, sem aviso."""
    AreaSegura.objects.filter(id=area.id).update(dentro_desde=None)
    pessoa = PessoaMonitorada.objects.filter(id=area.pessoa_id).first()
    if pessoa is not None and (pessoa.area_atual_id == area.id or pessoa.area_estado == "fora"):
        neutralizar(pessoa, f"área {area.id} alterada")


def _extra_saida(pessoa, area, dist, pos) -> dict:
    from .localizacao_service import distancia_texto, endereco_em_cache, link_mapa

    return {
        "area": area.nome,
        "area_id": area.id,
        "distancia_m": round(dist),
        "distancia": distancia_texto(dist),
        "limite": distancia_texto(area.raio_m),
        "precisao_m": pos.precisao_m,
        "latitude": round(pos.latitude, 6),
        "longitude": round(pos.longitude, 6),
        "posicao_id": pos.id,
        # Endereço só do cache: a consulta na internet não fica no caminho do alerta.
        "endereco": endereco_em_cache(pos.latitude, pos.longitude),
        "mapa": link_mapa(pos.latitude, pos.longitude),
        "recebido_em": pos.recebido_em,
    }


def verificar(pessoa, agora) -> list[tuple]:
    """Candidatos (tipo, valor, momento, recebido_em, extra) para alerta_service. Vazio se nada mudou."""
    from .localizacao_service import POSICAO_VALIDA, distancia_m, ultima

    if not pessoa.localizacao_ativa:
        return []
    todas = list(AreaSegura.objects.filter(pessoa=pessoa, ativo=True))
    vigentes = [a for a in todas if vigente(a, agora)]
    # Áreas individuais que deixaram de valer: zera sem aviso.
    for a in todas:
        if a.saida_individual and a.dentro_desde and a not in vigentes:
            AreaSegura.objects.filter(id=a.id).update(dentro_desde=None)
    if not vigentes:
        neutralizar(pessoa, "nenhuma área vigente")
        return []
    if pessoa.area_atual_id and pessoa.area_atual_id not in {a.id for a in vigentes}:
        neutralizar(pessoa, "área atual deixou de valer")
    pos = ultima(pessoa)
    if pos is None or agora - pos.momento > POSICAO_VALIDA:
        return saidas_atrasadas(pessoa, agora)
    if pessoa.area_estado_em and pos.momento <= pessoa.area_estado_em:
        # A mais nova já decidiu o estado. Uma posição que chegou depois ainda pode
        # provar uma saída que ficou sem aviso.
        return saidas_atrasadas(pessoa, agora)
    erro = pos.precisao_m or 0
    medidas = [(distancia_m(pos.latitude, pos.longitude, a.latitude, a.longitude), a) for a in vigentes]
    dentro = [(d, a) for d, a in medidas if d <= a.raio_m and erro <= a.raio_m / 2]
    fora_certo = all(d - erro > a.raio_m for d, a in medidas)
    candidatos = []
    de = (pessoa.area_estado, pessoa.area_estado_em)

    if fora_certo and pessoa.area_estado != "fora":
        anterior = next((a for a in vigentes if a.id == pessoa.area_atual_id), None)
        avisar = pessoa.area_estado != "neutro" and (anterior.avisar_saida if anterior else any(a.avisar_saida for a in vigentes))
        if _mudar_estado(pessoa, de, {"area_estado": "fora", "area_estado_em": pos.momento, "area_atual": None, "fora_da_area_desde": pos.momento}):
            if avisar:
                d, area = (next(((d, a) for d, a in medidas if a.id == anterior.id), None) if anterior else None) or min(medidas, key=lambda m: m[0] - m[1].raio_m)
                candidatos.append(("fora_area", f"{round(d)} m de {area.nome}", pos.momento, pos.recebido_em, _extra_saida(pessoa, area, d, pos)))
    elif dentro:
        d, area = min(dentro, key=lambda m: m[0])
        if pessoa.area_estado != "dentro" or pessoa.area_atual_id != area.id:
            voltou = pessoa.area_estado == "fora"
            if _mudar_estado(pessoa, de, {"area_estado": "dentro", "area_estado_em": pos.momento, "area_atual": area, "fora_da_area_desde": None}):
                if voltou and area.avisar_retorno:
                    from .localizacao_service import endereco_em_cache, link_mapa

                    candidatos.append(("voltou_area", area.nome, pos.momento, pos.recebido_em, {
                        "area": area.nome, "area_id": area.id, "precisao_m": pos.precisao_m,
                        "endereco": endereco_em_cache(pos.latitude, pos.longitude), "mapa": link_mapa(pos.latitude, pos.longitude),
                    }))
        else:
            PessoaMonitorada.objects.filter(id=pessoa.id, area_estado_em=pessoa.area_estado_em).update(area_estado_em=pos.momento)
    elif not fora_certo:
        # Em dúvida (perto do limite ou precisão ruim): pede posição nova ao relógio no próximo envio.
        pedir_posicao(pessoa, "precisao_insuficiente")

    # Saída desta área (individual), mesmo dentro de outra.
    ja_avisada = {c[4].get("area_id") for c in candidatos if c[0] == "fora_area"}
    for d, a in medidas:
        if not a.saida_individual:
            continue
        if d <= a.raio_m and erro <= a.raio_m / 2 and not a.dentro_desde:
            AreaSegura.objects.filter(id=a.id, dentro_desde__isnull=True).update(dentro_desde=pos.momento)
        elif d - erro > a.raio_m and a.dentro_desde and a.dentro_desde < pos.momento:
            if AreaSegura.objects.filter(id=a.id, dentro_desde=a.dentro_desde).update(dentro_desde=None) and a.avisar_saida and a.id not in ja_avisada:
                candidatos.append(("fora_area", f"{round(d)} m de {a.nome}", pos.momento, pos.recebido_em, {**_extra_saida(pessoa, a, d, pos), "individual": True}))
    for tipo, _v, _m, _r, extra in candidatos:
        if tipo == "fora_area":
            area = next((a for a in vigentes if a.id == extra.get("area_id")), None)
            if ativar_reforco(pessoa, f"Saída da área {extra.get('area')}", area):
                extra["reforco_ate"] = pessoa.reforco_ate
    candidatos += saidas_atrasadas(pessoa, agora)
    candidatos += parada_fora(pessoa, pos, agora)
    candidatos += trajeto_fora(pessoa, pos, agora, {c[0] for c in candidatos})
    return candidatos


# No trajeto, um link novo a cada 5 minutos se a pessoa se deslocou. Parada no mesmo ponto não repete.
TRAJETO_CADA = timedelta(minutes=5)

# Permanência fora da área: dois horários diferentes, perto um do outro, por este tempo.
PARADA_RAIO_M = 100
PARADA_MIN = timedelta(minutes=5)
PARADA_JANELA = timedelta(minutes=40)
# Outro aviso de parada só se o ponto novo estiver mais longe que isto do último aviso.
PARADA_IGUAL_M = 150


def _fora_com_certeza(pos, areas) -> tuple | None:
    """(distância, área mais próxima) se a posição está fora de todas. Senão None."""
    from .localizacao_service import distancia_m

    if not areas:
        return None
    erro = pos.precisao_m or 0
    medidas = [(distancia_m(pos.latitude, pos.longitude, a.latitude, a.longitude), a) for a in areas]
    if not all(d - erro > a.raio_m for d, a in medidas):
        return None
    return min(medidas, key=lambda m: m[0] - m[1].raio_m)


def _ja_avisou_saida(pessoa, momento) -> bool:
    from .models import AlertaEnviado

    return AlertaEnviado.objects.filter(
        pessoa=pessoa,
        tipo="fora_area",
        medido_em__gte=momento - timedelta(minutes=30),
        medido_em__lte=momento + timedelta(minutes=30),
    ).exists()


def saidas_atrasadas(pessoa, agora) -> list[tuple]:
    """Posição que chegou depois e prova uma saída ainda não avisada.

    Não altera o estado atual: uma posição mais nova já pode ter mostrado a volta.
    """
    if not pessoa.localizacao_ativa or not pessoa.area_estado_em:
        return []
    from .models import Localizacao

    # Janela de um dia: a saída de ontem que chegou atrasada ainda é avisada uma vez.
    recebidas = Localizacao.objects.filter(
        pessoa=pessoa,
        recebido_em__gte=agora - timedelta(hours=24),
        momento__lt=pessoa.area_estado_em,
        momento__gte=agora - timedelta(hours=24),
    ).order_by("momento")
    vistos: set = set()
    for pos in recebidas:
        if pos.momento in vistos:
            continue
        vistos.add(pos.momento)
        areas = [a for a in AreaSegura.objects.filter(pessoa=pessoa, ativo=True) if vigente(a, pos.momento)]
        achado = _fora_com_certeza(pos, areas)
        if achado is None:
            continue
        d, area = achado
        if not area.avisar_saida or _ja_avisou_saida(pessoa, pos.momento):
            continue
        extra = _extra_saida(pessoa, area, d, pos)
        extra["atrasada"] = True
        if pessoa.area_estado == "dentro":
            extra["ja_voltou"] = True
        return [("fora_area", f"{round(d)} m de {area.nome}", pos.momento, pos.recebido_em, extra)]
    return []


def parada_fora(pessoa, pos, agora) -> list[tuple]:
    """Avisa uma vez quando a pessoa permanece parada num endereço fora da área segura."""
    if pessoa.area_estado != "fora" or not getattr(pessoa, "fora_da_area_desde", None) or pos is None:
        return []
    if pos.momento < pessoa.fora_da_area_desde:
        return []
    from .localizacao_service import distancia_m, endereco_da_posicao
    from .models import AlertaEnviado, Localizacao

    areas = [a for a in AreaSegura.objects.filter(pessoa=pessoa, ativo=True) if vigente(a, pos.momento)]
    achado = _fora_com_certeza(pos, areas)
    if achado is None:
        return []
    inicio = pos.momento - PARADA_JANELA
    grupo = []
    vistos: set = set()
    for p in Localizacao.objects.filter(pessoa=pessoa, momento__gte=inicio, momento__lte=pos.momento).order_by("-momento"):
        if p.momento in vistos:
            continue
        vistos.add(p.momento)
        if distancia_m(p.latitude, p.longitude, pos.latitude, pos.longitude) > PARADA_RAIO_M:
            break
        if _fora_com_certeza(p, areas) is None:
            break
        grupo.append(p)
    if len(grupo) < 2 or grupo[0].momento - grupo[-1].momento < PARADA_MIN:
        return []
    d, area = achado
    ultimo = (
        AlertaEnviado.objects.filter(pessoa=pessoa, tipo="parou_fora", medido_em__gte=pessoa.fora_da_area_desde)
        .order_by("-medido_em")
        .first()
    )
    if ultimo is not None:
        loc = (ultimo.contexto or {}).get("localizacao") or {}
        lat, lon = loc.get("latitude"), loc.get("longitude")
        if lat is not None and lon is not None and distancia_m(lat, lon, pos.latitude, pos.longitude) <= PARADA_IGUAL_M:
            return []
    extra = _extra_saida(pessoa, area, d, pos)
    extra["endereco"] = endereco_da_posicao(pos.latitude, pos.longitude) or extra.get("endereco") or ""
    extra["parado_min"] = max(1, round((grupo[0].momento - grupo[-1].momento).total_seconds() / 60))
    return [("parou_fora", area.nome, pos.momento, pos.recebido_em, extra)]


def trajeto_fora(pessoa, pos, agora, ja_nesta_rodada: set) -> list[tuple]:
    """Enquanto está fora, manda o link de 5 em 5 minutos se o ponto mudou. O mesmo lugar não repete."""
    if pessoa.area_estado != "fora" or not getattr(pessoa, "fora_da_area_desde", None) or pos is None:
        return []
    if pos.momento < pessoa.fora_da_area_desde or ja_nesta_rodada & {"fora_area", "parou_fora"}:
        return []
    from .localizacao_service import distancia_m
    from .models import AlertaEnviado

    areas = [a for a in AreaSegura.objects.filter(pessoa=pessoa, ativo=True) if vigente(a, pos.momento)]
    achado = _fora_com_certeza(pos, areas)
    if achado is None:
        return []
    ultimo = (
        AlertaEnviado.objects.filter(
            pessoa=pessoa,
            tipo__in=("fora_area", "parou_fora", "trajeto_fora"),
            medido_em__gte=pessoa.fora_da_area_desde,
        )
        .order_by("-medido_em")
        .first()
    )
    if ultimo is None or pos.momento - ultimo.medido_em < TRAJETO_CADA:
        return []
    loc = (ultimo.contexto or {}).get("localizacao") or {}
    lat, lon = loc.get("latitude"), loc.get("longitude")
    if lat is not None and lon is not None and distancia_m(lat, lon, pos.latitude, pos.longitude) <= PARADA_RAIO_M:
        return []
    d, area = achado
    return [("trajeto_fora", area.nome, pos.momento, pos.recebido_em, _extra_saida(pessoa, area, d, pos))]


# --- Posição nova sob demanda -----------------------------------------------------------------

def pedir_posicao(pessoa, motivo: str) -> None:
    try:
        cache.set(CHAVE_PEDIR_POSICAO.format(pessoa.loja_id, pessoa.id), motivo, 10 * 60)
    except Exception:
        pass


def precisa_posicao(pessoa) -> str:
    """Lido (e limpo) na resposta ao relógio."""
    try:
        chave = CHAVE_PEDIR_POSICAO.format(pessoa.loja_id, pessoa.id)
        motivo = cache.get(chave) or ""
        if motivo:
            cache.delete(chave)
        return motivo
    except Exception:
        return ""


def precisao_insuficiente_agora(pessoa, pos) -> bool:
    """Rápido, na chegada da posição: está em dúvida para alguma área vigente?"""
    from .localizacao_service import distancia_m

    if pos is None or pos.precisao_m is None:
        return False
    for a in AreaSegura.objects.filter(pessoa=pessoa, ativo=True):
        if not vigente(a):
            continue
        d = distancia_m(pos.latitude, pos.longitude, a.latitude, a.longitude)
        if not (d - pos.precisao_m > a.raio_m) and not (d <= a.raio_m and pos.precisao_m <= a.raio_m / 2):
            return True
    return False


# Uma posição em dúvida pede outra leitura. Sem esta espera, o relógio manda de novo na hora
# e o ciclo enche o limite de envios: a posição seguinte é recusada e o contato não é avisado.
ESPERA_POSICAO_INCERTA = 5 * 60


def pedir_se_incerta(pessoa, pos) -> bool:
    """True no máximo uma vez a cada 5 minutos, mesmo que a dúvida continue."""
    if not precisao_insuficiente_agora(pessoa, pos):
        return False
    chave = f"lwk_saude:pedir_incerta:{pessoa.loja_id}:{pessoa.id}"
    try:
        if cache.get(chave):
            return False
        cache.set(chave, 1, ESPERA_POSICAO_INCERTA)
    except Exception:
        return False
    return True


# --- Acompanhamento reforçado ------------------------------------------------------------------

def reforco_ativo(pessoa, agora=None) -> bool:
    return bool(pessoa.reforco_ate and pessoa.reforco_ate > (agora or timezone.now()))


def ativar_reforco(pessoa, motivo: str, area=None) -> bool:
    if not pessoa.reforco_ligado or (area is not None and not area.reforco):
        return False
    agora = timezone.now()
    ate = agora + timedelta(minutes=pessoa.reforco_duracao_min or 30)
    PessoaMonitorada.objects.filter(id=pessoa.id).update(reforco_desde=agora, reforco_ate=ate, reforco_motivo=motivo[:120])
    pessoa.reforco_desde, pessoa.reforco_ate, pessoa.reforco_motivo = agora, ate, motivo[:120]
    _auditar(pessoa, "reforco_ativado", motivo=motivo, ate=ate.isoformat())
    return True


def encerrar_reforco(pessoa, quem: str, motivo: str = "encerrado pelo responsável") -> None:
    if not reforco_ativo(pessoa):
        return
    PessoaMonitorada.objects.filter(id=pessoa.id).update(reforco_ate=timezone.now())
    pessoa.reforco_ate = timezone.now()
    _auditar(pessoa, "reforco_encerrado", responsavel=quem, motivo=motivo)


def encerrar_reforco_se_voltou(pessoa) -> None:
    if reforco_ativo(pessoa) and pessoa.area_estado == "dentro":
        encerrar_reforco(pessoa, "sistema", "voltou à área segura")


def _auditar(pessoa, acao: str, **detalhes) -> None:
    try:
        from superadmin.models import AuditLog

        AuditLog.objects.create(
            acao="outro", usuario_nome=str(detalhes.get("responsavel") or "")[:200],
            descricao=f"LWK Saúde: {acao} (loja {pessoa.loja_id}, pessoa {pessoa.id})"[:500],
            detalhes={"tipo": "lwk_saude_localizacao", "acao": acao, "loja_id": pessoa.loja_id, "pessoa_id": pessoa.id,
                      **{k: str(v)[:200] for k, v in detalhes.items()}},
        )
    except Exception:
        logger.exception("LWK Saúde: auditoria de localização não gravada")


# --- Configuração enviada ao relógio -------------------------------------------------------------

def config_relogio(pessoa) -> dict:
    """O que o relógio aplica: intervalo, reforço e áreas (para detectar a saída nele mesmo)."""
    agora = timezone.now()
    reforco = reforco_ativo(pessoa, agora)
    areas = [
        {
            "id": a.id, "latitude": a.latitude, "longitude": a.longitude, "raio_m": a.raio_m,
            "dias": a.dias or [], "hora_inicio": a.hora_inicio.strftime("%H:%M") if a.hora_inicio else "",
            "hora_fim": a.hora_fim.strftime("%H:%M") if a.hora_fim else "", "avisar_saida": a.avisar_saida,
            "individual": a.saida_individual, "reforco": a.reforco,
        }
        for a in AreaSegura.objects.filter(pessoa=pessoa, ativo=True).order_by("id")
    ] if pessoa.localizacao_ativa else []
    base = {
        "modo": pessoa.localizacao_modo or "economico",
        "intervalo_s": modo(pessoa)["intervalo_s"],
        "areas": areas,
        "reforco": {"intervalo_s": pessoa.reforco_intervalo_s, "ate": pessoa.reforco_ate.isoformat()} if reforco else None,
        # Para o relógio já começar o reforço na saída detectada nele (sem esperar o servidor responder).
        "reforco_padrao": {
            "ligado": bool(pessoa.reforco_ligado), "intervalo_s": pessoa.reforco_intervalo_s, "duracao_min": pessoa.reforco_duracao_min,
            "areas": [a["id"] for a in areas if a.get("reforco")],
        },
    }
    base["versao"] = hashlib.sha256(json.dumps(base, sort_keys=True).encode()).hexdigest()[:12]
    return base


def situacao_config(pessoa, relogio) -> dict:
    """Configuração salva x aplicada no relógio (para o painel)."""
    salva = config_relogio(pessoa)
    aplicada = (relogio.config_local_aplicada or {}) if relogio else {}
    if not relogio:
        estado = "sem_relogio"
    elif aplicada.get("versao") == salva["versao"]:
        estado = "aplicada"
    else:
        estado = "aguardando"
    return {
        "estado": estado,
        "versao": salva["versao"],
        "intervalo_configurado_s": salva["intervalo_s"],
        "intervalo_aplicado_s": aplicada.get("intervalo_s"),
        "aplicada_em": aplicada.get("em"),
    }


def estatisticas_24h(pessoa) -> dict:
    """Intervalo real entre posições nas últimas 24 h (mediana e maior) e a última posição."""
    from statistics import median

    from .models import Localizacao

    desde = timezone.now() - timedelta(hours=24)
    momentos = list(Localizacao.objects.filter(pessoa=pessoa, momento__gte=desde).order_by("momento").values_list("momento", flat=True))
    gaps = [(b - a).total_seconds() for a, b in zip(momentos, momentos[1:])]
    return {
        "posicoes": len(momentos),
        "intervalo_mediano_s": round(median(gaps)) if gaps else None,
        "intervalo_maior_s": round(max(gaps)) if gaps else None,
        "ultima_em": momentos[-1].isoformat() if momentos else None,
    }


# --- Estado da localização (painel) ---------------------------------------------------------------

def estado_localizacao(pessoa, relogio, pos, agora=None) -> dict:
    """dentro | fora | desatualizada | indisponivel | sem_comunicacao | desligada."""
    from .estado_relogio import SEM_SINAL

    agora = agora or timezone.now()
    if not pessoa.localizacao_ativa:
        return {"estado": "desligada"}
    if relogio is None or relogio.ultimo_contato_em is None or agora - relogio.ultimo_contato_em > SEM_SINAL:
        return {"estado": "sem_comunicacao", "desde": relogio.ultimo_contato_em.isoformat() if relogio and relogio.ultimo_contato_em else None}
    limite = timedelta(seconds=max(10 * 60, 2 * modo(pessoa)["intervalo_s"]))
    if pos is None:
        return {"estado": "indisponivel", "motivo": "permissao" if relogio.localizacao_permitida is False else ""}
    if agora - pos.momento > limite:
        return {"estado": "desatualizada", "desde": pos.momento.isoformat()}
    if pessoa.area_estado == "fora":
        return {"estado": "fora", "desde": pessoa.fora_da_area_desde.isoformat() if pessoa.fora_da_area_desde else None}
    if pessoa.area_estado == "dentro" and pessoa.area_atual_id:
        return {"estado": "dentro", "area": pessoa.area_atual.nome if pessoa.area_atual else ""}
    return {"estado": "sem_area"}


def prazo_sem_posicao(pessoa, agora=None) -> timedelta:
    """Quanto tempo sem uma posição chegar ao servidor antes de avisar.

    O relógio captura e só depois envia. Contar a hora da captura faz um envio normal
    virar "indisponível" e, um minuto depois, "restabelecida". O prazo do modo começa
    na chegada e ganha mais um intervalo de folga. No acompanhamento reforçado vale
    o prazo curto, também pela chegada.
    """
    if reforco_ativo(pessoa, agora):
        return timedelta(seconds=max(3 * (pessoa.reforco_intervalo_s or 30), 120))
    info = modo(pessoa)
    return timedelta(minutes=info["aviso_min"]) + timedelta(seconds=info["intervalo_s"])


def decisao_sem_localizacao(chegada, momento, agora, prazo, avisado):
    """'sem', 'ok' ou None. None não gera mensagem.

    chegada: quando a última posição chegou ao servidor (ou a autorização, se nunca houve).
    momento: hora da captura. Ponto anterior ao aviso não encerra o alerta.
    """
    if chegada is None:
        return None
    sem = agora - chegada > prazo
    if sem and not avisado:
        return "sem"
    if not sem and avisado and momento is not None and momento > avisado - prazo:
        return "ok"
    return None


def sem_localizacao(pessoa, agora) -> list[tuple]:
    """Aviso de localização indisponível (opcional por pessoa). Relógio sem comunicação é outro aviso."""
    from .estado_relogio import SEM_SINAL
    from .localizacao_service import ultima
    from .models import Dispositivo

    if not pessoa.localizacao_ativa or not pessoa.aviso_sem_localizacao:
        return []
    relogio = Dispositivo.objects.filter(pessoa=pessoa, tipo="relogio", revogado_em__isnull=True).order_by("-ultimo_contato_em").first()
    if relogio is None or relogio.ultimo_contato_em is None or agora - relogio.ultimo_contato_em > SEM_SINAL:
        return []
    pos = ultima(pessoa)
    prazo = prazo_sem_posicao(pessoa, agora)
    if pos is not None:
        chegada, momento = pos.recebido_em or pos.momento, pos.momento
    else:
        chegada, momento = pessoa.localizacao_autorizada_em or agora, None
    avisado = pessoa.sem_localizacao_avisado_em
    decisao = decisao_sem_localizacao(chegada, momento, agora, prazo, avisado)
    if decisao == "sem":
        if PessoaMonitorada.objects.filter(id=pessoa.id, sem_localizacao_avisado_em__isnull=True).update(sem_localizacao_avisado_em=agora):
            from .estado_relogio import energia_dispositivo

            causas = []
            if relogio.localizacao_permitida is False:
                causas.append("permissão de localização desligada no relógio")
            if energia_dispositivo(relogio.id).get("economia"):
                causas.append("economia de energia ligada no relógio (informado pelo relógio)")
            extra = {
                "desde": momento or chegada, "prazo_min": round(prazo.total_seconds() / 60), "modo": modo(pessoa)["nome"],
                "causas": causas, "ultimo_contato": relogio.ultimo_contato_em, "dispositivo_ids": [relogio.id],
            }
            if pos is not None:
                from .localizacao_service import dados_posicao

                # O relógio ainda fala, mas a posição parou: o contato recebe o último lugar conhecido.
                extra.update(dados_posicao(pos, agora, buscar_endereco=False))
            return [("sem_localizacao", "", momento or chegada, None, extra)]
    elif decisao == "ok" and pos is not None:
        if PessoaMonitorada.objects.filter(id=pessoa.id, sem_localizacao_avisado_em=avisado).update(sem_localizacao_avisado_em=None):
            from .localizacao_service import dados_posicao

            extra = {"desde": avisado, "dispositivo_ids": [relogio.id]}
            extra.update(dados_posicao(pos, pos.momento, buscar_endereco=False))
            return [("localizacao_ok", "", pos.momento, pos.recebido_em, extra)]
    return []
