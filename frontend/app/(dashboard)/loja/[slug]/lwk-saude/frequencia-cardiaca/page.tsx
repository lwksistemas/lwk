"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { FileDown, FileSpreadsheet } from "lucide-react";
import {
  Bar,
  BarChart,
  Brush,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { DiagnosticoTecnicoPainel, type FiltroTecnico } from "@/components/lwk-saude/DiagnosticoTecnicoPainel";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { FiltroPeriodoFc } from "@/components/lwk-saude/pessoa/FiltroPeriodoFc";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { BotaoPrimario, Cartao, COR_SAUDE, Titulo } from "@/components/lwk-saude/SaudeShell";
import { TabelaResponsiva, type Coluna } from "@/components/lwk-saude/TabelaResponsiva";
import {
  mensagemErro,
  SaudeAPI,
  type DiagnosticoFc,
  type EpisodioFc,
  type ExameFc,
  type HistoricoFc,
  type PeriodoFc,
  type RelatorioFcHistorico,
  type AtividadeAutomaticaFc,
  type SintomaFc,
  type UsoRelogioFc,
  type VisaoFrequencia,
} from "@/lib/lwk-saude-api";

const ABAS = [
  ["geral", "Visão geral"],
  ["historico", "Histórico"],
  ["episodios", "Episódios"],
  ["sintomas", "Sintomas"],
  ["exames", "Exames"],
  ["diagnostico", "Diagnóstico técnico"],
  ["relatorios", "Relatórios"],
] as const;

const ATIVIDADES = [
  ["nao_informada", "Não informada"],
  ["repouso", "Em repouso"],
  ["sentado", "Sentado"],
  ["deitado", "Deitado"],
  ["caminhando", "Caminhando"],
  ["trabalhando", "Trabalhando"],
  ["dirigindo", "Dirigindo"],
  ["exercicio", "Praticando exercício"],
  ["dormindo", "Dormindo"],
  ["outra", "Outras atividades"],
] as const;

const SINTOMAS = [
  ["palpitacoes", "Palpitações"],
  ["tontura", "Tontura"],
  ["falta_de_ar", "Falta de ar"],
  ["dor_peito", "Dor no peito"],
  ["cansaco", "Cansaço"],
  ["sem_sintomas", "Sem sintomas"],
  ["outros", "Outros sintomas"],
] as const;

const EXAMES = [
  ["ecg_samsung", "Eletrocardiograma do Samsung Health Monitor"],
  ["ecg_clinica", "Eletrocardiograma realizado em clínica"],
  ["holter", "Holter"],
  ["outro_cardio", "Outros exames cardiológicos"],
  ["relatorio_medico", "Relatórios médicos"],
] as const;

function duracao(s: number, tipo?: string) {
  if (s <= 0) return "Medição isolada — duração desconhecida";
  if (s < 60) return `${s} s`;
  const min = s / 60;
  if (min < 120) return `${min.toFixed(1).replace(".", ",").replace(",0", "")} min`;
  return `${(min / 60).toFixed(1).replace(".", ",").replace(",0", "")} h`;
}

function textoSintomas(e: { sintomas_texto?: string; sintomas: { sintomas: string[]; sintomas_nomes: string[] }[] }) {
  if (e.sintomas_texto) return e.sintomas_texto;
  if (!e.sintomas.length) return "Não informado";
  if (e.sintomas.every((s) => s.sintomas.length === 1 && s.sintomas[0] === "sem_sintomas")) return "Sem sintomas declarados";
  return e.sintomas.map((s) => s.sintomas_nomes.join(", ")).join("; ");
}

function bpm(v: number | null | undefined) {
  return v == null ? "—" : `${Math.round(v)} bpm`;
}

export default function FrequenciaCardiacaPage() {
  const { pessoas, escolhida, escolher } = usePessoas();
  const [periodo, setPeriodo] = useState<PeriodoFc>({ recorte: "hoje" });
  const [aba, setAba] = useState<(typeof ABAS)[number][0]>("geral");
  const [agrupamento, setAgrupamento] = useState(5);
  const [visao, setVisao] = useState<VisaoFrequencia | null>(null);
  const [historico, setHistorico] = useState<HistoricoFc[] | null>(null);
  const [totalHist, setTotalHist] = useState(0);
  const [pagina, setPagina] = useState(1);
  const [busca, setBusca] = useState("");
  const [situacao, setSituacao] = useState("");
  const [fonte, setFonte] = useState("");
  const [ordem, setOrdem] = useState("-momento");
  const [episodios, setEpisodios] = useState<EpisodioFc[] | null>(null);
  const [criterios, setCriterios] = useState<string[]>([]);
  const [sintomas, setSintomas] = useState<SintomaFc[] | null>(null);
  const [atividadesAuto, setAtividadesAuto] = useState<AtividadeAutomaticaFc[]>([]);
  const [exames, setExames] = useState<ExameFc[] | null>(null);
  const [diag, setDiag] = useState<DiagnosticoFc | null>(null);
  const [relatorios, setRelatorios] = useState<RelatorioFcHistorico[] | null>(null);
  const [erro, setErro] = useState("");
  const [baixando, setBaixando] = useState("");
  const [graficoAmplo, setGraficoAmplo] = useState(false);
  const [episodioFoco, setEpisodioFoco] = useState<EpisodioFc | null>(null);
  const [uso, setUso] = useState<UsoRelogioFc | null>(null);
  const [criteriosAbertos, setCriteriosAbertos] = useState(false);
  const [episodioAberto, setEpisodioAberto] = useState<string | null>(null);
  const [usoMedico, setUsoMedico] = useState(true);
  const [diagAtualizadoEm, setDiagAtualizadoEm] = useState<string | null>(null);
  const [filtroTecnico, setFiltroTecnico] = useState<FiltroTecnico>({ grupo: "todos", periodo: "hoje", desde: "", ate: "", pagina: 1 });

  const carregar = useCallback(() => {
    if (!escolhida) return;
    setErro("");
    SaudeAPI.frequencia(escolhida, periodo, agrupamento, usoMedico).then(setVisao).catch((e) => setErro(mensagemErro(e)));
    if (aba === "historico") {
      SaudeAPI.frequenciaHistorico(escolhida, periodo, { page: pagina, q: busca, situacao, fonte, ordem }, usoMedico)
        .then((p) => {
          setHistorico(p.results);
          setTotalHist(p.count);
        })
        .catch((e) => setErro(mensagemErro(e)));
    }
    if (aba === "episodios") {
      SaudeAPI.frequenciaEpisodios(escolhida, periodo, usoMedico).then((d) => {
        setEpisodios(d.episodios);
        setCriterios(d.criterios);
      }).catch((e) => setErro(mensagemErro(e)));
    }
    if (aba === "sintomas") SaudeAPI.frequenciaSintomas(escolhida, periodo).then((d) => { setSintomas(d.declarados); setAtividadesAuto(d.automaticos); }).catch((e) => setErro(mensagemErro(e)));
    if (aba === "exames") SaudeAPI.frequenciaExames(escolhida).then(setExames).catch((e) => setErro(mensagemErro(e)));
    if (aba === "diagnostico") SaudeAPI.frequenciaDiagnostico(escolhida, periodo, filtroTecnico).then((d) => { setDiag(d); setDiagAtualizadoEm(new Date().toISOString()); }).catch((e) => setErro(mensagemErro(e)));
    if (aba === "relatorios") SaudeAPI.frequenciaRelatorios(escolhida).then(setRelatorios).catch((e) => setErro(mensagemErro(e)));
    SaudeAPI.usoRelogioFc(escolhida).then(setUso).catch(() => undefined);
  }, [escolhida, periodo, agrupamento, aba, pagina, busca, situacao, fonte, ordem, usoMedico, filtroTecnico]);

  useEffect(() => {
    carregar();
  }, [carregar]);

  useEffect(() => {
    if (aba !== "diagnostico" || !escolhida) return;
    const atualizar = () => {
      if (document.visibilityState !== "visible") return;
      const y = window.scrollY;
      SaudeAPI.frequenciaDiagnostico(escolhida, periodo, filtroTecnico).then((d) => {
        setDiag(d);
        setDiagAtualizadoEm(new Date().toISOString());
        window.requestAnimationFrame(() => window.scrollTo(0, y));
      }).catch(() => undefined);
    };
    const id = window.setInterval(atualizar, 45000);
    const aoVisivel = () => { if (document.visibilityState === "visible") atualizar(); };
    document.addEventListener("visibilitychange", aoVisivel);
    return () => {
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", aoVisivel);
    };
  }, [aba, escolhida, periodo, filtroTecnico]);

  const serie = useMemo(() => {
    const limites = visao?.limites;
    return (visao?.serie ?? [])
      .filter((p) => {
        if (!episodioFoco) return true;
        const t = new Date(p.em).getTime();
        return t >= new Date(episodioFoco.inicio).getTime() - 5 * 60_000 && t <= new Date(episodioFoco.ultima_alterada).getTime() + 10 * 60_000;
      })
      .map((p) => {
        const acima = limites && p.max != null && p.max > limites.maxima;
        const abaixo = limites && p.min != null && p.min < limites.minima;
        return {
          t: new Date(p.em).getTime(),
          valor: p.valor,
          min: p.min,
          max: p.max,
          captura_em: p.captura_em ?? null,
          capturas: p.capturas ?? [],
          recuperada: p.recuperada === true,
          consolidado: p.consolidado !== false,
          mediaDentro: p.valor != null && !acima && !abaixo ? p.valor : null,
          mediaAcima: p.valor != null && acima ? p.valor : null,
          mediaAbaixo: p.valor != null && abaixo && !acima ? p.valor : null,
        };
      });
  }, [visao, episodioFoco]);

  async function baixarPdf(tipo: string, examesPdf = false) {
    if (!escolhida) return;
    setBaixando(tipo);
    try {
      await SaudeAPI.baixarPdfFc(escolhida, periodo, tipo, examesPdf, usoMedico);
      if (aba === "relatorios") setRelatorios(await SaudeAPI.frequenciaRelatorios(escolhida));
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível gerar o PDF."));
    } finally {
      setBaixando("");
    }
  }

  const colunasHist: Coluna<HistoricoFc>[] = [
    { titulo: "Data e horário", celular: "titulo", render: (m) => quando(m.em) },
    { titulo: "bpm", render: (m) => <b className={m.fora_do_limite ? "text-red-700" : ""}>{Math.round(m.bpm)}</b> },
    { titulo: "Mín / máx", render: (m) => (m.bpm_min == null && m.bpm_max == null ? "—" : `${m.bpm_min == null ? "—" : Math.round(m.bpm_min)} / ${m.bpm_max == null ? "—" : Math.round(m.bpm_max)}`), celular: "oculta" },
    { titulo: "Situação", render: (m) => m.situacao },
    { titulo: "Origem", render: (m) => m.origem },
    { titulo: "Dispositivo", render: (m) => m.dispositivo },
    { titulo: "Qualidade", render: (m) => m.qualidade, celular: "oculta" },
    { titulo: "Atividade", render: (m) => m.atividade, celular: "oculta" },
    { titulo: "Recebida", render: (m) => quando(m.recebido_em), celular: "oculta" },
    { titulo: "Atraso", render: (m) => (m.atraso_min == null ? "—" : `${m.atraso_min} min`) },
  ];

  return (
    <>
      <Titulo
        titulo="Monitoramento da frequência cardíaca"
        subtitulo="Acompanhamento informativo. Não é laudo, eletrocardiograma nem diagnóstico."
        acao={pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
      />
      <div className="mb-4"><FiltroPeriodoFc valor={periodo} aoMudar={(p) => { setPeriodo(p); setPagina(1); }} /></div>
      {visao ? <p className="mb-3 text-sm text-gray-600">{visao.periodo.rotulo} · limites {visao.limites.minima}–{visao.limites.maxima} bpm · referência {quando(visao.periodo.ate_iso)}</p> : null}
      <label className="mb-3 flex items-center gap-2 text-sm text-gray-700">
        <input type="checkbox" checked={usoMedico} onChange={(e) => setUsoMedico(e.target.checked)} />
        Usar os mesmos registros dos relatórios médicos (uso exclusivo e períodos excluídos)
      </label>
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      <div className="mb-4 flex flex-wrap gap-1">
        {ABAS.map(([id, nome]) => (
          <button key={id} type="button" onClick={() => setAba(id)} className={`rounded-lg px-3 py-2 text-sm ${aba === id ? "font-semibold text-white" : "bg-white text-gray-700 ring-1 ring-[#E2E8EC]"}`} style={aba === id ? { background: COR_SAUDE } : undefined}>
            {nome}
          </button>
        ))}
      </div>

      {aba === "geral" && visao ? (
        <div className="space-y-4">
          {visao.ultima?.desatualizada ? (
            <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
              Última medição desatualizada: {Math.round(visao.ultima.bpm)} bpm em {quando(visao.ultima.em)}. Esse valor não descreve a situação cardíaca atual.
            </p>
          ) : null}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Cartao className="p-4"><p className="text-xs text-gray-500">Última frequência</p><p className="mt-1 text-2xl font-bold">{visao.ultima ? bpm(visao.ultima.bpm) : "—"}</p><p className="text-xs text-gray-500">{visao.ultima ? quando(visao.ultima.em) : "Sem dados"}</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">Mínima real / máxima real</p><p className="mt-1 text-lg font-bold">{bpm(visao.indicadores.minimo)} · {bpm(visao.indicadores.maximo)}</p><p className="text-xs text-gray-500">Média {bpm(visao.indicadores.media)} · mediana {bpm(visao.indicadores.mediana)}</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">Registros originais</p><p className="mt-1 text-2xl font-bold">{(visao.indicadores.registros_originais ?? visao.indicadores.medicoes_validas).toLocaleString("pt-BR")}</p><p className="text-xs text-gray-500">{visao.indicadores.minutos_com_medicao.toLocaleString("pt-BR")} minutos com medição</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">Minutos fora dos limites</p><p className="mt-1 text-2xl font-bold text-red-700">{visao.indicadores.fora_limite} · {String(visao.indicadores.percentual_fora).replace(".", ",")}%</p><p className="text-xs text-gray-500">{visao.indicadores.acima_limite} acima · {visao.indicadores.abaixo_limite} abaixo · dos minutos medidos</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">Cobertura do período</p><p className="mt-1 text-2xl font-bold">{String(visao.indicadores.cobertura_percentual ?? 0).replace(".", ",")}%</p><p className="text-xs text-gray-500">{visao.indicadores.minutos_com_medicao} minutos com medição · {visao.indicadores.minutos_sem_medicao ?? "—"} sem medição · {visao.indicadores.minutos_periodo ?? "—"} no período</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">Lacunas relevantes</p><p className="mt-1 text-2xl font-bold">{visao.indicadores.lacunas_quantidade ?? visao.lacunas.length}</p><p className="text-xs text-gray-500">{String(visao.indicadores.lacunas_minutos ?? 0).replace(".", ",")} min · maior {String(visao.indicadores.maior_lacuna_min ?? 0).replace(".", ",")} min</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">FC no sono / exercício</p><p className="mt-1 text-xl font-bold">{visao.indicadores.fc_sono ? bpm(visao.indicadores.fc_sono.media) : "—"} · {visao.indicadores.fc_exercicio ? bpm(visao.indicadores.fc_exercicio.media) : "—"}</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">Episódios / maior duração estimada</p><p className="mt-1 text-xl font-bold">{visao.indicadores.episodios} · {duracao(visao.indicadores.maior_duracao_s)}</p></Cartao>
          </div>
          <p className="text-xs text-gray-500">{visao.indicadores.percentual_fora_nota}</p>
          <p className="text-xs text-gray-500">{visao.indicadores.cobertura_nota || "Minutos sem medição incluem intervalos menores que 10 minutos. Lacuna relevante: 10 minutos ou mais sem frequência cardíaca. Tempo sem medição não significa que o relógio estava fora do pulso."}</p>
          <Cartao>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold">Evolução</h2>
              <div className="flex flex-wrap gap-1 text-sm">
                {[1, 5, 15, 60].map((n) => (
                  <button key={n} type="button" onClick={() => setAgrupamento(n)} className={`rounded-lg px-2 py-1 ${agrupamento === n ? "bg-[#CCFBF1] font-semibold text-[#0F766E]" : "bg-gray-50"}`}>{n} min</button>
                ))}
                <button type="button" className="rounded-lg bg-gray-50 px-2 py-1" onClick={() => setGraficoAmplo(true)}>Ampliar</button>
                {episodioFoco ? <button type="button" className="rounded-lg bg-gray-50 px-2 py-1" onClick={() => setEpisodioFoco(null)}>Ver período todo</button> : null}
              </div>
            </div>
            {episodioFoco ? <p className="mb-2 text-sm text-gray-600">Medições do episódio iniciado em {quando(episodioFoco.inicio)}.</p> : null}
            <GraficoFc serie={serie} limites={visao.limites} alto={graficoAmplo ? "h-[28rem]" : "h-72"} desde={visao.periodo.desde_iso} ate={visao.periodo.ate_iso} />
            <p className="mt-2 text-xs text-gray-500">Verde: dentro dos limites. Vermelho: acima. Azul: abaixo. Cinza: mínima e máxima. Agrupamento preserva os extremos. Períodos sem dados não são ligados. Limites: {visao.limites.minima}–{visao.limites.maxima} bpm. Qualidade: {visao.qualidade}.</p>
            {visao.serie_nota ? <p className="mt-1 text-xs text-gray-500">{visao.serie_nota}</p> : null}
          </Cartao>
          <Cartao>
            <h2 className="font-semibold">Origens</h2>
            <p className="mt-1 text-xs text-gray-500">As origens gravadas continuam separadas. A série e os indicadores usam um valor por minuto.</p>
            <div className="mt-2 grid gap-3 md:grid-cols-2">
              <div>
                <p className="text-xs font-semibold text-gray-500">Gravadas</p>
                {visao.origens.length ? visao.origens.map((o) => <p key={o.nome} className="text-sm">{o.nome}: {o.registros.toLocaleString("pt-BR")}</p>) : <p className="text-sm text-gray-500">Nenhuma medição no período.</p>}
              </div>
              <div>
                <p className="text-xs font-semibold text-gray-500">Na série</p>
                {(visao.origens_serie ?? []).length ? (visao.origens_serie ?? []).map((o) => <p key={o.nome} className="text-sm">{o.nome}: {o.registros.toLocaleString("pt-BR")}</p>) : <p className="text-sm text-gray-500">Nenhum minuto na série.</p>}
              </div>
            </div>
          </Cartao>
          <Cartao>
            <h2 className="font-semibold">Distribuição por faixa</h2>
            <div className="mt-3 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={visao.faixas}>
                  <CartesianGrid stroke="#E2E8EC" strokeDasharray="3 3" />
                  <XAxis dataKey="nome" tick={{ fontSize: 10 }} interval={0} angle={-20} textAnchor="end" height={70} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="quantidade" fill="#0F766E" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <p className="mt-2 text-xs text-gray-500">{visao.faixas_nota} {visao.tempo_em_faixa.motivo}</p>
          </Cartao>
          <Cartao>
            <h2 className="font-semibold">Períodos sem medições</h2>
            {visao.lacunas.length ? visao.lacunas.map((l) => <p key={l.desde} className="text-sm">{quando(l.desde)} a {quando(l.ate)} · {l.minutos} min</p>) : <p className="text-sm text-gray-500">Nenhuma lacuna de 10 minutos ou mais no período.</p>}
          </Cartao>
          {escolhida ? <CartaoUsoRelogio pessoaId={escolhida} uso={uso} aoSalvar={carregar} /> : null}
        </div>
      ) : null}

      {aba === "historico" ? (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <input value={busca} onChange={(e) => { setBusca(e.target.value); setPagina(1); }} placeholder="Pesquisar origem ou dispositivo" className="min-h-[40px] rounded-xl border px-3 text-sm" />
            <select value={situacao} onChange={(e) => { setSituacao(e.target.value); setPagina(1); }} className="rounded-xl border px-3 text-sm">
              <option value="">Todas as situações</option>
              <option value="dentro">Dentro dos limites</option>
              <option value="fora">Fora dos limites</option>
              <option value="acima">Acima</option>
              <option value="abaixo">Abaixo</option>
            </select>
            <select value={fonte} onChange={(e) => { setFonte(e.target.value); setPagina(1); }} className="rounded-xl border px-3 text-sm">
              <option value="">Todas as origens</option>
              <option value="relogio">Relógio</option>
              <option value="health_connect">Health Connect</option>
            </select>
            <select value={ordem} onChange={(e) => setOrdem(e.target.value)} className="rounded-xl border px-3 text-sm">
              <option value="-momento">Mais recentes</option>
              <option value="momento">Mais antigas</option>
              <option value="-valor">Maior bpm</option>
              <option value="valor">Menor bpm</option>
            </select>
            <button type="button" className="rounded-xl border px-3 text-sm" onClick={() => escolhida && SaudeAPI.baixarCsvFc(escolhida, periodo, usoMedico)}><FileSpreadsheet size={14} className="mr-1 inline" /> CSV</button>
          </div>
          <TabelaResponsiva colunas={colunasHist} itens={historico} chave={(m) => m.id} vazio="Nenhuma medição neste período e filtro." destaque={(m) => m.fora_do_limite} />
          <div className="flex items-center gap-2 text-sm">
            <button type="button" disabled={pagina <= 1} onClick={() => setPagina((p) => p - 1)} className="rounded-lg border px-3 py-1">Anterior</button>
            <span>Página {pagina} · {totalHist} medições</span>
            <button type="button" disabled={historico != null && pagina * 50 >= totalHist} onClick={() => setPagina((p) => p + 1)} className="rounded-lg border px-3 py-1">Próxima</button>
          </div>
        </div>
      ) : null}

      {aba === "episodios" ? (
        <div className="space-y-3">
          <Cartao>
            <button type="button" className="font-semibold" onClick={() => setCriteriosAbertos((v) => !v)}>
              Critérios técnicos de agrupamento {criteriosAbertos ? "▾" : "▸"}
            </button>
            {criteriosAbertos ? <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-gray-700">{criterios.map((c) => <li key={c}>{c}</li>)}</ul> : null}
          </Cartao>
          <div className="space-y-3 md:hidden">
            {(episodios ?? []).map((e) => (
              <Cartao key={e.chave} className={e.repouso_declarado ? "bg-amber-50" : ""}>
                <p className="font-semibold">{e.tipo_nome || (e.tipo === "sustentada" ? "Alteração sustentada" : "Episódio isolado")} · {quando(e.inicio)}</p>
                <p className="text-sm">Última alterada: {quando(e.ultima_alterada)}</p>
                <p className="text-sm">Duração: {e.duracao_texto || duracao(e.duracao_s, e.tipo)}</p>
                <p className="text-sm">Mín / méd / máx: {Math.round(e.minimo)} / {e.media} / {Math.round(e.maximo)}</p>
                <p className="text-sm">Sintomas: {textoSintomas(e)}</p>
                <p className="text-sm">Recuperação: {e.situacao === "recuperado" ? `Retorno aos limites · ${quando(e.recuperacao_em)}` : e.situacao_nome || "não comprovada"}</p>
                <button type="button" className="mt-2 text-sm font-semibold text-[#0F766E]" onClick={() => setEpisodioAberto(episodioAberto === e.chave ? null : e.chave)}>Ver detalhes</button>
              </Cartao>
            ))}
            {episodios && episodios.length === 0 ? <p className="text-sm text-gray-500">Nenhum episódio neste período.</p> : null}
          </div>
          <Cartao className="hidden overflow-x-auto md:block">
            <table className="min-w-full text-left text-sm">
              <thead>
                <tr className="text-xs text-gray-500">
                  <th className="p-2">Data</th>
                  <th className="p-2">Início</th>
                  <th className="p-2">Última alterada</th>
                  <th className="p-2">Tipo</th>
                  <th className="p-2">Duração estimada</th>
                  <th className="p-2">Mín / méd / máx</th>
                  <th className="p-2">Medições</th>
                  <th className="p-2">Atividade</th>
                  <th className="p-2">Sintomas</th>
                  <th className="p-2">Recuperação</th>
                  <th className="p-2">Detalhes</th>
                </tr>
              </thead>
              <tbody>
                {(episodios ?? []).map((e) => (
                  <tr key={e.chave} className={e.repouso_declarado ? "bg-amber-50" : "border-t"}>
                    <td className="p-2">{new Date(e.inicio).toLocaleDateString("pt-BR")}</td>
                    <td className="p-2">{new Date(e.inicio).toLocaleTimeString("pt-BR")}</td>
                    <td className="p-2">{quando(e.ultima_alterada)}</td>
                    <td className="p-2">{e.tipo_nome || (e.tipo === "sustentada" ? "Sustentada" : "Isolado")}</td>
                    <td className="p-2">{e.duracao_texto || duracao(e.duracao_s, e.tipo)}</td>
                    <td className="p-2">{Math.round(e.minimo)} / {e.media} / {Math.round(e.maximo)}</td>
                    <td className="p-2">{e.quantidade}</td>
                    <td className="p-2">{e.atividade_declarada ? `${e.atividade_declarada} (declarada)` : e.atividade_automatica || e.atividade}</td>
                    <td className="p-2">{textoSintomas(e)}</td>
                    <td className="p-2">{e.situacao === "recuperado" ? `Retorno aos limites · ${quando(e.recuperacao_em)} · ${e.recuperacao_bpm} bpm` : e.situacao_nome || (e.situacao === "interrompido_sem_dados" ? "Interrompido por falta de dados" : "não comprovada")}</td>
                    <td className="p-2"><button type="button" className="font-semibold text-[#0F766E]" onClick={() => setEpisodioAberto(episodioAberto === e.chave ? null : e.chave)}>Ver</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {episodios && episodios.length === 0 ? <p className="p-2 text-sm text-gray-500">Nenhum episódio neste período.</p> : null}
          </Cartao>
          {(episodios ?? []).filter((e) => e.chave === episodioAberto).map((e) => (
            <Cartao key={`d-${e.chave}`} className="space-y-2">
              <p className="font-semibold">{e.tipo_nome || (e.tipo === "sustentada" ? "Alteração sustentada" : "Episódio isolado")} · {e.lado === "alta" ? "acima do limite" : "abaixo do limite"}</p>
              <p className="text-sm text-gray-600">{e.duracao_nota || "A duração estimada não confirma alteração contínua."}</p>
              <p className="text-sm">Atividade automática: {e.atividade_automatica || e.atividade}.</p>
              <p className="text-sm">Atividade declarada: {e.atividade_declarada || "ainda não informada"}.</p>
              <p className="text-sm">Alertas: {e.alertas.length ? e.alertas.map((a) => `${a.tipo} ${a.valor}`).join(", ") : "nenhum neste episódio"}.</p>
              <p className="text-sm">Qualidade: {e.qualidade}.</p>
              {escolhida ? <DeclararAtividade pessoaId={escolhida} episodio={e} aoSalvar={carregar} /> : null}
              <button type="button" className="text-sm font-semibold text-[#0F766E]" onClick={() => { setEpisodioFoco(e); setAba("geral"); }}>Ver medições deste intervalo no gráfico</button>
            </Cartao>
          ))}
        </div>
      ) : null}

      {aba === "sintomas" && escolhida ? <AbaSintomas pessoaId={escolhida} itens={sintomas} automaticos={atividadesAuto} aoSalvar={carregar} /> : null}
      {aba === "exames" && escolhida ? <AbaExames pessoaId={escolhida} itens={exames} aoSalvar={carregar} /> : null}
      {aba === "diagnostico" && diag && escolhida ? <AbaDiagnostico pessoaId={escolhida} dados={diag} aoSalvar={carregar} atualizadoEm={diagAtualizadoEm} filtro={filtroTecnico} aoFiltrar={setFiltroTecnico} /> : null}

      {aba === "relatorios" ? (
        <div className="space-y-3">
          <Cartao className="space-y-3">
            <h2 className="font-semibold">Relatório para o médico</h2>
            <p className="text-sm text-gray-600">O relatório completo organiza os dados do período para avaliação profissional. Ele não informa se você está doente e não substitui a consulta.</p>
            <BotaoPrimario onClick={() => baixarPdf("completo", true)} disabled={!escolhida || Boolean(baixando)}>
              <FileDown size={16} /> {baixando === "completo" ? "Gerando PDF…" : "Baixar relatório completo para o médico"}
            </BotaoPrimario>
          </Cartao>
          <div className="grid gap-3 md:grid-cols-2">
            {[
              ["resumido", "Relatório resumido da frequência cardíaca"],
              ["completo", "Relatório completo para avaliação médica"],
              ["episodios", "Relatório de episódios de frequência alterada"],
              ["historico", "Histórico detalhado das medições"],
            ].map(([tipo, nome]) => (
              <Cartao key={tipo}>
                <p className="font-semibold">{nome}</p>
                <button type="button" className="mt-2 text-sm font-semibold text-[#0F766E]" onClick={() => baixarPdf(tipo, tipo === "completo")}>{baixando === tipo ? "Gerando…" : "Gerar PDF"}</button>
              </Cartao>
            ))}
          </div>
          <button type="button" className="rounded-xl border px-3 py-2 text-sm" onClick={() => escolhida && SaudeAPI.baixarCsvFc(escolhida, periodo, usoMedico)}>Exportar CSV das medições</button>
          {escolhida ? <CartaoUsoRelogio pessoaId={escolhida} uso={uso} aoSalvar={carregar} /> : null}
          <Cartao>
            <h2 className="font-semibold">Histórico de PDFs gerados</h2>
            {(relatorios ?? []).map((r) => (
              <p key={r.id} className="flex flex-wrap items-center gap-2 text-sm">
                <span>{r.tipo} · versão {r.versao} · {quando(r.gerado_em)} {r.tem_arquivo ? "" : "· original não guardado"}</span>
                {r.tem_arquivo ? (
                  <button type="button" className="font-semibold text-[#0F766E]" onClick={() => SaudeAPI.baixarRelatorioFcGuardado(r.id, r.versao)}>Baixar original</button>
                ) : null}
              </p>
            ))}
            {relatorios && relatorios.length === 0 ? <p className="text-sm text-gray-500">Nenhum PDF gerado ainda.</p> : null}
          </Cartao>
        </div>
      ) : null}
      {graficoAmplo && visao ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="max-h-[90vh] w-full max-w-5xl overflow-auto rounded-2xl bg-white p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-semibold">Gráfico ampliado</h2>
              <button type="button" className="text-sm font-semibold" onClick={() => setGraficoAmplo(false)}>Fechar</button>
            </div>
            <GraficoFc serie={serie} limites={visao.limites} alto="h-[32rem]" desde={visao.periodo.desde_iso} ate={visao.periodo.ate_iso} />
          </div>
        </div>
      ) : null}
    </>
  );
}

function horarioCaptura(iso: string | null | undefined) {
  if (!iso) return "horário original não informado";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "horário original não informado";
  return d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function GraficoFc({ serie, limites, alto, desde, ate }: { serie: { t: number; valor: number | null; min: number | null; max: number | null; captura_em?: string | null; capturas?: string[]; recuperada?: boolean; consolidado?: boolean; mediaDentro: number | null; mediaAcima: number | null; mediaAbaixo: number | null }[]; limites: { minima: number; maxima: number }; alto: string; desde?: string; ate?: string }) {
  const dominio: [number, number] | ["dataMin", "dataMax"] = desde && ate ? [new Date(desde).getTime(), new Date(ate).getTime()] : ["dataMin", "dataMax"];
  return (
    <div className={alto}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={serie}>
          <CartesianGrid stroke="#E2E8EC" strokeDasharray="3 3" />
          <XAxis dataKey="t" type="number" scale="time" domain={dominio} tickFormatter={(v) => new Date(v).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })} tick={{ fontSize: 11 }} />
          <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11 }} unit=" bpm" />
          <Tooltip
            labelFormatter={(_, itens) => {
              const ponto = itens?.[0]?.payload as { captura_em?: string | null; capturas?: string[]; recuperada?: boolean; consolidado?: boolean } | undefined;
              if (ponto?.recuperada && ponto.captura_em) return `Captura original ${horarioCaptura(ponto.captura_em)} · medição histórica recuperada`;
              if (ponto?.captura_em) return `Captura original ${horarioCaptura(ponto.captura_em)}`;
              if (ponto?.capturas?.length) return `Minuto consolidado · capturas ${ponto.capturas.map(horarioCaptura).join("; ")}`;
              return "Horário original da captura não informado neste ponto";
            }}
          />
          <Legend />
          <ReferenceLine y={limites.maxima} stroke="#B91C1C" strokeDasharray="4 4" />
          <ReferenceLine y={limites.minima} stroke="#2563EB" strokeDasharray="4 4" />
          <Line type="monotone" dataKey="min" name="Mínima" stroke="#94A3B8" strokeWidth={1.5} dot={{ r: 2 }} connectNulls={false} isAnimationActive={false} />
          <Line type="monotone" dataKey="max" name="Máxima" stroke="#6B7280" strokeWidth={1.5} dot={{ r: 2 }} connectNulls={false} isAnimationActive={false} />
          <Line type="monotone" dataKey="mediaDentro" name="Média dentro dos limites" stroke="#15803D" strokeWidth={2} dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />
          <Line type="monotone" dataKey="mediaAcima" name="Média acima do limite" stroke="#DC2626" strokeWidth={2} dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />
          <Line type="monotone" dataKey="mediaAbaixo" name="Média abaixo do limite" stroke="#2563EB" strokeWidth={2} dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />
          <Brush dataKey="t" height={24} travellerWidth={8} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

function DeclararAtividade({ pessoaId, episodio, aoSalvar }: { pessoaId: number; episodio: EpisodioFc; aoSalvar: () => void }) {
  const [atividade, setAtividade] = useState(episodio.atividade_declarada_chave || "nao_informada");
  const [erro, setErro] = useState("");
  return (
    <div className="flex flex-wrap items-center gap-2">
      <select value={atividade} onChange={(e) => setAtividade(e.target.value)} className="rounded-xl border px-3 py-2 text-sm">
        {ATIVIDADES.map(([v, n]) => <option key={v} value={v}>{n}</option>)}
      </select>
      <BotaoPrimario onClick={async () => {
        try {
          await SaudeAPI.declararAtividadeFc(pessoaId, { episodio_chave: episodio.chave, atividade, momento: episodio.inicio });
          aoSalvar();
        } catch (e) {
          setErro(mensagemErro(e));
        }
      }}>Registrar atividade</BotaoPrimario>
      {erro ? <p className="text-sm text-red-700">{erro}</p> : null}
    </div>
  );
}

function CartaoUsoRelogio({ pessoaId, uso, aoSalvar }: { pessoaId: number; uso: UsoRelogioFc | null; aoSalvar: () => void }) {
  const [desde, setDesde] = useState("");
  const [inicio, setInicio] = useState("");
  const [fim, setFim] = useState("");
  const [motivo, setMotivo] = useState("outra_pessoa");
  const [erro, setErro] = useState("");
  return (
    <Cartao className="space-y-3">
      <h2 className="font-semibold">Uso exclusivo do relógio</h2>
      <p className="text-sm text-gray-500">{uso?.nota || "Os períodos excluídos saem só dos relatórios médicos. As medições originais permanecem gravadas."}</p>
      <p className="text-sm">Uso exclusivo a partir de: {uso?.uso_exclusivo_desde ? quando(uso.uso_exclusivo_desde) : "não informado"}</p>
      <div className="flex flex-wrap gap-2">
        <input type="datetime-local" value={desde} onChange={(e) => setDesde(e.target.value)} className="rounded-xl border px-3 py-2 text-sm" />
        <BotaoPrimario onClick={async () => {
          try {
            await SaudeAPI.salvarUsoExclusivoFc(pessoaId, desde ? new Date(desde).toISOString() : null);
            aoSalvar();
          } catch (e) {
            setErro(mensagemErro(e));
          }
        }}>{uso?.uso_exclusivo_desde ? "Corrigir início do uso exclusivo" : "Salvar início do uso exclusivo"}</BotaoPrimario>
      </div>
      <div className="flex flex-wrap gap-2">
        <input type="datetime-local" value={inicio} onChange={(e) => setInicio(e.target.value)} className="rounded-xl border px-3 py-2 text-sm" />
        <input type="datetime-local" value={fim} onChange={(e) => setFim(e.target.value)} className="rounded-xl border px-3 py-2 text-sm" />
        <select value={motivo} onChange={(e) => setMotivo(e.target.value)} className="rounded-xl border px-3 py-2 text-sm">
          <option value="outra_pessoa">Outra pessoa utilizou o dispositivo</option>
          <option value="nao_identificado">Usuário não identificado</option>
        </select>
        <BotaoPrimario onClick={async () => {
          try {
            await SaudeAPI.excluirPeriodoFc(pessoaId, { inicio: new Date(inicio).toISOString(), fim: new Date(fim).toISOString(), motivo });
            aoSalvar();
          } catch (e) {
            setErro(mensagemErro(e));
          }
        }}>Excluir período dos relatórios</BotaoPrimario>
      </div>
      <h3 className="text-sm font-semibold">Histórico dos períodos excluídos</h3>
      {(uso?.periodos_excluidos ?? []).length ? (uso?.periodos_excluidos ?? []).map((p) => (
        <p key={p.id} className="flex flex-wrap items-center gap-2 text-sm">
          <span>{quando(p.inicio)} a {quando(p.fim)} · {p.motivo_nome} · {p.usuario || "responsável não informado"}{p.ativo === false ? ` · desfeito${p.desfeito_em ? ` em ${quando(p.desfeito_em)}` : ""}` : ""}</span>
          {p.ativo !== false ? <button type="button" className="font-semibold text-[#0F766E]" onClick={async () => { await SaudeAPI.removerPeriodoExcluidoFc(p.id); aoSalvar(); }}>Desfazer exclusão</button> : null}
        </p>
      )) : <p className="text-sm text-gray-500">Nenhum período excluído registrado.</p>}
      {erro ? <p className="text-sm text-red-700">{erro}</p> : null}
    </Cartao>
  );
}

function AbaSintomas({ pessoaId, itens, automaticos, aoSalvar }: { pessoaId: number; itens: SintomaFc[] | null; automaticos: AtividadeAutomaticaFc[]; aoSalvar: () => void }) {
  const [atividade, setAtividade] = useState("nao_informada");
  const [marcados, setMarcados] = useState<string[]>([]);
  const [obs, setObs] = useState("");
  const [momento, setMomento] = useState("");
  const [duracaoMin, setDuracaoMin] = useState("");
  const [episodio, setEpisodio] = useState("");
  const [editando, setEditando] = useState<number | null>(null);
  const [erro, setErro] = useState("");
  function marcar(v: string) {
    setMarcados((atuais) => {
      if (v === "sem_sintomas") return atuais.includes(v) ? [] : ["sem_sintomas"];
      const sem = atuais.filter((x) => x !== "sem_sintomas");
      return sem.includes(v) ? sem.filter((x) => x !== v) : [...sem, v];
    });
  }
  return (
    <div className="space-y-4">
      <Cartao className="space-y-4">
        <h2 className="font-semibold">Registrar sintoma declarado</h2>
        <p className="text-sm text-gray-500">Informação declarada pelo usuário. A atividade identificada automaticamente pelo relógio aparece abaixo, separada destes registros.</p>
        <label className="block text-sm">Data e horário<input type="datetime-local" value={momento} onChange={(e) => setMomento(e.target.value)} className="mt-1 w-full rounded-xl border px-3 py-2 text-sm" /></label>
        <label className="block text-sm">Atividade realizada
          <select value={atividade} onChange={(e) => setAtividade(e.target.value)} className="mt-1 w-full rounded-xl border px-3 py-2 text-sm">
            <option value="nao_informada">Selecione a atividade</option>
            {ATIVIDADES.filter(([v]) => v !== "nao_informada").map(([v, n]) => <option key={v} value={v}>{n}</option>)}
          </select>
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          {SINTOMAS.map(([v, n]) => (
            <label key={v} className="flex items-center gap-2 rounded-xl border px-3 py-3 text-sm"><input type="checkbox" checked={marcados.includes(v)} onChange={() => marcar(v)} />{n}</label>
          ))}
        </div>
        <label className="block text-sm">Duração aproximada dos sintomas (minutos)<input value={duracaoMin} onChange={(e) => setDuracaoMin(e.target.value)} className="mt-1 w-full rounded-xl border px-3 py-2 text-sm" /></label>
        <label className="block text-sm">Vínculo opcional com episódio<input value={episodio} onChange={(e) => setEpisodio(e.target.value)} placeholder="chave do episódio, se houver" className="mt-1 w-full rounded-xl border px-3 py-2 text-sm" /></label>
        <textarea value={obs} onChange={(e) => setObs(e.target.value)} placeholder="Observações" className="w-full rounded-xl border px-3 py-2 text-sm" />
        {erro ? <p className="text-sm text-red-700">{erro}</p> : null}
        <BotaoPrimario onClick={async () => {
          try {
            const dados = { momento: momento ? new Date(momento).toISOString() : new Date().toISOString(), atividade, sintomas: marcados, observacoes: obs, duracao_minutos: (duracaoMin ? Number(duracaoMin) : "") as number | "", episodio_chave: episodio };
            if (editando) await SaudeAPI.corrigirSintomaFc(editando, dados);
            else await SaudeAPI.registrarSintomaFc(pessoaId, dados);
            setObs("");
            setMarcados([]);
            setDuracaoMin("");
            setEpisodio("");
            setEditando(null);
            aoSalvar();
          } catch (e) {
            setErro(mensagemErro(e));
          }
        }}>{editando ? "Salvar correção" : "Salvar sintoma"}</BotaoPrimario>
      </Cartao>
      <Cartao>
        <h2 className="font-semibold">Atividade identificada automaticamente</h2>
        {automaticos.length ? automaticos.map((a) => (
          <p key={`${a.tipo}-${a.inicio}`} className="text-sm">{a.nome}: {a.inicio ? quando(a.inicio) : "—"} a {a.fim ? quando(a.fim) : "—"}</p>
        )) : <p className="text-sm text-gray-500">Nenhuma sessão de sono ou exercício identificada neste período.</p>}
      </Cartao>
      <h2 className="font-semibold">Histórico dos registros declarados</h2>
      {(itens ?? []).map((s) => (
        <Cartao key={s.id} className="space-y-1">
          <p className="font-semibold">{s.sintomas_nomes.join(", ")}</p>
          <p className="text-sm text-gray-600">{quando(s.momento)} · {s.atividade_nome} · {s.origem_nome}{s.duracao_minutos != null ? ` · ${s.duracao_minutos} min` : ""}</p>
          <p className="text-sm">{s.observacoes}</p>
          {s.episodio_chave ? <p className="text-xs text-gray-500">Episódio {s.episodio_chave}</p> : null}
          {(s.historico ?? []).length ? <p className="text-xs text-gray-500">Correções: {(s.historico ?? []).length} · última por {(s.historico ?? []).at(-1)?.usuario || "não informado"}</p> : null}
          <button type="button" className="text-sm font-semibold text-[#0F766E]" onClick={() => { setEditando(s.id); setMomento(s.momento.slice(0, 16)); setAtividade(s.atividade); setMarcados(s.sintomas); setObs(s.observacoes); setDuracaoMin(s.duracao_minutos != null ? String(s.duracao_minutos) : ""); setEpisodio(s.episodio_chave || ""); }}>Corrigir</button>
        </Cartao>
      ))}
    </div>
  );
}

function AbaExames({ pessoaId, itens, aoSalvar }: { pessoaId: number; itens: ExameFc[] | null; aoSalvar: () => void }) {
  const [tipo, setTipo] = useState("ecg_samsung");
  const [titulo, setTitulo] = useState("");
  const [realizado, setRealizado] = useState("");
  const [obs, setObs] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [erro, setErro] = useState("");
  return (
    <div className="space-y-3">
      <Cartao className="space-y-3">
        <h2 className="font-semibold">Anexar exame em PDF</h2>
        <p className="text-sm text-gray-500">Não há API oficial atual para importar o histórico de ECG do Samsung Health Monitor. Anexe o PDF exportado. O sistema não interpreta eletrocardiograma nem gera diagnóstico a partir do arquivo.</p>
        <select value={tipo} onChange={(e) => setTipo(e.target.value)} className="w-full rounded-xl border px-3 py-2 text-sm">{EXAMES.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select>
        <input value={titulo} onChange={(e) => setTitulo(e.target.value)} placeholder="Título" className="w-full rounded-xl border px-3 py-2 text-sm" />
        <input type="date" value={realizado} onChange={(e) => setRealizado(e.target.value)} className="w-full rounded-xl border px-3 py-2 text-sm" />
        <textarea value={obs} onChange={(e) => setObs(e.target.value)} placeholder="Observações" className="w-full rounded-xl border px-3 py-2 text-sm" />
        <input type="file" accept="application/pdf" onChange={(e) => setArquivo(e.target.files?.[0] ?? null)} />
        {erro ? <p className="text-sm text-red-700">{erro}</p> : null}
        <BotaoPrimario onClick={async () => {
          if (!arquivo) { setErro("Anexe o PDF."); return; }
          const fd = new FormData();
          fd.append("tipo", tipo);
          fd.append("titulo", titulo);
          fd.append("arquivo", arquivo);
          if (realizado) fd.append("realizado_em", realizado);
          fd.append("observacoes", obs);
          try {
            await SaudeAPI.anexarExameFc(pessoaId, fd);
            setTitulo("");
            setArquivo(null);
            setObs("");
            aoSalvar();
          } catch (e) {
            setErro(mensagemErro(e));
          }
        }}>Guardar exame</BotaoPrimario>
      </Cartao>
      {(itens ?? []).map((e) => (
        <Cartao key={e.id} className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="font-semibold">{e.titulo}</p>
            <p className="text-sm text-gray-600">{e.tipo_nome}{e.realizado_em ? ` · ${e.realizado_em}` : ""}</p>
            {e.observacoes ? <p className="text-sm">{e.observacoes}</p> : null}
          </div>
          <div className="flex flex-wrap gap-2">
            {e.tem_arquivo ? <button type="button" className="text-sm font-semibold text-[#0F766E]" onClick={() => SaudeAPI.visualizarExameFc(e.id)}>Visualizar</button> : null}
            {e.tem_arquivo ? <button type="button" className="text-sm font-semibold text-[#0F766E]" onClick={() => SaudeAPI.baixarExameFc(e.id, e.nome_arquivo)}>Baixar PDF</button> : null}
            <button type="button" className="text-sm font-semibold text-red-700" onClick={async () => { if (window.confirm("Excluir este exame anexado?")) { await SaudeAPI.excluirExameFc(e.id); aoSalvar(); } }}>Excluir</button>
          </div>
        </Cartao>
      ))}
    </div>
  );
}

function AbaDiagnostico({ pessoaId, dados, aoSalvar, atualizadoEm, filtro, aoFiltrar }: { pessoaId: number; dados: DiagnosticoFc; aoSalvar: () => void; atualizadoEm: string | null; filtro: FiltroTecnico; aoFiltrar: (filtro: FiltroTecnico) => void }) {
  const [ref, setRef] = useState("medição manual");
  const [aparelho, setAparelho] = useState("oxímetro ou aparelho de pressão");
  const [bpmRef, setBpmRef] = useState("");
  const [bpmRel, setBpmRel] = useState("");
  const [quandoComp, setQuandoComp] = useState("");
  return (
    <div className="space-y-3">
      <DiagnosticoTecnicoPainel dados={dados} atualizadoEm={atualizadoEm} filtro={filtro} aoFiltrar={aoFiltrar} />
      <Cartao className="space-y-2">
        <h2 className="font-semibold">Funcionamento do monitoramento</h2>
        <p className="text-sm">Qualidade: {dados.qualidade}</p>
        {dados.qualidade_nota ? <p className="text-sm text-gray-600">{dados.qualidade_nota}</p> : null}
        <p className="text-sm">Estado do relógio: {dados.estado_relogio.rotulo}</p>
        <div className="grid gap-2 sm:grid-cols-2">
          <p className="text-sm">Última comunicação: {dados.monitoramento?.ultimo_contato_em ? quando(dados.monitoramento.ultimo_contato_em) : "—"}</p>
          <p className="text-sm">Última frequência medida: {dados.monitoramento?.ultima_fc_medida_em ? `${quando(dados.monitoramento.ultima_fc_medida_em)}${dados.monitoramento.ultima_fc_bpm != null ? ` · ${dados.monitoramento.ultima_fc_bpm} bpm` : ""}${dados.monitoramento.minutos_desde_ultima_fc != null ? ` · há ${dados.monitoramento.minutos_desde_ultima_fc} min` : ""}` : "—"}</p>
          <p className="text-sm">Última frequência recebida: {dados.monitoramento?.ultima_fc_recebida_em ? quando(dados.monitoramento.ultima_fc_recebida_em) : "—"}</p>
          <p className="text-sm">Última medição de qualquer tipo: {dados.monitoramento?.ultima_medicao_qualquer_em ? `${quando(dados.monitoramento.ultima_medicao_qualquer_em)} · ${dados.monitoramento.ultima_medicao_qualquer_tipo}` : "—"}</p>
          <p className="text-sm">Medições pendentes no relógio: {dados.monitoramento?.fila_pendente ?? "não informado pelo aplicativo atual"}</p>
          <p className="text-sm">Medição pendente mais antiga: {dados.monitoramento?.fila_mais_antiga_em ? quando(dados.monitoramento.fila_mais_antiga_em) : "não informado pelo aplicativo atual"}</p>
          {dados.monitoramento?.sincronizacao_limites ? (
            <div className="rounded border border-gray-200 p-2 text-sm space-y-1">
              <p>Situação da configuração: {dados.monitoramento.sincronizacao_limites.situacao_rotulo}</p>
              <p>Limites no servidor: mínima {dados.monitoramento.sincronizacao_limites.limites_servidor.fc_minima} · máxima {dados.monitoramento.sincronizacao_limites.limites_servidor.fc_maxima} · versão {dados.monitoramento.sincronizacao_limites.limites_servidor.versao || "—"}</p>
              <p>Últimos limites confirmados pelo relógio: mínima {dados.monitoramento.sincronizacao_limites.limites_relogio.fc_minima ?? "—"} · máxima {dados.monitoramento.sincronizacao_limites.limites_relogio.fc_maxima ?? "—"} · versão {dados.monitoramento.sincronizacao_limites.limites_relogio.versao ?? "sem confirmação"}</p>
              <p>Versão da configuração: {dados.monitoramento.sincronizacao_limites.versao || "—"}</p>
              <p>Última sincronização: {dados.monitoramento.sincronizacao_limites.ultima_sincronizacao ? quando(dados.monitoramento.sincronizacao_limites.ultima_sincronizacao) : "sem confirmação do dispositivo"}</p>
              <p>Último envio bem-sucedido: {dados.monitoramento.sincronizacao_limites.ultimo_envio_bem_sucedido ? quando(dados.monitoramento.sincronizacao_limites.ultimo_envio_bem_sucedido) : "—"}</p>
              <p>Último HTTP 429: {dados.monitoramento.sincronizacao_limites.ultimo_429_em ? quando(dados.monitoramento.sincronizacao_limites.ultimo_429_em) : "não informado pelo aplicativo atual"}</p>
              <p>Bloqueios recentes: {dados.monitoramento.sincronizacao_limites.bloqueios_recentes ?? "não informado pelo aplicativo atual"}</p>
            </div>
          ) : null}
          <p className="text-sm">Uso no pulso: {dados.monitoramento?.pulso ? `${dados.monitoramento.pulso.no_pulso ? "no pulso" : "fora do pulso"} · ${dados.monitoramento.pulso.em ? quando(dados.monitoramento.pulso.em) : "—"}` : "não informado"}</p>
        </div>
        {dados.monitoramento?.nota_comunicacao ? <p className="text-sm text-gray-600">{dados.monitoramento.nota_comunicacao}</p> : null}
        {dados.monitoramento?.tempo_no_pulso_nota ? <p className="text-sm text-gray-600">{dados.monitoramento.tempo_no_pulso_nota}</p> : null}
        <p className="text-sm">Cobertura: {dados.cobertura_percentual ?? "—"}% · {dados.minutos_sem_medicao ?? "—"} minutos sem medição</p>
        <p className="text-sm">Intervalo entre registros originais: médio {dados.intervalo_original?.medio_s ?? dados.intervalo_medio_s ?? "—"} s · mediano {dados.intervalo_original?.mediano_s ?? dados.intervalo_mediano_s ?? "—"} s · máximo {dados.intervalo_original?.maximo_s ?? dados.intervalo_maximo_s ?? "—"} s</p>
        <p className="text-sm">Intervalo entre minutos com medição: médio {dados.intervalo_minutos?.medio_s ?? "—"} s · mediano {dados.intervalo_minutos?.mediano_s ?? "—"} s · máximo {dados.intervalo_minutos?.maximo_s ?? "—"} s</p>
        {dados.nota_intervalo ? <p className="text-sm text-gray-600">{dados.nota_intervalo}</p> : null}
        <p className="text-sm">Atraso médio {dados.atraso_medio_min ?? "—"} · mediano {dados.atraso_mediano_min ?? "—"} · p95 {dados.atraso_p95_min ?? "—"} · máximo {dados.atraso_maximo_min ?? "—"} min</p>
        {dados.atraso_relogio_etapas ? <p className="text-sm">Atraso direto do relógio: sensor até o app {dados.atraso_relogio_etapas.sensor_ate_app?.medio_min ?? "—"} min · app até o envio {dados.atraso_relogio_etapas.app_ate_envio?.medio_min ?? "—"} min · envio até o servidor {dados.atraso_relogio_etapas.envio_ate_servidor?.medio_min ?? "—"} min. {dados.atraso_relogio_etapas.nota}</p> : null}
        <p className="text-sm">Medições com bpm ≤ 0: {dados.medicoes_invalidas}</p>
        <p className="text-sm text-gray-600">{dados.sensor_sdk}</p>
        {dados.dispositivos.map((d) => {
          const aparelho = d.informado_pelo_dispositivo;
          const interno = d.controle_interno;
          const visto = (v: string | number | null | undefined) => (v === null || v === undefined || v === "" ? "não informado" : String(v));
          return (
            <div key={d.tipo + d.modelo} className="rounded border border-gray-200 p-2 text-sm space-y-1">
              <p>{d.tipo}: {d.modelo || "não informado"} · app {d.versao_app || "não informado"} · contato {d.ultimo_contato_em ? quando(d.ultimo_contato_em) : "não informado"}</p>
              <p>Informado pelo dispositivo: fabricante {visto(aparelho?.fabricante)} · sistema {visto(aparelho?.sistema)} · versionCode {visto(aparelho?.version_code)} · versão {visto(aparelho?.versao_app)}</p>
              <p>Controle interno: commit {visto(interno?.commit)} · compilação {visto(interno?.compilado_em)} · ambiente {visto(interno?.ambiente)} · distribuição {visto(interno?.distribuicao)} · homologação {visto(interno?.homologacao)}</p>
            </div>
          );
        })}
      </Cartao>
      {dados.por_origem ? (
        <div className="grid gap-3 md:grid-cols-2">
          {[dados.por_origem.lwk_relogio, dados.por_origem.samsung_health].map((o) => (
            <Cartao key={o.nome}>
              <h2 className="font-semibold">{o.nome}</h2>
              <p className="text-sm">{o.quantidade} medições · {o.minutos_com_medicao} minutos · cobertura {String(o.cobertura_percentual).replace(".", ",")}%</p>
              <p className="text-sm">Intervalo original mediano {o.intervalo_original?.mediano_s ?? o.intervalo_mediano_s ?? "—"} s · intervalo entre minutos {o.intervalo_minutos?.mediano_s ?? "—"} s</p>
              <p className="text-sm">Atraso médio {o.atraso_medio_min ?? "—"} · mediano {o.atraso_mediano_min ?? "—"} · p95 {o.atraso_p95_min ?? "—"} · máximo {o.atraso_maximo_min ?? "—"} min</p>
              <p className="text-sm">Última medição: {o.ultima_medicao ? quando(o.ultima_medicao) : "—"}</p>
              <p className="text-sm">Qualidade: {o.qualidade}</p>
              <p className="text-sm">Lacunas: {o.lacunas.length}</p>
            </Cartao>
          ))}
        </div>
      ) : null}
      <Cartao>
        <h2 className="font-semibold">Períodos sem medições</h2>
        {dados.lacunas.length ? dados.lacunas.map((l) => <p key={l.desde} className="text-sm">{quando(l.desde)} a {quando(l.ate)} · {l.minutos} min</p>) : <p className="text-sm text-gray-500">Nenhuma lacuna de 10 minutos ou mais.</p>}
      </Cartao>
      <Cartao className="space-y-2">
        <h2 className="font-semibold">Comparação manual com dispositivo de referência</h2>
        <p className="text-sm text-gray-500">{dados.aviso_comparacao}</p>
        <input type="datetime-local" value={quandoComp} onChange={(e) => setQuandoComp(e.target.value)} className="rounded-xl border px-3 py-2 text-sm" />
        <input value={bpmRel} onChange={(e) => setBpmRel(e.target.value)} placeholder="bpm do relógio" className="rounded-xl border px-3 py-2 text-sm" />
        <input value={bpmRef} onChange={(e) => setBpmRef(e.target.value)} placeholder="bpm de referência" className="rounded-xl border px-3 py-2 text-sm" />
        <input value={aparelho} onChange={(e) => setAparelho(e.target.value)} placeholder="tipo de aparelho" className="rounded-xl border px-3 py-2 text-sm" />
        <input value={ref} onChange={(e) => setRef(e.target.value)} placeholder="manual ou aparelho médico" className="rounded-xl border px-3 py-2 text-sm" />
        <BotaoPrimario onClick={async () => {
          await SaudeAPI.registrarComparacaoFc(pessoaId, { momento: quandoComp ? new Date(quandoComp).toISOString() : new Date().toISOString(), bpm_relogio: bpmRel ? Number(bpmRel) : "", bpm_referencia: Number(bpmRef), referencia: ref, tipo_aparelho: aparelho, observacoes: "" });
          aoSalvar();
        }}>Salvar comparação</BotaoPrimario>
        <h3 className="text-sm font-semibold">Histórico das comparações</h3>
        {dados.comparacoes.length ? dados.comparacoes.map((c) => <p key={c.id} className="text-sm">{quando(c.momento)} · relógio {c.bpm_relogio ?? "—"} bpm · referência {c.bpm_referencia} bpm ({c.tipo_aparelho || c.referencia}) · diferença {c.diferenca ?? "—"} bpm</p>) : <p className="text-sm text-gray-500">Nenhuma comparação neste período.</p>}
      </Cartao>
      <Cartao>
        <h2 className="font-semibold">Histórico dos alertas</h2>
        {dados.alertas_nota ? <p className="mb-2 text-sm text-gray-600">{dados.alertas_nota}</p> : null}
        {(dados.alertas ?? []).length ? (dados.alertas ?? []).map((a) => (
          <p key={a.id} className="text-sm">{a.valor} · medido {a.medido_em ? quando(a.medido_em) : "—"} · recebido {a.recebido_em ? quando(a.recebido_em) : "—"} · alerta {a.gerado_em ? quando(a.gerado_em) : "—"} · envio {a.enviado_em ? quando(a.enviado_em) : "—"} · entrega {a.entregue_em ? quando(a.entregue_em) : "—"} · confirmação {a.confirmado_em ? quando(a.confirmado_em) : "não registrada"} · origem {a.origem}</p>
        )) : <p className="text-sm text-gray-500">Nenhum alerta de frequência neste período.</p>}
      </Cartao>
    </div>
  );
}
