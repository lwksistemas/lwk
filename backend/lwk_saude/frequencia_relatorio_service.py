"""PDFs do módulo de frequência cardíaca. Reusa o visual dos relatórios do LWK Saúde."""
from datetime import datetime, time
from html import escape

from django.utils import timezone

from .frequencia_service import (
    AVISO_MEDICO,
    AVISO_PORTADOR,
    CRITERIOS_EPISODIO,
    NOTA_DURACAO,
    NOTA_LACUNA,
    NOTA_PERCENTUAL_FORA,
    QUALIDADE_AUSENTE,
    diagnostico_tecnico,
    episodios_detalhados,
    historico_item,
    medicoes_canonicas,
    serie_agrupada,
    texto_duracao,
    texto_sintomas_episodio,
    visao_geral,
    _janelas,
    NOME_SINTOMA,
)
from .models import AlertaEnviado, AtividadeDeclarada, ExameCardiaco, RelatorioFrequencia, SintomaFrequencia, TIPOS_RELATORIO_FC
from .relatorio_service import CSS, _e

NOMES = dict(TIPOS_RELATORIO_FC)
CSS_FC = CSS + """
body { font-family: "Liberation Sans", "DejaVu Sans", sans-serif; }
.repouso { background: #FEF3C7 !important; }
svg.graf { width: 100%; height: auto; margin: 2mm 0 3mm; }
table.t thead { display: table-header-group; }
table.t tr { page-break-inside: avoid; }
h2 { page-break-after: avoid; }
.secao { page-break-inside: avoid; }
"""


def _n(valor, casas=1):
    if valor is None:
        return "—"
    texto = f"{valor:.{casas}f}" if casas else f"{int(round(valor))}"
    if casas:
        texto = texto.rstrip("0").rstrip(".")
    return texto.replace(".", ",")


def _data_hora(iso):
    if not iso:
        return "—"
    from django.utils.dateparse import parse_datetime

    instante = parse_datetime(iso) if isinstance(iso, str) else iso
    return timezone.localtime(instante).strftime("%d/%m/%Y %H:%M:%S") if instante else "—"


def _duracao(segundos, tipo=None):
    return texto_duracao(segundos, tipo)


def _bpm(valor):
    if valor is None:
        return "—"
    if float(valor).is_integer():
        return f"{int(valor)} bpm"
    return f"{_n(valor)} bpm"


def _instante(iso):
    from django.utils.dateparse import parse_datetime

    if not iso:
        return None
    instante = parse_datetime(iso) if isinstance(iso, str) else iso
    return instante


