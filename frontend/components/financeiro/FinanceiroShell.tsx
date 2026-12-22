"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CalendarDays, ChevronDown, HelpCircle, Menu, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { AvisosSino } from "./AvisosSino";
import { menuFinanceiro, MENU_INFERIOR } from "@/lib/financeiro-menu";
import { tituloFinanceiro } from "@/lib/loja-tipo";
import { FinanceiroUsuario } from "./FinanceiroUsuario";
import { LogoFinanceiro } from "./LogoFinanceiro";
import { EVENTO_VISAO, gravarVisao, idOpcao, lerVisao, type EuVisao } from "@/lib/financeiro-visao";
import { PERIODOS, type PeriodoFinanceiro } from "@/lib/financeiro-tipos";

export function FinanceiroShell({
  slug,
  secao,
  ambiente,
  demonstracao,
  children,
}: {
  slug: string;
  secao: string;
  ambiente: string;
  demonstracao: boolean;
  children: React.ReactNode;
}) {
  const [podeUsuarios, setPodeUsuarios] = useState<boolean | null>(null);
  const [permissoes, setPermissoes] = useState<Record<string, boolean> | null>(null);
  const [opcoesVisao, setOpcoesVisao] = useState<EuVisao | null>(null);
  const [visaoId, setVisaoId] = useState("minha");
  const [periodoCabeca, setPeriodoCabeca] = useState<PeriodoFinanceiro>("mes_atual");
  useEffect(() => {
    setVisaoId(idOpcao(lerVisao()));
    const atualizar = () => setVisaoId(idOpcao(lerVisao()));
    window.addEventListener(EVENTO_VISAO, atualizar);
    return () => window.removeEventListener(EVENTO_VISAO, atualizar);
  }, []);
  const itens = menuFinanceiro(slug).filter((item) => {
    if (item.id === "configuracoes") {
      return Boolean(permissoes?.gerenciar_usuarios || permissoes?.acessar_configuracoes || permissoes?.gerenciar_adequacao || podeUsuarios);
    }
    if (!permissoes) return true;
    if (item.id === "dashboard") return permissoes.ver_dashboard !== false;
    if (item.id === "contas") return permissoes.ver_saldos !== false;
    if (item.id === "cartoes") return permissoes.ver_cartoes !== false;
    if (item.id === "faturas") return permissoes.ver_faturas !== false || permissoes.ver_cartoes !== false;
    if (["lancamentos", "pagar", "receber"].includes(item.id)) return permissoes.ver_lancamentos !== false || permissoes.ver_calendario !== false;
    if (item.id === "cadastros") return permissoes.gerenciar_categorias !== false || permissoes.ver_lancamentos !== false || permissoes.gerenciar_series !== false;
    return true;
  });
  const [aberto, setAberto] = useState(false);
  const [recolhido, setRecolhido] = useState(false);
  const [grupos, setGrupos] = useState<Record<string, boolean>>({
    cadastros: secao === "cadastros" || ["categorias", "centros", "clientes", "fornecedores", "formas", "recorrencias"].includes(secao),
    configuracoes: secao === "configuracoes",
  });
  const inferior = itens.filter((item) => MENU_INFERIOR.includes(item.id));

  const menu = (
    <nav className="flex h-full flex-col bg-[#071E36] text-white">
      <div className="flex items-center gap-2 px-4 py-4">
        <LogoFinanceiro compacto claro />
        {!recolhido && (
          <div className="min-w-0">
            <p className="truncate text-sm font-bold">LWK Financeiro</p>
          </div>
        )}
      </div>
      <div className={`flex-1 space-y-1 px-2 pb-4 ${recolhido ? "overflow-visible" : "overflow-y-auto"}`}>
        {itens.map((item) => {
          const ativo = item.id === secao || item.filhos?.some((filho) => filho.id === secao);
          const Icone = item.icone;
          if (item.filhos) {
            return (
              <div key={item.id}>
                <button
                  type="button"
                  onClick={() => setGrupos((atual) => ({ ...atual, [item.id]: !atual[item.id] }))}
                  title={item.rotulo}
                  aria-label={item.rotulo}
                  className={`group relative flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm ${ativo ? "bg-white/10" : "hover:bg-white/5"}`}
                >
                  <Icone className="h-4 w-4 shrink-0 text-emerald-300" />
                  {!recolhido && <span className="flex-1">{item.rotulo}</span>}
                  {!recolhido && <ChevronDown className={`h-4 w-4 transition ${grupos[item.id] ? "rotate-180" : ""}`} />}
                  {recolhido && <span className="pointer-events-none absolute left-full z-40 ml-2 hidden whitespace-nowrap rounded-lg bg-slate-950 px-2 py-1 text-xs text-white shadow group-hover:block">{item.rotulo}</span>}
                </button>
                {grupos[item.id] && !recolhido && (
                  <div className="ml-9 space-y-1 py-1">
                    {item.filhos.filter((filho) => {
                      if (filho.id === "adequacao") return Boolean(permissoes?.gerenciar_adequacao);
                      if (filho.id === "usuarios") return Boolean(permissoes?.gerenciar_usuarios || podeUsuarios);
                      return true;
                    }).map((filho) => (
                      <Link key={filho.id} href={filho.href} onClick={() => setAberto(false)} className={`block rounded-lg px-2 py-1.5 text-xs ${filho.id === secao || (filho.id === "usuarios" && secao === "configuracoes") ? "bg-emerald-500 text-white" : "text-slate-200 hover:bg-white/10"}`}>
                        {filho.rotulo}
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            );
          }
          return (
            <Link key={item.id} href={item.href} onClick={() => setAberto(false)} title={item.rotulo} aria-label={item.rotulo} className={`group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm ${ativo ? "bg-emerald-500 font-semibold text-white" : "text-slate-100 hover:bg-white/10"}`}>
              <Icone className="h-4 w-4 shrink-0" />
              {!recolhido && <span className="truncate">{item.rotulo}</span>}
              {recolhido && <span className="pointer-events-none absolute left-full z-40 ml-2 hidden whitespace-nowrap rounded-lg bg-slate-950 px-2 py-1 text-xs text-white shadow group-hover:block">{item.rotulo}</span>}
            </Link>
          );
        })}
      </div>
      <button type="button" onClick={() => setRecolhido((v) => !v)} title={recolhido ? "Expandir menu" : "Recolher menu"} aria-label={recolhido ? "Expandir menu" : "Recolher menu"} className="m-3 hidden items-center gap-2 rounded-xl px-3 py-2 text-xs text-slate-300 hover:bg-white/10 lg:flex">
        {recolhido ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        {!recolhido && "Recolher menu"}
      </button>
    </nav>
  );

  return (
    <div className="min-h-screen bg-[#F3F6FB] text-slate-900">
      <div className="lg:flex lg:items-start">
        <aside className={`fixed inset-y-0 left-0 z-30 hidden lg:block ${recolhido ? "w-[76px]" : "w-64"}`}>{menu}</aside>
        {aberto && (
          <div className="fixed inset-0 z-40 lg:hidden">
            <button type="button" className="absolute inset-0 bg-slate-900/50" aria-label="Fechar menu" onClick={() => setAberto(false)} />
            <aside className="relative h-full w-72 max-w-[85vw] shadow-2xl">{menu}</aside>
          </div>
        )}
        <div className={`min-w-0 flex-1 pb-[max(5.5rem,calc(4.5rem+env(safe-area-inset-bottom)))] lg:pb-6 ${recolhido ? "lg:pl-[76px]" : "lg:pl-64"}`}>
          <header className="sticky top-0 z-20 flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white/95 px-3 py-2 backdrop-blur sm:px-5" style={{ paddingTop: "max(0.5rem, env(safe-area-inset-top))" }}>
            <button type="button" className="order-1 rounded-xl p-2 hover:bg-slate-100 lg:hidden" aria-label="Abrir menu" onClick={() => setAberto(true)}>
              {aberto ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <div className="order-3 flex w-full min-w-0 flex-wrap items-center gap-2 sm:order-2 sm:w-auto sm:flex-1">
              <p className="truncate rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm font-semibold">{ambiente}</p>
              {secao === "dashboard" && (
                <label className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm">
                  <CalendarDays className="h-4 w-4 text-emerald-600" />
                  <select
                    className="bg-transparent font-semibold outline-none"
                    value={periodoCabeca}
                    aria-label="Período"
                    onChange={(evento) => {
                      const proximo = evento.target.value as PeriodoFinanceiro;
                      setPeriodoCabeca(proximo);
                      window.dispatchEvent(new CustomEvent("lwk-financeiro-periodo", { detail: proximo }));
                    }}
                  >
                    {PERIODOS.map((opcao) => <option key={opcao.id} value={opcao.id}>{opcao.rotulo}</option>)}
                  </select>
                </label>
              )}
              <div className="min-w-0 basis-full sm:basis-auto">
                <select
                  aria-label="Visão financeira"
                  className="w-full min-w-0 max-w-full rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold sm:w-auto sm:min-w-[13.5rem] sm:max-w-[22rem]"
                  value={visaoId}
                  onChange={(evento) => {
                    const proximo = evento.target.value;
                    if (proximo.startsWith("outro:")) gravarVisao({ visao: "outro", responsavel_id: proximo.split(":")[1] });
                    else gravarVisao({ visao: proximo });
                    setVisaoId(proximo);
                  }}
                >
                  {(opcoesVisao?.opcoes || [{ id: "minha", rotulo: "Minha visão" }]).map((opcao) => (
                    <option key={opcao.id} value={opcao.id}>{opcao.rotulo}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="order-2 ml-auto flex items-center gap-2 sm:order-3 sm:ml-0">
              <AvisosSino slug={slug} />
              <a href={`/loja/${slug}/suporte`} className="rounded-full p-2 text-slate-500 hover:bg-slate-100" aria-label="Ajuda"><HelpCircle className="h-5 w-5" /></a>
              <FinanceiroUsuario slug={slug} titulo={tituloFinanceiro(ambiente)} onEu={(eu) => { setPodeUsuarios(eu ? Boolean(eu.gerenciar_usuarios) : null); setPermissoes(eu?.permissoes || null); setOpcoesVisao(eu?.visao || null); }} />
            </div>
          </header>
          {demonstracao && (
            <p className="bg-amber-100 px-4 py-2 text-center text-xs font-medium text-amber-900">
              Ambiente de demonstração. Estes números não são de uma loja real.
            </p>
          )}
          <main key={visaoId} className="mx-auto max-w-[1400px] px-3 py-4 sm:px-5">{children}</main>
        </div>
      </div>
      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-slate-200 bg-[#071E36] text-white lg:hidden" style={{ paddingBottom: "env(safe-area-inset-bottom)" }}>
        {inferior.map((item) => {
          const Icone = item.icone;
          const ativo = item.id === secao;
          return (
            <Link key={item.id} href={item.href} className={`flex min-w-0 flex-col items-center gap-1 px-1 py-2 text-[10px] ${ativo ? "text-emerald-300" : "text-slate-300"}`}>
              <Icone className="h-4 w-4" />
              {item.curto || item.rotulo}
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
