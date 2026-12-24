"""PDFs do módulo de frequência cardíaca. Reusa o visual dos relatórios do LWK Saúde."""
from html import escape

from django.utils import timezone

from .frequencia_service import (
    AVISO_MEDICO,
    AVISO_PORTADOR,
    CRITERIOS_EPISODIO,
    QUALIDADE_AUSENTE,
    diagnostico_tecnico,
    episodios_detalhados,
    historico_item,
    medicoes_canonicas,
    visao_geral,
    _janelas,
)
from .models import ExameCardiaco, RelatorioFrequencia, SintomaFrequencia, TIPOS_RELATORIO_FC
from .relatorio_service import CSS, _e

NOMES = dict(TIPOS_RELATORIO_FC)


def _data_hora(iso):
    if not iso:
        return "—"
    from django.utils.dateparse import parse_datetime

    instante = parse_datetime(iso) if isinstance(iso, str) else iso
    return timezone.localtime(instante).strftime("%d/%m/%Y %H:%M:%S") if instante else "—"


def _duracao(segundos):
    if segundos is None:
        return "—"
    if segundos < 60:
        return f"{int(segundos)} s"
    minutos = segundos / 60
    if minutos < 120:
        return f"{minutos:.1f} min".replace(".", ",")
    return f"{minutos / 60:.1f} h".replace(".", ",")


def _bpm(valor):
    return "—" if valor is None else f"{valor:.0f} bpm" if float(valor).is_integer() else f"{valor} bpm".replace(".", ",")