def _svg_evolucao(serie, minima, maxima, largura=720, altura=210, desde=None, ate=None):
    pontos = [p for p in serie if p.get("valor") is not None]
    if not pontos:
        return '<div class="nota">Sem medições para desenhar o gráfico neste período.</div>'
    valores = []
    for p in serie:
        if p.get("valor") is None:
            continue
        valores.extend([p["valor"], p.get("min") if p.get("min") is not None else p["valor"], p.get("max") if p.get("max") is not None else p["valor"]])
    ymin = min(min(valores), minima) - 5
    ymax = max(max(valores), maxima) + 5
    if ymax <= ymin:
        ymax = ymin + 10
    esq, dir_, topo, base = 42, 12, 12, 32
    area_l = largura - esq - dir_
    area_a = altura - topo - base
    t0 = _instante(desde) or _instante(serie[0]["em"])
    t1 = _instante(ate) or _instante(serie[-1]["em"])
    if t0 is None or t1 is None or t1 <= t0:
        t0 = _instante(serie[0]["em"])
        t1 = _instante(serie[-1]["em"])
    span = max(1.0, (t1 - t0).total_seconds())

    def xy_em(iso, v):
        instante = _instante(iso) or t0
        x = esq + area_l * ((instante - t0).total_seconds() / span)
        y = topo + area_a * (1 - (v - ymin) / (ymax - ymin))
        return x, y

    def polilinhas(chave, cor, espessura):
        partes = []
        atual = []
        for p in serie:
            if p.get(chave) is None:
                if len(atual) >= 2:
                    partes.append(atual)
                atual = []
                continue
            atual.append(xy_em(p["em"], p[chave]))
        if len(atual) >= 2:
            partes.append(atual)
        return "".join(
            f'<polyline fill="none" stroke="{cor}" stroke-width="{espessura}" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in trecho)}" />'
            for trecho in partes
        )

    def polilinhas_fora(chave, cor, limite, acima):
        partes = []
        atual = []
        for p in serie:
            valor = p.get(chave)
            fora = valor is not None and ((valor > limite) if acima else (valor < limite))
            if not fora:
                if len(atual) >= 2:
                    partes.append(atual)
                atual = []
                continue
            atual.append(xy_em(p["em"], valor))
        if len(atual) >= 2:
            partes.append(atual)
        return "".join(
            f'<polyline fill="none" stroke="{cor}" stroke-width="2.2" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in trecho)}" />'
            for trecho in partes
        )

    _, y_lim_max = xy_em(serie[0]["em"], maxima)
    _, y_lim_min = xy_em(serie[0]["em"], minima)
    marcas = []
    circulos = []
    for p in serie:
        if p.get("valor") is None:
            continue
        x, y = xy_em(p["em"], p["valor"])
        vmax = p.get("max") if p.get("max") is not None else p["valor"]
        vmin = p.get("min") if p.get("min") is not None else p["valor"]
        if vmax > maxima:
            cor = "#B91C1C"
        elif vmin < minima:
            cor = "#2563EB"
        else:
            cor = "#15803D"
        circulos.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" fill="{cor}" />')
        if p.get("max") is not None:
            xm, ym = xy_em(p["em"], p["max"])
            cor_max = "#B91C1C" if p["max"] > maxima else "#6B7280"
            marcas.append(f'<circle cx="{xm:.1f}" cy="{ym:.1f}" r="{3.2 if p["max"] > maxima else 1.6}" fill="{cor_max}" />')
        if p.get("min") is not None:
            xn, yn = xy_em(p["em"], p["min"])
            cor_min = "#2563EB" if p["min"] < minima else "#94A3B8"
            marcas.append(f'<circle cx="{xn:.1f}" cy="{yn:.1f}" r="{3.2 if p["min"] < minima else 1.6}" fill="{cor_min}" />')
    ticks_x = []
    for i in range(5):
        instante = t0 + (t1 - t0) * i / 4
        x = esq + area_l * i / 4
        rotulo = timezone.localtime(instante).strftime("%H:%M")
        ticks_x.append(f'<text x="{x:.1f}" y="{altura - 8}" font-size="9" fill="#6B7280" text-anchor="middle">{escape(rotulo)}</text>')
    ticks_y = []
    for valor in sorted({int(ymin + 5), int(minima), int((ymin + ymax) / 2), int(maxima), int(ymax - 5)}):
        _, y = xy_em(serie[0]["em"], valor)
        ticks_y.append(f'<text x="4" y="{y + 3:.1f}" font-size="9" fill="#4B5563">{valor}</text>')
    return (
        f'<svg class="graf" viewBox="0 0 {largura} {altura}" xmlns="http://www.w3.org/2000/svg">'
        f'<rect x="0" y="0" width="{largura}" height="{altura}" fill="#F9FAFB" />'
        f'<line x1="{esq}" y1="{y_lim_max:.1f}" x2="{largura - dir_}" y2="{y_lim_max:.1f}" stroke="#B91C1C" stroke-dasharray="4 3" />'
        f'<line x1="{esq}" y1="{y_lim_min:.1f}" x2="{largura - dir_}" y2="{y_lim_min:.1f}" stroke="#2563EB" stroke-dasharray="4 3" />'
        + polilinhas("min", "#94A3B8", 1.2)
        + polilinhas("max", "#6B7280", 1.2)
        + polilinhas_fora("max", "#B91C1C", maxima, True)
        + polilinhas_fora("min", "#2563EB", minima, False)
        + polilinhas("valor", "#0F766E", 1.8)
        + "".join(marcas)
        + "".join(circulos)
        + "".join(ticks_x)
        + "".join(ticks_y)
        + "</svg>"
        + '<div class="nota">Verde: dentro dos limites. Vermelho: acima. Azul: abaixo. Cinza: mínima e máxima do intervalo. '
        "Extremo alterado fica destacado mesmo quando a média permanece dentro dos limites. "
        "O eixo horizontal respeita a duração real. O ponto é desenhado no centro do intervalo agrupado; o horário original da captura está no histórico. "
        "Linhas tracejadas: limites configurados. Períodos sem medição não são ligados.</div>"
    )


