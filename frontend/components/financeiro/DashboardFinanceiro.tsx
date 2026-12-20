"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Area, AreaChart, Bar, CartesianGrid, Cell, ComposedChart, Legend, Line, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowDownRight, ArrowUpRight, CalendarDays, CreditCard, Landmark, Sparkles, Wallet } from "lucide-react";
import { dataCurta, dinheiro, mesCurto, PERIODOS, type PainelFinanceiro, type PeriodoFinanceiro, saudacao, variacaoTexto } from "@/lib/financeiro-tipos";

const CORES = ["#F59E0B", "#3B82F6", "#22C55E", "#A855F7", "#94A3B8"];

function CardIndicador({ titulo, valor, detalhe, tom, icone }: { titulo: string; valor: string; detalhe: string; tom: string; icone: React.ReactNode }) {
  return (
    <article className={`rounded-2xl border bg-white p-4 shadow-sm ${tom}`}>
      <div className="mb-3 flex items-center justify-between">
        <p className="text-sm font-medium text-slate-600">{titulo}</p>
        <span className="rounded-xl bg-white/80 p-2 shadow-sm">{icone}</span>
      </div>
      <p className="text-xl font-bold tracking-tight sm:text-2xl">{valor}</p>
      <p className="mt-1 text-xs text-slate-500">{detalhe}</p>
    </article>
  );
}