def html_relatorio_fc(loja, pessoa, periodo, tipo="completo", incluir_exames=False) -> str:
    visao = visao_geral(pessoa, periodo, agrupamento=15)
    ind = visao["indicadores"]
    ultima = visao["ultima"]
    episodios = episodios_detalhados(pessoa, periodo)
    diag = diagnostico_tecnico(pessoa, periodo)
    sintomas = list(SintomaFrequencia.objects.filter(pessoa=pessoa, momento__gte=periodo["desde"], momento__lte=periodo["ate"]))
    exames = list(ExameCardiaco.objects.filter(pessoa=pessoa)) if incluir_exames else []
    gerado = timezone.localtime().strftime("%d/%m/%Y %H:%M")
    idade = visao["pessoa"].get("idade")
    dispositivos = ", ".join(
        f"{d['modelo'] or d['nome']} ({d['tipo']}, app {d['versao_app'] or '—'})" for d in diag["dispositivos"]
    ) or "não informado"

    def cartao(rotulo, valor, sub=""):
        return f'<td><div class="nk">{_e(rotulo)}</div><div class="nn">{_e(valor)}</div><div class="ns">{_e(sub)}</div></td>'

    ultima_txt = "Sem medição"
    ultima_sub = ""
    if ultima:
        ultima_txt = _bpm(ultima["bpm"])
        ultima_sub = _data_hora(ultima["em"]) + (" · desatualizada" if ultima["desatualizada"] else "")

    blocos = [
        f'<div class="conclusao aviso"><b>Aviso</b>{_e(AVISO_MEDICO)}</div>',
        '<div class="caixa"><table>'
        f'<tr><td class="rot">Pessoa monitorada</td><td class="val">{_e(pessoa.nome)}</td></tr>'
        f'<tr><td class="rot">Idade</td><td class="val">{_e(idade if idade is not None else "não informada")}</td></tr>'
        f'<tr><td class="rot">Dispositivo</td><td class="val">{_e(dispositivos)}</td></tr>'
        f'<tr><td class="rot">Período analisado</td><td class="val">{_e(periodo["rotulo"])}</td></tr>'
        f'<tr><td class="rot">Limites configurados</td><td class="val">{pessoa.fc_minima}–{pessoa.fc_maxima} bpm</td></tr>'
        "</table></div>",
        '<table class="cards"><tr>'
        + cartao("Última FC", ultima_txt, ultima_sub)
        + cartao("Mínima", _bpm(ind["minimo"]))
        + cartao("Média / mediana", "—" if ind["media"] is None else f'{ind["media"]} / {ind["mediana"]}', "bpm")
        + cartao("Máxima", _bpm(ind["maximo"]))
        + "</tr></table>",
        '<table class="cards"><tr>'
        + cartao("Medições válidas", str(ind["medicoes_validas"]), f'{ind["minutos_com_medicao"]} minutos com medição')
        + cartao("Fora dos limites", f'{ind["fora_limite"]} · {ind["percentual_fora"]}%'.replace(".", ","), f'{ind["acima_limite"]} acima · {ind["abaixo_limite"]} abaixo')
        + cartao("Episódios", str(ind["episodios"]), f'{ind["episodios_sustentados"]} sustentados · {ind["episodios_isolados"]} isolados')
        + cartao("Maior duração", _duracao(ind["maior_duracao_s"]))
        + "</tr></table>",
    ]

    if tipo in ("completo", "resumido"):
        sono = ind["fc_sono"]
        exerc = ind["fc_exercicio"]
        blocos.append("<h2>Frequência no sono, no exercício e em repouso</h2>")
        blocos.append(
            "<p class=\"frase\">"
            + (f"Sono: média {_bpm(sono['media'])}, mínima {_bpm(sono['minimo'])}, máxima {_bpm(sono['maximo'])}, {sono['n']} medições nas sessões registradas. " if sono else "Sono: sem medições nas sessões registradas. ")
            + (f"Exercício: média {_bpm(exerc['media'])}, mínima {_bpm(exerc['minimo'])}, máxima {_bpm(exerc['maximo'])}, {exerc['n']} medições. " if exerc else "Exercício: sem sessão identificada no período. ")
            + "Frequência em repouso: não identificada pelo dispositivo."
            + "</p>"
        )

    if tipo in ("completo", "resumido"):
        linhas = "".join(
            f'<tr><td>{_e(f["nome"])}</td><td class="n">{f["quantidade"]}</td><td>{str(f["percentual"]).replace(".", ",")}%</td></tr>'
            for f in visao["faixas"]
        )
        blocos.append("<h2>Distribuição por faixas de bpm</h2>")
        blocos.append('<table class="t"><tr><th>Faixa</th><th>Quantidade</th><th>Percentual</th></tr>' + linhas + "</table>")
        blocos.append(f'<div class="nota">{_e(visao["faixas_nota"])} { _e(visao["tempo_em_faixa"]["motivo"]) }</div>')
        blocos.append(f'<div class="nota">{_e(visao.get("serie_nota") or "")}</div>')
        if visao.get("origens"):
            linhas = "".join(
                f'<tr><td>{_e(o["nome"])}</td><td class="n">{o["registros"]}</td></tr>'
                for o in visao["origens"]
            )
            blocos.append("<h2>Origens gravadas</h2>")
            blocos.append('<table class="t"><tr><th>Origem</th><th>Registros</th></tr>' + linhas + "</table>")
            blocos.append('<div class="nota">As origens acima são as medições gravadas. Os indicadores usam a série de um valor por minuto.</div>')

    if tipo in ("completo", "episodios"):
        if episodios:
            linhas = []
            for e in episodios:
                rec = "não comprovada"
                if e["situacao"] == "recuperado":
                    rec = f'{_data_hora(e["recuperacao_em"])} · {_bpm(e["recuperacao_bpm"])}'
                elif e["situacao"] == "interrompido_sem_dados":
                    rec = "interrompido por falta de dados"
                elif e["situacao"] == "sem_medicao_depois":
                    rec = "sem medição posterior"
                linhas.append(
                    "<tr>"
                    f'<td>{_e(_data_hora(e["inicio"]))}</td>'
                    f'<td>{_e(_data_hora(e["ultima_alterada"]))}</td>'
                    f'<td>{_e(rec)}</td>'
                    f'<td>{_e(_bpm(e["minimo"]))} / {_e(_bpm(e["media"]))} / {_e(_bpm(e["maximo"]))}</td>'
                    f'<td>{e["quantidade"]}</td>'
                    f'<td>{_e(_duracao(e["duracao_s"]))}</td>'
                    f'<td>{_e(e["tipo"])}</td>'
                    f'<td>{_e(e["atividade"])}</td>'
                    "</tr>"
                )
            blocos.append("<h2>Episódios de frequência alterada</h2>")
            blocos.append(
                '<table class="t"><tr><th>Início</th><th>Última alterada</th><th>Recuperação</th><th>Mín / méd / máx</th><th>N</th><th>Duração</th><th>Tipo</th><th>Atividade</th></tr>'
                + "".join(linhas)
                + "</table>"
            )
        else:
            blocos.append("<h2>Episódios de frequência alterada</h2><div class=\"nota\">Nenhum episódio no período.</div>")
        blocos.append('<div class="nota">' + " ".join(_e(c) for c in CRITERIOS_EPISODIO) + "</div>")

    if tipo == "completo":
        por_dia = {}
        medicoes = medicoes_canonicas(pessoa, periodo["desde"], periodo["ate"])
        for m in medicoes:
            dia = timezone.localtime(m.momento).date().isoformat()
            por_dia.setdefault(dia, []).append(m)
        if por_dia:
            linhas = []
            for dia, pontos in por_dia.items():
                vals = [p.valor for p in pontos]
                minimo = min((p.minuto_min if p.minuto_min is not None else p.valor) for p in pontos)
                maximo = max((p.minuto_max if p.minuto_max is not None else p.valor) for p in pontos)
                linhas.append(
                    f'<tr><td>{_e(dia[8:10]+"/"+dia[5:7]+"/"+dia[:4])}</td><td>{minimo:.0f}</td>'
                    f'<td>{sum(vals)/len(vals):.0f}</td><td>{maximo:.0f}</td><td>{len(vals)}</td></tr>'
                )
            blocos.append("<h2>Resumo diário</h2>")
            blocos.append('<table class="t"><tr><th>Dia civil</th><th>Mínima</th><th>Média</th><th>Máxima</th><th>Medições</th></tr>' + "".join(linhas) + "</table>")
        if sintomas:
            linhas = "".join(
                f'<tr><td>{_e(_data_hora(s.momento.isoformat()))}</td><td>{_e(s.atividade)}</td><td>{_e(", ".join(s.sintomas))}</td><td>{_e(s.observacoes)}</td><td>Declarado pelo usuário</td></tr>'
                for s in sintomas
            )
            blocos.append("<h2>Sintomas e observações</h2>")
            blocos.append('<table class="t"><tr><th>Quando</th><th>Atividade</th><th>Sintomas</th><th>Observações</th><th>Origem</th></tr>' + linhas + "</table>")
        else:
            blocos.append("<h2>Sintomas e observações</h2><div class=\"nota\">Nenhum sintoma declarado no período.</div>")
        blocos.append("<h2>Qualidade, atrasos e períodos sem dados</h2>")
        blocos.append(
            f'<p class="frase">Qualidade: {_e(diag["qualidade"])}. '
            f'Atraso mediano: {_e(diag["atraso_mediano_min"] if diag["atraso_mediano_min"] is not None else "—")} min. '
            f'Atraso máximo: {_e(diag["atraso_maximo_min"] if diag["atraso_maximo_min"] is not None else "—")} min. '
            f'Intervalo mediano entre medições: {_e(diag["intervalo_mediano_s"] if diag["intervalo_mediano_s"] is not None else "—")} s.</p>'
        )
        if visao["lacunas"]:
            linhas = "".join(
                f'<tr><td>{_e(_data_hora(l["desde"]))}</td><td>{_e(_data_hora(l["ate"]))}</td><td>{str(l["minutos"]).replace(".", ",")} min</td></tr>'
                for l in visao["lacunas"]
            )
            blocos.append('<table class="t"><tr><th>Início da lacuna</th><th>Fim</th><th>Duração</th></tr>' + linhas + "</table>")
        else:
            blocos.append('<div class="nota">Nenhuma lacuna de 10 minutos ou mais no período.</div>')
        if incluir_exames:
            if exames:
                linhas = "".join(
                    f'<tr><td>{_e(e.get_tipo_display())}</td><td>{_e(e.titulo)}</td><td>{_e(e.realizado_em.strftime("%d/%m/%Y") if e.realizado_em else "—")}</td><td>{_e(e.nome_arquivo)}</td></tr>'
                    for e in exames
                )
                blocos.append("<h2>Exames anexados</h2>")
                blocos.append('<table class="t"><tr><th>Tipo</th><th>Título</th><th>Data</th><th>Arquivo</th></tr>' + linhas + "</table>")
            else:
                blocos.append("<h2>Exames anexados</h2><div class=\"nota\">Nenhum exame anexado.</div>")

    if tipo == "historico":
        medicoes = medicoes_canonicas(pessoa, periodo["desde"], periodo["ate"])
        sonos = _janelas(pessoa, "sono", periodo["desde"], periodo["ate"])
        exercicios = _janelas(pessoa, "exercicio", periodo["desde"], periodo["ate"])
        linhas = []
        for m in medicoes:
            item = historico_item(pessoa, m, sonos, exercicios)
            linhas.append(
                "<tr>"
                f'<td>{_e(_data_hora(item["em"]))}</td>'
                f'<td class="n">{item["bpm"]:.0f}</td>'
                f'<td>{_e(item["situacao"])}</td>'
                f'<td>{_e(item["origem"])}</td>'
                f'<td>{_e(item["dispositivo"])}</td>'
                f'<td>{_e(item["qualidade"])}</td>'
                f'<td>{_e(_data_hora(item["recebido_em"]))}</td>'
                f'<td>{_e(item["atraso_min"] if item["atraso_min"] is not None else "—")}</td>'
                "</tr>"
            )
        blocos.append("<h2>Histórico detalhado das medições</h2>")
        blocos.append(
            '<table class="t"><tr><th>Medição</th><th>bpm</th><th>Situação</th><th>Origem</th><th>Dispositivo</th><th>Qualidade</th><th>Recebida</th><th>Atraso (min)</th></tr>'
            + "".join(linhas)
            + "</table>"
        )

    blocos.append(f'<div class="nota">{_e(AVISO_PORTADOR)}</div>')
    blocos.append(f'<div class="rodape-aviso">{_e(AVISO_MEDICO)} Qualidade do sinal: {_e(QUALIDADE_AUSENTE if visao["qualidade"] == QUALIDADE_AUSENTE else visao["qualidade"])}.</div>')
    titulo = NOMES.get(tipo, NOMES["completo"])
    return (
        f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
        f'<div class="topo"><div class="data">Gerado em<b>{_e(gerado)}</b></div>'
        f'<h1>LWK Saúde</h1><div class="sub">{_e(titulo)} · {_e(pessoa.nome)}</div></div>'
        f'<div class="conteudo">{"".join(blocos)}</div></body></html>'
    )


def gerar_pdf_fc(loja, pessoa, periodo, tipo="completo", incluir_exames=False) -> bytes:
    from weasyprint import HTML

    html = html_relatorio_fc(loja, pessoa, periodo, tipo, incluir_exames)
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