def html_relatorio_fc(loja, pessoa, periodo, tipo="completo", incluir_exames=False, uso_medico=True) -> str:
    visao = visao_geral(pessoa, periodo, agrupamento=5, uso_medico=uso_medico)
    ind = visao["indicadores"]
    ultima = visao["ultima"]
    episodios = episodios_detalhados(pessoa, periodo, uso_medico=uso_medico)
    diag = diagnostico_tecnico(pessoa, periodo)
    sintomas = list(SintomaFrequencia.objects.filter(pessoa=pessoa, momento__gte=periodo["desde"], momento__lte=periodo["ate"]))
    atividades = list(AtividadeDeclarada.objects.filter(pessoa=pessoa, momento__gte=periodo["desde"], momento__lte=periodo["ate"]))
    alertas = list(AlertaEnviado.objects.filter(pessoa=pessoa, tipo__in=("fc_alta", "fc_baixa"), criado_em__gte=periodo["desde"], criado_em__lte=periodo["ate"]))
    exames = list(ExameCardiaco.objects.filter(pessoa=pessoa)) if incluir_exames else []
    gerado = timezone.localtime().strftime("%d/%m/%Y %H:%M:%S")
    idade = visao["pessoa"].get("idade")
    dispositivos = ", ".join(
        f"{d['modelo'] or d['nome']} ({d['tipo']}, app {d['versao_app'] or '—'})" for d in diag["dispositivos"]
    ) or "não informado"
    medicoes = medicoes_canonicas(pessoa, periodo["desde"], periodo["ate"], uso_medico=uso_medico)
    inicio_efetivo = medicoes[0].momento.isoformat() if medicoes else None
    fim_efetivo = medicoes[-1].momento.isoformat() if medicoes else None

    def cartao(rotulo, valor, sub=""):
        return f'<td><div class="nk">{_e(rotulo)}</div><div class="nn">{_e(valor)}</div><div class="ns">{_e(sub)}</div></td>'

    ultima_txt = "Sem medição"
    ultima_sub = ""
    if ultima:
        ultima_txt = _bpm(ultima["bpm"])
        ultima_sub = _data_hora(ultima["em"]) + (" · desatualizada" if ultima["desatualizada"] else "")

    uso = visao.get("uso_relogio") or {}
    blocos = [
        f'<div class="conclusao aviso"><b>Aviso</b>{_e(AVISO_MEDICO)}</div>',
        '<div class="caixa"><table>'
        f'<tr><td class="rot">Pessoa monitorada</td><td class="val">{_e(pessoa.nome)}</td></tr>'
        f'<tr><td class="rot">Idade</td><td class="val">{_e(idade if idade is not None else "não informada")}</td></tr>'
        f'<tr><td class="rot">Dispositivo</td><td class="val">{_e(dispositivos)}</td></tr>'
        f'<tr><td class="rot">Período pedido</td><td class="val">{_e(periodo["rotulo"])}</td></tr>'
        f'<tr><td class="rot">Início e fim do período</td><td class="val">{_e(_data_hora(periodo["desde_iso"]))} a {_e(_data_hora(periodo["ate_iso"]))}</td></tr>'
        f'<tr><td class="rot">Primeira e última medição</td><td class="val">{_e(_data_hora(inicio_efetivo))} a {_e(_data_hora(fim_efetivo))}</td></tr>'
        f'<tr><td class="rot">Limites configurados</td><td class="val">{pessoa.fc_minima}–{pessoa.fc_maxima} bpm</td></tr>'
        f'<tr><td class="rot">Uso exclusivo a partir de</td><td class="val">{_e(_data_hora(uso.get("uso_exclusivo_desde")))}</td></tr>'
        "</table></div>",
        '<table class="cards"><tr>'
        + cartao("Última FC", ultima_txt, ultima_sub)
        + cartao("Mínima real", _bpm(ind["minimo"]))
        + cartao("Média / mediana", "—" if ind["media"] is None else f'{_n(ind["media"])} / {_n(ind["mediana"])}', "bpm da média do minuto")
        + cartao("Máxima real", _bpm(ind["maximo"]))
        + "</tr></table>",
        '<table class="cards"><tr>'
        + cartao("Registros originais", f'{ind["registros_originais"]:,}'.replace(",", "."), "medições gravadas")
        + cartao("Minutos com medição", f'{ind["minutos_com_medicao"]:,}'.replace(",", "."), f'cobertura {_n(ind["cobertura_percentual"])}%')
        + cartao("Minutos fora dos limites", f'{ind["fora_limite"]} · {_n(ind["percentual_fora"])}%', f'{ind["acima_limite"]} acima · {ind["abaixo_limite"]} abaixo')
        + cartao("Lacunas relevantes", str(ind["lacunas_quantidade"]), f'{_n(ind["lacunas_minutos"])} min · maior {_n(ind.get("maior_lacuna_min"))} min')
        + "</tr></table>",
        '<table class="cards"><tr>'
        + cartao("Minutos sem medição", f'{ind.get("minutos_sem_medicao", 0):,}'.replace(",", "."), f'de {ind["minutos_periodo"]} minutos do período')
        + cartao("Instante de referência", _data_hora(ind.get("referencia_em") or periodo["ate_iso"]), "mesmo instante dos demais cálculos")
        + cartao("Critério de lacuna", "10 min ou mais", "sem frequência cardíaca")
        + cartao("Tempo no pulso", "não disponível", "sem medição não significa fora do pulso")
        + "</tr></table>",
        f'<div class="nota">{_e(NOTA_PERCENTUAL_FORA)} {_e(NOTA_LACUNA)}</div>',
    ]
    periodos_ativos = [p for p in (uso.get("periodos_excluidos") or []) if p.get("ativo", True)]
    if uso_medico and (uso.get("uso_exclusivo_desde") or periodos_ativos):
        blocos.append('<div class="nota">Este relatório médico aplica o uso exclusivo e os períodos excluídos. As medições originais não foram apagadas. Os indicadores foram recalculados com o período efetivamente incluído.</div>')
        if periodos_ativos:
            linhas = "".join(
                f'<tr><td>{_e(_data_hora(p["inicio"]))}</td><td>{_e(_data_hora(p["fim"]))}</td><td>{_e(p["motivo_nome"])}</td><td>{_e(p.get("usuario") or "—")}</td></tr>'
                for p in periodos_ativos
            )
            blocos.append("<h2>Períodos excluídos deste relatório</h2>")
            blocos.append('<table class="t"><thead><tr><th>Início</th><th>Fim</th><th>Motivo</th><th>Responsável</th></tr></thead><tbody>' + linhas + "</tbody></table>")

    if tipo in ("completo", "resumido"):
        blocos.append("<h2>Evolução da frequência cardíaca</h2>")
        blocos.append(_svg_evolucao(visao["serie"], pessoa.fc_minima, pessoa.fc_maxima, desde=periodo["desde"], ate=periodo["ate"]))
        sono = ind["fc_sono"]
        exerc = ind["fc_exercicio"]
        fc_repouso_decl = [
            m.valor for m in medicoes
            if any(
                a.atividade in ("repouso", "deitado", "dormindo") and abs((a.momento - m.momento).total_seconds()) <= 15 * 60
                for a in atividades
            )
        ]
        blocos.append("<h2>Frequência no sono, no exercício e em repouso</h2>")
        blocos.append(
            "<p class=\"frase\">"
            + (f"Sono: média {_bpm(sono['media'])}, mínima {_bpm(sono['minimo'])}, máxima {_bpm(sono['maximo'])}, {sono['n']} minutos nas sessões registradas. " if sono else "Sono: sem medições nas sessões registradas. ")
            + (f"Exercício: média {_bpm(exerc['media'])}, mínima {_bpm(exerc['minimo'])}, máxima {_bpm(exerc['maximo'])}, {exerc['n']} minutos. " if exerc else "Exercício: sem sessão identificada no período. ")
            + (
                f"Frequência em repouso declarada: média {_bpm(sum(fc_repouso_decl)/len(fc_repouso_decl))}, {len(fc_repouso_decl)} minutos próximos da declaração. "
                if fc_repouso_decl
                else "Frequência em repouso: não identificada automaticamente pelo dispositivo. Só entra como repouso quando a pessoa declara essa atividade. "
            )
            + "</p>"
        )

    if tipo in ("completo", "resumido"):
        linhas = "".join(
            f'<tr><td>{_e(f["nome"])}</td><td class="n">{f["quantidade"]}</td><td>{_n(f["percentual"])}%</td></tr>'
            for f in visao["faixas"]
        )
        blocos.append("<h2>Distribuição por faixas de bpm</h2>")
        blocos.append('<table class="t"><thead><tr><th>Faixa</th><th>Minutos</th><th>Percentual</th></tr></thead><tbody>' + linhas + "</tbody></table>")
        blocos.append(f'<div class="nota">{_e(visao["faixas_nota"])} {_e(visao["tempo_em_faixa"]["motivo"])}</div>')
        blocos.append(f'<div class="nota">{_e(visao.get("serie_nota") or "")}</div>')
        if visao.get("origens"):
            linhas = "".join(
                f'<tr><td>{_e(o["nome"])}</td><td class="n">{o["registros"]}</td></tr>'
                for o in visao["origens"]
            )
            blocos.append("<h2>Origens gravadas</h2>")
            blocos.append('<table class="t"><thead><tr><th>Origem</th><th>Registros originais</th></tr></thead><tbody>' + linhas + "</tbody></table>")
            blocos.append('<div class="nota">As origens acima são as medições gravadas. Os indicadores usam a série de um valor por minuto.</div>')

    if tipo in ("completo", "episodios"):
        if episodios:
            linhas = []
            for e in episodios:
                rec = e.get("situacao_nome") or "não comprovada"
                if e["situacao"] == "recuperado":
                    rec = f'Retorno aos limites · {_data_hora(e["recuperacao_em"])} · {_bpm(e["recuperacao_bpm"])}'
                atividade = e.get("atividade_declarada") or "não declarada"
                auto = e.get("atividade_automatica") or e.get("atividade")
                classe = ' class="repouso"' if e.get("repouso_declarado") else ""
                sintomas_txt = e.get("sintomas_texto") or texto_sintomas_episodio(e.get("sintomas") or [])
                linhas.append(
                    f"<tr{classe}>"
                    f'<td>{_e(_data_hora(e["inicio"]))}</td>'
                    f'<td>{_e(_data_hora(e["ultima_alterada"]))}</td>'
                    f'<td>{_e(e.get("tipo_nome") or e.get("tipo"))}</td>'
                    f'<td>{_e(_duracao(e["duracao_s"], e.get("tipo")))}</td>'
                    f'<td>{_e(_bpm(e["minimo"]))} / {_e(_bpm(e["media"]))} / {_e(_bpm(e["maximo"]))}</td>'
                    f'<td>{e["quantidade"]}</td>'
                    f'<td>{_e(auto)}</td>'
                    f'<td>{_e(atividade)}</td>'
                    f'<td>{_e(sintomas_txt)}</td>'
                    f'<td>{_e(rec)}</td>'
                    "</tr>"
                )
            blocos.append("<h2>Episódios de frequência alterada</h2>")
            blocos.append(
                '<table class="t"><thead><tr><th>Início</th><th>Última alterada</th><th>Tipo</th><th>Duração estimada</th><th>Mín / méd / máx</th><th>Minutos</th><th>Atividade automática</th><th>Atividade declarada</th><th>Sintomas</th><th>Recuperação</th></tr></thead><tbody>'
                + "".join(linhas)
                + "</tbody></table>"
            )
            blocos.append('<div class="nota">Linhas destacadas: a pessoa declarou repouso, deitada ou dormindo. Atividade desconhecida não é tratada como repouso. ' + _e(NOTA_DURACAO) + "</div>")
        else:
            blocos.append("<h2>Episódios de frequência alterada</h2><div class=\"nota\">Nenhum episódio no período.</div>")
        blocos.append('<div class="nota">' + " ".join(_e(c) for c in CRITERIOS_EPISODIO) + "</div>")

    if tipo == "completo":
        por_dia = {}
        for m in medicoes:
            dia = timezone.localtime(m.momento).date()
            por_dia.setdefault(dia, []).append(m)
        if por_dia:
            blocos.append("<h2>Gráficos por dia</h2>")
            for dia, pontos in por_dia.items():
                inicio_dia = timezone.make_aware(datetime.combine(dia, time.min), timezone.get_current_timezone())
                fim_dia = min(periodo["ate"], timezone.make_aware(datetime.combine(dia, time.max), timezone.get_current_timezone()))
                serie_dia = serie_agrupada(pontos, 15 if len(pontos) > 80 else 5, max(periodo["desde"], inicio_dia), fim_dia)
                vals = [p.valor for p in pontos]
                mins = [p.minuto_min for p in pontos if p.minuto_min is not None]
                maxs = [p.minuto_max for p in pontos if p.minuto_max is not None]
                minimo = min(mins) if mins else min(p.valor for p in pontos)
                maximo = max(maxs) if maxs else max(p.valor for p in pontos)
                blocos.append(f'<h2>{dia.strftime("%d/%m/%Y")} <span>mín {_n(minimo, 0)} · méd {_n(sum(vals)/len(vals), 0)} · máx {_n(maximo, 0)} · {len(pontos)} minutos</span></h2>')
                blocos.append(_svg_evolucao(serie_dia, pessoa.fc_minima, pessoa.fc_maxima, altura=160, desde=max(periodo["desde"], inicio_dia), ate=fim_dia))
        if sintomas or atividades:
            if sintomas:
                linhas = "".join(
                    f'<tr><td>{_e(_data_hora(s.momento.isoformat()))}</td><td>{_e(s.get_atividade_display())}</td><td>{_e("Sem sintomas declarados" if list(s.sintomas or []) == ["sem_sintomas"] else ", ".join(NOME_SINTOMA.get(x, x) for x in (s.sintomas or [])) or "Não informado")}</td><td>{_e(s.observacoes)}</td><td>Declarado pelo usuário</td></tr>'
                    for s in sintomas
                )
                blocos.append("<h2>Sintomas e observações</h2>")
                blocos.append('<table class="t"><thead><tr><th>Quando</th><th>Atividade</th><th>Sintomas</th><th>Observações</th><th>Origem</th></tr></thead><tbody>' + linhas + "</tbody></table>")
            if atividades:
                linhas = "".join(
                    f'<tr><td>{_e(_data_hora(a.momento.isoformat()))}</td><td>{_e(a.get_atividade_display())}</td><td>{_e(a.observacoes)}</td></tr>'
                    for a in atividades
                )
                blocos.append("<h2>Atividades declaradas</h2>")
                blocos.append('<table class="t"><thead><tr><th>Quando</th><th>Atividade</th><th>Observações</th></tr></thead><tbody>' + linhas + "</tbody></table>")
        else:
            blocos.append("<h2>Atividades e sintomas</h2><div class=\"nota\">Nenhuma atividade ou sintoma declarado no período.</div>")
        historico_alertas = diag.get("alertas") or []
        if historico_alertas:
            linhas = "".join(
                "<tr>"
                f'<td>{_e(_data_hora(a.get("medido_em")))}</td>'
                f'<td>{_e(_data_hora(a.get("recebido_em")))}</td>'
                f'<td>{_e(_data_hora(a.get("gerado_em")))}</td>'
                f'<td>{_e(_data_hora(a.get("enviado_em")))}</td>'
                f'<td>{_e(_data_hora(a.get("entregue_em")))}</td>'
                f'<td>{_e(_data_hora(a.get("confirmado_em")))}</td>'
                f'<td>{_e(a.get("valor"))}</td>'
                f'<td>{_e(a.get("origem"))}</td>'
                "</tr>"
                for a in historico_alertas
            )
            blocos.append("<h2>Histórico dos alertas</h2>")
            blocos.append('<table class="t"><thead><tr><th>Medido</th><th>Recebido</th><th>Alerta</th><th>Envio</th><th>Entrega</th><th>Confirmação</th><th>Valor</th><th>Origem</th></tr></thead><tbody>' + linhas + "</tbody></table>")
            blocos.append(f'<div class="nota">{_e(diag.get("alertas_nota") or "")}</div>')
        else:
            blocos.append("<h2>Histórico dos alertas</h2><div class=\"nota\">Nenhum alerta de frequência no período.</div>")
        blocos.append("<h2>Qualidade e origem das medições</h2>")
        for chave in ("lwk_relogio", "samsung_health"):
            bloco = diag["por_origem"][chave]
            blocos.append(
                f'<p class="frase"><b>{_e(bloco["nome"])}</b>: {bloco["quantidade"]} registros, {bloco["minutos_com_medicao"]} minutos, '
                f'cobertura {_n(bloco["cobertura_percentual"])}%. Intervalo mediano {_n(bloco["intervalo_mediano_s"])} s. '
                f'Atraso médio {_n(bloco["atraso_medio_min"])} min, mediano {_n(bloco["atraso_mediano_min"])} min, '
                f'p95 {_n(bloco["atraso_p95_min"])} min, máximo {_n(bloco["atraso_maximo_min"])} min. '
                f'Última medição: {_e(_data_hora(bloco["ultima_medicao"]))}. Qualidade: {_e(bloco["qualidade"])}.</p>'
            )
        blocos.append(f'<div class="nota">{_e(diag["qualidade_nota"])} {_e(diag["sensor_sdk"])}</div>')
        blocos.append("<h2>Atrasos e lacunas</h2>")
        blocos.append(
            f'<p class="frase">Atraso médio {_n(diag["atraso_medio_min"])} min, mediano {_n(diag["atraso_mediano_min"])} min, '
            f'p95 {_n(diag["atraso_p95_min"])} min, máximo {_n(diag["atraso_maximo_min"])} min. '
            f'Intervalo real mediano {_n(diag["intervalo_mediano_s"])} s.</p>'
        )
        if visao["lacunas"]:
            linhas = "".join(
                f'<tr><td>{_e(_data_hora(l["desde"]))}</td><td>{_e(_data_hora(l["ate"]))}</td><td>{_n(l["minutos"])} min</td></tr>'
                for l in visao["lacunas"]
            )
            blocos.append('<table class="t"><thead><tr><th>Início da lacuna</th><th>Fim</th><th>Duração</th></tr></thead><tbody>' + linhas + "</tbody></table>")
        else:
            blocos.append('<div class="nota">Nenhuma lacuna de 10 minutos ou mais no período.</div>')
        if incluir_exames:
            if exames:
                linhas = "".join(
                    f'<tr><td>{_e(e.get_tipo_display())}</td><td>{_e(e.titulo)}</td><td>{_e(e.realizado_em.strftime("%d/%m/%Y") if e.realizado_em else "—")}</td><td>{_e(e.nome_arquivo)}</td></tr>'
                    for e in exames
                )
                blocos.append("<h2>Exames anexados</h2>")
                blocos.append('<table class="t"><thead><tr><th>Tipo</th><th>Título</th><th>Data</th><th>Arquivo</th></tr></thead><tbody>' + linhas + "</tbody></table>")
            else:
                blocos.append("<h2>Exames anexados</h2><div class=\"nota\">Nenhum exame anexado.</div>")
        blocos.append("<h2>Limitações do dispositivo</h2>")
        blocos.append(
            '<p class="frase">O relógio estima a frequência cardíaca por sensor óptico. Movimento, ajuste da pulseira, '
            "pele, temperatura e ausência no pulso podem interromper ou atrasar as medições. "
            "O aplicativo LWK Saúde e o Samsung Health podem entregar amostras em ritmos diferentes. "
            "bpm maior que zero não comprova qualidade clínica. Este documento não substitui eletrocardiograma, Holter nem avaliação médica.</p>"
        )

    if tipo == "historico":
        sonos = _janelas(pessoa, "sono", periodo["desde"], periodo["ate"])
        exercicios = _janelas(pessoa, "exercicio", periodo["desde"], periodo["ate"])
        linhas = []
        for m in medicoes:
            item = historico_item(pessoa, m, sonos, exercicios)
            linhas.append(
                "<tr>"
                f'<td>{_e(_data_hora(item["em"]))}</td>'
                f'<td class="n">{_n(item["bpm"], 0)}</td>'
                f'<td>{_n(item["bpm_min"], 0)} / {_n(item["bpm_max"], 0)}</td>'
                f'<td>{_e(item["situacao"])}</td>'
                f'<td>{_e(item["origem"])}</td>'
                f'<td>{_e(item["dispositivo"])}</td>'
                f'<td>{_e(item["qualidade"])}</td>'
                f'<td>{_e(_data_hora(item["recebido_em"]))}</td>'
                f'<td>{_e(_n(item["atraso_min"]) if item["atraso_min"] is not None else "—")}</td>'
                "</tr>"
            )
        blocos.append("<h2>Histórico detalhado das medições</h2>")
        blocos.append(
            '<table class="t"><thead><tr><th>Medição</th><th>Média</th><th>Mín / máx</th><th>Situação</th><th>Origem</th><th>Dispositivo</th><th>Qualidade</th><th>Recebida</th><th>Atraso (min)</th></tr></thead><tbody>'
            + "".join(linhas)
            + "</tbody></table>"
        )

    blocos.append(f'<div class="nota">{_e(AVISO_PORTADOR)}</div>')
    blocos.append(f'<div class="rodape-aviso">{_e(AVISO_MEDICO)} Qualidade do sinal: {_e(QUALIDADE_AUSENTE if visao["qualidade"] == QUALIDADE_AUSENTE else visao["qualidade"])}.</div>')
    titulo = NOMES.get(tipo, NOMES["completo"])
    return (
        f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>{CSS_FC}</style></head><body>'
        f'<div class="topo"><div class="data">Gerado em<b>{_e(gerado)}</b></div>'
        f'<h1>LWK Saúde</h1><div class="sub">{_e(titulo)} · {_e(pessoa.nome)}</div></div>'
        f'<div class="conteudo">{"".join(blocos)}</div></body></html>'
    )


