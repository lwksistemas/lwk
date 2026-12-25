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
    Dispositivo,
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
    "Recuperação só quando existir medição posterior com média e extremos dentro dos limites.",
    "Lacuna maior que 3 minutos encerra o episódio como interrompido por falta de dados. Ausência de medição não é recuperação.",
    "Estes critérios agrupam medições. Não diagnosticam arritmia, taquicardia, fibrilação atrial nem outra doença cardíaca.",
]
NOTA_PERCENTUAL_FORA = (
    "O percentual fora dos limites é a fração dos minutos medidos em que a média ou um extremo saiu da faixa. "
    "Não é o percentual do tempo total do período em alteração."
)
NOTA_DURACAO = "A duração é estimada pelos horários da primeira e da última medição alterada. Não confirma alteração contínua."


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


def filtrar_uso_medico(pessoa, medicoes):
    """Remove dos relatórios o que está fora do uso exclusivo ou em janela não identificada. Não apaga medições."""
    desde = getattr(pessoa, "uso_exclusivo_desde", None)
    excluidos = []
    if getattr(pessoa, "id", None):
        excluidos = list(PeriodoExcluidoRelatorio.objects.filter(pessoa=pessoa))
    saida = []
    for m in medicoes:
        if desde and m.momento < desde:
            continue
        if any(p.inicio <= m.momento <= p.fim for p in excluidos):
            continue
        saida.append(m)
    return saida


def _qualidade(medicao) -> str:
    detalhe = (getattr(medicao, "detalhe", None) or "").strip()
    return detalhe or QUALIDADE_AUSENTE


def _atraso_min(medicao):
    if not medicao.momento or not medicao.recebido_em:
        return None
    return round((medicao.recebido_em - medicao.momento).total_seconds() / 60.0, 1)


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
    mins, maxs = [], []
    for m in medicoes:
        mins.append(m.valor_min if getattr(m, "valor_min", None) is not None else m.valor)
        maxs.append(m.valor_max if getattr(m, "valor_max", None) is not None else m.valor)
    return (min(mins) if mins else None, max(maxs) if maxs else None)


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
            escolhida = grupo["relogio"][-1]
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
        elif _lado_minuto(pessoa, depois) is None:
            recuperacao = depois
            situacao = "recuperado"
        elif depois.momento - fim > INTERVALO_EPISODIO:
            situacao = "interrompido_sem_dados"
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
            "duracao_nota": NOTA_DURACAO,
            "situacao": situacao,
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
        saida.append({
            "em": em.isoformat(),
            "valor": round(sum(vals) / len(vals), 1),
            "min": round(min(mins), 1),
            "max": round(max(maxs), 1),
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
        "medicao_id": s.medicao_id,
        "alerta_id": s.alerta_id,
        "episodio_chave": s.episodio_chave,
        "origem": "declarado",
        "origem_nome": "Declarado pelo usuário",
        "usuario": s.usuario,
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
    atrasos = [a for a in (_atraso_min(m) for m in medicoes) if a is not None]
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
            "acima_limite": len(acima),
            "abaixo_limite": len(abaixo),
            "fora_limite": len(fora),
            "percentual_fora": round(100.0 * len(fora) / len(medicoes), 1) if medicoes else 0.0,
            "percentual_fora_nota": NOTA_PERCENTUAL_FORA,
            "cobertura_percentual": cobertura,
            "lacunas_quantidade": len(lacunas),
            "lacunas_minutos": round(sum(l["minutos"] for l in lacunas), 1),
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
        "origens": [{"nome": k, "registros": v} for k, v in origens.most_common()],
        "origens_serie": [{"nome": k, "registros": v} for k, v in origens_canonicas.most_common()],
        "serie_nota": "A série usa um valor representativo por minuto e preserva a mínima e a máxima reais. Se o app do relógio mediu naquele minuto, vale essa amostra; senão, vale a mediana do Samsung Health. O histórico gravado não é alterado.",
        "qualidade": QUALIDADE_AUSENTE if not any((m.detalhe or "").strip() for m in medicoes) else "Há medições com detalhe informado pelo dispositivo.",
        "aviso": AVISO_MEDICO,
        "aviso_portador": AVISO_PORTADOR,
        "criterios_episodio": CRITERIOS_EPISODIO,
    }


def historico_item(pessoa, m, sonos, exercicios) -> dict:
    lado = _lado_minuto(pessoa, m)
    vmin, vmax = _extremos_minuto(m)
    if lado is None:
        situacao = "Dentro dos limites"
    elif _lado(pessoa, m.valor) is None:
        situacao = "Pico fora do limite no minuto" if lado == "alta" else "Mínima fora do limite no minuto"
    else:
        situacao = "Acima do limite" if lado == "alta" else "Abaixo do limite"
    return {
        "id": m.id,
        "em": m.momento.isoformat(),
        "bpm": m.valor,
        "bpm_min": vmin,
        "bpm_max": vmax,
        "situacao": situacao,
        "fora_do_limite": lado is not None,
        "lado": lado,
        "origem": m.origem or m.fonte,
        "fonte": m.fonte,
        "dispositivo": m.aparelho or "não informado",
        "qualidade": _qualidade(m),
        "atividade": _atividade_em(m.momento, sonos, exercicios),
        "recebido_em": m.recebido_em.isoformat() if m.recebido_em else None,
        "atraso_min": _atraso_min(m),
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
            "alertas": [{"id": a.id, "tipo": a.tipo, "valor": a.valor, "em": a.criado_em.isoformat()} for a in janela_alertas],
            "qualidade": QUALIDADE_AUSENTE,
        })
    return saida


