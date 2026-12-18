"""PDF do LWK Saúde (WeasyPrint). Resumo do período no formato de um app de saúde: passos, pulso, sono e sessões."""
from datetime import date
from html import escape

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import TIPOS_SE_HOUVER
from .resumo_service import formatar_valor, horas_minutos

AVISO = (
    "Relatório informativo gerado a partir dos dados do relógio. "
    "Não substitui avaliação, diagnóstico ou acompanhamento médico."
)


def _e(valor) -> str:
    return escape("" if valor is None else str(valor), quote=True)


def _data_hora(iso: str | None) -> str:
    if not iso:
        return "—"
    instante = parse_datetime(iso)
    return timezone.localtime(instante).strftime("%d/%m/%Y %H:%M") if instante else "—"


def _duracao(minutos) -> str:
    if minutos is None:
        return "—"
    if minutos < 1:
        return f"{round(minutos * 60)} s"
    if minutos < 120:
        return f"{round(minutos)} min"
    if minutos < 48 * 60:
        return f"{minutos / 60:.1f} h".replace(".", ",")
    return f"{round(minutos / 1440)} dias"


CSS = """
@page { size: A4; margin: 0 0 18mm 0;
  @bottom-left { content: "Gerado pelo LWK Saúde · lwksistemas.com.br"; font: 8pt sans-serif; color: #6B7280; margin-left: 14mm; }
  @bottom-right { content: "Página " counter(page) " de " counter(pages); font: 8pt sans-serif; color: #6B7280; margin-right: 14mm; } }
body { font-family: "DejaVu Sans", sans-serif; color: #1F2937; font-size: 9pt; margin: 0; }
.topo { background: #0F766E; color: #fff; padding: 9mm 14mm 7mm; border-bottom: 1.2mm solid #14B8A6; }
.topo h1 { margin: 0; font-size: 20pt; }
.topo .sub { color: #CCFBF1; font-size: 10pt; margin-top: 1mm; }
.topo .data { float: right; text-align: right; color: #CCFBF1; font-size: 8.5pt; }
.topo .data b { color: #fff; font-size: 10.5pt; display: block; }
.conteudo { padding: 6mm 14mm 0; }
.caixa { background: #F3F4F6; border-radius: 3mm; padding: 4mm 5mm; }
.caixa table td { padding: 0.6mm 0; }
.caixa td.rot { color: #6B7280; width: 48mm; }
.caixa td.val { font-weight: bold; }
.conclusao { border: 0.3mm solid; border-radius: 3mm; padding: 3.5mm 5mm; margin-top: 4mm; }
.conclusao b { font-size: 10.5pt; display: block; margin-bottom: 1mm; }
.ok { background: #F0FDFA; border-color: #0F766E; } .ok b { color: #0F766E; }
.aviso { background: #FFF7ED; border-color: #B45309; } .aviso b { color: #B45309; }
h2 { color: #0F766E; font-size: 12.5pt; margin: 7mm 0 3mm; border-left: 1.2mm solid #14B8A6; padding-left: 3mm; }
table.t { width: 100%; border-collapse: collapse; }
table.t th { background: #0F766E; color: #fff; font-size: 7.5pt; text-align: left; padding: 2mm; }
table.t td { padding: 1.8mm 2mm; font-size: 8pt; vertical-align: top; }
table.t tr:nth-child(even) td { background: #F3F4F6; }
table.t td.n { font-weight: bold; }
.com { color: #0F766E; font-weight: bold; } .sem { color: #6B7280; } .fora { color: #B91C1C; font-weight: bold; }
.nota { color: #6B7280; font-size: 7.5pt; margin-top: 2mm; }
.rodape-aviso { margin-top: 6mm; padding: 3mm 4mm; border: 0.3mm dashed #D1D5DB; border-radius: 2mm; color: #6B7280; font-size: 8pt; }
tr { page-break-inside: avoid; }
table.cards { width: 100%; border-collapse: separate; border-spacing: 2.5mm 0; margin: 4mm 0 1mm; }
table.cards td { width: 25%; background: #F9FAFB; border-radius: 3mm; padding: 3mm 3.5mm; border-top: 1.4mm solid #0F766E; vertical-align: top; }
.nk { font-size: 8pt; color: #6B7280; } .nn { font-size: 16pt; font-weight: bold; line-height: 1.15; margin-top: 1mm; }
.ns { font-size: 8pt; color: #4B5563; margin-top: 1mm; }
.frase { margin: 4mm 0 1mm; font-size: 10pt; line-height: 1.45; }
.barra { margin: 1.1mm 0; }
.bl { display: inline-block; width: 24mm; color: #6B7280; font-size: 8pt; }
.bt { display: inline-block; width: 108mm; height: 3.4mm; background: #F3F4F6; border-radius: 2mm; vertical-align: middle; }
.bt i { display: block; height: 3.4mm; border-radius: 2mm; }
.bv { display: inline-block; width: 36mm; text-align: right; font-weight: bold; font-size: 8.5pt; }
.acima { color: #B91C1C; font-weight: normal; font-size: 7.5pt; }
.vazio { color: #6B7280; font-size: 9pt; margin-top: 3mm; }
h2 span { font-weight: normal; color: #6B7280; font-size: 8.5pt; }
"""

SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
COR = {"passos": "#0F766E", "fc": "#E11D48", "sono": "#6D28D9", "exercicio": "#C2410C", "pressao": "#0369A1"}


def _mil(valor) -> str:
    return f"{int(round(valor)):,}".replace(",", ".")


def _rotulo_dia(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{SEMANA[d.weekday()]} {d.strftime('%d/%m')}"


def _entra(indicadores, tipo: str) -> bool:
    return not indicadores or tipo in indicadores


def _barra(rotulo: str, pct: float, texto: str, cor: str, extra: str = "") -> str:
    largura = max(2, min(100, pct)) if pct else 0
    miolo = f'<i style="width:{largura:.1f}%;background:{cor}"></i>' if largura else ""
    return (
        f'<div class="barra"><span class="bl">{_e(rotulo)}</span>'
        f'<span class="bt">{miolo}</span><span class="bv">{_e(texto)}{extra}</span></div>'
    )


def _bateria(pareados) -> str:
    partes = []
    for d in pareados[:1]:
        if d.get("bateria_relogio") is not None:
            partes.append(f"relógio {d['bateria_relogio']}%{' (carregando)' if d.get('relogio_carregando') else ''}")
        if d.get("bateria_celular") is not None:
            partes.append(f"celular {d['bateria_celular']}%{' (carregando)' if d.get('celular_carregando') else ''}")
    return " · ".join(partes) or "—"


def _listar(pessoa, resumo, tipo: str, limite: int = 20) -> list:
    """Sessões de exercício ou medições de pressão do período. Falha de banco não derruba o PDF."""
    from .models import Medicao

    desde, ate = parse_datetime(resumo["desde"]), parse_datetime(resumo["ate"])
    if not desde or not ate:
        return []
    return list(
        Medicao.objects.filter(pessoa=pessoa, tipo=tipo, momento__gte=desde, momento__lte=ate)
        .order_by("momento")
        .values("momento", "valor", "valor2")[:limite]
    )


def _cards(pessoa, dias, exercicios=None) -> tuple[str, str]:
    passos = [d["passos"] for d in dias if d.get("passos") is not None]
    fc = [d for d in dias if d.get("fc_media") is not None]
    sono = [d["sono_min"] for d in dias if d.get("sono_min") is not None]
    cartoes = []
    frases = []
    if passos:
        total = sum(passos)
        media = round(total / len(passos))
        melhor = max(dias, key=lambda d: d.get("passos") or 0)
        cartoes.append(("Passos", _mil(total), f"média de {_mil(media)} por dia", COR["passos"]))
        frases.append(f"Média de {_mil(media)} passos por dia. O dia com mais movimento foi {_rotulo_dia(melhor['dia'])}.")
    if fc:
        menor = min(d["fc_min"] for d in fc)
        maior = max(d["fc_max"] for d in fc)
        media = round(sum(d["fc_media"] for d in fc) / len(fc))
        acima = [d for d in fc if d.get("fc_fora")]
        cartoes.append(("Frequência", f"{media}", f"{menor}–{maior} bpm", COR["fc"]))
        texto = f"A frequência cardíaca ficou entre {menor} e {maior} bpm."
        if acima:
            texto += f" Passou do limite ({pessoa.fc_minima}–{pessoa.fc_maxima} bpm) em {len(acima)} dia{'s' if len(acima) != 1 else ''}."
        frases.append(texto)
    if sono:
        media = sum(sono) / len(sono)
        cartoes.append(("Sono", horas_minutos(media), f"{len(sono)} noite{'s' if len(sono) != 1 else ''}", COR["sono"]))
        frases.append(f"Sono médio de {horas_minutos(media)} nas noites registradas.")
    if exercicios:
        total = sum(m["valor"] or 0 for m in exercicios)
        cartoes.append(("Exercício", str(len(exercicios)), horas_minutos(total), COR["exercicio"]))
        frases.append(f"{len(exercicios)} sessão{'ões' if len(exercicios) != 1 else ''} de exercício, {horas_minutos(total)} no total.")
    calorias = [d["calorias"] for d in dias if d.get("calorias")]
    if calorias:
        total = round(sum(calorias))
        cartoes.append(("Calorias", _mil(total), "kcal na semana", "#B45309"))
        frases.append(f"{_mil(total)} kcal no período.")
    distancias = [d["distancia"] for d in dias if d.get("distancia")]
    if distancias:
        total = sum(distancias)
        cartoes.append(("Distância", formatar_valor("distancia", total), "no período", "#155E75"))
        frases.append(f"Distância de {formatar_valor('distancia', total)} no período.")
    if not cartoes:
        return "", ""
    largura = 100 / len(cartoes)
    celulas = "".join(
        f'<td style="width:{largura:.0f}%;border-top-color:{cor}"><div class="nk">{_e(nome)}</div>'
        f'<div class="nn" style="color:{cor}">{_e(valor)}</div><div class="ns">{_e(sub)}</div></td>'
        for nome, valor, sub, cor in cartoes
    )
    return f'<table class="cards"><tr>{celulas}</tr></table>', " ".join(frases)


def _secao_passos(dias) -> str:
    if not any(d.get("passos") for d in dias):
        return ""
    topo = max(d["passos"] or 0 for d in dias) or 1
    barras = "".join(
        _barra(
            _rotulo_dia(d["dia"]),
            ((d["passos"] or 0) / topo * 100) if d.get("passos") is not None else 0,
            _mil(d["passos"]) if d.get("passos") is not None else "—",
            COR["passos"],
        )
        for d in dias
    )
    return f'<h2 style="border-color:{COR["passos"]};color:{COR["passos"]}">Passos <span>total de cada dia</span></h2>{barras}'


def _secao_dia(dias, campo: str, titulo: str, subtitulo: str, cor: str, tipo: str) -> str:
    if not any(d.get(campo) for d in dias):
        return ""
    topo = max(d.get(campo) or 0 for d in dias) or 1
    barras = "".join(
        _barra(
            _rotulo_dia(d["dia"]),
            ((d.get(campo) or 0) / topo * 100) if d.get(campo) is not None else 0,
            formatar_valor(tipo, d[campo]) if d.get(campo) is not None else "—",
            cor,
        )
        for d in dias
    )
    return f'<h2 style="border-color:{cor};color:{cor}">{_e(titulo)} <span>{_e(subtitulo)}</span></h2>{barras}'


def _secao_lista(titulo: str, subtitulo: str, cor: str, linhas, tipo: str) -> str:
    if not linhas:
        return ""
    corpo = "".join(
        f'<tr><td class="n">{_e(_data_hora(m["momento"].isoformat()))}</td><td>{_e(formatar_valor(tipo, m["valor"], m.get("valor2")))}</td></tr>'
        for m in linhas
    )
    return (
        f'<h2 style="border-color:{cor};color:{cor}">{_e(titulo)} <span>{_e(subtitulo)}</span></h2>'
        f'<table class="t"><tr><th>Quando</th><th>Leitura</th></tr>{corpo}</table>'
    )


def _secao_fc(dias) -> str:
    amostras = [d for d in dias if d.get("fc_media") is not None]
    if not amostras:
        return ""
    piso, topo = 40, max(160, max(d["fc_max"] for d in amostras))
    faixa = topo - piso or 1
    linhas = []
    for d in dias:
        if d.get("fc_media") is None:
            linhas.append(_barra(_rotulo_dia(d["dia"]), 0, "—", COR["fc"]))
            continue
        esquerda = max(0, (d["fc_min"] - piso) / faixa * 100)
        largura = max(2, (d["fc_max"] - d["fc_min"]) / faixa * 100)
        if esquerda + largura > 100:
            largura = 100 - esquerda
        extra = '<span class="acima"> acima do limite</span>' if d.get("fc_fora") else ""
        miolo = f'<i style="margin-left:{esquerda:.1f}%;width:{largura:.1f}%;background:{COR["fc"]}"></i>'
        linhas.append(
            f'<div class="barra"><span class="bl">{_e(_rotulo_dia(d["dia"]))}</span><span class="bt">{miolo}</span>'
            f'<span class="bv">{d["fc_min"]}–{d["fc_max"]}{extra}</span></div>'
        )
    return (
        f'<h2 style="border-color:{COR["fc"]};color:{COR["fc"]}">Frequência cardíaca <span>mínima e máxima do dia</span></h2>'
        + "".join(linhas)
        + '<div class="nota">Cada barra é a variação do pulso naquele dia. A média do período está no destaque.</div>'
    )


def _secao_sono(dias) -> str:
    noites = [d for d in dias if d.get("sono_min")]
    if not noites:
        return ""
    referencia = max(8 * 60, max(d["sono_min"] for d in noites))
    barras = "".join(
        _barra(
            _rotulo_dia(d["dia"]),
            (d["sono_min"] / referencia * 100) if d.get("sono_min") is not None else 0,
            horas_minutos(d["sono_min"]) if d.get("sono_min") is not None else "—",
            COR["sono"],
        )
        for d in dias
    )
    return f'<h2 style="border-color:{COR["sono"]};color:{COR["sono"]}">Sono <span>duração de cada noite</span></h2>{barras}'


def _secao_pressao(leituras) -> str:
    if not leituras:
        return ""
    linhas = []
    for m in leituras:
        momento = m["momento"].isoformat() if hasattr(m["momento"], "isoformat") else m["momento"]
        leitura = f'{round(m["valor"])}/{round(m["valor2"] or 0)} mmHg'
        linhas.append(f'<tr><td class="n">{_e(_data_hora(momento))}</td><td>{_e(leitura)}</td></tr>')
    linhas = "".join(linhas)
    return (
        f'<h2 style="border-color:{COR["pressao"]};color:{COR["pressao"]}">Pressão arterial <span>medições do período</span></h2>'
        f'<table class="t"><tr><th>Quando</th><th>Leitura</th></tr>{linhas}</table>'
    )


def _secao_exercicio(sessoes) -> str:
    if not sessoes:
        return ""
    linhas = "".join(
        f'<tr><td class="n">{_e(_data_hora(m["momento"].isoformat()))}</td><td>{_e(horas_minutos(m["valor"]))}</td></tr>'
        for m in sessoes
    )
    return (
        f'<h2 style="border-color:{COR["exercicio"]};color:{COR["exercicio"]}">Exercício <span>sessões do período</span></h2>'
        f'<table class="t"><tr><th>Quando</th><th>Duração</th></tr>{linhas}</table>'
    )


def _secao_ausentes(resumo, indicadores) -> str:
    nomes = [
        t["nome"] for t in resumo["tipos"]
        if not t["registros"] and t["tipo"] not in TIPOS_SE_HOUVER and _entra(indicadores, t["tipo"])
    ]
    if not nomes:
        return ""
    return f'<p class="vazio">Sem medição neste período: {_e(", ".join(nomes))}.</p>'


def _aparelhos(resumo) -> str:
    ativos = [d for d in resumo.get("dispositivos") or [] if d.get("ativo")]
    relogio = next((d for d in ativos if d.get("tipo") == "relogio"), None)
    celular = next((d for d in ativos if d.get("tipo") != "relogio"), None)
    partes = []
    if relogio:
        partes.append(f'Relógio {relogio.get("nome") or "conectado"}')
    if celular:
        partes.append(f'Celular {celular.get("nome") or "conectado"}')
    bateria = _bateria(ativos)
    if bateria != "—":
        partes.append(f"Bateria: {bateria}")
    return " · ".join(partes)


def html_relatorio(loja, pessoa, resumo, indicadores=None, quedas=None, pressoes=None, exercicios=None, listas=None) -> str:
    """indicadores: tipos de medição que entram no relatório (vazio ou None = todos)."""
    if indicadores:
        resumo = {**resumo, "tipos": [t for t in resumo["tipos"] if t["tipo"] in indicadores]}
    dias = resumo.get("por_dia") or []
    if indicadores:
        dias = [
            {
                **d,
                "passos": d.get("passos") if "passos" in indicadores else None,
                "fc_media": d.get("fc_media") if "frequencia_cardiaca" in indicadores else None,
                "fc_min": d.get("fc_min") if "frequencia_cardiaca" in indicadores else None,
                "fc_max": d.get("fc_max") if "frequencia_cardiaca" in indicadores else None,
                "fc_fora": d.get("fc_fora") if "frequencia_cardiaca" in indicadores else 0,
                "sono_min": d.get("sono_min") if "sono" in indicadores else None,
                "calorias": d.get("calorias") if "calorias" in indicadores else None,
                "calorias_ativas": d.get("calorias_ativas") if "calorias_ativas" in indicadores else None,
                "distancia": d.get("distancia") if "distancia" in indicadores else None,
                "andares": d.get("andares") if "andares" in indicadores else None,
                "elevacao": d.get("elevacao") if "elevacao" in indicadores else None,
            }
            for d in dias
        ]
    gerado = timezone.localtime().strftime("%d/%m/%Y %H:%M")
    ultimos = "últimas 24 horas" if resumo["dias"] == 1 else f'últimos {resumo["dias"]} dias'
    periodo = f'{_data_hora(resumo["desde"])[:10]} a {_data_hora(resumo["ate"])[:10]} ({ultimos})'
    cartoes, frase = _cards(pessoa, dias, exercicios if _entra(indicadores, "exercicio") else None)
    if not cartoes and not any(t["registros"] for t in resumo["tipos"]):
        frase = "Nenhuma medição chegou neste período. Confira se o relógio está no pulso e se o Samsung Health sincroniza com o Health Connect."
    secoes = []
    listas = listas or {}
    if _entra(indicadores, "passos"):
        secoes.append(_secao_passos(dias))
    if _entra(indicadores, "calorias"):
        secoes.append(_secao_dia(dias, "calorias", "Calorias", "total de cada dia", "#B45309", "calorias"))
    if _entra(indicadores, "calorias_ativas"):
        secoes.append(_secao_dia(dias, "calorias_ativas", "Calorias ativas", "total de cada dia", "#C2410C", "calorias_ativas"))
    if _entra(indicadores, "distancia"):
        secoes.append(_secao_dia(dias, "distancia", "Distância", "total de cada dia", "#155E75", "distancia"))
    if _entra(indicadores, "andares"):
        secoes.append(_secao_dia(dias, "andares", "Andares", "total de cada dia", "#7C3AED", "andares"))
    if _entra(indicadores, "elevacao"):
        secoes.append(_secao_dia(dias, "elevacao", "Elevação", "ganho de cada dia", "#0F766E", "elevacao"))
    if _entra(indicadores, "frequencia_cardiaca"):
        secoes.append(_secao_fc(dias))
    if _entra(indicadores, "sono"):
        secoes.append(_secao_sono(dias))
    if _entra(indicadores, "pressao"):
        secoes.append(_secao_pressao(pressoes or []))
    if _entra(indicadores, "exercicio"):
        secoes.append(_secao_exercicio(exercicios or []))
    for tipo, titulo, cor in (
        ("vo2", "VO₂ máx", "#0369A1"),
        ("peso", "Peso", "#0F766E"),
        ("gordura", "Gordura corporal", "#B45309"),
        ("metabolismo", "Metabolismo basal", "#7C3AED"),
        ("glicemia", "Glicemia", "#BE123C"),
        ("altura", "Altura", "#155E75"),
    ):
        if _entra(indicadores, tipo):
            secoes.append(_secao_lista(titulo, "leituras do período", cor, listas.get(tipo) or [], tipo))
    aparelhos = _aparelhos(resumo)
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="topo"><div class="data">Gerado em<b>{_e(gerado)}</b></div>
<h1>LWK Saúde</h1><div class="sub">{_e(pessoa.nome)} · {_e(periodo)}</div></div>
<div class="conteudo">
{cartoes}
{f'<p class="frase">{_e(frase)}</p>' if frase else ""}
{"".join(secoes)}
{_secao_ausentes(resumo, indicadores)}
{_secao_quedas(quedas)}
{f'<p class="nota">{_e(aparelhos)} · {_e(loja.nome)}</p>' if aparelhos else ""}
<div class="rodape-aviso">{_e(AVISO)}</div>
</div></body></html>"""


FORA_DA_JANELA = "Ocorrência recebida fora da janela de notificação automática."
PRAZO_EXCEDIDO = "Notificação não enviada — prazo de envio excedido."


def quedas_do_periodo(pessoa, desde, ate) -> list[dict]:
    """Possíveis quedas pelo horário ORIGINAL da ocorrência, com atraso, localização e situação da notificação.
    Testes controlados ([TESTE]) ficam de fora."""
    from .models import Ocorrencia

    saida = []
    for o in Ocorrencia.objects.filter(pessoa=pessoa, tipo="queda", referencia_em__gte=desde, referencia_em__lte=ate).order_by("referencia_em"):
        alertas = list(o.alertas.all().order_by("criado_em"))
        principal = next((a for a in alertas if a.tipo in ("queda", "queda_atrasada", "queda_historica")), None)
        if principal is not None and (principal.contexto or {}).get("teste"):
            continue
        local = {}
        for a in alertas:
            local = (a.contexto or {}).get("localizacao") or local
        tipo = o.dados.get("tipo_alerta") or (principal.tipo if principal else "")
        if tipo == "queda_historica":
            situacao = FORA_DA_JANELA
        elif principal is None:
            situacao = "Não registrado"
        else:
            estados = list(principal.notificacoes.values_list("estado", flat=True))
            aceitos = sum(1 for e in estados if e in ("enviado", "entregue", "lido"))
            if aceitos:
                situacao = f"Notificação enviada ({aceitos} de {len(estados)} envios aceitos pelo provedor)"
            elif estados and all(e == "expirado" for e in estados):
                situacao = PRAZO_EXCEDIDO
            elif estados:
                situacao = "Notificação não enviada (falha ou cancelamento)"
            elif principal.envios:
                situacao = "Notificação enviada (registro anterior ao detalhamento)"
            else:
                situacao = "Sem envio (nenhum contato ativo)"
        atraso = (o.aberta_em - o.referencia_em).total_seconds() if o.referencia_em else None
        saida.append({
            "ocorrencia": o.referencia_em,
            "recebido": o.aberta_em,
            "atraso_min": round(atraso / 60) if atraso is not None and atraso >= 0 else None,
            "local": local.get("endereco") or ("posição sem endereço" if local.get("mapa") else ""),
            "local_antiga": bool(local.get("posicao_antiga")),
            "local_depois": bool(local.get("posicao_depois")) and not local.get("posicao_antiga"),
            "local_em": local.get("posicao_em"),
            "local_precisao": local.get("precisao_m"),
            "situacao": situacao,
        })
    return saida


def _secao_quedas(quedas) -> str:
    if quedas is None:
        return ""
    if not quedas:
        return '<h2>Possíveis quedas</h2><div class="nota">Nenhuma possível queda registrada no período.</div>'
    linhas = []
    for q in quedas:
        atraso = "—" if q["atraso_min"] is None else ("menos de 1 min" if q["atraso_min"] < 1 else _duracao(q["atraso_min"]))
        local = q["local"] or "Não registrada"
        if q["local"] and q["local_antiga"]:
            local = f"Última localização conhecida: {local}"
        elif q["local"] and q.get("local_depois"):
            local = f"Localização obtida depois da ocorrência: {local}"
        if q["local"] and q.get("local_em"):
            from .mensagem_service import AVISO_ANTERIOR, AVISO_DESLOCAMENTO, data_hora_seg, diferenca_local

            detalhes = [f"captura: {data_hora_seg(q['local_em'])}", diferenca_local(q["ocorrencia"], q["local_em"])]
            if q.get("local_precisao") is not None:
                detalhes.append(f"precisão de cerca de {int(round(float(q['local_precisao'])))} m")
            else:
                detalhes.append("precisão não informada pelo dispositivo")
            local = f"{local} ({'; '.join(detalhes)})"
            if q.get("local_depois"):
                local = f"{local}. Atenção: {AVISO_DESLOCAMENTO}."
            elif q["local_antiga"]:
                local = f"{local}. Atenção: {AVISO_ANTERIOR}."
        classe = ' class="fora"' if q["situacao"] in (FORA_DA_JANELA, PRAZO_EXCEDIDO) else ""
        linhas.append(
            f'<tr><td class="n">{_e(_data_hora(q["ocorrencia"].isoformat()))}</td><td>{_e(_data_hora(q["recebido"].isoformat()))}</td>'
            f"<td>{_e(atraso)}</td><td>{_e(local)}</td><td{classe}>{_e(q['situacao'])}</td></tr>"
        )
    return (
        '<h2>Possíveis quedas</h2><table class="t"><tr><th>Ocorrência (horário original)</th><th>Recebida pelo sistema</th>'
        "<th>Atraso</th><th>Localização</th><th>Notificação</th></tr>" + "".join(linhas) + "</table>"
        '<div class="nota">Quedas recebidas com atraso ficam no histórico e não representam a situação atual da pessoa.</div>'
    )


def nome_arquivo(pessoa, desde, ate) -> str:
    """Ex.: Relatorio_Luiz_Henrique_Felix_07-12-2026_a_14-12-2026.pdf (sem acento, vale em qualquer celular)."""
    import re
    import unicodedata

    from django.utils.dateparse import parse_datetime as _parse

    def _local(valor):
        valor = _parse(valor) if isinstance(valor, str) else valor
        return timezone.localtime(valor) if valor else timezone.localtime()

    nome = unicodedata.normalize("NFKD", pessoa.nome or "pessoa").encode("ascii", "ignore").decode()
    nome = re.sub(r"[^A-Za-z0-9]+", "_", nome).strip("_")[:60] or "pessoa"
    d1, d2 = _local(desde), _local(ate)
    periodo = f"{d1:%d-%m-%Y}" if d1.date() == d2.date() else f"{d1:%d-%m-%Y}_a_{d2:%d-%m-%Y}"
    return f"Relatorio_{nome}_{periodo}.pdf"


def gerar_pdf(loja, pessoa, resumo, indicadores=None, aviso: str = "") -> bytes:
    from weasyprint import HTML

    from django.utils.dateparse import parse_datetime

    quedas = None
    if not indicadores or "quedas" in indicadores:
        desde, ate = parse_datetime(resumo["desde"]), parse_datetime(resumo["ate"])
        quedas = quedas_do_periodo(pessoa, desde, ate)
    pressoes = _listar(pessoa, resumo, "pressao") if _entra(indicadores, "pressao") else []
    exercicios = _listar(pessoa, resumo, "exercicio") if _entra(indicadores, "exercicio") else []
    listas = {
        tipo: _listar(pessoa, resumo, tipo) if _entra(indicadores, tipo) else []
        for tipo in ("vo2", "peso", "gordura", "metabolismo", "glicemia", "altura")
    }
    html = html_relatorio(loja, pessoa, resumo, indicadores, quedas, pressoes, exercicios, listas)
    if aviso:
        # Faixa no topo (ex.: "documento original não armazenado").
        html = html.replace('<div class="conteudo">', f'<div class="conteudo"><div class="conclusao aviso"><b>Atenção</b>{_e(aviso)}</div>', 1)
    return HTML(string=html).write_pdf()