export function DashboardFinanceiro({ slug, painel, periodo, onPeriodo, vazio }: { slug: string; painel: PainelFinanceiro; periodo: PeriodoFinanceiro; onPeriodo: (p: PeriodoFinanceiro) => void; vazio: boolean }) {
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
  const fatias = painel.composicao.map((item) => ({ ...item, valorN: Number(item.valor) }));

  return (
    <div className="min-w-0 space-y-4">
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-[#0B3A4A] via-[#0E7490] to-[#14B8A6] p-5 text-white shadow-sm sm:p-7">
        <div className="relative z-10 max-w-xl">
          <p className="text-2xl font-bold sm:text-3xl">{saudacao()}</p>
          <p className="mt-1 text-sm text-cyan-50 sm:text-base">Acompanhe a saúde financeira da sua empresa.</p>
        </div>
        <div className="pointer-events-none absolute right-6 top-4 hidden h-24 w-40 items-end justify-center gap-2 sm:flex" aria-hidden>
          <div className="h-16 w-20 rounded-lg bg-slate-900/80" />
          <div className="h-14 w-8 rounded-full bg-emerald-300/90" />
        </div>
        <label className="relative z-10 mt-5 inline-flex items-center gap-2 rounded-full bg-white px-3 py-2 text-sm text-slate-800 shadow">
          <CalendarDays className="h-4 w-4 text-emerald-600" />
          <span className="text-xs font-medium text-slate-500">Período</span>
          <select className="bg-transparent font-semibold outline-none" value={periodo} onChange={(e) => onPeriodo(e.target.value as PeriodoFinanceiro)} aria-label="Período">
            {PERIODOS.map((opcao) => <option key={opcao.id} value={opcao.id}>{opcao.rotulo}</option>)}
          </select>
        </label>
        {periodo === "personalizado" && (
          <div className="relative z-10 mt-3 flex flex-wrap gap-2 text-slate-800">
            <input type="date" value={inicio} onChange={(e) => setInicio(e.target.value)} className="rounded-lg px-2 py-1 text-sm" aria-label="Início" />
            <input type="date" value={fim} onChange={(e) => setFim(e.target.value)} className="rounded-lg px-2 py-1 text-sm" aria-label="Fim" />
          </div>
        )}
      </section>

      <section className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <CardIndicador titulo="Receitas do período" valor={dinheiro(painel.receitas)} detalhe={variacaoTexto(painel.receitas_variacao) + " vs. período anterior"} tom="border-emerald-100" icone={<ArrowUpRight className="h-5 w-5 text-emerald-600" />} />
        <CardIndicador titulo="Despesas do período" valor={dinheiro(painel.despesas)} detalhe={variacaoTexto(painel.despesas_variacao) + " vs. período anterior"} tom="border-rose-100" icone={<ArrowDownRight className="h-5 w-5 text-rose-600" />} />
        <CardIndicador titulo="Saldo disponível" valor={dinheiro(painel.saldo)} detalhe={`Em ${painel.contas} ${painel.contas === 1 ? "conta" : "contas"} · posição em ${dataCurta(painel.referencia)}`} tom="border-sky-100" icone={<Wallet className="h-5 w-5 text-sky-600" />} />
        <CardIndicador titulo="Resultado do período" valor={dinheiro(painel.resultado)} detalhe={painel.margem ? `Margem: ${painel.margem.replace(".", ",")}%` : "Sem margem neste período"} tom="border-violet-100" icone={<Sparkles className="h-5 w-5 text-violet-600" />} />
      </section>

      <section className="grid gap-3 xl:grid-cols-5">
        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm xl:col-span-3">
          <h2 className="font-semibold">Evolução financeira</h2>
          <div className="h-64 min-w-0 overflow-hidden">
            {vazio ? <p className="pt-16 text-center text-sm text-slate-500">Nenhuma movimentação realizada neste período.</p> : (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={evolucao}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="nome" fontSize={12} />
                  <YAxis fontSize={11} width={48} />
                  <Tooltip formatter={(valor) => dinheiro(Number(valor))} />
                  <Legend />
                  <Bar dataKey="receitasN" name="Receitas" fill="#22C55E" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="despesasN" name="Despesas" fill="#F43F5E" radius={[6, 6, 0, 0]} />
                  <Line dataKey="resultadoN" name="Resultado" stroke="#2563EB" strokeWidth={2} dot={false} />
                </ComposedChart>
              </ResponsiveContainer>
            )}
          </div>
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm xl:col-span-2">
          <h2 className="font-semibold">Composição das despesas</h2>
          {vazio || fatias.length === 0 ? <p className="pt-16 text-center text-sm text-slate-500">Sem despesas realizadas neste período.</p> : (
            <div className="grid items-center gap-2 sm:grid-cols-2">
              <div className="h-52 min-w-0 overflow-hidden">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={fatias} dataKey="valorN" nameKey="categoria" innerRadius={48} outerRadius={72} onClick={(fatia) => router.push(`${base}/lancamentos?categoria=${encodeURIComponent(fatia.categoria)}`)}>
                      {fatias.map((fatia, indice) => <Cell key={fatia.categoria} fill={CORES[indice % CORES.length]} className="cursor-pointer" />)}
                    </Pie>
                    <Tooltip formatter={(valor) => dinheiro(Number(valor))} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <ul className="space-y-1 text-sm">
                <li className="font-semibold">{dinheiro(painel.despesas)}</li>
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
          )}
        </article>
      </section>

      <section className="grid gap-3 lg:grid-cols-3">
        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="mb-3 font-semibold">Contas em aberto</h2>
          {[
            [CreditCard, "A pagar", painel.aberto.pagar, `${base}/pagar`, "text-rose-600"],
            [ArrowDownRight, "A receber", painel.aberto.receber, `${base}/receber`, "text-emerald-600"],
            [CreditCard, "Fatura do cartão", painel.aberto.cartao, `${base}/cartoes`, "text-violet-600"],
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
          <p className="mb-2 text-[11px] text-slate-500">Referência {dataCurta(painel.referencia)}</p>
          {painel.vencimentos.length === 0 ? <p className="text-sm text-slate-500">Nenhum vencimento em aberto.</p> : painel.vencimentos.map((item) => (
            <div key={`${item.descricao}-${item.vencimento}`} className={`mb-2 flex items-center gap-2 rounded-xl px-2 py-2 text-sm ${item.vencido ? "bg-rose-50" : "bg-amber-50/60"}`}>
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{item.descricao}</p>
                <p className="text-xs text-slate-500">{item.categoria} · {dataCurta(item.vencimento)} · {item.vencido ? "Vencido" : "A vencer"}</p>
              </div>
              <span className="font-semibold">{dinheiro(item.valor)}</span>
            </div>
          ))}
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="font-semibold">Saldo por conta</h2>
          <p className="mb-2 text-[11px] text-slate-500">Somente movimentações realizadas · {dataCurta(painel.referencia)}</p>
          {painel.saldos.length === 0 ? <p className="text-sm text-slate-500">Nenhuma conta cadastrada.</p> : painel.saldos.map((conta) => (
            <div key={conta.id} className="flex items-center gap-2 border-b border-slate-100 py-2 text-sm last:border-0">
              <Landmark className="h-4 w-4 text-sky-600" />
              <span className="min-w-0 flex-1 truncate">{conta.nome}{conta.instituicao ? ` · ${conta.instituicao}` : ""}</span>
              <span className="font-semibold">{dinheiro(conta.saldo)}</span>
            </div>
          ))}
          <p className="mt-2 text-right text-sm font-bold">Saldo total {dinheiro(painel.saldo)}</p>
        </article>
      </section>

      <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="font-semibold">Fluxo de caixa (próximos 30 dias)</h2>
        <p className="text-xs text-slate-500">Projeção a partir de {dataCurta(painel.referencia)}. O fluxo realizado entra em uma próxima etapa.</p>
        <div className="h-52 min-w-0 overflow-hidden">
          {fluxo.length === 0 ? <p className="pt-12 text-center text-sm text-slate-500">Sem projeção: não há saldo nem lançamentos previstos.</p> : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={fluxo}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="nome" fontSize={12} />
                <YAxis fontSize={11} width={48} />
                <Tooltip formatter={(valor) => dinheiro(Number(valor))} />
                <Area dataKey="saldoN" name="Saldo projetado" stroke="#16A34A" fill="#BBF7D0" />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
        <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
          <p>Saldo atual<br /><strong>{dinheiro(painel.fluxo.saldo_atual)}</strong></p>
          <p>Recebimentos<br /><strong className="text-emerald-700">{dinheiro(painel.fluxo.recebimentos)}</strong></p>
          <p>Pagamentos<br /><strong className="text-rose-700">{dinheiro(painel.fluxo.pagamentos)}</strong></p>
          <p>Saldo projetado<br /><strong>{dinheiro(painel.fluxo.saldo_projetado)}</strong></p>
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
