"""Monitoramento da frequência cardíaca: período, indicadores, episódios e qualidade técnica.

Os números desta tela e dos PDFs saem daqui. Frequência cardíaca sozinha não diagnostica doença.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from statistics import mean, median
from types import SimpleNamespace

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from .models import (
    ATIVIDADES_FC,
    MOTIVOS_EXCLUSAO_FC,
    SINTOMAS_FC,
    TIPOS_EXAME_FC,
    AlertaEnviado,
    AtividadeDeclarada,
    ComparacaoFrequencia,
    ConfirmacaoAcao,
    Dispositivo,
    EnvioNotificacao,
    ExameCardiaco,
    Medicao,
    PeriodoExcluidoRelatorio,
    PessoaMonitorada,
    SintomaFrequencia,
)
from .resumo_service import fora_do_limite, pessoa_dict

INTERVALO_EPISODIO = timedelta(minutes=3)
DURACAO_SUSTENTADA = timedelta(seconds=60)
LACUNA_SEM_DADOS = timedelta(minutes=10)
MEDICAO_RECENTE = timedelta(minutes=60)
MAX_DIAS = 92
QUALIDADE_AUSENTE = "Qualidade não informada pelo dispositivo"
AVISO_MEDICO = (
    "As informações deste relatório não constituem laudo médico, eletrocardiograma ou diagnóstico "
    "e não substituem avaliação profissional."
)
AVISO_PORTADOR = (
    "Não é possível identificar automaticamente quem utilizava o relógio. "
    "Se outra pessoa usou o mesmo aparelho, as medições permanecem neste cadastro e não foram reatribuídas."
)
FAIXAS_BPM = (
    ("abaixo_40", "Abaixo de 40 bpm", lambda v: v < 40),
    ("40_59", "40 a 59 bpm", lambda v: 40 <= v <= 59),
    ("60_79", "60 a 79 bpm", lambda v: 60 <= v <= 79),
    ("80_99", "80 a 99 bpm", lambda v: 80 <= v <= 99),
    ("100_119", "100 a 119 bpm", lambda v: 100 <= v <= 119),
    ("120_139", "120 a 139 bpm", lambda v: 120 <= v <= 139),
    ("140_159", "140 a 159 bpm", lambda v: 140 <= v <= 159),
    ("160_179", "160 a 179 bpm", lambda v: 160 <= v <= 179),
    ("180_mais", "180 bpm ou mais", lambda v: v >= 180),
)
NOME_ATIVIDADE = dict(ATIVIDADES_FC)
NOME_SINTOMA = dict(SINTOMAS_FC)
NOME_EXAME = dict(TIPOS_EXAME_FC)
NOME_MOTIVO_EXCLUSAO = dict(MOTIVOS_EXCLUSAO_FC)
ATIVIDADES_REPOUSO = {"repouso", "deitado", "dormindo"}
CRITERIOS_EPISODIO = [
    "Registro original com bpm maior que 0 entra na série. Isso não comprova qualidade clínica do sinal.",
    "A série usa um valor representativo por minuto e preserva a mínima e a máxima reais daquele minuto.",
    "Fora do limite: a média do minuto ou um extremo do minuto ficou abaixo da mínima ou acima da máxima configuradas.",
    "Episódio de alta não se mistura com episódio de baixa.",
    "A sequência continua se o próximo minuto alterado, do mesmo lado, chegar em até 3 minutos.",
    "Isolada: um minuto, ou duração estimada menor que 60 segundos entre o primeiro e o último minuto alterado.",
    "Sustentada: pelo menos 2 minutos e duração estimada de 60 segundos ou mais, pelos horários reais.",
    "Duração estimada: horário da última medição alterada menos o horário da primeira. Não confirma alteração contínua entre as amostras.",
    "Retorno aos limites só quando a próxima medição, em até 3 minutos, tiver média e extremos dentro da faixa.",
    "Lacuna maior que 3 minutos encerra o episódio como interrompido por falta de dados. Ausência de medição não é recuperação.",
    "Estes critérios agrupam medições. Não diagnosticam arritmia, taquicardia, fibrilação atrial nem outra doença cardíaca.",
]
NOTA_PERCENTUAL_FORA = (
    "O percentual fora dos limites é a fração dos minutos medidos em que a média ou um extremo saiu da faixa. "
    "Não é o percentual do tempo total do período em alteração."
)
NOTA_DURACAO = "A duração é estimada pelos horários da primeira e da última medição alterada. Não confirma alteração contínua."
NOTA_LACUNA = (
    "Lacuna relevante: intervalo de 10 minutos ou mais sem medição de frequência cardíaca. "
    "Minutos sem medição incluem também intervalos menores que 10 minutos. "
    "Tempo sem medição não significa, por si só, que o relógio estava fora do pulso."
)
NOTA_INTERVALO_ORIGINAL = (
    "O intervalo entre registros originais descreve o ritmo de gravação. "
    "Intervalo mediano de 1 segundo não significa monitoramento contínuo a cada segundo."
)


def _aware(valor):
    if valor is None:
        return None
    if timezone.is_naive(valor):
        return timezone.make_aware(valor, timezone.get_current_timezone())
    return valor


def resolver_periodo(params) -> dict:
    """Recorte do módulo. Dia civil e janela móvel ficam separados."""
    agora = timezone.now()
    local = timezone.localtime(agora)
    fuso = timezone.get_current_timezone()
    recorte = (params.get("recorte") or "").strip()
    desde_txt = (params.get("desde") or "").strip()
    ate_txt = (params.get("ate") or "").strip()

    def civil(dia, fim_agora=False):
        inicio = timezone.make_aware(datetime.combine(dia, time.min), fuso)
        fim = agora if fim_agora else timezone.make_aware(datetime.combine(dia, time.max), fuso)
        return inicio, min(fim, agora)

    if recorte == "hoje" or (not recorte and not desde_txt):
        recorte = recorte or "hoje"
        desde, ate = civil(local.date(), fim_agora=True)
        rotulo = f"Hoje, dia civil {local:%d/%m/%Y}"
        tipo = "civil"
    elif recorte == "ontem":
        desde, ate = civil(local.date() - timedelta(days=1))
        rotulo = f"Ontem, dia civil {(local.date() - timedelta(days=1)):%d/%m/%Y}"
        tipo = "civil"
    elif recorte == "24h":
        desde, ate = agora - timedelta(hours=24), agora
        rotulo = "Últimas 24 horas (janela móvel)"
        tipo = "movel"
    elif recorte == "48h":
        desde, ate = agora - timedelta(hours=48), agora
        rotulo = "Últimas 48 horas (janela móvel)"
        tipo = "movel"
    elif recorte in ("7d", "15d", "30d"):
        dias = int(recorte[:-1])
        desde, ate = agora - timedelta(days=dias), agora
        rotulo = f"Últimos {dias} dias (janela móvel)"
        tipo = "movel"
    elif desde_txt and ate_txt:
        d1, d2 = parse_date(desde_txt), parse_date(ate_txt)
        if not d1 or not d2:
            raise ValueError("Período personalizado inválido.")
        if d1 > d2:
            d1, d2 = d2, d1
        if (d2 - d1).days + 1 > MAX_DIAS:
            d1 = d2 - timedelta(days=MAX_DIAS - 1)
        desde = timezone.make_aware(datetime.combine(d1, time.min), fuso)
        ate = min(timezone.make_aware(datetime.combine(d2, time.max), fuso), agora)
        recorte = "personalizado"
        rotulo = f"Período personalizado, dias civis {d1:%d/%m/%Y} a {d2:%d/%m/%Y}"
        tipo = "civil"
    else:
        raise ValueError("Informe o período.")
    return {
        "recorte": recorte,
        "tipo": tipo,
        "rotulo": rotulo,
        "desde": desde,
        "ate": ate,
        "desde_iso": desde.isoformat(),
        "ate_iso": ate.isoformat(),
    }


def _lado(pessoa, valor) -> str | None:
    if valor > pessoa.fc_maxima:
        return "alta"
    if valor < pessoa.fc_minima:
        return "baixa"
    return None


def _extremos_minuto(m):
    vmin = getattr(m, "minuto_min", None)
    vmax = getattr(m, "minuto_max", None)
    if vmin is None:
        vmin = m.valor_min if getattr(m, "valor_min", None) is not None else m.valor
    if vmax is None:
        vmax = m.valor_max if getattr(m, "valor_max", None) is not None else m.valor
    return vmin, vmax


def _lado_minuto(pessoa, m) -> str | None:
    """Usa a média representativa e os extremos do minuto, para não esconder pico curto."""
    vmin, vmax = _extremos_minuto(m)
    alta = m.valor > pessoa.fc_maxima or vmax > pessoa.fc_maxima
    baixa = m.valor < pessoa.fc_minima or vmin < pessoa.fc_minima
    if alta and baixa:
        desvio_alta = max(m.valor, vmax) - pessoa.fc_maxima
        desvio_baixa = pessoa.fc_minima - min(m.valor, vmin)
        return "alta" if desvio_alta >= desvio_baixa else "baixa"
    if alta:
        return "alta"
    if baixa:
        return "baixa"
    return None


def _percentil(valores, p):
    if not valores:
        return None
    ordenados = sorted(valores)
    if len(ordenados) == 1:
        return ordenados[0]
    k = (len(ordenados) - 1) * p
    baixo = int(k)
    alto = min(baixo + 1, len(ordenados) - 1)
    if baixo == alto:
        return ordenados[baixo]
    return ordenados[baixo] + (ordenados[alto] - ordenados[baixo]) * (k - baixo)


def periodos_excluidos_ativos(pessoa):
    if not getattr(pessoa, "id", None):
        return []
    qs = PeriodoExcluidoRelatorio.objects.filter(pessoa=pessoa)
    if hasattr(PeriodoExcluidoRelatorio, "desfeito_em"):
        qs = qs.filter(desfeito_em__isnull=True)
    return list(qs)


def filtrar_uso_medico(pessoa, medicoes):
    """Remove dos relatórios o que está fora do uso exclusivo ou em janela não identificada. Não apaga medições."""
    desde = getattr(pessoa, "uso_exclusivo_desde", None)
    excluidos = periodos_excluidos_ativos(pessoa)
    saida = []
    for m in medicoes:
        if desde and m.momento < desde:
            continue
        if any(p.inicio <= m.momento <= p.fim for p in excluidos):
            continue
        saida.append(m)
    return saida


def texto_duracao(segundos, tipo=None):
    if segundos is None:
        return "—"
    if segundos <= 0:
        return "Medição isolada — duração desconhecida"
    if segundos < 60:
        return f"{int(segundos)} s"
    minutos = segundos / 60.0
    if minutos < 120:
        texto = f"{minutos:.1f}".replace(".", ",").rstrip("0").rstrip(",")
        return f"{texto} min"
    horas = minutos / 60.0
    texto = f"{horas:.1f}".replace(".", ",").rstrip("0").rstrip(",")
    return f"{texto} h"


def texto_sintomas_episodio(sintomas):
    if not sintomas:
        return "Não informado"
    chaves = []
    for item in sintomas:
        chaves.extend(item.get("sintomas") or [])
    if chaves and all(c == "sem_sintomas" for c in chaves):
        return "Sem sintomas declarados"
    nomes = []
    for item in sintomas:
        nomes.extend(item.get("sintomas_nomes") or [])
    return "; ".join(nomes) if nomes else "Não informado"


def _minutos_entre(a, b):
    return round((b - a).total_seconds() / 60.0, 1)


def _qualidade(medicao) -> str:
    detalhe = (getattr(medicao, "detalhe", None) or "").strip()
    return detalhe or QUALIDADE_AUSENTE


def _atraso_min(medicao):
    if not medicao.momento or not medicao.recebido_em:
        return None
    return round((medicao.recebido_em - medicao.momento).total_seconds() / 60.0, 1)


def _intervalo_s(inicio, fim):
    """Intervalo em segundos. Ausente ou negativo permanece fora da estatística válida."""
    if inicio is None or fim is None:
        return None
    delta = (fim - inicio).total_seconds()
    if delta < 0:
        return None
    return delta


def _callback_conhecido(medicao):
    return getattr(medicao, "primeiro_callback_em", None) or getattr(medicao, "primeiro_lido_em", None)


def _atrasos_validos(valores):
    return [a for a in valores if a is not None and a >= 0]


def medicoes_periodo(pessoa, desde, ate, uso_medico=False):
    medicoes = list(
        Medicao.objects.filter(
            pessoa=pessoa,
            tipo="frequencia_cardiaca",
            momento__gte=desde,
            momento__lte=ate,
            valor__gt=0,
        ).order_by("momento", "id")
    )
    if uso_medico:
        return filtrar_uso_medico(pessoa, medicoes)
    return medicoes


def _minuto(momento):
    return timezone.localtime(momento).replace(second=0, microsecond=0)


def _extremos(medicoes):
    from .recuperacao_service import e_medicao_recuperada

    mins, maxs = [], []
    recuperadas = []
    outras = []
    for m in medicoes:
        if e_medicao_recuperada(m):
            recuperadas.append(m)
        else:
            outras.append(m)
    for m in outras:
        mins.append(m.valor_min if getattr(m, "valor_min", None) is not None else m.valor)
        maxs.append(m.valor_max if getattr(m, "valor_max", None) is not None else m.valor)
    if outras:
        # Leitura recuperada conhecida entra no extremo só quando o minuto já tem outras amostras.
        for m in recuperadas:
            if m.valor is not None:
                mins.append(m.valor)
                maxs.append(m.valor)
        return (min(mins) if mins else None, max(maxs) if maxs else None)
    return (None, None)


def _ponto_canonico(escolhida, minuto_min, minuto_max):
    return SimpleNamespace(
        id=escolhida.id,
        momento=escolhida.momento,
        valor=escolhida.valor,
        valor_min=minuto_min,
        valor_max=minuto_max,
        minuto_min=minuto_min,
        minuto_max=minuto_max,
        origem=escolhida.origem,
        fonte=escolhida.fonte,
        aparelho=escolhida.aparelho,
        detalhe=escolhida.detalhe,
        recebido_em=escolhida.recebido_em,
        chave=getattr(escolhida, "chave", ""),
        observacao=getattr(escolhida, "observacao", ""),
        importacao=getattr(escolhida, "importacao", False),
    )


def serie_canonica(medicoes) -> list:
    """Uma linha por minuto. Relógio vence; senão, mediana do Samsung Health. O histórico gravado não muda."""
    grupos = defaultdict(lambda: {"relogio": [], "samsung": []})
    for m in medicoes:
        grupos[_minuto(m.momento)]["relogio" if m.fonte == "relogio" else "samsung"].append(m)
    saida = []
    for minuto in sorted(grupos):
        grupo = grupos[minuto]
        if grupo["relogio"]:
            from .recuperacao_service import e_medicao_recuperada

            consolidadas = [m for m in grupo["relogio"] if not e_medicao_recuperada(m)]
            escolhida = (consolidadas or grupo["relogio"])[-1]
            minuto_min, minuto_max = _extremos(grupo["relogio"])
        else:
            vals = [m.valor for m in grupo["samsung"]]
            mediana = median(vals)
            base = min(grupo["samsung"], key=lambda m: (abs(m.valor - mediana), m.momento, m.id))
            escolhida = SimpleNamespace(
                id=base.id,
                momento=base.momento,
                valor=mediana,
                origem=base.origem,
                fonte=base.fonte,
                aparelho=base.aparelho,
                detalhe=base.detalhe,
                recebido_em=base.recebido_em,
            )
            minuto_min, minuto_max = _extremos(grupo["samsung"])
        saida.append(_ponto_canonico(escolhida, minuto_min, minuto_max))
    return saida


def medicoes_canonicas(pessoa, desde, ate, fonte="", uso_medico=False):
    canon = serie_canonica(medicoes_periodo(pessoa, desde, ate, uso_medico=uso_medico))
    if fonte:
        canon = [m for m in canon if m.fonte == fonte]
    return canon


def _stats(valores):
    if not valores:
        return {"minimo": None, "media": None, "mediana": None, "maximo": None, "n": 0}
    return {
        "minimo": round(min(valores), 1),
        "media": round(sum(valores) / len(valores), 1),
        "mediana": round(median(valores), 1),
        "maximo": round(max(valores), 1),
        "n": len(valores),
    }


def _janelas(pessoa, tipo, desde, ate):
    qs = Medicao.objects.filter(pessoa=pessoa, tipo=tipo, fim__gte=desde, inicio__lte=ate).order_by("inicio")
    return list(qs)


def _valores_nas_janelas(medicoes, janelas):
    valores = []
    for m in medicoes:
        for j in janelas:
            if j.inicio <= m.momento <= (j.fim or j.inicio):
                valores.append(m.valor)
                break
    return valores


def _atividade_em(momento, sonos, exercicios) -> str:
    for s in exercicios:
        if s.inicio <= momento <= (s.fim or s.inicio):
            return "Exercício identificado automaticamente"
    for s in sonos:
        if s.inicio <= momento <= (s.fim or s.inicio):
            return "Sono identificado automaticamente"
    return "Atividade não identificada"


def agrupar_episodios(medicoes, pessoa) -> list[dict]:
    """Agrupa minutos fora do limite, inclusive pico curto dentro do minuto. Duração pelos horários reais."""
    grupos = []
    atual = []
    lado_atual = None
    for m in medicoes:
        lado = _lado_minuto(pessoa, m)
        if lado is None:
            if atual:
                grupos.append(atual)
                atual = []
                lado_atual = None
            continue
        if not atual:
            atual = [m]
            lado_atual = lado
            continue
        gap = m.momento - atual[-1].momento
        if lado == lado_atual and gap <= INTERVALO_EPISODIO:
            atual.append(m)
        else:
            grupos.append(atual)
            atual = [m]
            lado_atual = lado
    if atual:
        grupos.append(atual)

    saida = []
    for grupo in grupos:
        inicio, fim = grupo[0].momento, grupo[-1].momento
        duracao = fim - inicio
        valores = [x.valor for x in grupo]
        mins = [_extremos_minuto(x)[0] for x in grupo]
        maxs = [_extremos_minuto(x)[1] for x in grupo]
        depois = next((m for m in medicoes if m.momento > fim), None)
        recuperacao = None
        if depois is None:
            situacao = "sem_medicao_depois"
        elif depois.momento - fim > INTERVALO_EPISODIO:
            situacao = "interrompido_sem_dados"
        elif _lado_minuto(pessoa, depois) is None:
            recuperacao = depois
            situacao = "recuperado"
        else:
            situacao = "mudou_de_lado"
        tipo = "isolada" if len(grupo) == 1 or duracao < DURACAO_SUSTENTADA else "sustentada"
        chave = f"{int(inicio.timestamp())}-{grupo[0].id}"
        saida.append({
            "chave": chave,
            "lado": _lado_minuto(pessoa, grupo[0]),
            "tipo": tipo,
            "inicio": inicio,
            "ultima_alterada": fim,
            "recuperacao_em": recuperacao.momento if recuperacao else None,
            "recuperacao_bpm": recuperacao.valor if recuperacao else None,
            "minimo": min(mins),
            "media": round(sum(valores) / len(valores), 1),
            "maximo": max(maxs),
            "quantidade": len(grupo),
            "duracao_s": int(duracao.total_seconds()),
            "duracao_texto": texto_duracao(int(duracao.total_seconds()), tipo),
            "duracao_nota": NOTA_DURACAO,
            "tipo_nome": "Alteração sustentada" if tipo == "sustentada" else "Episódio isolado",
            "situacao": situacao,
            "situacao_nome": {
                "recuperado": "Retorno aos limites",
                "interrompido_sem_dados": "Interrompido por falta de dados",
                "sem_medicao_depois": "Sem medição posterior",
                "mudou_de_lado": "Mudou de lado",
            }.get(situacao, situacao),
            "ids": [x.id for x in grupo],
            "fontes": sorted({x.fonte for x in grupo}),
        })
    return saida


def _lacunas(medicoes, desde, ate):
    pontos = [desde] + [m.momento for m in medicoes] + [ate]
    saida = []
    for a, b in zip(pontos, pontos[1:]):
        if b - a >= LACUNA_SEM_DADOS:
            saida.append({
                "desde": a.isoformat(),
                "ate": b.isoformat(),
                "minutos": round((b - a).total_seconds() / 60.0, 1),
            })
    return saida


def serie_agrupada(medicoes, minutos: int, desde, ate) -> list[dict]:
    """Agrupa preservando mínima e máxima. Faixa vazia vira ponto nulo para não ligar a linha."""
    if minutos not in (1, 5, 15, 60):
        minutos = 5
    passo = timedelta(minutes=minutos)
    buckets = defaultdict(list)
    for m in medicoes:
        idx = int((m.momento - desde) / passo)
        buckets[idx].append(m)
    if not buckets:
        return []
    ultimo = int((ate - desde) / passo)
    saida = []
    for i in range(0, ultimo + 1):
        em = desde + passo * i + passo / 2
        pontos = buckets.get(i)
        if not pontos:
            if saida and saida[-1]["valor"] is not None:
                saida.append({"em": em.isoformat(), "valor": None, "min": None, "max": None})
            continue
        vals = [p.valor for p in pontos]
        mins = [_extremos_minuto(p)[0] for p in pontos]
        maxs = [_extremos_minuto(p)[1] for p in pontos]
        from .recuperacao_service import e_medicao_recuperada

        capturas = [p.momento.isoformat() for p in pontos if getattr(p, "momento", None)]
        recuperada = any(e_medicao_recuperada(p) for p in pontos)
        saida.append({
            "em": em.isoformat(),
            "valor": round(sum(vals) / len(vals), 1),
            "min": round(min(mins), 1),
            "max": round(max(maxs), 1),
            "captura_em": capturas[0] if len(capturas) == 1 else None,
            "capturas": capturas,
            "recuperada": recuperada,
            "consolidado": not (recuperada and len(pontos) == 1),
            "agrupamento_min": minutos,
        })
    return saida


def _sintoma_dict(s: SintomaFrequencia) -> dict:
    return {
        "id": s.id,
        "momento": s.momento.isoformat(),
        "atividade": s.atividade,
        "atividade_nome": NOME_ATIVIDADE.get(s.atividade, s.atividade),
        "sintomas": s.sintomas,
        "sintomas_nomes": [NOME_SINTOMA.get(x, x) for x in (s.sintomas or [])],
        "observacoes": s.observacoes,
        "duracao_minutos": s.duracao_minutos,
        "medicao_id": s.medicao_id,
        "alerta_id": s.alerta_id,
        "episodio_chave": s.episodio_chave,
        "origem": "declarado",
        "origem_nome": "Declarado pelo usuário",
        "usuario": s.usuario,
        "criado_em": s.criado_em.isoformat() if s.criado_em else None,
        "atualizado_em": s.atualizado_em.isoformat() if getattr(s, "atualizado_em", None) else None,
        "historico": s.historico or [],
    }


def _exame_dict(e: ExameCardiaco) -> dict:
    return {
        "id": e.id,
        "tipo": e.tipo,
        "tipo_nome": NOME_EXAME.get(e.tipo, e.tipo),
        "titulo": e.titulo,
        "realizado_em": e.realizado_em.isoformat() if e.realizado_em else None,
        "observacoes": e.observacoes,
        "nome_arquivo": e.nome_arquivo,
        "tem_arquivo": bool(e.documento_url),
        "usuario": e.usuario,
        "criado_em": e.criado_em.isoformat(),
    }


def _cobertura(desde, ate, minutos_com_medicao):
    minutos_periodo = max(1, int(round((ate - desde).total_seconds() / 60.0)))
    return minutos_periodo, round(100.0 * minutos_com_medicao / minutos_periodo, 1)


def cobertura_detalhada(desde, ate, minutos_com_medicao, lacunas):
    minutos_periodo, cobertura = _cobertura(desde, ate, minutos_com_medicao)
    minutos_sem = max(0, minutos_periodo - minutos_com_medicao)
    maior = max((l["minutos"] for l in lacunas), default=0)
    return {
        "referencia_em": ate.isoformat(),
        "minutos_periodo": minutos_periodo,
        "minutos_com_medicao": minutos_com_medicao,
        "minutos_sem_medicao": minutos_sem,
        "cobertura_percentual": cobertura,
        "lacunas_quantidade": len(lacunas),
        "lacunas_minutos": round(sum(l["minutos"] for l in lacunas), 1),
        "maior_lacuna_min": maior,
        "criterio_lacuna": "Intervalo de 10 minutos ou mais sem medição de frequência cardíaca.",
        "nota": NOTA_LACUNA,
    }


def visao_geral(pessoa: PessoaMonitorada, periodo: dict, agrupamento=5, uso_medico=False) -> dict:
    desde, ate = periodo["desde"], periodo["ate"]
    brutas = medicoes_periodo(pessoa, desde, ate, uso_medico=uso_medico)
    medicoes = serie_canonica(brutas)
    valores = [m.valor for m in medicoes]
    stats = _stats(valores)
    if medicoes:
        stats["minimo"] = round(min(_extremos_minuto(m)[0] for m in medicoes), 1)
        stats["maximo"] = round(max(_extremos_minuto(m)[1] for m in medicoes), 1)
    acima = [m for m in medicoes if _extremos_minuto(m)[1] > pessoa.fc_maxima or m.valor > pessoa.fc_maxima]
    abaixo = [m for m in medicoes if _extremos_minuto(m)[0] < pessoa.fc_minima or m.valor < pessoa.fc_minima]
    fora = [m for m in medicoes if _lado_minuto(pessoa, m) is not None]
    minutos = {(timezone.localtime(m.momento).replace(second=0, microsecond=0)) for m in medicoes}
    minutos_periodo, cobertura = _cobertura(desde, ate, len(minutos))
    lacunas = _lacunas(medicoes, desde, ate)
    cobertura_info = cobertura_detalhada(desde, ate, len(minutos), lacunas)
    ultima = Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", valor__gt=0).order_by("-momento").first()
    ultima_no_periodo = medicoes[-1] if medicoes else None
    agora = timezone.now()
    desatualizada = bool(ultima and agora - ultima.momento > MEDICAO_RECENTE)
    sonos = _janelas(pessoa, "sono", desde, ate)
    exercicios = _janelas(pessoa, "exercicio", desde, ate)
    fc_sono = _stats(_valores_nas_janelas(medicoes, sonos))
    fc_exercicio = _stats(_valores_nas_janelas(medicoes, exercicios))
    fc_repouso_registros = Medicao.objects.filter(pessoa=pessoa, tipo="fc_repouso", momento__gte=desde, momento__lte=ate).count()
    episodios = agrupar_episodios(medicoes, pessoa)
    maior = max((e["duracao_s"] for e in episodios), default=0)
    faixas = []
    n = len(valores) or 1
    for chave, nome, teste in FAIXAS_BPM:
        qtd = sum(1 for v in valores if teste(v))
        faixas.append({"chave": chave, "nome": nome, "quantidade": qtd, "percentual": round(100.0 * qtd / n, 1) if valores else 0.0})
    atrasos = _atrasos_validos(_atraso_min(m) for m in medicoes)
    origens = Counter((m.origem or m.fonte or "não informada") for m in brutas)
    origens_canonicas = Counter((m.origem or m.fonte or "não informada") for m in medicoes)
    uso = uso_relogio_dict(pessoa)
    return {
        "pessoa": pessoa_dict(pessoa),
        "periodo": {k: periodo[k] for k in ("recorte", "tipo", "rotulo", "desde_iso", "ate_iso")},
        "limites": {"minima": pessoa.fc_minima, "maxima": pessoa.fc_maxima},
        "uso_relogio": uso,
        "uso_medico": bool(uso_medico),
        "ultima": None if not ultima else {
            "bpm": ultima.valor,
            "em": ultima.momento.isoformat(),
            "recebido_em": ultima.recebido_em.isoformat() if ultima.recebido_em else None,
            "origem": ultima.origem,
            "fonte": ultima.fonte,
            "aparelho": ultima.aparelho,
            "desatualizada": desatualizada,
            "no_periodo": bool(ultima_no_periodo and ultima_no_periodo.id == ultima.id),
        },
        "indicadores": {
            **stats,
            "registros_originais": len(brutas),
            "medicoes_validas": len(brutas),
            "minutos_com_medicao": len(minutos),
            "minutos_periodo": minutos_periodo,
            "minutos_sem_medicao": cobertura_info["minutos_sem_medicao"],
            "acima_limite": len(acima),
            "abaixo_limite": len(abaixo),
            "fora_limite": len(fora),
            "percentual_fora": round(100.0 * len(fora) / len(medicoes), 1) if medicoes else 0.0,
            "percentual_fora_nota": NOTA_PERCENTUAL_FORA,
            "cobertura_percentual": cobertura,
            "lacunas_quantidade": len(lacunas),
            "lacunas_minutos": cobertura_info["lacunas_minutos"],
            "maior_lacuna_min": cobertura_info["maior_lacuna_min"],
            "criterio_lacuna": cobertura_info["criterio_lacuna"],
            "cobertura_nota": cobertura_info["nota"],
            "referencia_em": cobertura_info["referencia_em"],
            "episodios": len(episodios),
            "episodios_sustentados": sum(1 for e in episodios if e["tipo"] == "sustentada"),
            "episodios_isolados": sum(1 for e in episodios if e["tipo"] == "isolada"),
            "maior_duracao_s": maior,
            "fc_sono": fc_sono if fc_sono["n"] else None,
            "fc_exercicio": fc_exercicio if fc_exercicio["n"] else None,
            "fc_repouso": None,
            "fc_repouso_disponivel": fc_repouso_registros > 0,
            "atraso_mediano_min": round(median(atrasos), 1) if atrasos else None,
            "atraso_maximo_min": round(max(atrasos), 1) if atrasos else None,
        },
        "faixas": faixas,
        "faixas_nota": "Faixas estatísticas descritivas, pela média representativa de cada minuto. Não são classificação clínica de risco.",
        "tempo_em_faixa": {
            "disponivel": False,
            "motivo": NOTA_PERCENTUAL_FORA,
        },
        "serie": serie_agrupada(medicoes, int(agrupamento or 5), desde, ate),
        "lacunas": lacunas,
        "cobertura": cobertura_info,
        "origens": [{"nome": k, "registros": v} for k, v in origens.most_common()],
        "origens_serie": [{"nome": k, "registros": v} for k, v in origens_canonicas.most_common()],
        "serie_nota": "O ponto no gráfico fica no centro do intervalo agrupado. O horário da captura original aparece no detalhe, no histórico e no PDF. A série usa um valor representativo por minuto e preserva a mínima e a máxima reais. Se o app do relógio mediu naquele minuto, vale essa amostra; senão, vale a mediana do Samsung Health. A leitura histórica recuperada permanece distinta do minuto consolidado. O histórico gravado não é alterado.",
        "qualidade": QUALIDADE_AUSENTE if not any((m.detalhe or "").strip() for m in medicoes) else "Há medições com detalhe informado pelo dispositivo.",
        "aviso": AVISO_MEDICO,
        "aviso_portador": AVISO_PORTADOR,
        "criterios_episodio": CRITERIOS_EPISODIO,
    }


def historico_item(pessoa, m, sonos, exercicios) -> dict:
    from .recuperacao_service import e_medicao_recuperada

    recuperada = e_medicao_recuperada(m)
    lado = _lado_minuto(pessoa, m)
    vmin, vmax = _extremos_minuto(m)
    if recuperada:
        vmin = getattr(m, "valor_min", None) if getattr(m, "valor_min", None) is not None else getattr(m, "minuto_min", None)
        vmax = getattr(m, "valor_max", None) if getattr(m, "valor_max", None) is not None else getattr(m, "minuto_max", None)
    if lado is None:
        situacao = "Dentro dos limites"
    elif _lado(pessoa, m.valor) is None:
        situacao = "Pico fora do limite no minuto" if lado == "alta" else "Mínima fora do limite no minuto"
    else:
        situacao = "Acima do limite" if lado == "alta" else "Abaixo do limite"
    if recuperada:
        situacao = f"{situacao}; medição histórica recuperada"
    origem = m.origem or m.fonte
    if recuperada:
        origem = "Medição histórica recuperada"
    return {
        "id": m.id,
        "em": m.momento.isoformat(),
        "bpm": m.valor,
        "bpm_min": vmin,
        "bpm_max": vmax,
        "situacao": situacao,
        "fora_do_limite": lado is not None,
        "lado": lado,
        "origem": origem,
        "fonte": m.fonte,
        "dispositivo": m.aparelho or "não informado",
        "qualidade": _qualidade(m),
        "atividade": _atividade_em(m.momento, sonos, exercicios),
        "recebido_em": m.recebido_em.isoformat() if m.recebido_em else None,
        "atraso_min": _atraso_min(m),
        "recuperada": recuperada,
    }


def episodios_detalhados(pessoa, periodo, uso_medico=False) -> list[dict]:
    desde, ate = periodo["desde"], periodo["ate"]
    medicoes = medicoes_canonicas(pessoa, desde, ate, uso_medico=uso_medico)
    sonos = _janelas(pessoa, "sono", desde, ate)
    exercicios = _janelas(pessoa, "exercicio", desde, ate)
    sintomas = list(SintomaFrequencia.objects.filter(pessoa=pessoa, momento__gte=desde, momento__lte=ate))
    declaradas = {a.episodio_chave: a for a in AtividadeDeclarada.objects.filter(pessoa=pessoa).order_by("criado_em")}
    alertas = list(AlertaEnviado.objects.filter(pessoa=pessoa, tipo__in=("fc_alta", "fc_baixa"), criado_em__gte=desde - timedelta(hours=1), criado_em__lte=ate + timedelta(hours=1)))
    saida = []
    for e in agrupar_episodios(medicoes, pessoa):
        janela_sintomas = [s for s in sintomas if e["inicio"] <= s.momento <= (e["recuperacao_em"] or e["ultima_alterada"]) or s.episodio_chave == e["chave"]]
        janela_alertas = [a for a in alertas if a.medido_em and e["inicio"] <= a.medido_em <= e["ultima_alterada"] + INTERVALO_EPISODIO]
        auto = _atividade_em(e["inicio"], sonos, exercicios)
        decl = declaradas.get(e["chave"])
        atividade_declarada = NOME_ATIVIDADE.get(decl.atividade, decl.atividade) if decl else None
        saida.append({
            **{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in e.items() if k != "ids"},
            "atividade": auto,
            "atividade_automatica": auto,
            "atividade_declarada": atividade_declarada,
            "atividade_declarada_chave": decl.atividade if decl else None,
            "repouso_declarado": bool(decl and decl.atividade in ATIVIDADES_REPOUSO),
            "sintomas": [_sintoma_dict(s) for s in janela_sintomas],
            "sintomas_texto": texto_sintomas_episodio([_sintoma_dict(s) for s in janela_sintomas]),
            "alertas": [{"id": a.id, "tipo": a.tipo, "valor": a.valor, "em": a.criado_em.isoformat()} for a in janela_alertas],
            "qualidade": QUALIDADE_AUSENTE,
        })
    return saida


def _intervalos_s(momentos):
    intervalos = [(b - a).total_seconds() for a, b in zip(momentos, momentos[1:])]
    return {
        "medio_s": round(mean(intervalos), 1) if intervalos else None,
        "mediano_s": round(median(intervalos), 1) if intervalos else None,
        "maximo_s": round(max(intervalos), 1) if intervalos else None,
    }


def _stats_origem(medicoes, desde, ate) -> dict:
    originais = _intervalos_s([m.momento for m in medicoes])
    atrasos = _atrasos_validos(_atraso_min(m) for m in medicoes)
    canon = serie_canonica(medicoes)
    minutos = _intervalos_s([m.momento for m in canon])
    lacunas = _lacunas(canon, desde, ate)
    cobertura_info = cobertura_detalhada(desde, ate, len(canon), lacunas)
    qualidade = QUALIDADE_AUSENTE if not any((m.detalhe or "").strip() for m in medicoes) else "Há detalhe informado em parte das medições."
    return {
        "quantidade": len(medicoes),
        "minutos_com_medicao": len(canon),
        "intervalo_medio_s": originais["medio_s"],
        "intervalo_mediano_s": originais["mediano_s"],
        "intervalo_maximo_s": originais["maximo_s"],
        "intervalo_original": originais,
        "intervalo_minutos": minutos,
        "atraso_medio_min": round(mean(atrasos), 1) if atrasos else None,
        "atraso_mediano_min": round(median(atrasos), 1) if atrasos else None,
        "atraso_p95_min": round(_percentil(atrasos, 0.95), 1) if atrasos else None,
        "atraso_maximo_min": round(max(atrasos), 1) if atrasos else None,
        "cobertura_percentual": cobertura_info["cobertura_percentual"],
        "minutos_periodo": cobertura_info["minutos_periodo"],
        "minutos_sem_medicao": cobertura_info["minutos_sem_medicao"],
        "qualidade": qualidade,
        "ultima_medicao": medicoes[-1].momento.isoformat() if medicoes else None,
        "lacunas": lacunas,
        "nota_intervalo": NOTA_INTERVALO_ORIGINAL,
    }


def _iso(valor):
    return valor.isoformat() if valor else None


def _atraso_etapa(inicio, fim):
    if not inicio or not fim:
        return None
    return round((fim - inicio).total_seconds() / 60.0, 1)


def historico_alertas_fc(pessoa, desde, ate) -> list[dict]:
    alertas = list(
        AlertaEnviado.objects.filter(pessoa=pessoa, tipo__in=("fc_alta", "fc_baixa"), criado_em__gte=desde, criado_em__lte=ate).order_by("criado_em")
    )
    saida = []
    for alerta in alertas:
        envios = list(EnvioNotificacao.objects.filter(alerta=alerta).order_by("id"))
        enviado = next((e.enviado_em for e in envios if e.enviado_em), None)
        entregue = next((e.entregue_em for e in envios if e.entregue_em), None)
        confirmado = (
            ConfirmacaoAcao.objects.filter(link__alerta=alerta).order_by("em").values_list("em", flat=True).first()
        )
        contexto = alerta.contexto or {}
        origem = contexto.get("origem") or contexto.get("fonte") or contexto.get("aparelho") or contexto.get("dispositivo") or ""
        if not origem and alerta.medido_em:
            med = Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", momento=alerta.medido_em).first()
            origem = (med.origem or med.fonte) if med else ""
        origem = origem or "não informada"
        saida.append({
            "id": alerta.id,
            "tipo": alerta.tipo,
            "valor": alerta.valor,
            "origem": origem,
            "medido_em": _iso(alerta.medido_em),
            "recebido_em": _iso(alerta.recebido_em),
            "gerado_em": _iso(alerta.criado_em),
            "enviado_em": _iso(enviado),
            "entregue_em": _iso(entregue),
            "confirmado_em": _iso(confirmado),
            "atraso_medicao_recebimento_min": _atraso_etapa(alerta.medido_em, alerta.recebido_em),
            "atraso_recebimento_alerta_min": _atraso_etapa(alerta.recebido_em, alerta.criado_em),
            "atraso_alerta_envio_min": _atraso_etapa(alerta.criado_em, enviado),
            "atraso_envio_entrega_min": _atraso_etapa(enviado, entregue),
            "atraso_entrega_confirmacao_min": _atraso_etapa(entregue, confirmado),
        })
    return saida


def _sincronizacao_limites(pessoa, relogio, diag) -> dict:
    """Situação da configuração no relógio. Sem confirmação do aparelho, não marca sincronizado."""
    from .dispositivo_service import limites_da_pessoa

    servidor = limites_da_pessoa(pessoa)
    confirmacao = diag.get("confirmacao_limites") if isinstance(diag.get("confirmacao_limites"), dict) else {}
    contato = getattr(relogio, "ultimo_contato_em", None) if relogio else None
    sem_comunicacao = contato is None or (timezone.now() - contato) > timedelta(minutes=30)
    conhecidos = bool(diag.get("limites_conhecidos"))
    versao_relogio = str(confirmacao.get("versao") or diag.get("limites_versao") or "")
    confirmado = bool(confirmacao.get("versao") or confirmacao.get("aplicado_em"))
    if sem_comunicacao:
        situacao, rotulo = "relogio_sem_comunicacao", "Relógio sem comunicação"
    elif not conhecidos and not confirmado:
        situacao, rotulo = "limites_desconhecidos", "Limites desconhecidos"
    elif not confirmado:
        situacao, rotulo = "aguardando_sincronizacao", "Aguardando sincronização"
    elif versao_relogio and versao_relogio != servidor["versao"]:
        situacao, rotulo = "configuracao_desatualizada", "Configuração desatualizada"
    elif confirmado and versao_relogio == servidor["versao"]:
        situacao, rotulo = "sincronizado", "Sincronizado"
    else:
        situacao, rotulo = "aguardando_sincronizacao", "Aguardando sincronização"
    return {
        "limites_servidor": {"fc_minima": servidor["fc_minima"], "fc_maxima": servidor["fc_maxima"], "versao": servidor["versao"], "alterado_em": servidor["alterado_em"]},
        "limites_relogio": {
            "fc_minima": confirmacao.get("fc_minima") or diag.get("limites_min"),
            "fc_maxima": confirmacao.get("fc_maxima") or diag.get("limites_max"),
            "versao": versao_relogio or None,
            "recebido_em": confirmacao.get("recebido_em") or diag.get("limites_recebido_em"),
            "aplicado_em": confirmacao.get("aplicado_em") or diag.get("limites_aplicado_em"),
        },
        "versao": servidor["versao"],
        "ultima_sincronizacao": confirmacao.get("aplicado_em") or diag.get("limites_aplicado_em"),
        "situacao": situacao,
        "situacao_rotulo": rotulo,
        "medicoes_pendentes": diag.get("fila_pendente"),
        "ultimo_envio_bem_sucedido": contato.isoformat() if contato else None,
        "ultimo_429_em": diag.get("ultimo_429_em") or None,
        "bloqueios_recentes": diag.get("bloqueios_recentes"),
        "retry_after_s": diag.get("retry_after_s"),
        "limites_conhecidos": diag.get("limites_conhecidos"),
    }


def _relogio_diagnostico(pessoa) -> dict:
    from .estado_relogio import _no_pulso, estado_relogio
    from .resumo_service import _ultima_fc_do_app

    relogio = Dispositivo.objects.filter(pessoa=pessoa, tipo="relogio", revogado_em__isnull=True).order_by("-ultimo_contato_em").first()
    ultima_fc = _ultima_fc_do_app(pessoa)
    ultima_fc_recebida = (
        Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", fonte="relogio", importacao=False, recebido_em__isnull=False)
        .order_by("-recebido_em")
        .first()
    )
    ultima_qualquer = (
        Medicao.objects.filter(pessoa=pessoa, fonte="relogio").order_by("-momento").first()
        if relogio
        else None
    )
    diag = (getattr(relogio, "diagnostico_fc", None) or {}) if relogio else {}
    pulso = _no_pulso(relogio.id) if relogio else None
    return {
        "estado": estado_relogio(pessoa),
        "ultimo_contato_em": _iso(relogio.ultimo_contato_em) if relogio else None,
        "ultima_fc_medida_em": _iso(ultima_fc),
        "ultima_fc_bpm": (
            Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", fonte="relogio", importacao=False, momento=ultima_fc)
            .values_list("valor", flat=True)
            .first()
            if ultima_fc
            else None
        ),
        "minutos_desde_ultima_fc": int((timezone.now() - ultima_fc).total_seconds() // 60) if ultima_fc else None,
        "ultima_fc_recebida_em": _iso(ultima_fc_recebida.recebido_em) if ultima_fc_recebida else None,
        "ultima_fc_recebida_momento": _iso(ultima_fc_recebida.momento) if ultima_fc_recebida else None,
        "ultima_medicao_qualquer_em": _iso(ultima_qualquer.momento) if ultima_qualquer else None,
        "ultima_medicao_qualquer_tipo": ultima_qualquer.tipo if ultima_qualquer else None,
        "fila_pendente": diag.get("fila_pendente"),
        "fila_mais_antiga_em": diag.get("fila_mais_antiga_em"),
        "fila_atualizada_em": diag.get("em") or None,
        "ultima_fc_no_aparelho_em": diag.get("ultima_fc_em"),
        "sincronizacao_limites": _sincronizacao_limites(pessoa, relogio, diag),
        "leituras_fc_recebidas": diag.get("hr_recebidos"),
        "leituras_fc_descartadas": diag.get("hr_descartados_zero"),
        "permissao_fc": diag.get("permissao_fc"),
        "permissao_fundo": diag.get("permissao_fundo"),
        "qualidade_oficial": diag.get("qualidade_oficial") or "",
        "pulso": None if not pulso else {
            "no_pulso": pulso.get("valor"),
            "em": _iso(pulso.get("em")),
            "desde": _iso(pulso.get("desde")),
            "efetivo_em": _iso(pulso.get("efetivo_em")),
            "recebido_em": _iso(pulso.get("recebido_em")),
            "atual": pulso.get("atual"),
        },
        "ultimo_callback_em": diag.get("ultimo_callback_em"),
        "registro_ok": diag.get("registro_ok") if "registro_ok" in diag else None,
        "queda_disponivel": diag.get("queda_disponivel") if "queda_disponivel" in diag else None,
        "watchdog": diag.get("watchdog") if isinstance(diag.get("watchdog"), dict) else None,
        "ultima_tentativa_em": (diag.get("watchdog") or {}).get("ultima_tentativa_em") if isinstance(diag.get("watchdog"), dict) else None,
        "ultima_tentativa_resultado": (diag.get("watchdog") or {}).get("ultima_tentativa_resultado") if isinstance(diag.get("watchdog"), dict) else None,
        "diagnostico_recebido_em": diag.get("em") or None,
        "ultima_fc_no_aparelho_bpm": diag.get("ultima_fc_bpm"),
        "situacao_fc": diag.get("situacao_fc") or None,
        "fila_por_tipo": diag.get("fila_por_tipo") if isinstance(diag.get("fila_por_tipo"), dict) else None,
        "fila_linhas": diag.get("fila_linhas"),
        "fila_confirmadas_no_arquivo": diag.get("fila_confirmadas_no_arquivo"),
        "ultima_confirmacao_em": diag.get("ultima_confirmacao_em"),
        "ultima_remocao_em": diag.get("ultima_remocao_em"),
        "diagnostico_antes_confirmacao": diag.get("diagnostico_antes_confirmacao"),
        "agendamento": diag.get("agendamento") if isinstance(diag.get("agendamento"), dict) else None,
        "fila_migracao_original": diag.get("fila_migracao_original"),
        "fila_migracao_verificacao": diag.get("fila_migracao_verificacao"),
        "migracao_original_perdida": diag.get("migracao_original_perdida"),
        "diagnostico_antes_confirmacao": diag.get("diagnostico_antes_confirmacao"),
        "agendamento": diag.get("agendamento") if isinstance(diag.get("agendamento"), dict) else None,
        "fila_migracao_original": diag.get("fila_migracao_original"),
        "fila_migracao_verificacao": diag.get("fila_migracao_verificacao"),
        "migracao_original_perdida": diag.get("migracao_original_perdida"),
        "tempo_no_pulso": None,
        "tempo_no_pulso_nota": "O tempo contínuo de uso no pulso ainda não é gravado. O último relato do sensor de uso aparece acima, quando existir. Tempo sem medição não é tratado como fora do pulso.",
        "nota_comunicacao": "Comunicação do relógio não comprova recebimento de frequência cardíaca. Totais de passos, distância ou calorias podem atualizar a última medição sem nova frequência.",
    }


def diagnostico_tecnico(pessoa, periodo, params=None) -> dict:
    desde, ate = periodo["desde"], periodo["ate"]
    medicoes = medicoes_periodo(pessoa, desde, ate)
    relogio = [m for m in medicoes if m.fonte == "relogio"]
    samsung = [m for m in medicoes if m.fonte != "relogio"]
    originais = _intervalos_s([m.momento for m in medicoes])
    canon = serie_canonica(medicoes)
    minutos = _intervalos_s([m.momento for m in canon])
    atrasos = _atrasos_validos(_atraso_min(m) for m in medicoes)
    atrasos_relogio = _atrasos_validos(_atraso_min(m) for m in relogio)
    dispositivos = list(Dispositivo.objects.filter(pessoa=pessoa, revogado_em__isnull=True))
    monitoramento = _relogio_diagnostico(pessoa)
    suspeitas = Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", momento__gte=desde, momento__lte=ate).filter(valor__lte=0).count()
    lacunas = _lacunas(canon, desde, ate)
    cobertura_info = cobertura_detalhada(desde, ate, len(canon), lacunas)
    etapas_atraso = {
        "sensor_app": [],
        "callback_fila": [],
        "fila_tentativa": [],
        "tentativa_aceitacao": [],
        "callback_recebimento": [],
        "revisao_posterior": [],
        "app_envio": [],
        "envio_servidor": [],
    }
    inconsistentes = []
    ate_60s = 0
    conhecidos_callback = 0
    for m in relogio:
        callback = _callback_conhecido(m)
        captura = getattr(m, "primeira_captura_em", None)
        if callback and captura:
            delta = _intervalo_s(captura, callback)
            if delta is None:
                inconsistentes.append(m.id)
            else:
                etapas_atraso["sensor_app"].append(delta / 60.0)
        elif m.lido_em and m.recebido_em and m.lido_em > m.recebido_em:
            inconsistentes.append(m.id)
        elif not callback:
            captura_rep = getattr(m, "captura_representativa_em", None) or m.momento
            if m.lido_em and captura_rep and m.lido_em < (m.recebido_em or m.lido_em):
                delta = _intervalo_s(captura_rep, m.lido_em)
                if delta is None:
                    inconsistentes.append(m.id)
        fila = getattr(m, "primeira_entrada_fila_em", None)
        if callback and fila:
            delta = _intervalo_s(callback, fila)
            if delta is None:
                inconsistentes.append(m.id)
            else:
                etapas_atraso["callback_fila"].append(delta / 60.0)
        tentativa = getattr(m, "primeira_tentativa_em", None)
        if fila and tentativa:
            delta = _intervalo_s(fila, tentativa)
            if delta is None:
                inconsistentes.append(m.id)
            else:
                etapas_atraso["fila_tentativa"].append(delta / 60.0)
        aceitacao = getattr(m, "primeira_aceitacao_em", None) or m.recebido_em
        if tentativa and aceitacao:
            delta = _intervalo_s(tentativa, aceitacao)
            if delta is None:
                inconsistentes.append(m.id)
            else:
                etapas_atraso["tentativa_aceitacao"].append(delta / 60.0)
        if callback and m.recebido_em:
            delta = _intervalo_s(callback, m.recebido_em)
            if delta is None:
                inconsistentes.append(m.id)
            else:
                conhecidos_callback += 1
                etapas_atraso["callback_recebimento"].append(delta / 60.0)
                if delta <= 60:
                    ate_60s += 1
        if callback and m.enviado_em:
            delta = _intervalo_s(callback, m.enviado_em)
            if delta is None:
                inconsistentes.append(m.id)
            else:
                etapas_atraso["app_envio"].append(delta / 60.0)
        elif m.lido_em and m.enviado_em and m.lido_em <= (m.recebido_em or m.lido_em):
            delta = _intervalo_s(m.lido_em, m.enviado_em)
            if delta is None:
                inconsistentes.append(m.id)
            else:
                etapas_atraso["app_envio"].append(delta / 60.0)
        if m.enviado_em and m.recebido_em:
            delta = _intervalo_s(m.enviado_em, m.recebido_em)
            if delta is None:
                inconsistentes.append(m.id)
            else:
                etapas_atraso["envio_servidor"].append(delta / 60.0)
        revisao_em = getattr(m, "revisao_em", None)
        aceitacao_rev = getattr(m, "aceitacao_revisao_em", None)
        if revisao_em and aceitacao_rev and callback and revisao_em > callback:
            delta = _intervalo_s(revisao_em, aceitacao_rev)
            if delta is None:
                inconsistentes.append(m.id)
            else:
                etapas_atraso["revisao_posterior"].append(delta / 60.0)

    def _resumo_atraso(valores):
        validos = [v for v in valores if v is not None and v >= 0]
        if not validos:
            return None
        return {
            "medio_min": round(mean(validos), 1),
            "mediano_min": round(median(validos), 1),
            "maximo_min": round(max(validos), 1),
            "n": len(validos),
        }

    return {
        "dispositivos": [{
            "tipo": d.tipo,
            "modelo": d.modelo,
            "nome": d.nome or d.relogio_nome,
            "versao_app": d.versao_app,
            "ultimo_contato_em": d.ultimo_contato_em.isoformat() if d.ultimo_contato_em else None,
            "ultima_medicao_em": d.ultima_medicao_em.isoformat() if d.ultima_medicao_em else None,
            "informado_pelo_dispositivo": {
                "fabricante": (d.diagnostico_fc or {}).get("fabricante") or None,
                "modelo": d.modelo or None,
                "sistema": (d.diagnostico_fc or {}).get("sistema") or None,
                "versao_app": d.versao_app or None,
                "version_code": (d.diagnostico_fc or {}).get("version_code"),
                "ultima_comunicacao": d.ultimo_contato_em.isoformat() if d.ultimo_contato_em else None,
                "recursos": {
                    "qualidade_oficial": (d.diagnostico_fc or {}).get("qualidade_oficial") or None,
                    "permissao_fc": (d.diagnostico_fc or {}).get("permissao_fc"),
                    "permissao_fundo": (d.diagnostico_fc or {}).get("permissao_fundo"),
                    "localizacao_permitida": d.localizacao_permitida,
                },
            },
            "controle_interno": {
                "commit": None,
                "compilado_em": None,
                "instalado_ou_atualizado_em": None,
                "ambiente": None,
                "distribuicao": None,
                "homologacao": "não homologada",
            },
        } for d in dispositivos],
        "origens": Counter((m.origem or m.fonte) for m in medicoes),
        "por_origem": {
            "lwk_relogio": {"nome": "LWK Saúde no relógio", **_stats_origem(relogio, desde, ate)},
            "samsung_health": {"nome": "Samsung Health", **_stats_origem(samsung, desde, ate)},
        },
        "qualidade": QUALIDADE_AUSENTE if not any((m.detalhe or "").strip() for m in medicoes) else "Há detalhe informado em parte das medições.",
        "qualidade_nota": "bpm maior que zero só descarta leitura vazia. Não torna a medição automaticamente confiável.",
        "estado_relogio": monitoramento["estado"],
        "monitoramento": monitoramento,
        "ultima_fc": medicoes[-1].momento.isoformat() if medicoes else None,
        "intervalo_medio_s": originais["medio_s"],
        "intervalo_mediano_s": originais["mediano_s"],
        "intervalo_maximo_s": originais["maximo_s"],
        "intervalo_original": originais,
        "intervalo_minutos": minutos,
        "nota_intervalo": NOTA_INTERVALO_ORIGINAL,
        "cobertura_percentual": cobertura_info["cobertura_percentual"],
        "minutos_periodo": cobertura_info["minutos_periodo"],
        "minutos_com_medicao": cobertura_info["minutos_com_medicao"],
        "minutos_sem_medicao": cobertura_info["minutos_sem_medicao"],
        "cobertura": cobertura_info,
        "lacunas": lacunas,
        "medicoes_invalidas": suspeitas,
        "atraso_medio_min": round(mean(atrasos), 1) if atrasos else None,
        "atraso_mediano_min": round(median(atrasos), 1) if atrasos else None,
        "atraso_p95_min": round(_percentil(atrasos, 0.95), 1) if atrasos else None,
        "atraso_maximo_min": round(max(atrasos), 1) if atrasos else None,
        "atraso_relogio_etapas": {
            "sensor_ate_app": _resumo_atraso(etapas_atraso["sensor_app"]),
            "callback_ate_fila": _resumo_atraso(etapas_atraso["callback_fila"]),
            "fila_ate_tentativa": _resumo_atraso(etapas_atraso["fila_tentativa"]),
            "tentativa_ate_aceitacao": _resumo_atraso(etapas_atraso["tentativa_aceitacao"]),
            "callback_ate_recebimento": _resumo_atraso(etapas_atraso["callback_recebimento"]),
            "revisao_posterior": _resumo_atraso(etapas_atraso["revisao_posterior"]),
            "app_ate_envio": _resumo_atraso(etapas_atraso["app_envio"]),
            "envio_ate_servidor": _resumo_atraso(etapas_atraso["envio_servidor"]),
            "total": _resumo_atraso(atrasos_relogio),
            "ate_60s_apos_callback": ate_60s,
            "n_callback_conhecido": conhecidos_callback,
            "inconsistentes": sorted(set(inconsistentes)),
            "n_inconsistentes": len(set(inconsistentes)),
            "nota": "A meta de 60 s conta depois da disponibilização ao aplicativo. Intervalo negativo fica fora da mediana e do percentil. Horário histórico ausente permanece desconhecido. A captura representativa posterior não substitui o primeiro callback.",
        },
        "alertas": historico_alertas_fc(pessoa, desde, ate),
        "alertas_nota": (
            "Episódios e alertas usam regras diferentes. O episódio agrupa minutos da série canônica, inclusive pico curto no minuto. "
            "O alerta dispara pelo valor gravado, no máximo um por tipo a cada 30 minutos, e só para medições recebidas na última hora. "
            "Por isso pode haver mais episódios do que alertas, sem alterar os limites nem as regras."
        ),
        "comparacoes": [{
            "id": c.id,
            "momento": c.momento.isoformat(),
            "bpm_relogio": c.bpm_relogio,
            "bpm_referencia": c.bpm_referencia,
            "referencia": c.referencia,
            "tipo_aparelho": c.tipo_aparelho or c.referencia,
            "diferenca": None if c.bpm_relogio is None else c.bpm_relogio - c.bpm_referencia,
            "observacoes": c.observacoes,
        } for c in ComparacaoFrequencia.objects.filter(pessoa=pessoa, momento__gte=desde, momento__lte=ate)],
        "aviso_comparacao": "O registro comparativo organiza medições manuais e de aparelhos médicos. Não é validação clínica formal e não gera percentual de confiança clínica.",
        "sensor_sdk": (
            "HEART_RATE_STATUS e HeartRateAccuracy existem no Health Services, mas o aplicativo 0.4.8 ainda não grava esses campos. "
            "A disponibilidade no Galaxy Watch precisa ser confirmada no aparelho. Não há classificação de confiança clínica."
        ),
        "uso_relogio": uso_relogio_dict(pessoa),
        "referencia_em": ate.isoformat(),
        "historico_tecnico": _historico_tecnico(pessoa, params),
    }


def _historico_tecnico(pessoa, params):
    from .historico_tecnico_service import listar

    return listar(pessoa, params)


def registrar_sintoma(pessoa, dados, usuario="") -> tuple[SintomaFrequencia | None, str | None]:
    momento = parse_datetime(str(dados.get("momento") or ""))
    if momento is None:
        return None, "Informe a data e o horário."
    momento = _aware(momento)
    atividade = dados.get("atividade") or ""
    if atividade not in NOME_ATIVIDADE:
        return None, "Informe a atividade."
    sintomas = dados.get("sintomas") or []
    if not isinstance(sintomas, list) or not sintomas or any(s not in NOME_SINTOMA for s in sintomas):
        return None, "Informe ao menos um sintoma da lista."
    if "sem_sintomas" in sintomas and len(sintomas) > 1:
        return None, "Sem sintomas não pode ser marcado junto com outros sintomas."
    duracao = dados.get("duracao_minutos")
    if duracao in ("", None):
        duracao = None
    else:
        try:
            duracao = int(duracao)
        except (TypeError, ValueError):
            return None, "Duração aproximada inválida."
        if duracao < 0 or duracao > 24 * 60:
            return None, "Duração aproximada inválida."
    s = SintomaFrequencia(
        pessoa=pessoa,
        momento=momento,
        atividade=atividade,
        sintomas=sintomas,
        observacoes=str(dados.get("observacoes") or "")[:2000],
        episodio_chave=str(dados.get("episodio_chave") or "")[:40],
        duracao_minutos=duracao,
        origem="declarado",
        usuario=usuario[:150],
        historico=[],
    )
    if dados.get("medicao_id"):
        s.medicao = Medicao.objects.filter(pessoa=pessoa, pk=dados.get("medicao_id"), tipo="frequencia_cardiaca").first()
    if dados.get("alerta_id"):
        s.alerta = AlertaEnviado.objects.filter(pessoa=pessoa, pk=dados.get("alerta_id")).first()
    s.save()
    return s, None


def atualizar_sintoma(sintoma, dados, usuario="") -> tuple[SintomaFrequencia | None, str | None]:
    antes = _sintoma_dict(sintoma)
    if "momento" in dados:
        momento = parse_datetime(str(dados.get("momento") or ""))
        if momento is None:
            return None, "Informe a data e o horário."
        sintoma.momento = _aware(momento)
    if "atividade" in dados:
        atividade = dados.get("atividade") or ""
        if atividade not in NOME_ATIVIDADE:
            return None, "Informe a atividade."
        sintoma.atividade = atividade
    if "sintomas" in dados:
        sintomas = dados.get("sintomas") or []
        if not isinstance(sintomas, list) or not sintomas or any(s not in NOME_SINTOMA for s in sintomas):
            return None, "Informe ao menos um sintoma da lista."
        if "sem_sintomas" in sintomas and len(sintomas) > 1:
            return None, "Sem sintomas não pode ser marcado junto com outros sintomas."
        sintoma.sintomas = sintomas
    if "observacoes" in dados:
        sintoma.observacoes = str(dados.get("observacoes") or "")[:2000]
    if "episodio_chave" in dados:
        sintoma.episodio_chave = str(dados.get("episodio_chave") or "")[:40]
    if "duracao_minutos" in dados:
        duracao = dados.get("duracao_minutos")
        if duracao in ("", None):
            sintoma.duracao_minutos = None
        else:
            try:
                duracao = int(duracao)
            except (TypeError, ValueError):
                return None, "Duração aproximada inválida."
            if duracao < 0 or duracao > 24 * 60:
                return None, "Duração aproximada inválida."
            sintoma.duracao_minutos = duracao
    historico = list(sintoma.historico or [])
    historico.append({
        "em": timezone.now().isoformat(),
        "usuario": usuario[:150],
        "antes": {
            "momento": antes["momento"],
            "atividade": antes["atividade"],
            "sintomas": antes["sintomas"],
            "observacoes": antes["observacoes"],
            "duracao_minutos": antes["duracao_minutos"],
            "episodio_chave": antes["episodio_chave"],
        },
    })
    sintoma.historico = historico[-20:]
    sintoma.usuario = usuario[:150] or sintoma.usuario
    sintoma.save()
    return sintoma, None


def registrar_comparacao(pessoa, dados, usuario="") -> tuple[ComparacaoFrequencia | None, str | None]:
    momento = parse_datetime(str(dados.get("momento") or ""))
    if momento is None:
        return None, "Informe a data e o horário."
    try:
        bpm_ref = int(dados.get("bpm_referencia"))
    except (TypeError, ValueError):
        return None, "Informe a frequência de referência."
    if not 25 <= bpm_ref <= 250:
        return None, "A frequência de referência deve ficar entre 25 e 250 bpm."
    bpm_rel = dados.get("bpm_relogio")
    if bpm_rel not in (None, ""):
        try:
            bpm_rel = int(bpm_rel)
        except (TypeError, ValueError):
            return None, "Frequência do relógio inválida."
    else:
        bpm_rel = None
    referencia = str(dados.get("referencia") or dados.get("tipo_aparelho") or "").strip()[:80]
    if not referencia:
        return None, "Informe se a referência foi manual ou de aparelho médico."
    c = ComparacaoFrequencia(
        pessoa=pessoa,
        momento=_aware(momento),
        bpm_relogio=bpm_rel,
        bpm_referencia=bpm_ref,
        referencia=referencia,
        tipo_aparelho=str(dados.get("tipo_aparelho") or referencia)[:80],
        observacoes=str(dados.get("observacoes") or "")[:2000],
        usuario=usuario[:150],
    )
    c.save()
    return c, None


def csv_historico(pessoa, periodo, uso_medico=False) -> str:
    import csv
    from io import StringIO

    desde, ate = periodo["desde"], periodo["ate"]
    medicoes = medicoes_canonicas(pessoa, desde, ate, uso_medico=uso_medico)
    sonos = _janelas(pessoa, "sono", desde, ate)
    exercicios = _janelas(pessoa, "exercicio", desde, ate)
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(["data_hora", "bpm_media", "bpm_min", "bpm_max", "situacao", "origem", "dispositivo", "qualidade", "atividade", "recebido_em", "atraso_min"])
    for m in medicoes:
        item = historico_item(pessoa, m, sonos, exercicios)
        w.writerow([item["em"], item["bpm"], item["bpm_min"], item["bpm_max"], item["situacao"], item["origem"], item["dispositivo"], item["qualidade"], item["atividade"], item["recebido_em"], item["atraso_min"]])
    return buf.getvalue()


def uso_relogio_dict(pessoa) -> dict:
    periodos = []
    if getattr(pessoa, "id", None):
        periodos = [{
            "id": p.id,
            "inicio": p.inicio.isoformat(),
            "fim": p.fim.isoformat(),
            "motivo": p.motivo,
            "motivo_nome": NOME_MOTIVO_EXCLUSAO.get(p.motivo, p.motivo),
            "observacoes": p.observacoes,
            "usuario": p.usuario,
            "criado_em": p.criado_em.isoformat() if p.criado_em else None,
            "desfeito_em": p.desfeito_em.isoformat() if getattr(p, "desfeito_em", None) else None,
            "desfeito_por": getattr(p, "desfeito_por", "") or "",
            "ativo": getattr(p, "desfeito_em", None) is None,
        } for p in PeriodoExcluidoRelatorio.objects.filter(pessoa=pessoa)]
    desde = getattr(pessoa, "uso_exclusivo_desde", None)
    return {
        "uso_exclusivo_desde": desde.isoformat() if desde else None,
        "periodos_excluidos": periodos,
        "nota": "Visão geral e relatórios médicos usam os mesmos registros quando o uso exclusivo está aplicado. As medições originais permanecem gravadas.",
    }


def desfazer_periodo_excluido(item, usuario=""):
    if item.desfeito_em:
        return item
    item.desfeito_em = timezone.now()
    item.desfeito_por = usuario[:150]
    item.save(update_fields=["desfeito_em", "desfeito_por"])
    return item


def _ausente_diagnostico(valor):
    """Ausente ou vazio. Falso e zero continuam valores informados."""
    return valor is None or valor == "" or valor == {} or valor == []


def _instante_diagnostico(valor):
    if not valor:
        return None
    if hasattr(valor, "isoformat") and not isinstance(valor, str):
        return valor
    data = parse_datetime(str(valor))
    if data is None:
        return None
    if timezone.is_naive(data):
        return timezone.make_aware(data, timezone.utc)
    return data


def _agendamento_limpo(bruto):
    if not isinstance(bruto, dict):
        return None
    campos = (
        "diagnostico_antes_confirmacao", "primeira_pendente_em", "solicitacao_em", "previsto_execucao_em",
        "inicio_worker_em", "motivo", "trabalho_existente", "restricao_rede", "rota_callback", "rota_inicio",
        "rota_usada", "economia", "transmissao_em", "confirmacao_em", "remocao_em", "resultado",
        "callback_em", "entrada_fila_em", "captura_em", "disponibilizacao_em", "em_execucao", "envios_na_hora",
    )
    limpo = {}
    for campo in campos:
        if campo not in bruto:
            continue
        valor = bruto.get(campo)
        if isinstance(valor, str):
            limpo[campo] = valor[:80]
        else:
            limpo[campo] = valor
    return limpo


def _watchdog_limpo(bruto):
    if not isinstance(bruto, dict):
        return None
    campos = (
        "watchdog_ciclo_min", "watchdog_sem_callback_min", "ultimo_callback_em", "ultimo_callback_origem",
        "ultimo_registro_em", "registro_ok", "ultimo_erro", "ultimo_erro_em", "ultima_tentativa_em",
        "ultima_tentativa_resultado", "tentativas_consecutivas", "falha_persistente", "queda_disponivel",
        "queda_interrupcao_inicio", "queda_interrupcao_fim", "no_pulso", "pulso_lido_em", "pulso_efetivo_em",
        "recuperacao_em_andamento",
    )
    limpo = {}
    for campo in campos:
        if campo not in bruto:
            continue
        valor = bruto.get(campo)
        if isinstance(valor, str):
            limpo[campo] = valor[:80]
        else:
            limpo[campo] = valor
    return limpo


def _diagnostico_mais_novo(dados, anterior):
    candidatos_novos = [
        _instante_diagnostico(dados.get("ultimo_callback_em")),
        _instante_diagnostico(dados.get("ultima_fc_em")),
        _instante_diagnostico((dados.get("watchdog") or {}).get("ultimo_callback_em") if isinstance(dados.get("watchdog"), dict) else None),
    ]
    candidatos_velhos = [
        _instante_diagnostico(anterior.get("ultimo_callback_em")),
        _instante_diagnostico(anterior.get("ultima_fc_em")),
        _instante_diagnostico((anterior.get("watchdog") or {}).get("ultimo_callback_em") if isinstance(anterior.get("watchdog"), dict) else None),
    ]
    novo = max((c for c in candidatos_novos if c is not None), default=None)
    velho = max((c for c in candidatos_velhos if c is not None), default=None)
    if novo is None or velho is None:
        return True
    return novo >= velho


def registrar_diagnostico_fc(dispositivo, dados):
    if dispositivo is None or dispositivo.tipo != "relogio" or not isinstance(dados, dict):
        return
    # Sem os campos do relógio o lote veio pela ponte do celular: preserva o diagnóstico já gravado.
    if not any(
        not _ausente_diagnostico(dados.get(campo))
        for campo in (
            "ultima_fc_em",
            "ultima_fc_bpm",
            "hr_recebidos",
            "fila_pendente",
            "qualidade_oficial",
            "version_code",
            "confirmacao_limites",
            "limites_versao",
            "limites_conhecidos",
            "watchdog",
            "ultimo_callback_em",
            "registro_ok",
            "queda_disponivel",
        )
    ):
        return
    anterior = dispositivo.diagnostico_fc if isinstance(getattr(dispositivo, "diagnostico_fc", None), dict) else {}
    watchdog = _watchdog_limpo(dados.get("watchdog"))
    limpo = {
        "fila_pendente": dados.get("fila_pendente"),
        "ultima_fc_em": dados.get("ultima_fc_em"),
        "ultima_fc_bpm": dados.get("ultima_fc_bpm"),
        "hr_recebidos": dados.get("hr_recebidos"),
        "hr_descartados_zero": dados.get("hr_descartados_zero"),
        "permissao_fc": dados.get("permissao_fc"),
        "permissao_fundo": dados.get("permissao_fundo"),
        "qualidade_oficial": str(dados.get("qualidade_oficial") or "")[:120] if "qualidade_oficial" in dados else None,
        "version_code": dados.get("version_code"),
        "fabricante": str(dados.get("fabricante") or "")[:60] if "fabricante" in dados else None,
        "sistema": str(dados.get("sistema") or "")[:60] if "sistema" in dados else None,
        "limites_conhecidos": dados.get("limites_conhecidos"),
        "limites_versao": str(dados.get("limites_versao") or "")[:32] if "limites_versao" in dados else None,
        "limites_min": dados.get("limites_min"),
        "limites_max": dados.get("limites_max"),
        "limites_alterado_em": str(dados.get("limites_alterado_em") or "")[:40] if "limites_alterado_em" in dados else None,
        "limites_recebido_em": str(dados.get("limites_recebido_em") or "")[:40] if "limites_recebido_em" in dados else None,
        "limites_aplicado_em": str(dados.get("limites_aplicado_em") or "")[:40] if "limites_aplicado_em" in dados else None,
        "ultimo_429_em": str(dados.get("ultimo_429_em") or "")[:40] if "ultimo_429_em" in dados else None,
        "bloqueios_recentes": dados.get("bloqueios_recentes"),
        "retry_after_s": dados.get("retry_after_s"),
        "fila_mais_antiga_em": dados.get("fila_mais_antiga_em"),
        "situacao_limites": str(dados.get("situacao_limites") or "")[:40] if "situacao_limites" in dados else None,
        "confirmacao_limites": _confirmacao_limites(dados.get("confirmacao_limites")),
        "fila_bytes": dados.get("fila_bytes"),
        "fila_descartados": dados.get("fila_descartados"),
        "fila_por_tipo": dados.get("fila_por_tipo") if isinstance(dados.get("fila_por_tipo"), dict) else None,
        "fila_linhas": dados.get("fila_linhas"),
        "fila_linhas_por_tipo": dados.get("fila_linhas_por_tipo") if isinstance(dados.get("fila_linhas_por_tipo"), dict) else None,
        "fila_confirmadas_no_arquivo": dados.get("fila_confirmadas_no_arquivo"),
        "fila_migracao": str(dados.get("fila_migracao") or "")[:2000] if "fila_migracao" in dados else None,
        "fila_migracao_original": str(dados.get("fila_migracao_original") or "")[:1200] if "fila_migracao_original" in dados else None,
        "fila_migracao_verificacao": str(dados.get("fila_migracao_verificacao") or "")[:1200] if "fila_migracao_verificacao" in dados else None,
        "migracao_original_perdida": dados.get("migracao_original_perdida") if "migracao_original_perdida" in dados else None,
        "diagnostico_antes_confirmacao": dados.get("diagnostico_antes_confirmacao") if "diagnostico_antes_confirmacao" in dados else None,
        "agendamento": _agendamento_limpo(dados.get("agendamento")),
        "ultima_confirmacao_em": str(dados.get("ultima_confirmacao_em") or "")[:40] if "ultima_confirmacao_em" in dados else None,
        "ultima_remocao_em": str(dados.get("ultima_remocao_em") or "")[:40] if "ultima_remocao_em" in dados else None,
        "fila_prioridade_pendente": dados.get("fila_prioridade_pendente"),
        "situacao_fc": str(dados.get("situacao_fc") or "")[:40] if "situacao_fc" in dados else None,
        "watchdog": watchdog,
        "ultimo_callback_em": dados.get("ultimo_callback_em") if "ultimo_callback_em" in dados else (watchdog or {}).get("ultimo_callback_em"),
        "registro_ok": dados.get("registro_ok") if "registro_ok" in dados else (watchdog or {}).get("registro_ok"),
        "queda_disponivel": dados.get("queda_disponivel") if "queda_disponivel" in dados else (watchdog or {}).get("queda_disponivel"),
        "em": timezone.now().isoformat(),
    }
    if not hasattr(dispositivo, "diagnostico_fc"):
        return
    mais_novo = _diagnostico_mais_novo(dados, anterior)
    for campo, valor in list(limpo.items()):
        if campo == "em":
            continue
        if not mais_novo and not _ausente_diagnostico(anterior.get(campo)):
            limpo[campo] = anterior.get(campo)
            continue
        if _ausente_diagnostico(valor) and not _ausente_diagnostico(anterior.get(campo)):
            limpo[campo] = anterior.get(campo)
    dispositivo.diagnostico_fc = limpo
    dispositivo.save(update_fields=["diagnostico_fc"])
    pulso = None
    efetivo = None
    identificado = None
    if watchdog and isinstance(watchdog.get("no_pulso"), bool):
        pulso = watchdog.get("no_pulso")
        efetivo = _instante_diagnostico(watchdog.get("pulso_efetivo_em"))
        identificado = _instante_diagnostico(watchdog.get("pulso_lido_em"))
    if isinstance(pulso, bool):
        from .estado_relogio import registrar_no_pulso

        registrar_no_pulso(dispositivo.id, pulso, timezone.now(), efetivo=efetivo, identificado=identificado)
    try:
        from .historico_tecnico_service import observar_pessoa

        observar_pessoa(getattr(dispositivo, "pessoa", None))
    except Exception:
        pass


def _confirmacao_limites(bruto):
    if not isinstance(bruto, dict):
        return None
    return {
        "pessoa_id": bruto.get("pessoa_id"),
        "fc_minima": bruto.get("fc_minima"),
        "fc_maxima": bruto.get("fc_maxima"),
        "versao": str(bruto.get("versao") or "")[:32],
        "alterado_em": str(bruto.get("alterado_em") or "")[:40],
        "recebido_em": str(bruto.get("recebido_em") or "")[:40],
        "aplicado_em": str(bruto.get("aplicado_em") or "")[:40],
    }


def registrar_uso_exclusivo(pessoa, dados) -> tuple[PessoaMonitorada | None, str | None]:
    bruto = dados.get("uso_exclusivo_desde")
    if bruto in (None, ""):
        pessoa.uso_exclusivo_desde = None
        pessoa.save(update_fields=["uso_exclusivo_desde", "atualizado_em"])
        return pessoa, None
    momento = parse_datetime(str(bruto))
    if momento is None:
        return None, "Informe a data e o horário de início do uso exclusivo."
    pessoa.uso_exclusivo_desde = _aware(momento)
    pessoa.save(update_fields=["uso_exclusivo_desde", "atualizado_em"])
    return pessoa, None


def registrar_periodo_excluido(pessoa, dados, usuario="") -> tuple[PeriodoExcluidoRelatorio | None, str | None]:
    inicio = parse_datetime(str(dados.get("inicio") or ""))
    fim = parse_datetime(str(dados.get("fim") or ""))
    if inicio is None or fim is None:
        return None, "Informe o início e o fim do período."
    inicio, fim = _aware(inicio), _aware(fim)
    if fim < inicio:
        return None, "O fim do período deve ser depois do início."
    motivo = dados.get("motivo") or ""
    if motivo not in NOME_MOTIVO_EXCLUSAO:
        return None, "Informe se outra pessoa usou o relógio ou se o usuário não pôde ser identificado."
    item = PeriodoExcluidoRelatorio(
        pessoa=pessoa,
        inicio=inicio,
        fim=fim,
        motivo=motivo,
        observacoes=str(dados.get("observacoes") or "")[:2000],
        usuario=usuario[:150],
    )
    item.save()
    return item, None


def registrar_atividade_declarada(pessoa, dados, usuario="") -> tuple[AtividadeDeclarada | None, str | None]:
    chave = str(dados.get("episodio_chave") or "").strip()[:40]
    if not chave:
        return None, "Informe o episódio."
    atividade = dados.get("atividade") or ""
    if atividade not in NOME_ATIVIDADE:
        return None, "Informe a atividade."
    momento = parse_datetime(str(dados.get("momento") or "")) or timezone.now()
    item = AtividadeDeclarada(
        pessoa=pessoa,
        episodio_chave=chave,
        momento=_aware(momento),
        atividade=atividade,
        observacoes=str(dados.get("observacoes") or "")[:2000],
        usuario=usuario[:150],
    )
    item.save()
    return item, None
