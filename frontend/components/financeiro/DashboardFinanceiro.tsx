"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Area, AreaChart, Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowDownRight, ArrowUpRight, CalendarDays, CreditCard, Sparkles, Wallet } from "lucide-react";
import { MarcaInstituicao } from "./ContaFormulario";
import { CampoDataFinanceira } from "./CampoDataFinanceira";
import { dataCurta, dinheiro, mesCurto, PERIODOS, type PainelFinanceiro, type PeriodoFinanceiro, saudacao, variacaoTexto } from "@/lib/financeiro-tipos";
import { classeSaldo } from "@/lib/saldo-financeiro";
import { frasePerfilFinanceiro } from "@/lib/loja-tipo";

const CORES = ["#F59E0B", "#3B82F6", "#22C55E", "#A855F7", "#94A3B8"];

function tetoEixo(valores: number[]): number {
  const maximo = Math.max(0, ...valores);
  if (maximo <= 0) return 1;
  const passo = maximo <= 50 ? 10 : maximo <= 200 ? 50 : maximo <= 1000 ? 100 : 500;
  return Math.ceil(maximo / passo) * passo;
}

function DonutDespesas({ fatias, total, onFatia }: { fatias: { categoria: string; valorN: number; percentual: string; neutro: boolean }[]; total: string; onFatia: (categoria: string) => void }) {
  const raio = 52;
  const circ = 2 * Math.PI * raio;
  const soma = fatias.reduce((acc, fatia) => acc + fatia.valorN, 0);
  let acumulado = 0;
  return (
    <div className="relative mx-auto h-40 w-40 sm:h-48 sm:w-48">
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
              key={fatia.categoria}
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
              onClick={() => { if (!fatia.neutro) onFatia(fatia.categoria); }}
            />
          );
        })}
      </svg>
      <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
        <span className="text-sm font-bold text-slate-800">{dinheiro(total)}</span>
      </div>
    </div>
  );
}

function CardIndicador({ titulo, valor, detalhe, tom, icone, valorClasse }: { titulo: string; valor: string; detalhe: string; tom: string; icone: React.ReactNode; valorClasse?: string }) {
  return (
    <article className={`rounded-2xl border p-3 shadow-sm sm:p-4 ${tom}`}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="text-sm font-medium">{titulo}</p>
        <span className="rounded-2xl bg-white/80 p-2 shadow-sm">{icone}</span>
      </div>
      <p className={`text-2xl font-bold tracking-tight sm:text-3xl ${valorClasse || ""}`}>{valor}</p>
      <p className="mt-1 text-xs opacity-80">{detalhe}</p>
    </article>
  );
}

function isoMaisDias(iso: string, dias: number): string {
  const [ano, mes, dia] = iso.slice(0, 10).split("-").map(Number);
  const data = new Date(Date.UTC(ano, (mes || 1) - 1, dia || 1));
  data.setUTCDate(data.getUTCDate() + dias);
  const m = String(data.getUTCMonth() + 1).padStart(2, "0");
  const d = String(data.getUTCDate()).padStart(2, "0");
  return `${data.getUTCFullYear()}-${m}-${d}`;
}

function eixoReais(valor: number): string {
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
    notation: Math.abs(valor) >= 10000 ? "compact" : "standard",
    maximumFractionDigits: Math.abs(valor) >= 10000 ? 1 : 0,
  }).format(valor);
}

