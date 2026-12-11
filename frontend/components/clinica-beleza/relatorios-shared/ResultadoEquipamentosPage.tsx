"use client";

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, ChevronDown, Download, Filter, Printer, Trash2 } from "lucide-react";
import { Cell, LabelList, Pie, PieChart, Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { clinicaBelezaFetch } from "@/lib/clinica-beleza-api";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { FotoEquipamento } from "@/components/clinica-beleza/estoque/EquipamentoFichaForm";
import { buildConsultaDetailHref } from "@/components/clinica-beleza/consultas-page/consultas-page-utils";
import { abrirRelatorioPdf } from "@/components/clinica-beleza/relatorios-shared/abrir-relatorio-pdf";
import { abrirJanelaPdf, fecharJanelaPdf } from "@/lib/consulta-print";

type Preset = "mes" | "passado" | "trimestre" | "semestre" | "anual" | "personalizado";

interface Atendimento {
  data: string;
  cliente: string;
  profissional: string;
  procedimento: string;
  valor: string;
  desconto: string;
  recebido: string;
  a_receber: string;
}

interface LocacaoLinha {
  id: number;
  numero: number;
  nome: string;
  modelo: string;
  foto: string;
  locadora: string;
  periodo: string;
  diarias: number;
  provisoria: boolean;
  custo_rotulo?: string;
  faturamento: string;
  custo: string | null;
  resultado: string | null;
  margem: string | null;
  disparos: number | null;
  fechamento_id: number | null;
  lancamentos: { id: number; status: string; valor: string }[];
  atendimentos: Atendimento[];
}

interface Grupo {
  id: number;
  nome: string;
  modelo: string;
  foto: string;
  locadora: string;
  diarias: number;
  provisoria: boolean;
  custo_rotulo?: string;
  faturamento: string;
  custo: string | null;
  resultado: string | null;
  margem: string | null;
  locacoes: LocacaoLinha[];
}

interface OpcaoLocacao {
  id: number;
  rotulo: string;
}

interface OpcaoEquipamento {
  id: number;
  nome: string;
  locacoes: OpcaoLocacao[];
}

interface Pendencia {
  data: string;
  consulta_id?: number;
  procedimento_id?: number;
  cliente: string;
  profissional: string;
  procedimento: string;
  equipamento: string;
  valor: string;
  motivo: string;
  opcoes?: OpcaoEquipamento[];
}

interface Relatorio {
  indicadores: { faturamento: string; custo: string; resultado: string; margem: string | null };
  grafico: { id: number; nome: string; faturamento: number; custo: number | null; resultado: number | null }[];
  composicao: {
    modo: "percentual" | "absoluto";
    faturamento: number;
    custo: number;
    resultado: number;
    percentual_custo?: number;
    percentual_resultado?: number;
  };
  grupos: Grupo[];
  inconsistencias: Pendencia[];
  pendencias?: { quantidade: number; faturamento: string };
  opcoes: {
    equipamentos: { id: number; nome: string }[];
    locacoes: { id: number; equipamento_id: number; rotulo: string }[];
    locadoras: { id: number; nome: string }[];
    profissionais: { id: number; nome: string }[];
    categorias: { id: number; nome: string }[];
    procedimentos: { id: number; nome: string }[];
    situacoes: { id: string; nome: string }[];
  };
}

const PERIODOS: { id: Preset; label: string }[] = [
  { id: "mes", label: "Mês atual" },
  { id: "passado", label: "Mês passado" },
  { id: "trimestre", label: "Trimestre" },
  { id: "semestre", label: "Semestre" },
  { id: "anual", label: "Anual" },
  { id: "personalizado", label: "Personalizado" },
];

const VERDE = "#34d399";
const ROSA = "#f9a8d4";
const ROXO = "#c084fc";
const VERMELHO = "#ef4444";

function iso(data: Date) {
  const mes = String(data.getMonth() + 1).padStart(2, "0");
  const dia = String(data.getDate()).padStart(2, "0");
  return `${data.getFullYear()}-${mes}-${dia}`;
}

function periodoDe(preset: Preset, hoje = new Date()) {
  const ano = hoje.getFullYear();
  const mes = hoje.getMonth();
  if (preset === "passado") {
    const inicio = new Date(ano, mes - 1, 1);
    return { inicio: iso(inicio), fim: iso(new Date(ano, mes, 0)) };
  }
  if (preset === "trimestre") {
    const primeiro = Math.floor(mes / 3) * 3;
    return { inicio: iso(new Date(ano, primeiro, 1)), fim: iso(new Date(ano, primeiro + 3, 0)) };
  }
  if (preset === "semestre") {
    const primeiro = mes < 6 ? 0 : 6;
    return { inicio: iso(new Date(ano, primeiro, 1)), fim: iso(new Date(ano, primeiro + 6, 0)) };
  }
  if (preset === "anual") return { inicio: iso(new Date(ano, 0, 1)), fim: iso(new Date(ano, 11, 31)) };
  return { inicio: iso(new Date(ano, mes, 1)), fim: iso(new Date(ano, mes + 1, 0)) };
}

function PeriodoTexto({ texto }: { texto: string }) {
  const partes = String(texto || "—").split(" a ");
  if (partes.length === 2 && partes[0] && partes[1]) {
    return (
      <span className="inline-block align-top leading-snug">
        <span className="block whitespace-nowrap">{partes[0]}</span>
        <span className="block whitespace-nowrap">a {partes[1]}</span>
      </span>
    );
  }
  return <span className="block whitespace-normal break-words">{texto || "—"}</span>;
}

function textoCusto(linha: { custo: string | null; custo_rotulo?: string }) {
  if (linha.custo_rotulo === "Aguardando finalização da locação") return "Aguardando finalização da locação";
  if (linha.custo == null) return "Provisória";
  const valor = formatCurrency(linha.custo);
  return linha.custo_rotulo === "Previsto" ? `${valor} previsto` : valor;
}

function textoResultado(linha: { resultado: string | null; custo_rotulo?: string }) {
  if (linha.custo_rotulo === "Aguardando finalização da locação") return "Provisório";
  if (linha.resultado == null) return "Provisória";
  const valor = formatCurrency(linha.resultado);
  return linha.custo_rotulo === "Previsto" ? `${valor} provisório` : valor;
}

function dataBr(valor: string) {
  if (!valor || valor.length < 10) return "—";
  const [ano, mes, dia] = valor.slice(0, 10).split("-");
  return `${dia}/${mes}/${ano}`;
}

function margemTexto(valor: string | null) {
  if (valor === null || valor === undefined || valor === "") return "Não aplicável";
  return `${Number(valor).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`;
}

function resultadoClasse(valor: string | null) {
  if (valor === null) return "text-amber-700";
  return Number(valor) < 0 ? "text-red-600" : "text-emerald-600";
}

function classeIndicador(valor: string | null | undefined) {
  if (valor === null || valor === undefined || valor === "") return "bg-gray-50 text-gray-600 dark:bg-neutral-800 dark:text-gray-300";
  return Number(valor) < 0 ? "bg-red-50 text-red-700" : "bg-emerald-50 text-emerald-700";
}

function quebrarRotulo(nome: string, limite = 16) {
  const palavras = nome.split(/\s+/).filter(Boolean);
  const linhas: string[] = [];
  let atual = "";
  const guardar = (texto: string) => {
    if (texto) linhas.push(texto);
  };
  for (const palavra of palavras) {
    if (palavra.length > limite) {
      guardar(atual);
      atual = "";
      linhas.push(palavra);
      continue;
    }
    const proxima = atual ? `${atual} ${palavra}` : palavra;
    if (proxima.length > limite) {
      guardar(atual);
      atual = palavra;
    } else {
      atual = proxima;
    }
  }
  guardar(atual);
  return linhas.length ? linhas : [nome];
}

function TickEquipamento({ x = 0, y = 0, payload }: { x?: number; y?: number; payload?: { value?: string } }) {
  const nome = String(payload?.value || "");
  const linhas = quebrarRotulo(nome);
  return (
    <g transform={`translate(${x},${y})`}>
      <title>{nome}</title>
      {linhas.map((linha, indice) => (
        <text key={`${linha}-${indice}`} y={12 + indice * 12} textAnchor="middle" fill="#6b7280" fontSize={11}>
          {linha}
        </text>
      ))}
    </g>
  );
}

function DicaGrafico({ active, payload }: { active?: boolean; payload?: { payload?: Relatorio["grafico"][number] }[] }) {
  const item = payload?.[0]?.payload;
  if (!active || !item) return null;
  return (
    <div className="rounded-xl border border-gray-200 bg-white px-3 py-2 text-xs shadow-md dark:border-neutral-700 dark:bg-neutral-900">
      <p className="mb-1 font-medium text-gray-900 dark:text-gray-100">{item.nome}</p>
      <p className="text-emerald-700">Faturamento: {formatCurrency(item.faturamento)}</p>
      <p className="text-pink-700">Custo da locação: {item.custo == null ? "Aguardando finalização" : formatCurrency(item.custo)}</p>
      <p className={item.resultado != null && item.resultado < 0 ? "text-red-600" : "text-violet-700"}>Resultado: {item.resultado == null ? "Provisório" : formatCurrency(item.resultado)}</p>
    </div>
  );
}

export default function ResultadoEquipamentosPage() {
  const slug = (useParams()?.slug as string) ?? "";
  const router = useRouter();
  const inicial = periodoDe("mes");
  const [preset, setPreset] = useState<Preset>("mes");
  const [inicio, setInicio] = useState(inicial.inicio);
  const [fim, setFim] = useState(inicial.fim);
  const [equipamento, setEquipamento] = useState("");
  const [locacao, setLocacao] = useState("");
  const [fornecedor, setFornecedor] = useState("");
  const [profissional, setProfissional] = useState("");
  const [categoria, setCategoria] = useState("");
  const [procedimento, setProcedimento] = useState("");
  const [situacao, setSituacao] = useState("");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [relatorio, setRelatorio] = useState<Relatorio | null>(null);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(false);
  const [abertos, setAbertos] = useState<number[]>([]);
  const [detalhes, setDetalhes] = useState<number[]>([]);
  const [conferenciaAberta, setConferenciaAberta] = useState(false);
  const [avisoVinculo, setAvisoVinculo] = useState("");

  const consultar = useCallback(async (silencioso = false) => {
    if (!silencioso) {
      setCarregando(true);
      setErro("");
    }
    const qp = new URLSearchParams({ data_inicio: inicio, data_fim: fim });
    if (equipamento) qp.set("equipamento", equipamento);
    if (locacao) qp.set("locacao", locacao);
    if (fornecedor) qp.set("fornecedor", fornecedor);
    if (profissional) qp.set("professional_id", profissional);
    if (categoria) qp.set("categoria", categoria);
    if (procedimento) qp.set("procedimento", procedimento);
    if (situacao) qp.set("situacao", situacao);
    try {
      const res = await clinicaBelezaFetch(`/relatorios/resultado-equipamentos/?${qp.toString()}`);
      if (!res.ok) {
        if (!silencioso) {
          setErro("Não foi possível carregar o relatório.");
          setRelatorio(null);
        }
        return;
      }
      setRelatorio(await res.json());
    } catch {
      if (!silencioso) {
        setErro("Não foi possível carregar o relatório.");
        setRelatorio(null);
      }
    } finally {
      if (!silencioso) setCarregando(false);
    }
  }, [inicio, fim, equipamento, locacao, fornecedor, profissional, categoria, procedimento, situacao]);

  useEffect(() => {
    void consultar();
  }, [consultar]);

  useEffect(() => {
    const atualizar = () => {
      if (document.visibilityState === "visible") void consultar(true);
    };
    document.addEventListener("visibilitychange", atualizar);
    window.addEventListener("focus", atualizar);
    const timer = window.setInterval(atualizar, 15000);
    return () => {
      document.removeEventListener("visibilitychange", atualizar);
      window.removeEventListener("focus", atualizar);
      window.clearInterval(timer);
    };
  }, [consultar]);

  const escolherPeriodo = (proximo: Preset) => {
    setPreset(proximo);
    if (proximo !== "personalizado") {
      const datas = periodoDe(proximo);
      setInicio(datas.inicio);
      setFim(datas.fim);
    }
  };

  const limpar = () => {
    const datas = periodoDe("mes");
    setPreset("mes");
    setInicio(datas.inicio);
    setFim(datas.fim);
    setEquipamento("");
    setLocacao("");
    setFornecedor("");
    setProfissional("");
    setCategoria("");
    setProcedimento("");
    setSituacao("");
    setFiltrosAbertos(false);
  };

  const locacoes = useMemo(() => {
    const todas = relatorio?.opcoes.locacoes || [];
    return equipamento ? todas.filter((item) => String(item.equipamento_id) === equipamento) : todas;
  }, [relatorio, equipamento]);

  const query = useMemo(() => {
    const qp = new URLSearchParams({ data_inicio: inicio, data_fim: fim });
    if (equipamento) qp.set("equipamento", equipamento);
    if (locacao) qp.set("locacao", locacao);
    if (fornecedor) qp.set("fornecedor", fornecedor);
    if (profissional) qp.set("professional_id", profissional);
    if (categoria) qp.set("categoria", categoria);
    if (procedimento) qp.set("procedimento", procedimento);
    if (situacao) qp.set("situacao", situacao);
    return qp.toString();
  }, [inicio, fim, equipamento, locacao, fornecedor, profissional, categoria, procedimento, situacao]);

  const exportar = async () => {
    const res = await clinicaBelezaFetch(`/relatorios/resultado-equipamentos/xlsx/?${query}`);
    if (!res.ok) {
      setErro("Não foi possível exportar a planilha.");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `resultado_equipamentos_${inicio}_${fim}.xlsx`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const indicadores = relatorio?.indicadores;
  const composicao = relatorio?.composicao;
  const grafico = relatorio?.grafico || [];
  const temResultadoPositivo = grafico.some((item) => item.resultado != null && item.resultado >= 0);
  const temResultadoNegativo = grafico.some((item) => item.resultado != null && item.resultado < 0);
  const alternarGrupo = (id: number) => {
    setAbertos((atual) => atual.includes(id) ? atual.filter((item) => item !== id) : [...atual, id]);
  };
  const alternarLocacao = (id: number) => {
    setDetalhes((atual) => atual.includes(id) ? atual.filter((item) => item !== id) : [...atual, id]);
  };

  return (
    <>
      <ClinicaBelezaStandardPageHeader title="Resultado de Equipamentos" showOffline={false} actionsOnly beforeLogout={(
        <button type="button" aria-label="Voltar aos relatórios" className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-800" onClick={() => router.push(`/loja/${slug}/relatorios`)}>
          <ArrowLeft size={18} />
        </button>
      )} />
      <ClinicaBelezaPageContent>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold text-gray-900 dark:text-gray-100">Relatório de Resultado de Equipamentos</h1>
            <p className="text-sm text-gray-500">Faturamento, custo da locação e rentabilidade por equipamento.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {PERIODOS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => escolherPeriodo(item.id)}
                className={`px-3 py-1.5 rounded-full text-sm border ${preset === item.id ? "text-white border-transparent" : "bg-white dark:bg-neutral-900 text-gray-700 dark:text-gray-200"}`}
                style={preset === item.id ? { backgroundColor: "var(--cb-primary, #8B3D52)" } : undefined}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={limpar} className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-full border bg-white dark:bg-neutral-900">
              <Trash2 size={14} /> Limpar filtros
            </button>
            <button type="button" onClick={() => void imprimir(query, setErro)} className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-full border bg-white dark:bg-neutral-900">
              <Printer size={14} /> Imprimir
            </button>
            <button type="button" onClick={() => void exportar()} className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-full border bg-white dark:bg-neutral-900">
              <Download size={14} /> Exportar
            </button>
          </div>
        </div>

        {preset === "personalizado" ? (
          <div className="mt-3 flex flex-wrap gap-3">
            <label className="text-sm">Data inicial
              <input type="date" className="mt-1 block rounded-lg border px-3 py-2 bg-white dark:bg-neutral-900" value={inicio} onChange={(e) => setInicio(e.target.value)} />
            </label>
            <label className="text-sm">Data final
              <input type="date" className="mt-1 block rounded-lg border px-3 py-2 bg-white dark:bg-neutral-900" value={fim} onChange={(e) => setFim(e.target.value)} />
            </label>
          </div>
        ) : null}

        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="text-sm flex-1 min-w-[14rem]">Equipamento
            <select className="mt-1 w-full rounded-lg border px-3 py-2 bg-white dark:bg-neutral-900" value={equipamento} onChange={(e) => { setEquipamento(e.target.value); setLocacao(""); }}>
              <option value="">Todos os equipamentos</option>
              {(relatorio?.opcoes.equipamentos || []).map((item) => <option key={item.id} value={item.id}>{item.nome}</option>)}
            </select>
          </label>
          <label className="text-sm flex-1 min-w-[14rem]">Locação
            <select className="mt-1 w-full rounded-lg border px-3 py-2 bg-white dark:bg-neutral-900" value={locacao} onChange={(e) => setLocacao(e.target.value)}>
              <option value="">Todas as locações</option>
              {locacoes.map((item) => <option key={item.id} value={item.id}>{item.rotulo}</option>)}
            </select>
          </label>
          <button type="button" onClick={() => setFiltrosAbertos((aberto) => !aberto)} className="inline-flex items-center gap-1.5 px-3 py-2 text-sm rounded-full border text-white" style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}>
            <Filter size={14} /> Filtros
          </button>
        </div>
        {filtrosAbertos ? (
          <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <SelectFiltro label="Locadora" value={fornecedor} onChange={setFornecedor} opcoes={relatorio?.opcoes.locadoras || []} vazio="Todas" />
            <SelectFiltro label="Profissional" value={profissional} onChange={setProfissional} opcoes={relatorio?.opcoes.profissionais || []} vazio="Todos" />
            <SelectFiltro label="Categoria de procedimentos" value={categoria} onChange={setCategoria} opcoes={relatorio?.opcoes.categorias || []} vazio="Todas" />
            <SelectFiltro label="Procedimento" value={procedimento} onChange={setProcedimento} opcoes={relatorio?.opcoes.procedimentos || []} vazio="Todos" />
            <SelectFiltro label="Situação da locação" value={situacao} onChange={setSituacao} opcoes={relatorio?.opcoes.situacoes || []} vazio="Todas" />
          </div>
        ) : null}

        {erro ? <p className="mt-3 text-sm text-red-600">{erro}</p> : null}

        <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
          <Indicador titulo="Faturamento dos procedimentos" valor={indicadores?.faturamento} classe={classeIndicador(indicadores?.faturamento ?? "0")} />
          <Indicador titulo="Custo da locação" valor={indicadores?.custo} classe="bg-pink-50 text-pink-700" />
          <Indicador titulo="Resultado após locação" valor={indicadores?.resultado} classe={classeIndicador(indicadores?.resultado ?? "0")} />
          <Indicador titulo="Margem de resultado" texto={relatorio ? margemTexto(indicadores?.margem ?? null) : "—"} classe={relatorio ? classeIndicador(indicadores?.margem) : classeIndicador("0")} />
        </div>

        <div className="mt-4 grid grid-cols-1 xl:grid-cols-2 gap-3 items-stretch">
          <section className="flex h-full flex-col rounded-2xl border bg-white dark:bg-neutral-900 p-4">
            <h2 className="font-semibold mb-3 shrink-0" style={{ color: "var(--cb-primary, #8B3D52)" }}>Resultado por equipamento</h2>
            {grafico.length ? (
              <div className="overflow-x-auto">
                <div className="h-80" style={{ width: "100%", minWidth: grafico.length * 168 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={grafico} margin={{ top: 28, right: 8, left: 8, bottom: 8 }} barGap={2} barCategoryGap="18%">
                      <XAxis dataKey="nome" interval={0} height={64} tick={<TickEquipamento />} />
                      <YAxis width={104} tick={{ fontSize: 11 }} tickFormatter={(valor) => formatCurrency(Number(valor ?? 0))} />
                      <Tooltip content={<DicaGrafico />} cursor={{ fill: "rgba(0,0,0,0.04)" }} allowEscapeViewBox={{ x: true, y: true }} wrapperStyle={{ zIndex: 20 }} />
                      <Bar dataKey="faturamento" name="Faturamento" fill={VERDE} radius={[4, 4, 0, 0]}>
                        <LabelList dataKey="faturamento" position="top" formatter={(valor) => formatCurrency(Number(valor || 0))} style={{ fontSize: 10 }} />
                      </Bar>
                      <Bar dataKey="custo" name="Custo da locação" fill={ROSA} radius={[4, 4, 0, 0]} />
                      <Bar dataKey="resultado" name="Resultado" radius={[4, 4, 0, 0]}>
                        {grafico.map((item) => <Cell key={item.id} fill={item.resultado != null && item.resultado < 0 ? VERMELHO : ROXO} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ) : <p className="text-sm text-gray-500">{carregando ? "Carregando…" : "Nenhum faturamento de equipamento no período."}</p>}
            <div className="mt-2 flex shrink-0 flex-wrap gap-4 text-xs text-gray-600">
              <span><i className="inline-block w-3 h-3 rounded-sm mr-1 align-middle" style={{ background: VERDE }} />Faturamento</span>
              <span><i className="inline-block w-3 h-3 rounded-sm mr-1 align-middle" style={{ background: ROSA }} />Custo da locação</span>
              {temResultadoPositivo || !temResultadoNegativo ? <span><i className="inline-block w-3 h-3 rounded-sm mr-1 align-middle" style={{ background: ROXO }} />{temResultadoNegativo ? "Resultado positivo" : "Resultado"}</span> : null}
              {temResultadoNegativo ? <span><i className="inline-block w-3 h-3 rounded-sm mr-1 align-middle" style={{ background: VERMELHO }} />{temResultadoPositivo ? "Resultado negativo" : "Resultado"}</span> : null}
            </div>
          </section>
          <section className="flex h-full flex-col rounded-2xl border bg-white dark:bg-neutral-900 p-4">
            <h2 className="font-semibold mb-3 shrink-0" style={{ color: "var(--cb-primary, #8B3D52)" }}>Composição do resultado</h2>
            {composicao?.modo === "percentual" ? (
              <div className="flex flex-1 flex-wrap items-center gap-6">
                <div className="relative h-56 w-56">
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie data={[{ nome: "Resultado", valor: composicao.resultado }, { nome: "Custo", valor: composicao.custo }]} dataKey="valor" nameKey="nome" innerRadius={68} outerRadius={92} stroke="none">
                        <Cell fill={VERDE} />
                        <Cell fill={ROSA} />
                      </Pie>
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center">
                    <span className="text-sm font-semibold">{formatCurrency(composicao.faturamento)}</span>
                    <span className="text-xs text-gray-500">Faturamento</span>
                  </div>
                </div>
                <div className="text-sm space-y-2">
                  <p><i className="inline-block w-3 h-3 rounded-sm mr-1" style={{ background: VERDE }} />Resultado ({Number(composicao.percentual_resultado || 0).toLocaleString("pt-BR", { maximumFractionDigits: 2 })}%)</p>
                  <p className="font-medium text-emerald-700">{formatCurrency(composicao.resultado)}</p>
                  <p><i className="inline-block w-3 h-3 rounded-sm mr-1" style={{ background: ROSA }} />Custo da locação ({Number(composicao.percentual_custo || 0).toLocaleString("pt-BR", { maximumFractionDigits: 2 })}%)</p>
                  <p className="font-medium text-pink-700">{formatCurrency(composicao.custo)}</p>
                </div>
              </div>
            ) : (
              <div className="flex flex-1 flex-col justify-center">
                <ComposicaoAbsoluta faturamento={composicao?.faturamento || 0} custo={composicao?.custo || 0} resultado={composicao?.resultado || 0} />
              </div>
            )}
          </section>
        </div>

        <section className="mt-4 rounded-2xl border bg-white dark:bg-neutral-900 overflow-x-auto">
          <h2 className="px-4 pt-4 font-semibold" style={{ color: "var(--cb-primary, #8B3D52)" }}>Resultado por equipamento</h2>
          <table className="w-full text-sm">
            <thead className="text-left text-[11px] uppercase tracking-wide text-gray-500">
              <tr>
                <th className="px-3 py-2 font-medium align-bottom">Equipamento</th>
                <th className="px-3 py-2 font-medium align-bottom">Modelo</th>
                <th className="px-3 py-2 font-medium align-bottom">Locadora</th>
                <th className="px-3 py-2 font-medium align-bottom">Período da locação</th>
                <th className="px-3 py-2 font-medium align-bottom">Diárias</th>
                <th className="px-3 py-2 font-medium text-right align-bottom">Faturamento</th>
                <th className="px-3 py-2 font-medium text-right align-bottom">Custo da locação</th>
                <th className="px-3 py-2 font-medium text-right align-bottom">Resultado</th>
                <th className="px-3 py-2 font-medium text-right align-bottom">Margem</th>
              </tr>
            </thead>
            <tbody>
              {(relatorio?.grupos || []).length === 0 ? (
                <tr><td colSpan={9} className="px-3 py-8 text-center text-gray-500">{carregando ? "Carregando…" : "Nenhum equipamento no período."}</td></tr>
              ) : (relatorio?.grupos || []).map((grupo) => {
                const unica = grupo.locacoes.length === 1 ? grupo.locacoes[0] : null;
                const aberto = abertos.includes(grupo.id);
                const linha = unica || grupo;
                const locadora = linha.locadora || "—";
                return (
                  <Fragment key={grupo.id}>
                    <tr className="border-t">
                      <td className="px-3 py-2 align-top whitespace-normal min-w-[14rem]">
                        <span className="flex items-start gap-2">
                          <button type="button" className="mt-0.5 inline-flex shrink-0 flex-col items-center rounded px-0.5 text-[10px] leading-none text-gray-500 hover:bg-gray-100 dark:hover:bg-neutral-800" aria-expanded={aberto} onClick={() => alternarGrupo(grupo.id)}>
                            <ChevronDown size={14} className={`transition-transform ${aberto ? "rotate-180" : ""}`} />
                            {aberto ? "Ocultar" : "Detalhes"}
                          </button>
                          <FotoEquipamento src={grupo.foto} />
                          <span className="block whitespace-normal break-words font-medium" title={grupo.nome}>{grupo.nome}</span>
                        </span>
                      </td>
                      <td className="px-3 py-2 align-top whitespace-normal break-words min-w-[7rem]" title={grupo.modelo || undefined}>{grupo.modelo || "—"}</td>
                      <td className="px-3 py-2 align-top whitespace-normal break-words min-w-[9rem]" title={locadora}>{locadora}</td>
                      <td className="px-3 py-2 align-top whitespace-normal min-w-[8.5rem]">
                        <PeriodoTexto texto={unica ? unica.periodo : "Várias locações"} />
                      </td>
                      <td className="px-3 py-2 align-top whitespace-nowrap">{linha.diarias}</td>
                      <td className="px-3 py-2 align-top text-right whitespace-nowrap">{formatCurrency(linha.faturamento)}</td>
                      <td className="px-3 py-2 align-top text-right whitespace-normal min-w-[8rem]">{textoCusto(linha)}</td>
                      <td className={`px-3 py-2 align-top text-right whitespace-normal font-medium min-w-[8rem] ${resultadoClasse(linha.resultado)}`}>{textoResultado(linha)}</td>
                      <td className={`px-3 py-2 align-top text-right break-words ${linha.margem == null ? "text-gray-500" : resultadoClasse(linha.resultado)}`}>{linha.custo_rotulo === "Aguardando finalização da locação" || linha.margem == null ? "—" : margemTexto(linha.margem)}</td>
                    </tr>
                    {aberto ? (
                      <tr className="border-t bg-gray-50 dark:bg-neutral-950">
                        <td colSpan={9} className="px-4 py-3 space-y-3">
                          {grupo.locacoes.map((item) => (
                            <PainelLocacao
                              key={item.id}
                              item={item}
                              slug={slug}
                              aberto={unica != null || detalhes.includes(item.id)}
                              mostrarControle={unica == null}
                              onAlternar={() => alternarLocacao(item.id)}
                            />
                          ))}
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                );
              })}
            </tbody>
            {indicadores ? (
              <tfoot>
                <tr className="border-t font-semibold">
                  <td className="px-3 py-2" colSpan={5}>Total</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{formatCurrency(indicadores.faturamento)}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{formatCurrency(indicadores.custo)}</td>
                  <td className={`px-3 py-2 text-right whitespace-nowrap ${resultadoClasse(indicadores.resultado)}`}>{formatCurrency(indicadores.resultado)}</td>
                  <td className={`px-3 py-2 text-right break-words ${indicadores.margem == null ? "text-gray-500" : resultadoClasse(indicadores.resultado)}`}>{margemTexto(indicadores.margem)}</td>
                </tr>
              </tfoot>
            ) : null}
          </table>
        </section>

        {avisoVinculo ? <p className="mt-4 text-sm text-emerald-700">{avisoVinculo}</p> : null}
        {relatorio?.inconsistencias.length ? (
          <ConferenciaPendencias
            slug={slug}
            itens={relatorio.inconsistencias}
            quantidade={relatorio.pendencias?.quantidade ?? relatorio.inconsistencias.length}
            faturamento={relatorio.pendencias?.faturamento ?? relatorio.inconsistencias.reduce((soma, item) => soma + Number(item.valor || 0), 0).toFixed(2)}
            aberta={conferenciaAberta}
            onAlternar={() => setConferenciaAberta((aberta) => !aberta)}
            onVinculou={async (mensagem) => {
              setAvisoVinculo(mensagem);
              await consultar();
            }}
            onErro={setErro}
          />
        ) : null}
      </ClinicaBelezaPageContent>
    </>
  );
}

async function imprimir(query: string, setErro: (valor: string) => void) {
  const janela = abrirJanelaPdf();
  try {
    await abrirRelatorioPdf(`/relatorios/resultado-equipamentos/pdf/?${query}`, "imprimir", janela);
  } catch {
    fecharJanelaPdf(janela);
    setErro("Não foi possível gerar o PDF.");
  }
}

function ComposicaoAbsoluta({ faturamento, custo, resultado }: { faturamento: number; custo: number; resultado: number }) {
  const maior = Math.max(Math.abs(faturamento), Math.abs(custo), Math.abs(resultado), 0);
  const negativo = resultado < 0;
  const linhas = [
    { rotulo: "Faturamento dos procedimentos", valor: faturamento, cor: VERDE, classe: "text-emerald-700" },
    { rotulo: "Custo da locação", valor: custo, cor: ROSA, classe: "text-pink-700" },
    { rotulo: "Resultado após locação", valor: resultado, cor: negativo ? VERMELHO : resultado > 0 ? VERDE : "#d1d5db", classe: negativo ? "text-red-600" : resultado > 0 ? "text-emerald-700" : "text-gray-700", destaque: true },
  ];
  return (
    <div className="space-y-3">
      {linhas.map((linha) => (
        <div key={linha.rotulo} className={linha.destaque ? `rounded-xl border px-3 py-2 ${negativo ? "border-red-200 bg-red-50" : resultado > 0 ? "border-emerald-200 bg-emerald-50" : "border-gray-200 bg-gray-50"}` : ""}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span>{linha.rotulo}</span>
            <span className={`font-semibold whitespace-nowrap ${linha.classe}`}>{formatCurrency(linha.valor)}</span>
          </div>
          <div className="mt-1.5 h-2 rounded-full bg-gray-100 dark:bg-neutral-800">
            <div className="h-full rounded-full" style={{ width: maior > 0 ? `${Math.max((Math.abs(linha.valor) / maior) * 100, linha.valor === 0 ? 0 : 4)}%` : "0%", background: linha.cor }} />
          </div>
        </div>
      ))}
      <p className="text-xs text-gray-500">
        {faturamento > custo + resultado
          ? "O faturamento de máquina sem custo fechado entra aqui e o resultado dela espera a finalização da locação."
          : "A composição percentual não se aplica quando não há faturamento ou o resultado é negativo."}
      </p>
    </div>
  );
}

function PainelLocacao({ item, slug, aberto, mostrarControle, onAlternar }: { item: LocacaoLinha; slug: string; aberto: boolean; mostrarControle: boolean; onAlternar: () => void }) {
  return (
    <div className="rounded-xl border bg-white dark:bg-neutral-900 p-3 space-y-2">
      <div className="flex flex-wrap items-start justify-between gap-2 text-sm">
        <p className="min-w-0 font-medium break-words">
          Locação {item.numero} · {item.periodo} · <span title={item.locadora}>{item.locadora}</span>{item.provisoria ? " · Provisória" : ""}
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <p>Disparos: {item.disparos ?? "—"} · Custo: {textoCusto(item)} · Resultado: <span className={resultadoClasse(item.resultado)}>{textoResultado(item)}</span></p>
          {mostrarControle ? (
            <button type="button" className="underline" style={{ color: "var(--cb-primary, #8B3D52)" }} aria-expanded={aberto} onClick={onAlternar}>
              {aberto ? "Ocultar detalhes" : "Detalhes"}
            </button>
          ) : null}
        </div>
      </div>
      {aberto ? (
        <>
          <div className="flex flex-wrap gap-3 text-sm">
            {item.fechamento_id ? <button type="button" className="underline" onClick={() => void abrirRelatorioPdf(`/estoque/equipamentos/fechamentos/${item.fechamento_id}/pdf/`, "visualizar", null)}>Comprovante da locação</button> : null}
            {item.lancamentos[0] ? <a className="underline" href={`/loja/${slug}/clinica-beleza/financeiro?aba=despesas&despesa=${item.lancamentos[0].id}`}>Lançamento financeiro</a> : null}
          </div>
          {item.atendimentos.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="text-left text-gray-500">
                  <tr>
                    <th className="py-1 pr-2">Data</th>
                    <th className="pr-2">Cliente</th>
                    <th className="pr-2">Profissional</th>
                    <th className="pr-2">Procedimento</th>
                    <th className="pr-2 text-right">Valor</th>
                    <th className="pr-2 text-right">Desconto</th>
                    <th className="pr-2 text-right">Recebido</th>
                    <th className="text-right">A receber</th>
                  </tr>
                </thead>
                <tbody>
                  {item.atendimentos.map((atendimento, indice) => (
                    <tr key={`${item.id}-${indice}`}>
                      <td className="py-1 pr-2 whitespace-nowrap">{dataBr(atendimento.data)}</td>
                      <td className="pr-2 break-words" title={atendimento.cliente || undefined}>{atendimento.cliente || "—"}</td>
                      <td className="pr-2 break-words" title={atendimento.profissional || undefined}>{atendimento.profissional || "—"}</td>
                      <td className="pr-2 break-words" title={atendimento.procedimento || undefined}>{atendimento.procedimento || "—"}</td>
                      <td className="pr-2 text-right whitespace-nowrap">{formatCurrency(atendimento.valor)}</td>
                      <td className="pr-2 text-right whitespace-nowrap">{formatCurrency(atendimento.desconto)}</td>
                      <td className="pr-2 text-right whitespace-nowrap">{formatCurrency(atendimento.recebido)}</td>
                      <td className="text-right whitespace-nowrap">{formatCurrency(atendimento.a_receber)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="text-xs text-gray-500">Nenhum procedimento realizado nesta locação no período.</p>}
        </>
      ) : null}
    </div>
  );
}

function ConferenciaPendencias({ slug, itens, quantidade, faturamento, aberta, onAlternar, onVinculou, onErro }: {
  slug: string;
  itens: Pendencia[];
  quantidade: number;
  faturamento: string;
  aberta: boolean;
  onAlternar: () => void;
  onVinculou: (mensagem: string) => Promise<void>;
  onErro: (mensagem: string) => void;
}) {
  return (
    <section className="mt-4 rounded-2xl border bg-white dark:bg-neutral-900 p-4">
      <button type="button" className="flex w-full items-start justify-between gap-3 text-left" aria-expanded={aberta} onClick={onAlternar}>
        <span>
          <span className="block font-semibold" style={{ color: "var(--cb-primary, #8B3D52)" }}>Atendimentos sem vínculo com equipamento ou locação</span>
          <span className="mt-1 block text-sm text-gray-500">{quantidade} pendente{quantidade === 1 ? "" : "s"} · Faturamento fora do resultado {formatCurrency(faturamento)}. Estes valores não entram no resultado.</span>
        </span>
        <ChevronDown size={16} className={`mt-1 shrink-0 transition-transform ${aberta ? "rotate-180" : ""}`} />
      </button>
      {aberta ? (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="text-left text-[11px] uppercase tracking-wide text-gray-500">
              <tr>
                <th className="py-2 pr-2 font-medium">Data</th>
                <th className="py-2 pr-2 font-medium">Cliente</th>
                <th className="py-2 pr-2 font-medium">Procedimento</th>
                <th className="py-2 pr-2 font-medium text-right">Valor</th>
                <th className="py-2 pr-2 font-medium">Motivo da pendência</th>
                <th className="py-2 font-medium">Ações</th>
              </tr>
            </thead>
            <tbody>
              {itens.map((item, indice) => (
                <tr key={`${item.procedimento_id || indice}-${item.data}`} className="border-t align-top">
                  <td className="py-2 pr-2 whitespace-nowrap">{dataBr(item.data)}</td>
                  <td className="py-2 pr-2 break-words">{item.cliente || "—"}</td>
                  <td className="py-2 pr-2 break-words">{item.procedimento || "—"}</td>
                  <td className="py-2 pr-2 text-right whitespace-nowrap">{formatCurrency(item.valor)}</td>
                  <td className="py-2 pr-2 break-words">{item.motivo}</td>
                  <td className="py-2">
                    <div className="flex flex-col items-start gap-2">
                      {item.consulta_id ? <a className="underline" href={buildConsultaDetailHref(slug, item.consulta_id)}>Abrir atendimento</a> : null}
                      <VinculoPendencia item={item} onVinculou={onVinculou} onErro={onErro} />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}

function VinculoPendencia({ item, onVinculou, onErro }: { item: Pendencia; onVinculou: (mensagem: string) => Promise<void>; onErro: (mensagem: string) => void }) {
  const opcoes = item.opcoes || [];
  const [equipamento, setEquipamento] = useState(opcoes.length === 1 ? String(opcoes[0].id) : "");
  const [locacao, setLocacao] = useState("");
  const [enviando, setEnviando] = useState(false);
  const locacoes = opcoes.find((opcao) => String(opcao.id) === equipamento)?.locacoes || [];
  if (!item.procedimento_id || opcoes.length === 0) {
    return <span className="text-xs text-gray-500">Nenhuma locação cobre a data deste atendimento.</span>;
  }
  const vincular = async () => {
    if (!equipamento || !locacao) {
      onErro("Selecione o equipamento e a locação do período do atendimento.");
      return;
    }
    setEnviando(true);
    onErro("");
    try {
      const res = await clinicaBelezaFetch("/relatorios/resultado-equipamentos/vincular/", {
        method: "POST",
        body: JSON.stringify({
          procedimento_id: item.procedimento_id,
          equipamento_id: Number(equipamento),
          locacao_id: Number(locacao),
        }),
      });
      const corpo = await res.json().catch(() => ({}));
      if (!res.ok) {
        onErro(corpo.error || "Não foi possível vincular o atendimento.");
        return;
      }
      const responsavel = corpo.responsavel ? ` por ${corpo.responsavel}` : "";
      const quando = corpo.registrado_em ? ` em ${corpo.registrado_em}` : "";
      await onVinculou(`Vínculo registrado${responsavel}${quando}. O atendimento passa a compor o resultado do período da locação escolhida.`);
    } catch {
      onErro("Não foi possível vincular o atendimento.");
    } finally {
      setEnviando(false);
    }
  };
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="text-xs">Equipamento
        <select className="mt-1 block rounded-lg border bg-white px-2 py-1 dark:bg-neutral-900" value={equipamento} onChange={(evento) => { setEquipamento(evento.target.value); setLocacao(""); }}>
          <option value="">Selecione</option>
          {opcoes.map((opcao) => <option key={opcao.id} value={opcao.id}>{opcao.nome}</option>)}
        </select>
      </label>
      <label className="text-xs">Locação
        <select className="mt-1 block max-w-[16rem] rounded-lg border bg-white px-2 py-1 dark:bg-neutral-900" value={locacao} onChange={(evento) => setLocacao(evento.target.value)}>
          <option value="">Selecione</option>
          {locacoes.map((opcao) => <option key={opcao.id} value={opcao.id}>{opcao.rotulo}</option>)}
        </select>
      </label>
      <button type="button" className="rounded-full px-3 py-1.5 text-xs text-white disabled:opacity-60" style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }} disabled={enviando} onClick={() => void vincular()}>
        {enviando ? "Vinculando…" : "Vincular equipamento e locação"}
      </button>
    </div>
  );
}

function Indicador({ titulo, valor, texto, classe }: { titulo: string; valor?: string; texto?: string; classe: string }) {
  return (
    <div className={`rounded-2xl border px-4 py-3 ${classe}`}>
      <p className="text-sm">{titulo}</p>
      <p className="text-2xl font-semibold mt-1">{texto || formatCurrency(valor || 0)}</p>
    </div>
  );
}

function SelectFiltro({ label, value, onChange, opcoes, vazio }: { label: string; value: string; onChange: (valor: string) => void; opcoes: { id: number | string; nome: string }[]; vazio: string }) {
  return (
    <label className="text-sm">{label}
      <select className="mt-1 w-full rounded-lg border px-3 py-2 bg-white dark:bg-neutral-900" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{vazio}</option>
        {opcoes.map((item) => <option key={item.id} value={item.id}>{item.nome}</option>)}
      </select>
    </label>
  );
}