def _stats_origem(medicoes, desde, ate) -> dict:
    intervalos = [(b.momento - a.momento).total_seconds() for a, b in zip(medicoes, medicoes[1:])]
    atrasos = [a for a in (_atraso_min(m) for m in medicoes) if a is not None]
    canon = serie_canonica(medicoes)
    minutos_periodo, cobertura = _cobertura(desde, ate, len(canon))
    qualidade = QUALIDADE_AUSENTE if not any((m.detalhe or "").strip() for m in medicoes) else "Há detalhe informado em parte das medições."
    return {
        "quantidade": len(medicoes),
        "minutos_com_medicao": len(canon),
        "intervalo_medio_s": round(mean(intervalos), 1) if intervalos else None,
        "intervalo_mediano_s": round(median(intervalos), 1) if intervalos else None,
        "intervalo_maximo_s": round(max(intervalos), 1) if intervalos else None,
        "atraso_medio_min": round(mean(atrasos), 1) if atrasos else None,
        "atraso_mediano_min": round(median(atrasos), 1) if atrasos else None,
        "atraso_p95_min": round(_percentil(atrasos, 0.95), 1) if atrasos else None,
        "atraso_maximo_min": round(max(atrasos), 1) if atrasos else None,
        "cobertura_percentual": cobertura,
        "minutos_periodo": minutos_periodo,
        "qualidade": qualidade,
        "ultima_medicao": medicoes[-1].momento.isoformat() if medicoes else None,
        "lacunas": _lacunas(canon, desde, ate),
    }


def diagnostico_tecnico(pessoa, periodo) -> dict:
    from .estado_relogio import estado_relogio

    desde, ate = periodo["desde"], periodo["ate"]
    medicoes = medicoes_periodo(pessoa, desde, ate)
    relogio = [m for m in medicoes if m.fonte == "relogio"]
    samsung = [m for m in medicoes if m.fonte != "relogio"]
    intervalos = [(b.momento - a.momento).total_seconds() for a, b in zip(medicoes, medicoes[1:])]
    atrasos = [a for a in (_atraso_min(m) for m in medicoes) if a is not None]
    dispositivos = list(Dispositivo.objects.filter(pessoa=pessoa, revogado_em__isnull=True))
    estado = estado_relogio(pessoa)
    suspeitas = Medicao.objects.filter(pessoa=pessoa, tipo="frequencia_cardiaca", momento__gte=desde, momento__lte=ate).filter(valor__lte=0).count()
    canon = serie_canonica(medicoes)
    minutos_periodo, cobertura = _cobertura(desde, ate, len(canon))
    return {
        "dispositivos": [{
            "tipo": d.tipo,
            "modelo": d.modelo,
            "nome": d.nome or d.relogio_nome,
            "versao_app": d.versao_app,
            "ultimo_contato_em": d.ultimo_contato_em.isoformat() if d.ultimo_contato_em else None,
            "ultima_medicao_em": d.ultima_medicao_em.isoformat() if d.ultima_medicao_em else None,
        } for d in dispositivos],
        "origens": Counter((m.origem or m.fonte) for m in medicoes),
        "por_origem": {
            "lwk_relogio": {"nome": "LWK Saúde no relógio", **_stats_origem(relogio, desde, ate)},
            "samsung_health": {"nome": "Samsung Health", **_stats_origem(samsung, desde, ate)},
        },
        "qualidade": QUALIDADE_AUSENTE if not any((m.detalhe or "").strip() for m in medicoes) else "Há detalhe informado em parte das medições.",
        "qualidade_nota": "bpm maior que zero só descarta leitura vazia. Não torna a medição automaticamente confiável.",
        "estado_relogio": estado,
        "ultima_fc": medicoes[-1].momento.isoformat() if medicoes else None,
        "intervalo_medio_s": round(mean(intervalos), 1) if intervalos else None,
        "intervalo_mediano_s": round(median(intervalos), 1) if intervalos else None,
        "intervalo_maximo_s": round(max(intervalos), 1) if intervalos else None,
        "cobertura_percentual": cobertura,
        "minutos_periodo": minutos_periodo,
        "lacunas": _lacunas(canon, desde, ate),
        "medicoes_invalidas": suspeitas,
        "atraso_medio_min": round(mean(atrasos), 1) if atrasos else None,
        "atraso_mediano_min": round(median(atrasos), 1) if atrasos else None,
        "atraso_p95_min": round(_percentil(atrasos, 0.95), 1) if atrasos else None,
        "atraso_maximo_min": round(max(atrasos), 1) if atrasos else None,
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
        "sensor_sdk": "A qualidade oficial (HEART_RATE_STATUS / HeartRateAccuracy) ainda não é gravada pelo aplicativo atual.",
        "uso_relogio": uso_relogio_dict(pessoa),
    }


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
    s = SintomaFrequencia(
        pessoa=pessoa,
        momento=momento,
        atividade=atividade,
        sintomas=sintomas,
        observacoes=str(dados.get("observacoes") or "")[:2000],
        episodio_chave=str(dados.get("episodio_chave") or "")[:40],
        origem="declarado",
        usuario=usuario[:150],
    )
    if dados.get("medicao_id"):
        s.medicao = Medicao.objects.filter(pessoa=pessoa, pk=dados.get("medicao_id"), tipo="frequencia_cardiaca").first()
    if dados.get("alerta_id"):
        s.alerta = AlertaEnviado.objects.filter(pessoa=pessoa, pk=dados.get("alerta_id")).first()
    s.save()
    return s, None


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
        } for p in PeriodoExcluidoRelatorio.objects.filter(pessoa=pessoa)]
    desde = getattr(pessoa, "uso_exclusivo_desde", None)
    return {
        "uso_exclusivo_desde": desde.isoformat() if desde else None,
        "periodos_excluidos": periodos,
        "nota": "Os períodos excluídos saem só dos relatórios médicos. As medições originais permanecem gravadas.",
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
