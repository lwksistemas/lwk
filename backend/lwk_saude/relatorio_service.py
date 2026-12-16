"""PDF do LWK Saúde (WeasyPrint). Mesmo desenho do relatório do app Android."""
from datetime import date
from html import escape

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .resumo_service import horas_minutos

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


def _dia(iso: str) -> str:
    d = date.fromisoformat(iso)
    return d.strftime("%d/%m")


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


def _ou_traco(valor, sufixo: str = "") -> str:
    return "—" if valor is None else f"{valor}{sufixo}"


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
"""


def _linhas_tipos(resumo) -> str:
    linhas = []
    for t in resumo["tipos"]:
        if t["registros"]:
            fora = f' <span class="fora">({t["fora_do_limite"]} fora do limite)</span>' if t.get("fora_do_limite") else ""
            linhas.append(
                f'<tr><td class="n">{_e(t["nome"])}</td><td class="com">com dados</td>'
                f'<td>{t["registros"]}{fora}</td><td>{_e(_data_hora(t["ultima"]))}</td>'
                f'<td>{_e(t["ultimo_valor"])}</td><td>{_e(t.get("minimo") or "—")} / {_e(t.get("maximo") or "—")}</td>'
                f'<td>{_e(_duracao(t["intervalo_mediano_min"]))}</td><td>{_e(_duracao(t["atraso_servidor_mediano_min"]))}</td></tr>',
            )
        else:
            linhas.append(
                f'<tr><td class="n">{_e(t["nome"])}</td><td class="sem">sem dados</td>'
                "<td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>",
            )
    return "".join(linhas)


# Colunas do resumo por dia e o indicador de cada uma.
COLUNAS_DIA = (
    ("frequencia_cardiaca", "FC mín. / média / máx. (bpm)"),
    ("spo2", "SpO2 mín. / média"),
    ("passos", "Passos"),
    ("sono", "Sono"),
)


def _celula_dia(d, tipo) -> str:
    if tipo == "frequencia_cardiaca":
        fc = "—" if d["fc_media"] is None else f'{d["fc_min"]} / {d["fc_media"]} / {d["fc_max"]}'
        fora = f' <span class="fora">({d["fc_fora"]})</span>' if d["fc_fora"] else ""
        return f"<td>{_e(fc)}{fora}</td>"
    if tipo == "spo2":
        texto = "—" if d["spo2_media"] is None else f'{d["spo2_min"]}% / {d["spo2_media"]}%'
    elif tipo == "passos":
        texto = "—" if d["passos"] is None else f'{d["passos"]:,}'.replace(",", ".")
    else:
        texto = "—" if d["sono_min"] is None else horas_minutos(d["sono_min"])
    return f"<td>{_e(texto)}</td>"


def _linhas_dias(resumo, colunas) -> str:
    return "".join(
        f'<tr><td class="n">{_e(_dia(d["dia"]))}</td>' + "".join(_celula_dia(d, t) for t, _ in colunas) + "</tr>"
        for d in resumo["por_dia"]
    )


def _bateria(pareados) -> str:
    partes = []
    for d in pareados[:1]:
        if d.get("bateria_relogio") is not None:
            partes.append(f"relógio {d['bateria_relogio']}%{' (carregando)' if d.get('relogio_carregando') else ''}")
        if d.get("bateria_celular") is not None:
            partes.append(f"celular {d['bateria_celular']}%{' (carregando)' if d.get('celular_carregando') else ''}")
    return " · ".join(partes) or "—"


def html_relatorio(loja, pessoa, resumo, indicadores=None, quedas=None) -> str:
    """indicadores: tipos de medição que entram no relatório (vazio ou None = todos)."""
    if indicadores:
        resumo = {**resumo, "tipos": [t for t in resumo["tipos"] if t["tipo"] in indicadores]}
    colunas = [c for c in COLUNAS_DIA if not indicadores or c[0] in indicadores]
    com_dados = [t for t in resumo["tipos"] if t["registros"]]
    if com_dados:
        conclusao = (
            '<div class="conclusao ok"><b>'
            f'{len(com_dados)} de {len(resumo["tipos"])} indicadores com dados no período</b>'
            f'Recebidas: {_e(", ".join(t["nome"] for t in com_dados))}.</div>'
        )
    else:
        conclusao = (
            '<div class="conclusao aviso"><b>Nenhum indicador com dados no período</b>'
            "Confira se o celular está pareado, com internet e com o Samsung Health sincronizando "
            "com o Health Connect.</div>"
        )
    pareados = [d for d in resumo["dispositivos"] if d["ativo"]]
    celular = ", ".join(f'{d["nome"]} (app {d["versao_app"] or "?"})' for d in pareados) or "nenhum celular pareado"
    gerado = timezone.localtime().strftime("%d/%m/%Y %H:%M")
    ultimos = "últimas 24 horas" if resumo["dias"] == 1 else f'últimos {resumo["dias"]} dias'
    periodo = f'{_data_hora(resumo["desde"])[:10]} a {_data_hora(resumo["ate"])[:10]} ({ultimos})'
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="topo"><div class="data">Gerado em<b>{_e(gerado)}</b></div>
<h1>LWK Saúde</h1><div class="sub">Relatório de {_e(pessoa.nome)}</div></div>
<div class="conteudo">
<div class="caixa"><table>
<tr><td class="rot">Pessoa monitorada</td><td class="val">{_e(pessoa.nome)}</td></tr>
<tr><td class="rot">Conta</td><td class="val">{_e(loja.nome)}</td></tr>
<tr><td class="rot">Período</td><td class="val">{_e(periodo)}</td></tr>
<tr><td class="rot">Celular pareado</td><td class="val">{_e(celular)}</td></tr>
<tr><td class="rot">Último envio do celular</td><td class="val">{_e(_data_hora(resumo["ultimo_contato"].isoformat() if resumo["ultimo_contato"] else None))}</td></tr>
<tr><td class="rot">Bateria</td><td class="val">{_e(_bateria(pareados))}</td></tr>
<tr><td class="rot">Limites de alerta</td><td class="val">FC entre {pessoa.fc_minima} e {pessoa.fc_maxima} bpm · SpO2 a partir de {pessoa.spo2_minima}% · bateria abaixo de {pessoa.bateria_minima}%</td></tr>
</table></div>
{conclusao}
<h2>Medições do período</h2>
<table class="t"><tr><th>Medição</th><th>Situação</th><th>Registros</th><th>Última medição</th><th>Último valor</th><th>Mín. / máx.</th><th>Intervalo típico</th><th>Atraso até o LWK</th></tr>
{_linhas_tipos(resumo)}</table>
<div class="nota">Intervalo típico: tempo mais comum entre duas medições. Atraso até o LWK: tempo entre a medição no relógio e a chegada ao servidor (mediana).</div>
{_tabela_dias(resumo, colunas)}
{_secao_quedas(quedas)}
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


def _tabela_dias(resumo, colunas) -> str:
    if not colunas:
        return ""
    cabecalho = "".join(f"<th>{_e(nome)}</th>" for _, nome in colunas)
    nota = (
        '<div class="nota">Entre parênteses, em vermelho: medições de FC fora do limite no dia.</div>'
        if any(t == "frequencia_cardiaca" for t, _ in colunas)
        else ""
    )
    return f'<h2>Resumo por dia</h2><table class="t"><tr><th>Dia</th>{cabecalho}</tr>{_linhas_dias(resumo, colunas)}</table>{nota}'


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
    html = html_relatorio(loja, pessoa, resumo, indicadores, quedas)
    if aviso:
        # Faixa no topo (ex.: "documento original não armazenado").
        html = html.replace('<div class="conteudo">', f'<div class="conteudo"><div class="conclusao aviso"><b>Atenção</b>{_e(aviso)}</div>', 1)
    return HTML(string=html).write_pdf()