def gerar_pdf_fc(loja, pessoa, periodo, tipo="completo", incluir_exames=False, uso_medico=True) -> bytes:
    from weasyprint import HTML

    html = html_relatorio_fc(loja, pessoa, periodo, tipo, incluir_exames, uso_medico=uso_medico)
    return HTML(string=html).write_pdf()


def nome_arquivo_fc(pessoa, periodo, tipo) -> str:
    from .relatorio_service import nome_arquivo

    base = nome_arquivo(pessoa, periodo["desde_iso"], periodo["ate_iso"]).replace("Relatorio_", f"FC_{tipo}_")
    return base


def guardar_relatorio(loja, pessoa, periodo, tipo, pdf, usuario="", incluir_exames=False) -> RelatorioFrequencia:
    import hashlib

    from core.media_storage import media_upload

    sha = hashlib.sha256(pdf).hexdigest()
    anterior = RelatorioFrequencia.objects.filter(pessoa=pessoa, tipo=tipo, recorte=periodo["recorte"]).order_by("-versao").first()
    rel = RelatorioFrequencia(
        pessoa=pessoa,
        tipo=tipo,
        recorte=periodo["recorte"],
        desde=periodo["desde"],
        ate=periodo["ate"],
        incluir_exames=incluir_exames,
        versao=(anterior.versao + 1) if anterior else 1,
        versao_de=anterior,
        usuario=usuario[:150],
        documento_sha256=sha,
        documento_tamanho=len(pdf),
    )
    pasta = f"lwk-saude-fc-p{pessoa.id}/pdf"
    url = media_upload(loja, pdf, filename=f"{sha[:32]}.pdf", folder=pasta)
    if url:
        rel.documento_url = url
    rel.save()
    return rel
