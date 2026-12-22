"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { Area, AreaChart, Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowDownRight, ArrowUpRight, CalendarDays, ChevronRight, CreditCard, Landmark, Sparkles, Wallet } from "lucide-react";
import { MarcaInstituicao } from "./ContaFormulario";
import { CampoDataFinanceira } from "./CampoDataFinanceira";
import { JanelaFinanceira } from "./JanelaFinanceira";
import {
  dataBr,
  dataCurta,
  dinheiro,
  mesCurto,
  PERIODOS,
  type FatiaDespesa,
  type PainelFinanceiro,
  type PeriodoFinanceiro,
  type PeriodoFluxo,
  rotuloVencimento,
  saudacao,
  variacaoTexto,
} from "@/lib/financeiro-tipos";
import { classeSaldo } from "@/lib/saldo-financeiro";
import { frasePerfilFinanceiro } from "@/lib/loja-tipo";

const CORES = ["#F59E0B", "#3B82F6", "#22C55E", "#A855F7", "#94A3B8", "#0EA5E9", "#F97316", "#14B8A6"];
const FLUXOS: { id: PeriodoFluxo; rotulo: string }[] = [
  { id: "7", rotulo: "7 dias" },
  { id: "15", rotulo: "15 dias" },
  { id: "30", rotulo: "30 dias" },
  { id: "60", rotulo: "60 dias" },
  { id: "90", rotulo: "90 dias" },
  { id: "180", rotulo: "180 dias" },
  { id: "personalizado", rotulo: "Personalizado" },
];

function tetoEixo(valores: number[]): number {
  const maximo = Math.max(0, ...valores.map((valor) => Math.abs(valor)));
  if (maximo <= 0) return 1;
  const bruto = maximo * 1.05;
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  const passo = bruto / potencia <= 2 ? potencia / 2 : bruto / potencia <= 5 ? potencia : potencia * 2;
  return Math.ceil(bruto / passo) * passo;
}

function eixoReais(valor: number): string {
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
    notation: Math.abs(valor) >= 10000 ? "compact" : "standard",
    maximumFractionDigits: Math.abs(valor) >= 10000 ? 1 : 0,
  }).format(valor);
}

function fimMes(iso: string): string {
  const [ano, mes] = iso.split("-").map(Number);
  const ultimo = new Date(Date.UTC(ano, mes, 0)).getUTCDate();
  return `${iso}-${String(ultimo).padStart(2, "0")}`;
}

function DonutDespesas({ fatias, total, onFatia }: { fatias: { categoria: string; valorN: number; percentual: string; neutro: boolean; categoria_id?: number | null }[]; total: string; onFatia: (fatia: FatiaDespesa) => void }) {
  const raio = 52;
  const circ = 2 * Math.PI * raio;
  const soma = fatias.reduce((acc, fatia) => acc + fatia.valorN, 0);
  let acumulado = 0;
  return (
    <div className="relative mx-auto h-36 w-36 sm:h-44 sm:w-44">
      <svg viewBox="0 0 140 140" className="h-full w-full" role="img" aria-label="Composição das despesas">
        <circle cx="70" cy="70" r={raio} fill="none" stroke="#E2E8F0" strokeWidth="18" />
        {soma > 0 && fatias.map((fatia, indice) => {
          const fracao = fatia.valorN / soma;
          const comprimento = Math.max(fracao * circ, fatias.length === 1 ? circ : 0);
          const dash = `${comprimento} ${circ - comprimento}`;
          const offset = -acumulado;
          acumulado += comprimento;
          return (
            <circle
              key={`${fatia.categoria}-${indice}`}
              cx="70"
              cy="70"
              r={raio}
              fill="none"
              stroke={fatia.neutro ? "#CBD5E1" : CORES[indice % CORES.length]}
              strokeWidth="18"
              strokeDasharray={dash}
              strokeDashoffset={offset}
              transform="rotate(-90 70 70)"
              className={fatia.neutro ? "" : "cursor-pointer"}
              onClick={() => { if (!fatia.neutro) onFatia(fatia); }}
            />
          );
        })}
      </svg>
      <div className="pointer-events-none absolute inset-0 flex items-center justify-center px-3 text-center">
        <span className="text-sm font-bold text-slate-800">{dinheiro(total)}</span>
      </div>
    </div>
  );
}