export function DashboardFinanceiro({ slug, painel, periodo, onPeriodo, vazio, perfil = "" }: { slug: string; painel: PainelFinanceiro; periodo: PeriodoFinanceiro; onPeriodo: (p: PeriodoFinanceiro) => void; vazio: boolean; perfil?: string }) {
  const router = useRouter();
  const [inicio, setInicio] = useState(painel.inicio);
  const [fim, setFim] = useState(painel.fim);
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
    { nome: dataCurta(painel.referencia), saldoN: Number(painel.fluxo.saldo_atual) },
    { nome: dataCurta(isoMaisDias(painel.referencia, 30)), saldoN: Number(painel.fluxo.saldo_atual) },
  ];
  const evolucaoZerada = evolucao.every((ponto) => ponto.receitasN === 0 && ponto.despesasN === 0 && ponto.resultadoN === 0);
  const tetoEvolucao = tetoEixo(evolucao.flatMap((ponto) => [ponto.receitasN, ponto.despesasN, ponto.resultadoN]));
  const fluxoZerado = fluxoGrafico.every((ponto) => ponto.saldoN === 0);
  const fatias = painel.composicao.map((item) => ({ ...item, valorN: Number(item.valor), neutro: false }));
  const semMovimento = evolucao.every((ponto) => ponto.receitasN === 0 && ponto.despesasN === 0);
  const fatiasGrafico = fatias.length > 0 ? fatias : [{ categoria: "Sem despesas", valorN: 1, percentual: "0", neutro: true }];

  return (
    <div className="min-w-0 space-y-4 pb-24 lg:pb-0">
      <section className="relative min-h-[7.5rem] overflow-hidden rounded-3xl bg-[#0B3A4A] text-white shadow-sm">
        <div className="absolute inset-y-0 right-0 hidden w-[48%] sm:block" aria-hidden>
          <img src="/financeiro/banner.jpg" alt="" className="h-full w-full object-cover object-right" />
          <div className="absolute inset-0 bg-gradient-to-r from-[#0B3A4A] via-[#0B3A4A]/55 to-transparent" />
        </div>
        <div className="relative z-10 p-4 sm:w-[58%] sm:p-6">
        <div>
          <p className="text-xl font-bold sm:text-3xl">{saudacao()}</p>
          <p className="mt-1 text-sm text-cyan-50">{frasePerfilFinanceiro(perfil)}</p>
        </div>
        <label className="mt-3 inline-flex items-center gap-2 rounded-full bg-white px-3 py-1.5 text-sm text-slate-800 shadow sm:mt-4">
          <CalendarDays className="h-4 w-4 text-emerald-600" />
          <span className="text-xs font-medium text-slate-500">Período</span>
          <select className="bg-transparent font-semibold outline-none" value={periodo} onChange={(e) => onPeriodo(e.target.value as PeriodoFinanceiro)} aria-label="Período">
            {PERIODOS.map((opcao) => <option key={opcao.id} value={opcao.id}>{opcao.rotulo}</option>)}
          </select>
        </label>
        {periodo === "personalizado" && (
          <div className="relative z-10 mt-3 flex flex-wrap gap-2 text-slate-800">
            <CampoDataFinanceira rotulo="Início" valor={inicio} onChange={setInicio} className="rounded-lg px-2 py-1 text-sm" />
            <CampoDataFinanceira rotulo="Fim" valor={fim} onChange={setFim} className="rounded-lg px-2 py-1 text-sm" />
          </div>
        )}
        </div>
      </section>

      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <CardIndicador titulo="Receitas do período" valor={dinheiro(painel.receitas)} detalhe={variacaoTexto(painel.receitas_variacao)} tom="border-emerald-200 bg-emerald-50 text-emerald-950" icone={<ArrowUpRight className="h-6 w-6 text-emerald-600" />} />
        <CardIndicador titulo="Despesas do período" valor={dinheiro(painel.despesas)} detalhe={variacaoTexto(painel.despesas_variacao)} tom="border-rose-200 bg-rose-50 text-rose-950" icone={<ArrowDownRight className="h-6 w-6 text-rose-600" />} />
        <CardIndicador titulo="Saldo disponível" valor={dinheiro(painel.saldo)} detalhe={`Em ${painel.contas} ${painel.contas === 1 ? "conta" : "contas"} · posição em ${dataCurta(painel.referencia)}`} tom="border-sky-200 bg-sky-50 text-sky-950" icone={<Wallet className="h-6 w-6 text-sky-600" />} valorClasse={classeSaldo(painel.saldo)} />
        <CardIndicador titulo="Resultado do período" valor={dinheiro(painel.resultado)} detalhe={painel.margem ? `Margem: ${painel.margem.replace(".", ",")}%` : "Sem margem neste período"} tom="border-violet-200 bg-violet-50 text-violet-950" icone={<Sparkles className="h-6 w-6 text-violet-600" />} />
      </section>

      <section className="grid gap-3 lg:grid-cols-5">
        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-3">
          <h2 className="font-semibold">Evolução financeira</h2>
          {semMovimento && <p className="text-xs text-slate-500">{vazio ? "Não há contas nem lançamentos neste período." : "Nenhuma movimentação neste período."}</p>}
          <div className="h-40 min-w-0 overflow-hidden sm:h-52">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={evolucao}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="nome" fontSize={12} />
                  <YAxis fontSize={11} width={72} domain={[0, evolucaoZerada ? 1 : tetoEvolucao]} tickFormatter={(valor) => eixoReais(Number(valor))} />
                  <Tooltip formatter={(valor) => dinheiro(Number(valor))} />
                  <Legend />
                  <Bar dataKey="receitasN" name="Receitas" fill="#22C55E" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="despesasN" name="Despesas" fill="#F43F5E" radius={[6, 6, 0, 0]} />
                  <Line dataKey="resultadoN" name="Resultado" stroke="#2563EB" strokeWidth={2} dot={false} />
                </ComposedChart>
              </ResponsiveContainer>
          </div>
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-2">
          <h2 className="font-semibold">Composição das despesas</h2>
            <div className="grid items-center gap-2 sm:grid-cols-2">
              <DonutDespesas fatias={fatiasGrafico} total={painel.despesas} onFatia={(categoria) => router.push(`${base}/lancamentos?categoria=${encodeURIComponent(categoria)}`)} />
              <ul className="space-y-1 text-sm">
                {fatias.length === 0 && <li className="text-slate-500">Sem despesas registradas</li>}
                {fatias.map((fatia, indice) => (
                  <li key={fatia.categoria}>
                    <button type="button" className="flex w-full items-center gap-2 text-left hover:underline" onClick={() => router.push(`${base}/lancamentos?categoria=${encodeURIComponent(fatia.categoria)}`)}>
                      <span className="h-2.5 w-2.5 rounded-full" style={{ background: CORES[indice % CORES.length] }} />
                      <span className="flex-1">{fatia.categoria}</span>
                      <span className="text-slate-500">{fatia.percentual.replace(".", ",")}%</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
        </article>
      </section>

      <section className="grid gap-3 lg:grid-cols-3">
        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="mb-1 font-semibold">Contas em aberto</h2>
          <p className="mb-3 text-[11px] text-slate-500">{painel.aberto.base || "Todas as obrigações em aberto, sem o recorte do período."}</p>
          {[
            [CreditCard, "A pagar", painel.aberto.pagar, `${base}/pagar`, "text-rose-600"],
            [ArrowDownRight, "A receber", painel.aberto.receber, `${base}/receber`, "text-emerald-600"],
            [CreditCard, "Fatura do cartão", painel.aberto.cartao, `${base}/faturas`, "text-violet-600"],
          ].map(([Icone, rotulo, valor, href, cor]) => {
            const Icon = Icone as typeof CreditCard;
            return (
              <button key={String(rotulo)} type="button" onClick={() => router.push(String(href))} className="flex w-full items-center gap-3 rounded-xl px-2 py-2 text-left hover:bg-slate-50">
                <Icon className={`h-4 w-4 ${cor}`} />
                <span className="flex-1 text-sm">{String(rotulo)}</span>
                <span className="font-semibold">{dinheiro(String(valor))}</span>
              </button>
            );
          })}
          {Number(painel.aberto.vencido) > 0 && <p className="mt-2 rounded-lg bg-rose-50 px-2 py-1 text-xs text-rose-700">Vencido: {dinheiro(painel.aberto.vencido)}</p>}
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">Próximos vencimentos</h2>
            <button type="button" className="text-xs font-semibold text-emerald-700" onClick={() => router.push(`${base}/pagar`)}>Ver todos</button>
          </div>
          <p className="mb-2 text-[11px] text-slate-500">{painel.vencimentos_horizonte || `Próximos 30 dias e vencidos em aberto · referência ${dataCurta(painel.referencia)}`}</p>
          {painel.vencimentos.length === 0 ? <p className="text-sm text-slate-500">Nenhum vencimento em aberto nos próximos 30 dias.</p> : painel.vencimentos.map((item) => (
            <button key={`${item.fatura_id || item.id || item.descricao}-${item.vencimento}`} type="button" onClick={() => item.fatura_id ? router.push(`${base}/faturas`) : item.id && router.push(`${base}/lancamentos?lancamento=${item.id}`)} className={`mb-2 flex w-full items-center gap-2 rounded-xl px-2 py-2 text-left text-sm ${item.tipo === "receita" ? "bg-emerald-50" : item.tipo === "fatura" ? "bg-violet-50" : "bg-rose-50"}`}>
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{item.descricao}</p>
                <p className="text-xs text-slate-500">{item.categoria || "Sem categoria"}</p>
                <p className="text-xs text-slate-500">Vencimento {item.vencimento.slice(8, 10)}/{item.vencimento.slice(5, 7)}/{item.vencimento.slice(0, 4)} · {item.situacao || (item.vencido ? "Vencido" : "Previsto")}</p>
              </div>
              <span className={`font-semibold ${item.tipo === "receita" ? "text-emerald-700" : "text-rose-700"}`}>{dinheiro(item.valor)}</span>
            </button>
          ))}
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="font-semibold">Saldo por conta</h2>
          <p className="mb-2 text-[11px] text-slate-500">Somente movimentações realizadas · {dataCurta(painel.referencia)}</p>
          {painel.saldos.length === 0 ? <p className="text-sm text-slate-500">Nenhuma conta cadastrada.</p> : painel.saldos.map((conta) => (
            <div key={conta.id} className="flex items-center gap-2 border-b border-slate-100 py-2 text-sm last:border-0">
              <MarcaInstituicao codigo={conta.instituicao_codigo || ""} nome={conta.instituicao || conta.nome} />
              <span className="min-w-0 flex-1 truncate">{conta.nome}{conta.instituicao ? ` · ${conta.instituicao}` : ""}</span>
              <span className={`font-semibold ${classeSaldo(conta.saldo)}`}>{dinheiro(conta.saldo)}</span>
            </div>
          ))}
          <p className={`mt-2 text-right text-sm font-bold ${classeSaldo(painel.saldo)}`}>Saldo total {dinheiro(painel.saldo)}</p>
        </article>
      </section>

      <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="font-semibold">Fluxo de caixa (próximos 30 dias)</h2>
        <p className="text-xs text-slate-500">Próximos 30 dias, a partir de {dataCurta(painel.referencia)}. O saldo fica constante até a data de cada vencimento. Faturas do cartão entram pelo saldo em aberto na data de vencimento.</p>
        {Number(painel.fluxo.faturas_vencidas || painel.aberto.faturas_vencidas || 0) > 0 && (
          <p className="mt-2 rounded-lg bg-rose-50 px-2 py-1 text-xs text-rose-700">Faturas vencidas, fora dos próximos 30 dias: {dinheiro(painel.fluxo.faturas_vencidas || painel.aberto.faturas_vencidas || "0")}</p>
        )}
        {fluxo.length === 0 && <p className="text-xs text-slate-500">Sem projeção: não há lançamentos previstos. A linha mostra o saldo atual, sem valores inventados.</p>}
        <div className="h-36 min-w-0 overflow-hidden sm:h-44">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={fluxoGrafico}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="nome" fontSize={12} />
                <YAxis fontSize={11} width={72} domain={fluxoZerado ? [0, 1] : ["auto", "auto"]} ticks={fluxoZerado ? [0] : undefined} tickFormatter={(valor) => eixoReais(Number(valor))} />
                <Tooltip formatter={(valor) => dinheiro(Number(valor))} />
                <Area type="stepAfter" dataKey="saldoN" name="Saldo projetado" stroke="#16A34A" fill="#BBF7D0" />
              </AreaChart>
            </ResponsiveContainer>
        </div>
        <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
          <p>Saldo atual<br /><strong className={classeSaldo(painel.fluxo.saldo_atual)}>{dinheiro(painel.fluxo.saldo_atual)}</strong></p>
          <p>Recebimentos<br /><strong className="text-emerald-700">{dinheiro(painel.fluxo.recebimentos)}</strong></p>
          <p>Pagamentos<br /><strong className="text-rose-700">{dinheiro(painel.fluxo.pagamentos)}</strong></p>
          <p>Saldo projetado<br /><strong className={classeSaldo(painel.fluxo.saldo_projetado)}>{dinheiro(painel.fluxo.saldo_projetado)}</strong></p>
        </div>
      </article>

      <article className="rounded-3xl border border-violet-200 bg-gradient-to-r from-violet-50 to-fuchsia-50 p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="flex items-center gap-2 font-semibold text-violet-900"><Sparkles className="h-4 w-4" /> Análise com Inteligência Artificial</p>
            <p className="mt-1 max-w-3xl text-sm text-violet-800">Em breve, análises das receitas e despesas, identificação de aumento de gastos, sugestões de economia, previsão de fluxo de caixa e recomendações. Nenhuma análise é exibida antes dos dados reais da loja.</p>
          </div>
          <span className="rounded-full bg-white px-4 py-2 text-sm font-medium text-violet-700 shadow-sm">Recurso em desenvolvimento</span>
        </div>
      </article>
    </div>
  );
}
