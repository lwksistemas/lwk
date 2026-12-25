"""Resumo das medições: painel, tela da pessoa e PDF usam os mesmos números."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median

from django.db.models import Max, Q
from django.utils import timezone

from .models import NOME_TIPO, TIPOS_MEDICAO, UNIDADE_TIPO, Dispositivo, Medicao, PessoaMonitorada

CAMPOS = (
    "id", "tipo", "inicio", "fim", "momento", "valor", "valor2", "valor_min", "valor_max",
    "detalhe", "origem", "aparelho", "fonte",
    "gravado_no_hc", "lido_em", "enviado_em", "recebido_em", "verificado_em", "importacao",
)


def _num(valor: float, casas: int = 0) -> str:
    texto = f"{valor:.{casas}f}"
    return texto.replace(".", ",")


def horas_minutos(minutos: float) -> str:
    total = int(round(minutos))
    h, m = divmod(total, 60)
    if h == 0:
        return f"{m} min"
    return f"{h} h" if m == 0 else f"{h} h {m} min"


def formatar_valor(tipo: str, valor: float, valor2: float | None = None) -> str:
    if tipo in ("frequencia_cardiaca", "fc_repouso"):
        return f"{_num(valor)} bpm"
    if tipo == "spo2":
        return f"{_num(valor)}%"
    if tipo == "pressao":
        return f"{_num(valor)}/{_num(valor2 or 0)} mmHg"
    if tipo == "respiracao":
        return f"{_num(valor, 1)} rpm"
    if tipo == "hrv":
        return f"{_num(valor)} ms"
    if tipo in ("temp_pele", "temp_corporal"):
        return f"{_num(valor, 1)} °C"
    if tipo == "passos":
        return f"{_num(valor)} passos"
    if tipo in ("calorias", "calorias_ativas", "metabolismo"):
        return f"{_num(valor)} kcal"
    if tipo == "distancia":
        return f"{_num(valor / 1000, 1)} km" if valor >= 1000 else f"{_num(valor)} m"
    if tipo == "andares":
        return f"{_num(valor, 0 if float(valor).is_integer() else 1)} andares"
    if tipo == "elevacao":
        return f"{_num(valor)} m"
    if tipo == "vo2":
        return f"{_num(valor, 1)} ml/kg/min"
    if tipo == "peso":
        return f"{_num(valor, 1)} kg"
    if tipo == "gordura":
        return f"{_num(valor, 1)}%"
    if tipo == "glicemia":
        return f"{_num(valor)} mg/dL"
    if tipo == "altura":
        return f"{_num(valor)} cm"
    if tipo in ("sono", "exercicio"):
        return horas_minutos(valor)
    return _num(valor, 1)


def _minutos(delta) -> float:
    return delta.total_seconds() / 60.0


def _mediana(valores):
    return round(median(valores), 1) if valores else None


def pressao_fora(pessoa: PessoaMonitorada, sistolica: float, diastolica: float | None) -> str | None:
    """'pa_alta', 'pa_baixa' ou None, pelos limites que o responsável configurou."""
    d = diastolica or 0
    if (pessoa.pa_sistolica_max and sistolica > pessoa.pa_sistolica_max) or (pessoa.pa_diastolica_max and diastolica and d > pessoa.pa_diastolica_max):
        return "pa_alta"
    if (pessoa.pa_sistolica_min and sistolica < pessoa.pa_sistolica_min) or (pessoa.pa_diastolica_min and diastolica and d < pessoa.pa_diastolica_min):
        return "pa_baixa"
    return None


def fora_do_limite(pessoa: PessoaMonitorada, tipo: str, valor: float, valor2: float | None = None) -> bool:
    if tipo == "pressao":
        return pressao_fora(pessoa, valor, valor2) is not None
    if tipo == "frequencia_cardiaca":
        return valor > pessoa.fc_maxima or valor < pessoa.fc_minima
    if tipo == "spo2":
        return valor < pessoa.spo2_minima
    return False


def totais_painel(linhas: list[dict]) -> dict:
    """Números do topo do painel. Comunicação = celular falou com o servidor na última hora."""
    agora = timezone.now()
    hora = timedelta(hours=1)
    ativas = [p for p in linhas if p["ativo"]]

    def recente(iso, limite):
        return bool(iso) and agora - datetime.fromisoformat(iso) <= limite

    parciais = 0
    for p in ativas:
        comunicando = recente(p["ultimo_contato"], hora)
        relogio_ok = recente(p["ultima_do_relogio"], timedelta(hours=p["sem_medicao_horas"] or 2))
        if not (comunicando and relogio_ok):
            parciais += 1
    return {
        "pessoas": len(ativas),
        "celulares_comunicando": sum(1 for p in ativas if recente(p["ultimo_contato"], hora)),
        "parciais": parciais,
        "alertas_24h": sum(p["alertas_24h"] for p in linhas),
    }


def _momento(m):
    return m["momento"] or m["fim"]


def _fc_canonica_linhas(linhas):
    """Mesma série da página Frequência cardíaca: um valor por minuto, com mínima e máxima."""
    from types import SimpleNamespace

    from .frequencia_service import serie_canonica

    objs = [
        SimpleNamespace(
            id=m.get("id") or i,
            momento=_momento(m),
            valor=m["valor"],
            valor_min=m.get("valor_min"),
            valor_max=m.get("valor_max"),
            fonte=m.get("fonte") or "health_connect",
            origem=m.get("origem") or "",
            aparelho=m.get("aparelho") or "",
            detalhe=m.get("detalhe") or "",
            recebido_em=m.get("recebido_em"),
        )
        for i, m in enumerate(linhas)
        if _momento(m) and m.get("valor")
    ]
    saida = []
    for c in serie_canonica(objs):
        saida.append({
            "id": c.id,
            "tipo": "frequencia_cardiaca",
            "inicio": c.momento,
            "fim": c.momento,
            "momento": c.momento,
            "valor": c.valor,
            "valor2": None,
            "valor_min": c.minuto_min,
            "valor_max": c.minuto_max,
            "detalhe": c.detalhe,
            "origem": c.origem,
            "aparelho": c.aparelho,
            "fonte": c.fonte,
            "gravado_no_hc": None,
            "lido_em": None,
            "enviado_em": None,
            "recebido_em": c.recebido_em,
            "verificado_em": None,
            "importacao": False,
        })
    return saida


def _resumo_tipo(pessoa, tipo, linhas) -> dict:
    base = {"tipo": tipo, "nome": NOME_TIPO[tipo], "unidade": UNIDADE_TIPO.get(tipo, "")}
    if not linhas:
        return {**base, "registros": 0}
    originais = len(linhas)
    if tipo == "frequencia_cardiaca":
        linhas = _fc_canonica_linhas(linhas)
        if not linhas:
            return {**base, "registros": originais}
    linhas = sorted(linhas, key=_momento)
    ultima = linhas[-1]
    intervalos = [
        _minutos(_momento(b) - _momento(a)) for a, b in zip(linhas, linhas[1:], strict=False) if _momento(b) > _momento(a)
    ]
    # Velocidade normal: só o que chegou depois do pareamento (a importação inicial distorce).
    ao_vivo = [m for m in linhas if not m["importacao"]]
    atraso_hc = [_minutos(m["gravado_no_hc"] - _momento(m)) for m in ao_vivo if m["gravado_no_hc"] and m["gravado_no_hc"] >= _momento(m)]
    atraso_servidor = [_minutos(m["recebido_em"] - _momento(m)) for m in ao_vivo if m.get("recebido_em") and m["recebido_em"] >= _momento(m)]
    valores = [m["valor"] for m in linhas]
    numerico = tipo not in ("sono", "exercicio", "passos", "calorias", "calorias_ativas", "distancia", "andares", "elevacao")
    return {
        **base,
        "registros": originais if tipo == "frequencia_cardiaca" else len(linhas),
        "primeira": linhas[0]["inicio"].isoformat(),
        "ultima": _momento(ultima).isoformat(),
        "ao_vivo": len(ao_vivo),
        "importadas": len(linhas) - len(ao_vivo),
        "ultimo_valor": formatar_valor(tipo, ultima["valor"], ultima["valor2"]),
        "minimo": formatar_valor(tipo, min((m.get("valor_min") if m.get("valor_min") is not None else m["valor"]) for m in linhas)) if numerico and tipo != "pressao" else None,
        "maximo": formatar_valor(tipo, max((m.get("valor_max") if m.get("valor_max") is not None else m["valor"]) for m in linhas)) if numerico and tipo != "pressao" else None,
        "intervalo_mediano_min": _mediana(intervalos),
        "atraso_hc_mediano_min": _mediana(atraso_hc),
        "atraso_servidor_mediano_min": _mediana(atraso_servidor),
        "atraso_servidor_maximo_min": round(max(atraso_servidor), 1) if atraso_servidor else None,
        "fora_do_limite": sum(
            1 for m in linhas
            if (
                fora_do_limite(pessoa, tipo, m["valor"], m["valor2"])
                or (tipo == "frequencia_cardiaca" and (
                    (m.get("valor_max") is not None and m["valor_max"] > pessoa.fc_maxima)
                    or (m.get("valor_min") is not None and m["valor_min"] < pessoa.fc_minima)
                ))
            )
        ),
        "origens": [{"nome": nome, "registros": qtd} for nome, qtd in Counter(m["origem"] or "não informado" for m in linhas).most_common()],
    }


# Teste e avisos de "restabelecido" não são alarmes: não entram na contagem de alertas.
# queda_local: complemento de uma queda já contada (não é nova ocorrência).
NAO_CONTAM_COMO_ALERTA = ("teste", "comunicacao_ok", "medicao_ok", "bateria_ok", "queda_local")
# Testes e simulados fora dos indicadores reais. "contains" e não "contexto__teste=True": alerta sem a chave
# "teste" daria NULL no exclude e o alerta REAL sumiria da contagem (32 alertas antigos sem a chave em 16/12/2026).
SO_TESTE = Q(contexto__contains={"teste": True})


def _alertas_por_dia(pessoa, desde, ate) -> dict:
    from .models import AlertaEnviado

    contagem = Counter()
    for criado in AlertaEnviado.objects.filter(pessoa=pessoa, criado_em__gte=desde, criado_em__lte=ate).exclude(tipo__in=NAO_CONTAM_COMO_ALERTA).exclude(SO_TESTE).values_list("criado_em", flat=True):
        contagem[timezone.localtime(criado).date()] += 1
    return contagem


def _dias(pessoa, por_tipo, desde, ate, alertas=None, quantidade=None) -> list[dict]:
    """Uma linha por dia (fuso local): FC, SpO2, passos e sono."""
    fuso = timezone.get_current_timezone()
    dia_de = lambda instante: timezone.localtime(instante, fuso).date()  # noqa: E731
    fc = defaultdict(list)
    fc_extremos = defaultdict(lambda: {"min": [], "max": []})
    fc_canon = _fc_canonica_linhas(por_tipo.get("frequencia_cardiaca", []))
    for m in fc_canon:
        dia = dia_de(_momento(m))
        fc[dia].append(m["valor"])
        fc_extremos[dia]["min"].append(m["valor_min"] if m.get("valor_min") is not None else m["valor"])
        fc_extremos[dia]["max"].append(m["valor_max"] if m.get("valor_max") is not None else m["valor"])
    spo2 = defaultdict(list)
    for m in por_tipo.get("spo2", []):
        spo2[dia_de(_momento(m))].append(m["valor"])
    # Celular, Samsung Health e o app do relógio podem contar o mesmo dia: vale a maior soma entre as origens.
    def por_origem(tipo):
        grupos = defaultdict(lambda: defaultdict(float))
        for m in por_tipo.get(tipo, []):
            grupos[dia_de(_momento(m))][m["origem"]] += m["valor"]
        return grupos

    def maior(grupos, dia, casas=0):
        if dia not in grupos:
            return None
        return round(max(grupos[dia].values()), casas)

    passos = por_origem("passos")
    calorias = por_origem("calorias")
    calorias_ativas = por_origem("calorias_ativas")
    distancia = por_origem("distancia")
    andares = por_origem("andares")
    elevacao = por_origem("elevacao")
    sono = defaultdict(float)
    for m in por_tipo.get("sono", []):
        sono[dia_de(m["fim"])] += m["valor"]
    pressao = defaultdict(list)
    for m in por_tipo.get("pressao", []):
        pressao[dia_de(_momento(m))].append((m["valor"], m["valor2"] or 0))
    alertas = alertas or {}

    saida = []
    ultimo = dia_de(ate)
    # "7 dias" = hoje e os 6 anteriores (antes saíam 8 datas).
    dia = ultimo - timedelta(days=(quantidade or max(1, (ate - desde).days)) - 1)
    while dia <= ultimo:
        f, s = fc.get(dia, []), spo2.get(dia, [])
        saida.append({
            "dia": dia.isoformat(),
            "fc_min": round(min(fc_extremos[dia]["min"])) if f else None,
            "fc_media": round(sum(f) / len(f)) if f else None,
            "fc_max": round(max(fc_extremos[dia]["max"])) if f else None,
            "fc_fora": sum(
                1 for m in fc_canon
                if dia_de(_momento(m)) == dia and (
                    fora_do_limite(pessoa, "frequencia_cardiaca", m["valor"])
                    or (m.get("valor_max") is not None and m["valor_max"] > pessoa.fc_maxima)
                    or (m.get("valor_min") is not None and m["valor_min"] < pessoa.fc_minima)
                )
            ),
            "spo2_min": round(min(s)) if s else None,
            "spo2_media": round(sum(s) / len(s)) if s else None,
            "passos": maior(passos, dia),
            "calorias": maior(calorias, dia),
            "calorias_ativas": maior(calorias_ativas, dia),
            "distancia": maior(distancia, dia),
            "andares": maior(andares, dia, 1),
            "elevacao": maior(elevacao, dia),
            "sono_min": round(sono[dia]) if dia in sono else None,
            "pressao": (
                f"{round(sum(a for a, _ in pressao[dia]) / len(pressao[dia]))}/{round(sum(b for _, b in pressao[dia]) / len(pressao[dia]))}"
                if dia in pressao else None
            ),
            "alertas": alertas.get(dia, 0),
        })
        dia += timedelta(days=1)
    return saida


MAX_PONTOS = 400
# Com o período conhecido, as faixas têm largura fixa: 24 h = 5 min, 7 dias = 35 min, 30 dias = 2 h 30.
FAIXAS_PERIODO = 288


def _serie(linhas, desde=None, ate=None) -> list[dict]:
    """Medições no tempo para o gráfico. Muitas amostras viram médias por faixa (com mín. e máx.)."""
    linhas = sorted(linhas, key=_momento)
    if desde is not None and ate is not None and len(linhas) > FAIXAS_PERIODO:
        # O relógio manda uma leitura a cada poucos segundos: sem isto a linha vira um borrão.
        passo = (ate - desde) / FAIXAS_PERIODO
        faixas = defaultdict(list)
        for m in linhas:
            faixas[max(0, min(FAIXAS_PERIODO - 1, int((_momento(m) - desde) / passo)))].append(m)
        return [
            {
                "em": (desde + passo * i + passo / 2).isoformat(),
                "valor": round(sum(p["valor"] for p in pts) / len(pts), 1),
                "min": round(min((p.get("valor_min") if p.get("valor_min") is not None else p["valor"]) for p in pts), 1),
                "max": round(max((p.get("valor_max") if p.get("valor_max") is not None else p["valor"]) for p in pts), 1),
            }
            for i, pts in sorted(faixas.items())
        ]
    if len(linhas) <= MAX_PONTOS:
        return [
            {
                "em": _momento(m).isoformat(),
                "valor": round(m["valor"], 1),
                "min": round(m["valor_min"] if m.get("valor_min") is not None else m["valor"], 1),
                "max": round(m["valor_max"] if m.get("valor_max") is not None else m["valor"], 1),
                **({"valor2": round(m["valor2"], 1)} if m.get("valor2") is not None else {}),
            }
            for m in linhas
        ]
    inicio, fim = _momento(linhas[0]), _momento(linhas[-1])
    passo = (fim - inicio) / MAX_PONTOS or timedelta(minutes=1)
    faixas = defaultdict(list)
    for m in linhas:
        faixas[min(MAX_PONTOS - 1, int((_momento(m) - inicio) / passo))].append(m["valor"])
    saida = []
    for i in sorted(faixas):
        v = faixas[i]
        saida.append({
            "em": (inicio + passo * i + passo / 2).isoformat(),
            "valor": round(sum(v) / len(v), 1),
            "min": round(min(v), 1),
            "max": round(max(v), 1),
        })
    return saida


# Indicadores com valor numérico (vão para gráfico de linha).
TIPOS_SERIE = (
    "frequencia_cardiaca", "spo2", "pressao", "respiracao", "hrv", "fc_repouso", "temp_pele", "temp_corporal",
    "calorias", "calorias_ativas", "distancia", "andares", "elevacao", "vo2", "peso", "gordura", "metabolismo", "glicemia", "altura",
)
ORIGEM_CELULAR = "Android (contador do celular)"


def _ultimos(pessoa) -> dict:
    """Última medição de cada tipo, mesmo fora do período (o card mostra e marca como antiga)."""
    campos = ("tipo", "valor", "valor2", "momento", "recebido_em", "origem", "importacao")
    base = Medicao.objects.filter(pessoa=pessoa, momento__isnull=False).order_by("-momento")
    linhas = [m for m in (base.filter(tipo=t).values(*campos).first() for t, _ in TIPOS_MEDICAO) if m]
    return {
        m["tipo"]: {
            "valor": formatar_valor(m["tipo"], m["valor"], m["valor2"]),
            "numero": m["valor"],
            "numero2": m["valor2"],
            "em": m["momento"].isoformat() if m["momento"] else None,
            "recebido_em": m["recebido_em"].isoformat(),
            "origem": m["origem"],
            "fora_do_limite": fora_do_limite(pessoa, m["tipo"], m["valor"], m["valor2"]),
        }
        for m in linhas
    }


def _do_relogio(qs):
    """Medições do relógio: as do app LWK no relógio e as do Health Connect (sem o contador do celular,
    registro manual e aparelho de pressão)."""
    from django.db.models import Q

    return qs.filter(Q(fonte="relogio") | (Q(fonte="health_connect") & ~Q(origem=ORIGEM_CELULAR)))


def _ultima_do_relogio(pessoa):
    return (
        _do_relogio(Medicao.objects.filter(pessoa=pessoa, momento__isnull=False))
        .order_by("-momento")
        .values_list("momento", flat=True)
        .first()
    )


def _ultima_fc_do_app(pessoa):
    """Última frequência medida pelo app do relógio. A cópia do Health Connect não entra."""
    return (
        Medicao.objects.filter(
            pessoa=pessoa, tipo="frequencia_cardiaca", fonte="relogio", importacao=False, momento__isnull=False,
        )
        .order_by("-momento")
        .values_list("momento", flat=True)
        .first()
    )


def _niveis_bateria(pessoa) -> list:
    from .bateria_service import niveis

    return niveis(pessoa)


def _modo_teste(pessoa) -> dict:
    """Indicador visível do modo de teste (início, fim, responsável, contatos de teste). Falha nunca derruba a tela."""
    try:
        from .teste_service import situacao_modo_teste

        return situacao_modo_teste(pessoa)
    except Exception:
        return {"ativo": False}


def _monitoramento(pessoa) -> dict | None:
    """Estado do monitoramento pelo relógio (com horário de início). Falha aqui nunca derruba a tela."""
    try:
        from .estado_relogio import estado_relogio

        return estado_relogio(pessoa)
    except Exception:
        return None


def resumo_pessoa(pessoa: PessoaMonitorada, dias: int = 7, desde=None, ate=None) -> dict:
    ate = ate or timezone.now()
    desde = desde or (ate - timedelta(days=dias))
    por_tipo = defaultdict(list)
    for linha in Medicao.objects.filter(pessoa=pessoa, momento__gte=desde, momento__lte=ate).values(*CAMPOS).iterator(chunk_size=2000):
        por_tipo[linha["tipo"]].append(linha)
    tipos = [_resumo_tipo(pessoa, tipo, por_tipo.get(tipo, [])) for tipo, _ in TIPOS_MEDICAO]
    serie_fc = _serie(_fc_canonica_linhas(por_tipo.get("frequencia_cardiaca", [])), desde, ate)
    serie_spo2 = _serie(por_tipo.get("spo2", []), desde, ate)
    dispositivos = list(Dispositivo.objects.filter(pessoa=pessoa).order_by("-pareado_em"))
    return {
        "desde": desde.isoformat(),
        "ate": ate.isoformat(),
        "dias": dias,
        "monitoramento_relogio": _monitoramento(pessoa),
        "modo_teste": _modo_teste(pessoa),
        "tipos": tipos,
        "com_dados": sum(1 for t in tipos if t["registros"]),
        "por_dia": _dias(pessoa, por_tipo, desde, ate, _alertas_por_dia(pessoa, desde, ate), dias),
        "serie_fc": serie_fc,
        "serie_spo2": serie_spo2,
        "series": {t: _serie(por_tipo[t], None if t == "pressao" else desde, None if t == "pressao" else ate) for t in TIPOS_SERIE if por_tipo.get(t)},
        "ultimos": _ultimos(pessoa),
        "ultima_do_relogio": (lambda u: u.isoformat() if u else None)(_ultima_do_relogio(pessoa)),
        "dispositivos": [dispositivo_dict(d) for d in dispositivos],
        "ultimo_contato": max((d.ultimo_contato_em for d in dispositivos if d.ultimo_contato_em and d.ativo), default=None),
    }


def dispositivo_dict(d: Dispositivo) -> dict:
    return {
        "id": d.id,
        "tipo": d.tipo,
        "nome": d.nome or ("Relógio" if d.tipo == "relogio" else "Celular"),
        "modelo": d.modelo if d.modelo and d.modelo != d.nome else "",
        "versao_app": d.versao_app,
        "pareado_em": d.pareado_em.isoformat(),
        "ultimo_contato_em": d.ultimo_contato_em.isoformat() if d.ultimo_contato_em else None,
        "ultima_medicao_em": d.ultima_medicao_em.isoformat() if d.ultima_medicao_em else None,
        "ativo": d.ativo,
        **bateria_dict(d),
    }


def bateria_combinada(dispositivos: list[Dispositivo]) -> dict | None:
    """Bateria do celular (do celular mais recente) + do relógio (do relógio direto, se houver)."""
    if not dispositivos:
        return None
    celulares = [d for d in dispositivos if d.tipo != "relogio"]
    relogios = [d for d in dispositivos if d.tipo == "relogio"]
    base = bateria_dict(celulares[0] if celulares else dispositivos[0])
    if relogios:
        r = bateria_dict(relogios[0])
        base.update({k: r[k] for k in ("bateria_relogio", "relogio_carregando", "bateria_relogio_em", "relogio_nome", "relogio_modelo")})
        base["relogio_direto"] = True
    if not celulares:
        base.update({"bateria_celular": None, "celular_carregando": False, "bateria_celular_em": None})
    return base


def bateria_dict(d: Dispositivo) -> dict:
    def iso(v):
        return v.isoformat() if v else None

    return {
        "bateria_celular": d.bateria_celular,
        "celular_carregando": d.celular_carregando,
        "bateria_celular_em": iso(d.bateria_celular_em),
        "bateria_relogio": d.bateria_relogio,
        "relogio_carregando": d.relogio_carregando,
        "bateria_relogio_em": iso(d.bateria_relogio_em),
        "relogio_nome": nome_relogio(d.relogio_nome),
        "relogio_modelo": d.relogio_nome if nome_relogio(d.relogio_nome) != d.relogio_nome else "",
    }


# O relógio informa só o código do modelo (ex.: "SM-L340"); o painel mostra o nome comercial.
# Só modelos confirmados no aparelho real; os demais aparecem com o código.
NOMES_RELOGIO = {"SM-L340": "Galaxy Watch9"}


def nome_relogio(codigo: str) -> str:
    codigo = (codigo or "").strip()
    return NOMES_RELOGIO.get(codigo.upper(), codigo)


def _ultima(pessoa_ids, tipo):
    """Último valor de um tipo para cada pessoa (uma consulta)."""
    linhas = (
        Medicao.objects.filter(pessoa_id__in=pessoa_ids, tipo=tipo, momento__isnull=False)
        .order_by("pessoa_id", "-momento")
        .distinct("pessoa_id")
        .values("pessoa_id", "valor", "valor2", "momento", "origem")
    )
    return {m["pessoa_id"]: m for m in linhas}


def _valor_painel(tipo, linha):
    if not linha:
        return None
    return {"valor": formatar_valor(tipo, linha["valor"], linha["valor2"]), "em": linha["momento"].isoformat(), "origem": linha["origem"]}


def painel(pessoas: list[PessoaMonitorada]) -> list[dict]:
    """Uma linha por pessoa: celular, último contato, última FC/SpO2 e valores fora do limite em 24 h."""
    ids = [p.id for p in pessoas]
    if not ids:
        return []
    contato = dict(
        Dispositivo.objects.filter(pessoa_id__in=ids, revogado_em__isnull=True)
        .values_list("pessoa_id")
        .annotate(ultimo=Max("ultimo_contato_em")),
    )
    por_pessoa = defaultdict(list)
    for d in Dispositivo.objects.filter(pessoa_id__in=ids, revogado_em__isnull=True).order_by("pessoa_id", "-ultimo_contato_em"):
        por_pessoa[d.pessoa_id].append(d)
    baterias = {pid: bateria_combinada(lista) for pid, lista in por_pessoa.items()}
    fc = _ultima(ids, "frequencia_cardiaca")
    spo2 = _ultima(ids, "spo2")
    pressao = _ultima(ids, "pressao")
    sono = _ultima(ids, "sono")
    ultima_qualquer = dict(
        Medicao.objects.filter(pessoa_id__in=ids, momento__isnull=False).values_list("pessoa_id").annotate(u=Max("momento")),
    )
    ultima_relogio = dict(
        _do_relogio(Medicao.objects.filter(pessoa_id__in=ids, momento__isnull=False)).values_list("pessoa_id").annotate(u=Max("momento")),
    )
    from .models import AlertaEnviado

    alertas_24h = Counter(
        AlertaEnviado.objects.filter(pessoa_id__in=ids, criado_em__gte=timezone.now() - timedelta(hours=24))
        .exclude(tipo__in=NAO_CONTAM_COMO_ALERTA).exclude(SO_TESTE)
        .values_list("pessoa_id", flat=True),
    )
    desde = timezone.now() - timedelta(hours=24)
    recentes = defaultdict(list)
    for m in Medicao.objects.filter(pessoa_id__in=ids, tipo__in=("frequencia_cardiaca", "spo2"), momento__gte=desde).values("pessoa_id", "tipo", "valor"):
        recentes[m["pessoa_id"]].append(m)
    saida = []
    for p in pessoas:
        ultimo = contato.get(p.id)
        saida.append({
            **pessoa_dict(p),
            "pareado": p.id in contato,
            "ultimo_contato": ultimo.isoformat() if ultimo else None,
            "ultima_fc": _valor_painel("frequencia_cardiaca", fc.get(p.id)),
            "ultima_spo2": _valor_painel("spo2", spo2.get(p.id)),
            "ultima_pressao": _valor_painel("pressao", pressao.get(p.id)),
            "ultimo_sono": _valor_painel("sono", sono.get(p.id)),
            "ultima_medicao": ultima_qualquer[p.id].isoformat() if p.id in ultima_qualquer else None,
            "ultima_do_relogio": ultima_relogio[p.id].isoformat() if p.id in ultima_relogio else None,
            "alertas_24h": alertas_24h.get(p.id, 0),
            "bateria": baterias.get(p.id),
            "tem_celular": any(d.tipo != "relogio" for d in por_pessoa.get(p.id, [])),
            "relogio_direto": any(d.tipo == "relogio" for d in por_pessoa.get(p.id, [])),
            "fora_da_area_desde": p.fora_da_area_desde.isoformat() if p.fora_da_area_desde else None,
            "fora_do_limite_24h": sum(1 for m in recentes[p.id] if fora_do_limite(p, m["tipo"], m["valor"])),
        })
    return saida


def _idade(nascimento):
    if not nascimento:
        return None
    hoje = timezone.localdate()
    return hoje.year - nascimento.year - ((hoje.month, hoje.day) < (nascimento.month, nascimento.day))


def pessoa_dict(p: PessoaMonitorada) -> dict:
    return {
        "id": p.id,
        "nome": p.nome,
        "nascimento": p.nascimento.isoformat() if p.nascimento else None,
        "idade": _idade(p.nascimento),
        "observacoes": p.observacoes,
        "fc_maxima": p.fc_maxima,
        "fc_minima": p.fc_minima,
        "spo2_minima": p.spo2_minima,
        "bateria_minima": p.bateria_minima,
        "bateria_niveis": _niveis_bateria(p),
        "pa_sistolica_max": p.pa_sistolica_max,
        "pa_sistolica_min": p.pa_sistolica_min,
        "pa_diastolica_max": p.pa_diastolica_max,
        "pa_diastolica_min": p.pa_diastolica_min,
        "sem_medicao_horas": p.sem_medicao_horas,
        "ativo": p.ativo,
        "localizacao_ativa": p.localizacao_ativa,
        "uso_exclusivo_desde": p.uso_exclusivo_desde.isoformat() if getattr(p, "uso_exclusivo_desde", None) else None,
    }


ETAPAS = (
    ("relogio_ate_hc", "Medição → Health Connect", "momento", "gravado_no_hc"),
    ("hc_ate_app", "Health Connect → leitura do app", "gravado_no_hc", "lido_em"),
    ("app_ate_envio", "Leitura → envio do celular", "lido_em", "enviado_em"),
    ("envio_ate_servidor", "Envio → servidor LWK", "enviado_em", "recebido_em"),
    ("servidor_ate_alerta", "Servidor → verificação de alertas", "recebido_em", "verificado_em"),
    ("total", "Medição → servidor (total)", "momento", "recebido_em"),
)


def _estatistica(valores: list[float]) -> dict | None:
    if not valores:
        return None
    s = sorted(valores)
    return {
        "n": len(s),
        "mediana_min": round(median(s), 1),
        "p90_min": round(s[min(len(s) - 1, int(len(s) * 0.9))], 1),
        "max_min": round(s[-1], 1),
    }


def sincronizacao(pessoa: PessoaMonitorada, dias: int = 7) -> dict:
    """Atraso de cada etapa do caminho relógio → servidor, por tipo. Só medições novas (sem a importação)."""
    desde = timezone.now() - timedelta(days=dias)
    linhas = list(Medicao.objects.filter(pessoa=pessoa, recebido_em__gte=desde).values(*CAMPOS))
    por_tipo = defaultdict(list)
    for m in linhas:
        por_tipo[m["tipo"]].append(m)
    tipos = []
    for tipo, nome in TIPOS_MEDICAO:
        todas = por_tipo.get(tipo, [])
        if not todas:
            continue
        ao_vivo = [m for m in todas if not m["importacao"]]
        etapas = {}
        for chave, _rotulo, de, ate in ETAPAS:
            valores = []
            for m in ao_vivo:
                a = _momento(m) if de == "momento" else m[de]
                b = m[ate]
                if a and b and b >= a:
                    valores.append(_minutos(b - a))
            etapas[chave] = _estatistica(valores)
        tipos.append({
            "tipo": tipo,
            "nome": nome,
            "ao_vivo": len(ao_vivo),
            "importadas": len(todas) - len(ao_vivo),
            "origens": sorted({m["origem"] or "não informado" for m in todas}),
            "etapas": etapas,
        })
    return {
        "dias": dias,
        "etapas": [{"chave": c, "nome": n} for c, n, _, _ in ETAPAS],
        "tipos": tipos,
        "sem_dados": [nome for tipo, nome in TIPOS_MEDICAO if tipo not in por_tipo],
    }


# Noite com menos que isso de sono somado é marcada como parcial (sessão curta ou relógio tirado).
SONO_PARCIAL_MIN = 180


def noites_de_sono(pessoa: PessoaMonitorada, dias: int = 30, desde=None, ate=None) -> dict:
    """Uma linha por noite: sessões da mesma madrugada juntas (pela data em que acordou)."""
    ate = ate or timezone.now()
    desde = desde or (ate - timedelta(days=dias))
    fuso = timezone.get_current_timezone()
    sessoes = list(
        Medicao.objects.filter(pessoa=pessoa, tipo="sono", fim__gte=desde, fim__lte=ate + timedelta(hours=12))
        .order_by("inicio")
        .values("id", "inicio", "fim", "valor", "detalhe", "origem", "fonte"),
    )
    por_noite = defaultdict(list)
    for s in sessoes:
        por_noite[timezone.localtime(s["fim"], fuso).date()].append(s)
    noites = []
    for dia in sorted(por_noite, reverse=True):
        lista = por_noite[dia]
        total = sum(s["valor"] for s in lista)
        fases = [s["detalhe"] for s in lista if s["detalhe"]]
        noites.append({
            "noite": dia.isoformat(),
            "dormiu": lista[0]["inicio"].isoformat(),
            "acordou": max(s["fim"] for s in lista).isoformat(),
            "total_min": round(total),
            "sessoes": [
                {"id": s["id"], "inicio": s["inicio"].isoformat(), "fim": s["fim"].isoformat(), "min": round(s["valor"]), "detalhe": s["detalhe"], "origem": s["origem"]}
                for s in lista
            ],
            "parcial": total < SONO_PARCIAL_MIN,
            "fases": fases[0] if fases else "",
        })
    com_dados = [n["total_min"] for n in noites]
    return {
        "desde": desde.isoformat(),
        "ate": ate.isoformat(),
        "dias": dias,
        "noites": noites,
        "media_min": round(sum(com_dados) / len(com_dados)) if com_dados else None,
        "noites_com_dados": len(noites),
    }