function CardIndicador({
  titulo, valor, detalhe, tom, icone, valorClasse, onClick,
}: {
  titulo: string; valor: string; detalhe: string; tom: string; icone: React.ReactNode; valorClasse?: string; onClick: () => void;
}) {
  return (
    <button type="button" onClick={onClick} className={`rounded-2xl border p-3 text-left shadow-sm transition hover:-translate-y-0.5 hover:shadow sm:p-4 ${tom}`}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="text-sm font-medium">{titulo}</p>
        <span className="rounded-2xl bg-white/80 p-2 shadow-sm">{icone}</span>
      </div>
      <p className={`text-xl font-bold tracking-tight sm:text-2xl ${valorClasse || ""}`}>{valor}</p>
      <p className="mt-1 text-xs opacity-80">{detalhe}</p>
    </button>
  );
}

function TooltipEvolucao({ active, payload, label }: { active?: boolean; payload?: { name: string; value: number; color: string }[]; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs shadow-lg">
      <p className="mb-1 font-semibold text-slate-800">{label}</p>
      {payload.map((item) => (
        <p key={item.name} style={{ color: item.color }}>{item.name}: {dinheiro(item.value)}</p>
      ))}
      <p className="mt-1 text-slate-500">Toque para ver os lançamentos do mês</p>
    </div>
  );
}

function TooltipFluxo({ active, payload }: { active?: boolean; payload?: { payload: { data: string; saldoN: number } }[] }) {
  if (!active || !payload?.[0]) return null;
  const ponto = payload[0].payload;
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs shadow-lg">
      <p className="font-semibold text-slate-800">{dataBr(ponto.data)}</p>
      <p className={classeSaldo(ponto.saldoN)}>Saldo projetado: {dinheiro(ponto.saldoN)}</p>
    </div>
  );
}

export function DashboardFinanceiro({
  slug,
  painel,
  periodo,
  onPeriodo,
  vazio,
  perfil = "",
  fluxoPeriodo,
  onFluxoPeriodo,
}: {
  slug: string;
  painel: PainelFinanceiro;
  periodo: PeriodoFinanceiro;
  onPeriodo: (p: PeriodoFinanceiro, inicio?: string, fim?: string) => void;
  vazio: boolean;
  perfil?: string;
  fluxoPeriodo: PeriodoFluxo;
  onFluxoPeriodo: (p: PeriodoFluxo, inicio?: string, fim?: string) => void;
}) {
  const router = useRouter();
  const [inicio, setInicio] = useState(painel.inicio);
  const [fim, setFim] = useState(painel.fim);
  const [fluxoInicio, setFluxoInicio] = useState(painel.fluxo.inicio || painel.referencia);
  const [fluxoFim, setFluxoFim] = useState(painel.fluxo.fim || painel.referencia);
  const [resultadoAberto, setResultadoAberto] = useState(false);
  const [diaFluxo, setDiaFluxo] = useState<string | null>(null);
  const base = `/loja/${slug}/financeiro`;
  const evolucao = painel.evolucao.map((ponto) => ({
    ...ponto,
    nome: mesCurto(ponto.mes),
    receitasN: Number(ponto.receitas),
    despesasN: Number(ponto.despesas),
    resultadoN: Number(ponto.resultado),
  }));
  const fluxo = painel.fluxo.pontos.map((ponto) => ({ ...ponto, nome: dataCurta(ponto.data), saldoN: Number(ponto.saldo) }));
  const fluxoGrafico = fluxo.length > 0 ? fluxo : [
    { data: painel.referencia, nome: dataCurta(painel.referencia), saldoN: Number(painel.fluxo.saldo_atual || 0), itens: [] },
  ];
  const evolucaoZerada = evolucao.every((ponto) => ponto.receitasN === 0 && ponto.despesasN === 0 && ponto.resultadoN === 0);
  const tetoEvolucao = tetoEixo(evolucao.flatMap((ponto) => [ponto.receitasN, ponto.despesasN, ponto.resultadoN]));
  const saldosFluxo = fluxoGrafico.map((ponto) => ponto.saldoN);
  const fluxoMin = Math.min(0, ...saldosFluxo);
  const fluxoMax = Math.max(0, ...saldosFluxo);
  const tetoFluxo = tetoEixo([fluxoMax, Math.abs(fluxoMin)]);
  const fatias = painel.composicao.map((item) => ({ ...item, valorN: Number(item.valor), neutro: false }));
  const semMovimento = evolucao.every((ponto) => ponto.receitasN === 0 && ponto.despesasN === 0);
  const fatiasGrafico = fatias.length > 0 ? fatias : [{ categoria: "Sem despesas", valorN: 1, percentual: "0", neutro: true }];
  const vencimentosVisiveis = painel.vencimentos.slice(0, 8);
  const pontoSelecionado = fluxoGrafico.find((ponto) => ponto.data === diaFluxo);
  const criterioPeriodo = `periodo=personalizado&inicio=${painel.inicio}&fim=${painel.fim}&tipo_data=realizacao&obrigacao=realizado`;
  const ir = (href: string) => {
    if (!painel.demonstracao) {
      router.push(href);
      return;
    }
    router.push(href.includes("?") ? `${href}&demonstracao=1` : `${href}?demonstracao=1`);
  };

  const abrirReceitas = () => ir(`${base}/lancamentos?tipo=receita&${criterioPeriodo}`);
  const abrirDespesas = () => ir(`${base}/lancamentos?tipo=despesa&${criterioPeriodo}`);
  const abrirCategoria = (fatia: FatiaDespesa) => {
    const extra = fatia.categoria_id ? `&categoria_id=${fatia.categoria_id}` : `&busca=${encodeURIComponent(fatia.categoria)}`;
    ir(`${base}/lancamentos?tipo=despesa&${criterioPeriodo}${extra}`);
  };
  const abrirMes = (mes: string) => {
    ir(`${base}/lancamentos?periodo=personalizado&inicio=${mes}-01&fim=${fimMes(mes)}&tipo_data=realizacao&obrigacao=realizado`);
  };

  const gradienteFluxo = useMemo(() => {
    if (fluxoMax <= 0) return { positivo: 0, negativo: 0 };
    if (fluxoMin >= 0) return { positivo: 1, negativo: 1 };
    const corte = fluxoMax / (fluxoMax - fluxoMin);
    return { positivo: corte, negativo: corte };
  }, [fluxoMax, fluxoMin]);

  return (
    <div className="min-w-0 space-y-3 overflow-x-hidden pb-28 lg:pb-0">
      <section className="relative min-h-[5.75rem] overflow-hidden rounded-3xl bg-[#0B3A4A] text-white shadow-sm sm:min-h-[6.25rem]">
        <div className="absolute inset-y-0 right-0 w-[58%] sm:w-[48%]" aria-hidden>
          <img src="/financeiro/banner.jpg" alt="" className="h-full w-full object-cover object-right" />
          <div className="absolute inset-0 bg-gradient-to-r from-[#0B3A4A] via-[#0B3A4A]/60 to-transparent" />
        </div>
        <div className="relative z-10 flex flex-col gap-3 p-3 sm:flex-row sm:items-center sm:justify-between sm:p-4">
          <div className="min-w-0 sm:max-w-[58%]">
            <p className="text-xl font-bold sm:text-2xl">{saudacao()}</p>
            <p className="mt-0.5 text-sm text-cyan-50">{frasePerfilFinanceiro(perfil)}</p>
            {periodo === "personalizado" && (
              <div className="mt-2 flex flex-wrap gap-2 text-slate-800">
                <CampoDataFinanceira rotulo="Início" valor={inicio} onChange={setInicio} className="rounded-lg px-2 py-1 text-sm" />
                <CampoDataFinanceira rotulo="Fim" valor={fim} onChange={setFim} className="rounded-lg px-2 py-1 text-sm" />
                <button type="button" className="rounded-lg bg-white px-3 py-1 text-sm font-semibold text-slate-800" onClick={() => onPeriodo("personalizado", inicio, fim)}>Aplicar</button>
              </div>
            )}
          </div>
          <label className="inline-flex w-fit items-center gap-2 rounded-full bg-white px-3 py-1.5 text-sm text-slate-800 shadow">
            <CalendarDays className="h-4 w-4 text-emerald-600" />
            <span className="text-xs font-medium text-slate-500">Período</span>
            <select className="bg-transparent font-semibold outline-none" value={periodo} onChange={(e) => onPeriodo(e.target.value as PeriodoFinanceiro)} aria-label="Período">
              {PERIODOS.map((opcao) => <option key={opcao.id} value={opcao.id}>{opcao.rotulo}</option>)}
            </select>
          </label>
        </div>
      </section>

      <section className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        <CardIndicador titulo="Receitas do período" valor={dinheiro(painel.receitas)} detalhe={variacaoTexto(painel.receitas_variacao)} tom="border-emerald-200 bg-emerald-50 text-emerald-950" icone={<ArrowUpRight className="h-5 w-5 text-emerald-600" />} onClick={abrirReceitas} />
        <CardIndicador titulo="Despesas do período" valor={dinheiro(painel.despesas)} detalhe={variacaoTexto(painel.despesas_variacao)} tom="border-rose-200 bg-rose-50 text-rose-950" icone={<ArrowDownRight className="h-5 w-5 text-rose-600" />} onClick={abrirDespesas} />
        <CardIndicador titulo="Saldo disponível" valor={dinheiro(painel.saldo)} detalhe={`Em ${painel.contas} ${painel.contas === 1 ? "conta" : "contas"}`} tom="border-sky-200 bg-sky-50 text-sky-950" icone={<Wallet className="h-5 w-5 text-sky-600" />} valorClasse={classeSaldo(painel.saldo)} onClick={() => ir(`${base}/contas`)} />
        <CardIndicador titulo="Resultado do período" valor={dinheiro(painel.resultado)} detalhe={painel.margem ? `Margem: ${painel.margem.replace(".", ",")}%` : "Sem margem neste período"} tom="border-violet-200 bg-violet-50 text-violet-950" icone={<Sparkles className="h-5 w-5 text-violet-600" />} onClick={() => setResultadoAberto(true)} />
      </section>

      <section className="grid items-start gap-3 md:grid-cols-5">
        <article className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4 md:col-span-3">
          <div className="mb-1 flex items-center justify-between gap-2">
            <h2 className="font-semibold">Evolução financeira</h2>
            <span className="text-[11px] text-slate-500">Toque no mês para consultar</span>
          </div>
          {semMovimento && <p className="text-xs text-slate-500">{vazio ? "Não há contas nem lançamentos neste período." : "Nenhuma movimentação neste período."}</p>}
          <div className="h-44 min-w-0 sm:h-52">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={evolucao} onClick={(estado) => { const mes = estado?.activePayload?.[0]?.payload?.mes; if (mes) abrirMes(String(mes)); }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="nome" fontSize={12} />
                <YAxis fontSize={11} width={64} domain={[0, evolucaoZerada ? 1 : tetoEvolucao]} tickFormatter={(valor) => eixoReais(Number(valor))} />
                <Tooltip content={<TooltipEvolucao />} />
                <Bar dataKey="receitasN" name="Receitas" fill="#22C55E" radius={[6, 6, 0, 0]} cursor="pointer" />
                <Bar dataKey="despesasN" name="Despesas" fill="#F43F5E" radius={[6, 6, 0, 0]} cursor="pointer" />
                <Line dataKey="resultadoN" name="Resultado" stroke="#2563EB" strokeWidth={2} dot={{ r: 3 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-1 flex flex-wrap justify-center gap-4 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />Receitas</span>
            <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm bg-rose-500" />Despesas</span>
            <span className="inline-flex items-center gap-1"><span className="h-0.5 w-4 bg-blue-600" />Resultado</span>
          </div>
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4 md:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-semibold">Composição das despesas</h2>
            <button type="button" className="text-xs font-semibold text-emerald-700" onClick={abrirDespesas}>Ver detalhes</button>
          </div>
          {fatias.length === 0 ? (
            <p className="py-10 text-center text-sm text-slate-500">Nenhuma despesa realizada neste período.</p>
          ) : (
            <div className="grid items-center gap-3 sm:grid-cols-[auto_1fr]">
              <DonutDespesas fatias={fatiasGrafico} total={painel.despesas} onFatia={abrirCategoria} />
              <ul className="max-h-44 space-y-1 overflow-y-auto text-sm">
                {fatias.map((fatia, indice) => (
                  <li key={`${fatia.categoria}-${indice}`}>
                    <button type="button" className="flex w-full items-center gap-2 text-left hover:underline" onClick={() => abrirCategoria(fatia)}>
                      <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: CORES[indice % CORES.length] }} />
                      <span className="min-w-0 flex-1 truncate">{fatia.categoria}</span>
                      <span className="shrink-0 text-slate-500">{fatia.percentual.replace(".", ",")}%</span>
                      <span className="hidden shrink-0 font-medium text-slate-700 md:inline">{dinheiro(fatia.valor)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </article>
      </section>

      <section className="grid items-start gap-3 md:grid-cols-2 xl:grid-cols-3">
        <article className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4">
          <h2 className="mb-1 font-semibold">Contas em aberto</h2>
          <p className="mb-2 text-[11px] text-slate-500">{painel.aberto.base || "Todas as obrigações em aberto, sem o recorte do período."}</p>
          {[
            [CreditCard, "A pagar", painel.aberto.pagar, `${base}/pagar?obrigacao=aberto`, "text-rose-600"],
            [ArrowDownRight, "A receber", painel.aberto.receber, `${base}/receber?obrigacao=aberto`, "text-emerald-600"],
            [Landmark, "Faturas do cartão", painel.aberto.cartao, `${base}/faturas`, "text-violet-600"],
          ].map(([Icone, rotulo, valor, href, cor]) => {
            const Icon = Icone as typeof CreditCard;
            return (
              <button key={String(rotulo)} type="button" onClick={() => ir(String(href))} className="flex w-full items-center gap-3 rounded-xl px-2 py-2 text-left hover:bg-slate-50">
                <Icon className={`h-4 w-4 ${cor}`} />
                <span className="flex-1 text-sm">{String(rotulo)}</span>
                <span className="font-semibold">{dinheiro(String(valor))}</span>
                <ChevronRight className="h-4 w-4 text-slate-400" />
              </button>
            );
          })}
          {Number(painel.aberto.vencido) > 0 && <p className="mt-2 rounded-lg bg-rose-50 px-2 py-1 text-xs text-rose-700">Vencido: {dinheiro(painel.aberto.vencido)}</p>}
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-semibold">Saldo por conta</h2>
            <button type="button" className="text-xs font-semibold text-emerald-700" onClick={() => ir(`${base}/contas`)}>Ver todas</button>
          </div>
          <p className="mb-2 text-[11px] text-slate-500">Somente movimentações realizadas · {dataCurta(painel.referencia)}</p>
          {painel.saldos.length === 0 ? <p className="text-sm text-slate-500">Nenhuma conta cadastrada.</p> : (
            <div className={painel.saldos.length > 6 ? "max-h-72 overflow-y-auto" : ""}>
              {painel.saldos.map((conta) => (
                <button key={conta.id} type="button" onClick={() => ir(`${base}/contas?conta=${conta.id}`)} className="flex w-full items-center gap-2 border-b border-slate-100 py-2 text-left text-sm last:border-0 hover:bg-slate-50">
                  <MarcaInstituicao codigo={conta.instituicao_codigo || ""} nome={conta.instituicao || conta.nome} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{conta.nome}</span>
                    <span className="block truncate text-xs text-slate-500">{conta.instituicao || "Instituição não informada"}</span>
                  </span>
                  <span className={`font-semibold ${classeSaldo(conta.saldo)}`}>{dinheiro(conta.saldo)}</span>
                </button>
              ))}
            </div>
          )}
          <p className={`mt-2 rounded-xl bg-emerald-50 px-3 py-2 text-right text-sm font-bold ${classeSaldo(painel.saldo)}`}>Saldo total {dinheiro(painel.saldo)}</p>
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4 md:col-span-2 xl:col-span-1">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-semibold">Próximos vencimentos</h2>
            <button type="button" className="text-xs font-semibold text-emerald-700" onClick={() => ir(`${base}/lancamentos?periodo=todos&tipo_data=vencimento&obrigacao=aberto`)}>Ver todos</button>
          </div>
          <p className="mb-2 text-[11px] text-slate-500">{painel.vencimentos_horizonte || `Próximos 30 dias e vencidos em aberto · referência ${dataCurta(painel.referencia)}`}</p>
          {painel.vencimentos.length === 0 ? <p className="text-sm text-slate-500">Nenhum vencimento em aberto nos próximos 30 dias.</p> : (
            <div className={painel.vencimentos.length > 4 ? "max-h-72 space-y-2 overflow-y-auto" : "space-y-2"}>
              {vencimentosVisiveis.map((item) => (
                <button
                  key={`${item.fatura_id || item.id || item.descricao}-${item.vencimento}`}
                  type="button"
                  onClick={() => item.fatura_id ? ir(`${base}/faturas?fatura=${item.fatura_id}`) : item.id && ir(`${base}/lancamentos?lancamento=${item.id}`)}
                  className={`flex w-full items-center gap-2 rounded-xl px-2 py-2 text-left text-sm ${item.vencido ? "bg-rose-100 ring-1 ring-rose-200" : item.tipo === "receita" ? "bg-emerald-50" : item.tipo === "fatura" ? "bg-violet-50" : "bg-rose-50"}`}
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{item.descricao}</p>
                    <p className="truncate text-xs text-slate-500">{[item.categoria, item.subcategoria].filter(Boolean).join(" · ") || "Sem categoria"}</p>
                    <p className="text-xs text-slate-500">Venc. {dataBr(item.vencimento)}</p>
                  </div>
                  <div className="shrink-0 text-right">
                    <span className={`block rounded-full px-2 py-0.5 text-[11px] font-semibold ${item.vencido ? "bg-rose-600 text-white" : "bg-white/80 text-slate-700"}`}>
                      {rotuloVencimento(item.dias, item.vencido, item.vencimento, painel.referencia)}
                    </span>
                    <span className={`mt-1 block font-semibold ${item.tipo === "receita" ? "text-emerald-700" : "text-rose-700"}`}>{dinheiro(item.valor)}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </article>
      </section>

      <article className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h2 className="font-semibold">Fluxo de caixa</h2>
            <p className="text-xs text-slate-500">Projeção independente do período do dashboard. Faturas do cartão entram pelo saldo em aberto, sem repetir as compras.</p>
          </div>
          <div className="flex max-w-full flex-wrap gap-1">
            {FLUXOS.map((opcao) => (
              <button
                key={opcao.id}
                type="button"
                onClick={() => onFluxoPeriodo(opcao.id, fluxoInicio, fluxoFim)}
                className={`rounded-full px-2.5 py-1 text-xs font-semibold ${fluxoPeriodo === opcao.id ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-700"}`}
              >
                {opcao.rotulo}
              </button>
            ))}
          </div>
        </div>
        {fluxoPeriodo === "personalizado" && (
          <div className="mt-2 flex flex-wrap gap-2">
            <CampoDataFinanceira rotulo="Início da projeção" valor={fluxoInicio} onChange={setFluxoInicio} className="rounded-lg px-2 py-1 text-sm" />
            <CampoDataFinanceira rotulo="Fim da projeção" valor={fluxoFim} onChange={setFluxoFim} className="rounded-lg px-2 py-1 text-sm" />
            <button type="button" className="rounded-lg bg-slate-900 px-3 py-1 text-sm font-semibold text-white" onClick={() => onFluxoPeriodo("personalizado", fluxoInicio, fluxoFim)}>Aplicar</button>
          </div>
        )}
        {Number(painel.fluxo.faturas_vencidas || painel.aberto.faturas_vencidas || 0) > 0 && (
          <p className="mt-2 rounded-lg bg-rose-50 px-2 py-1 text-xs text-rose-700">Faturas vencidas, fora da projeção: {dinheiro(painel.fluxo.faturas_vencidas || painel.aberto.faturas_vencidas || "0")}</p>
        )}
        {fluxo.length === 0 && <p className="text-xs text-slate-500">Sem projeção: não há lançamentos previstos. A linha mostra o saldo atual, sem valores inventados.</p>}
        <div className="mt-2 h-44 min-w-0 sm:h-52">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={fluxoGrafico} onClick={(estado) => { const data = estado?.activePayload?.[0]?.payload?.data; if (data) setDiaFluxo(String(data)); }}>
              <defs>
                <linearGradient id="fluxoSaldo" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#16A34A" stopOpacity={0.35} />
                  <stop offset={`${Math.round(gradienteFluxo.positivo * 100)}%`} stopColor="#16A34A" stopOpacity={0.12} />
                  <stop offset={`${Math.round(gradienteFluxo.negativo * 100)}%`} stopColor="#E11D48" stopOpacity={0.18} />
                  <stop offset="100%" stopColor="#E11D48" stopOpacity={0.35} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="nome" fontSize={11} interval="preserveStartEnd" minTickGap={16} />
              <YAxis fontSize={11} width={64} domain={[fluxoMin < 0 ? -tetoFluxo : 0, tetoFluxo]} tickFormatter={(valor) => eixoReais(Number(valor))} />
              <Tooltip content={<TooltipFluxo />} />
              <Area type="stepAfter" dataKey="saldoN" name="Saldo projetado" stroke={fluxoMin < 0 ? "#E11D48" : "#16A34A"} fill="url(#fluxoSaldo)" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-3 lg:grid-cols-5">
          <p className="rounded-xl bg-slate-50 px-3 py-2">Saldo atual<br /><strong className={classeSaldo(painel.fluxo.saldo_atual)}>{dinheiro(painel.fluxo.saldo_atual)}</strong></p>
          <p className="rounded-xl bg-slate-50 px-3 py-2">Recebimentos previstos<br /><strong className="text-emerald-700">{dinheiro(painel.fluxo.recebimentos)}</strong></p>
          <p className="rounded-xl bg-slate-50 px-3 py-2">Pagamentos previstos<br /><strong className="text-rose-700">{dinheiro(painel.fluxo.pagamentos)}</strong></p>
          <p className="rounded-xl bg-slate-50 px-3 py-2">Menor saldo projetado<br /><strong className={classeSaldo(painel.fluxo.menor_saldo)}>{dinheiro(painel.fluxo.menor_saldo)}</strong><span className="mt-0.5 block text-slate-500">{painel.fluxo.menor_saldo_data ? dataBr(painel.fluxo.menor_saldo_data) : ""}</span></p>
          <p className="rounded-xl bg-slate-50 px-3 py-2">Saldo projetado ao final<br /><strong className={classeSaldo(painel.fluxo.saldo_projetado)}>{dinheiro(painel.fluxo.saldo_projetado)}</strong></p>
        </div>
      </article>

      {resultadoAberto && (
        <JanelaFinanceira titulo="Resultado do período" onFechar={() => setResultadoAberto(false)} estreita>
          <p className="text-sm text-slate-600">Receitas realizadas menos despesas realizadas, pela data de pagamento, no período {dataBr(painel.inicio)} a {dataBr(painel.fim)}.</p>
          <dl className="mt-3 space-y-2 text-sm">
            <div className="flex justify-between rounded-xl bg-emerald-50 px-3 py-2"><dt>Receitas</dt><dd className="font-semibold text-emerald-800">{dinheiro(painel.receitas)}</dd></div>
            <div className="flex justify-between rounded-xl bg-rose-50 px-3 py-2"><dt>Despesas</dt><dd className="font-semibold text-rose-800">{dinheiro(painel.despesas)}</dd></div>
            <div className="flex justify-between rounded-xl bg-violet-50 px-3 py-2"><dt>Resultado</dt><dd className="font-semibold text-violet-900">{dinheiro(painel.resultado)}</dd></div>
          </dl>
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" className="rounded-xl bg-emerald-600 px-3 py-2 text-sm font-semibold text-white" onClick={abrirReceitas}>Ver receitas</button>
            <button type="button" className="rounded-xl bg-rose-600 px-3 py-2 text-sm font-semibold text-white" onClick={abrirDespesas}>Ver despesas</button>
          </div>
        </JanelaFinanceira>
      )}

      {pontoSelecionado && (
        <JanelaFinanceira titulo={`Projeção em ${dataBr(pontoSelecionado.data)}`} onFechar={() => setDiaFluxo(null)} estreita>
          <p className={`text-sm font-semibold ${classeSaldo(pontoSelecionado.saldoN)}`}>Saldo projetado: {dinheiro(pontoSelecionado.saldoN)}</p>
          {(pontoSelecionado.itens || []).length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">Nenhuma receita, despesa ou fatura prevista nesta data.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {(pontoSelecionado.itens || []).map((item, indice) => (
                <li key={`${item.tipo}-${item.id || item.fatura_id || indice}`}>
                  <button
                    type="button"
                    className="flex w-full items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-left text-sm"
                    onClick={() => item.fatura_id ? ir(`${base}/faturas?fatura=${item.fatura_id}`) : item.id && ir(`${base}/lancamentos?lancamento=${item.id}`)}
                  >
                    <span>{item.descricao}<span className="block text-xs text-slate-500">{item.tipo === "fatura" ? "Fatura do cartão" : item.tipo === "receita" ? "Receita prevista" : "Despesa prevista"}</span></span>
                    <strong>{dinheiro(item.valor)}</strong>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </JanelaFinanceira>
      )}
    </div>
  );
}
