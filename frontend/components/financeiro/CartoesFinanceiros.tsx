"use client";

import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  CreditCard,
  FileText,
  LayoutGrid,
  LayoutList,
  List,
  Pencil,
  Plus,
  Search,
  ShoppingCart,
  Wallet,
} from "lucide-react";
import apiClient from "@/lib/api-client";
import { dinheiro } from "@/lib/financeiro-tipos";
import { INSTITUICOES } from "@/lib/instituicoes-financeiras";
import {
  BANDEIRAS_CARTAO,
  CORES_CARTAO,
  TIPOS_CARTAO,
  cartaoParaFormulario,
  dataBr,
  formularioCartaoVazio,
  type CartaoFinanceiro,
  type FormularioCartao,
  type ResumoCartoes,
} from "@/lib/cartao-financeiro";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { MarcaInstituicao } from "./ContaFormulario";
import { ItemMenu, MenuFlutuante } from "./MenuFlutuante";

const VAZIO: ResumoCartoes = {
  indicadores: { faturas_mes: "0.00", faturas_aberto: "0.00", faturas_vencidas: "0.00" },
  cartoes: [],
  contas: [],
  principais: [],
  titulares: [],
  bandeiras: BANDEIRAS_CARTAO,
};

function Bandeira({ nome }: { nome: string }) {
  if (nome === "mastercard") {
    return (
      <span className="inline-flex items-center" aria-label="Mastercard">
        <span className="h-6 w-6 rounded-full bg-[#EB001B]" />
        <span className="-ml-2.5 h-6 w-6 rounded-full bg-[#F79E1B]" />
      </span>
    );
  }
  if (nome === "visa") {
    return <span className="text-sm font-black italic tracking-wide">VISA</span>;
  }
  return <span className="rounded bg-white/20 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide">{nome}</span>;
}

function escurecer(cor: string): string {
  const hex = cor.replace("#", "");
  if (hex.length !== 6) return cor;
  const n = Number.parseInt(hex, 16);
  const r = Math.max(0, ((n >> 16) & 255) - 36);
  const g = Math.max(0, ((n >> 8) & 255) - 36);
  const b = Math.max(0, (n & 255) - 36);
  return `#${[r, g, b].map((v) => v.toString(16).padStart(2, "0")).join("")}`;
}

export function CartoesFinanceiros({ demonstracao }: { demonstracao: boolean }) {
  const [resumo, setResumo] = useState<ResumoCartoes>(VAZIO);
  const [erro, setErro] = useState("");
  const [busca, setBusca] = useState("");
  const [filtros, setFiltros] = useState(false);
  const [indicador, setIndicador] = useState("");
  const [instituicao, setInstituicao] = useState("");
  const [situacao, setSituacao] = useState("ativas");
  const [modo, setModo] = useState<"cartoes" | "tabela">("cartoes");
  const [menu, setMenu] = useState<number | null>(null);
  const [formulario, setFormulario] = useState<FormularioCartao | null>(null);
  const [editando, setEditando] = useState<CartaoFinanceiro | null>(null);
  const [erros, setErros] = useState<Record<string, string>>({});
  const [salvando, setSalvando] = useState(false);
  const [confirmarLimite, setConfirmarLimite] = useState("");
  const [historico, setHistorico] = useState<CartaoFinanceiro | null>(null);
  const [confirmar, setConfirmar] = useState<{ cartao: CartaoFinanceiro; acao: "excluir" | "situacao" } | null>(null);
  const [eu, setEu] = useState<Record<string, boolean>>({});

  async function carregar() {
    if (demonstracao) return;
    const [cartoes, acesso] = await Promise.all([
      apiClient.get<ResumoCartoes>("/financeiro/cartoes/"),
      apiClient.get<{ permissoes?: Record<string, boolean> }>("/financeiro/eu/"),
    ]);
    setResumo(cartoes.data);
    setEu(acesso.data.permissoes || {});
  }

  useEffect(() => {
    let ativo = true;
    if (demonstracao) return;
    carregar().catch((falha: { response?: { status?: number } }) => {
      if (!ativo) return;
      setErro(falha.response?.status === 403 ? "Seu usuário não tem permissão para ver os cartões." : "Não foi possível carregar os cartões.");
    });
    return () => { ativo = false; };
  }, [demonstracao]);

  const visiveis = useMemo(() => resumo.cartoes.filter((cartao) => {
    const texto = `${cartao.nome} ${cartao.titular} ${cartao.final} ${cartao.instituicao}`.toLowerCase();
    if (busca && !texto.includes(busca.toLowerCase())) return false;
    if (instituicao && cartao.instituicao_codigo !== instituicao) return false;
    if (situacao === "ativas" && !cartao.ativo) return false;
    if (situacao === "inativas" && cartao.ativo) return false;
    if (indicador === "utilizado" && Number(cartao.limite_utilizado || 0) <= 0) return false;
    if (indicador === "disponivel" && Number(cartao.limite_disponivel || 0) <= 0) return false;
    if (indicador === "faturas_mes" || indicador === "faturas_aberto" || indicador === "faturas_vencidas") return false;
    return true;
  }), [busca, indicador, instituicao, resumo.cartoes, situacao]);

  const podeGerenciar = eu.gerenciar_cartoes !== false;
  const vazio = indicador.startsWith("faturas")
    ? "Nenhuma fatura neste indicador. As faturas entram na próxima etapa."
    : busca || instituicao || situacao !== "ativas" || indicador
      ? "Nenhum cartão encontrado com estes filtros."
      : "Nenhum cartão cadastrado.";

  function abrirNovo() {
    setEditando(null);
    setFormulario(formularioCartaoVazio());
    setErros({});
    setConfirmarLimite("");
  }

  function abrirEdicao(cartao: CartaoFinanceiro) {
    setMenu(null);
    setEditando(cartao);
    setFormulario(cartaoParaFormulario(cartao));
    setErros({});
    setConfirmarLimite("");
  }

  async function salvar(confirmarAjuste = false) {
    if (!formulario) return;
    setSalvando(true);
    setErros({});
    const corpo = {
      ...formulario,
      titular_usuario_id: formulario.titular_usuario_id || null,
      principal_id: formulario.principal_id || null,
      conta_pagamento_id: formulario.conta_pagamento_id || null,
      sublimite: formulario.sublimite || null,
      confirmar_limite: confirmarAjuste,
    };
    try {
      if (editando) await apiClient.patch(`/financeiro/cartoes/${editando.id}/`, corpo);
      else await apiClient.post("/financeiro/cartoes/", corpo);
      setFormulario(null);
      await carregar();
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: Record<string, string> & { detail?: string; exige_confirmacao?: boolean } } }).response?.data;
      if (dados?.exige_confirmacao) setConfirmarLimite(dados.detail || "Confirme a alteração de limite.");
      else if (dados?.detail) setErro(dados.detail);
      else setErros((dados || {}) as Record<string, string>);
    } finally {
      setSalvando(false);
    }
  }

  async function abrirHistorico(cartao: CartaoFinanceiro) {
    setMenu(null);
    const resposta = await apiClient.get<CartaoFinanceiro>(`/financeiro/cartoes/${cartao.id}/`);
    setHistorico(resposta.data);
  }

  async function executarConfirmacao() {
    if (!confirmar) return;
    try {
      if (confirmar.acao === "excluir") await apiClient.delete(`/financeiro/cartoes/${confirmar.cartao.id}/`);
      else await apiClient.post(`/financeiro/cartoes/${confirmar.cartao.id}/situacao/`, { ativo: !confirmar.cartao.ativo });
      setConfirmar(null);
      await carregar();
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: { detail?: string } } }).response?.data;
      setErro(dados?.detail || "Não foi possível concluir a operação.");
      setConfirmar(null);
    }
  }

  const indicadores = [
    ["total", "Limite total", resumo.indicadores.limite_total, "text-slate-900", "bg-sky-50 text-sky-700", Wallet],
    ["utilizado", "Limite utilizado", resumo.indicadores.limite_utilizado, "text-rose-700", "bg-rose-50 text-rose-600", CreditCard],
    ["disponivel", "Limite disponível", resumo.indicadores.limite_disponivel, "text-emerald-700", "bg-emerald-50 text-emerald-600", CheckCircle2],
    ["faturas_mes", "Faturas do mês", resumo.indicadores.faturas_mes, "text-slate-900", "bg-violet-50 text-violet-600", CalendarDays],
    ["faturas_aberto", "Faturas em aberto", resumo.indicadores.faturas_aberto, "text-slate-900", "bg-slate-100 text-slate-600", FileText],
    ["faturas_vencidas", "Faturas vencidas", resumo.indicadores.faturas_vencidas, "text-rose-700", "bg-rose-50 text-rose-600", AlertTriangle],
  ] as const;

  return (
    <div className="min-w-0 space-y-4 pb-24 lg:pb-0">
      <section className="relative overflow-hidden rounded-3xl bg-[#0B1F3A] px-5 py-5 text-white">
        <h1 className="text-2xl font-bold">Cartões de crédito</h1>
        <p className="mt-1 max-w-xl text-sm text-slate-200">Gerencie seus cartões, limites, compras e faturas.</p>
        <div className="pointer-events-none absolute -right-4 top-3 hidden h-24 w-40 rotate-12 rounded-2xl bg-gradient-to-br from-sky-400/40 to-indigo-500/20 sm:block" aria-hidden />
      </section>
      {erro && <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      <div className="flex justify-end">
        {podeGerenciar && (
          <button type="button" onClick={abrirNovo} className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white">
            <Plus className="h-4 w-4" /> Novo cartão
          </button>
        )}
      </div>
      <section className="grid grid-cols-2 gap-2 xl:grid-cols-6">
        {indicadores.map(([id, titulo, valor, cor, fundo, Icone]) => (
          <button
            key={id}
            type="button"
            onClick={() => setIndicador(indicador === id ? "" : id)}
            className={`rounded-2xl border bg-white p-3 text-left ${indicador === id ? "border-emerald-500" : "border-slate-200"}`}
          >
            <span className="flex items-center gap-2">
              <span className={`inline-flex h-8 w-8 items-center justify-center rounded-full ${fundo}`}><Icone className="h-4 w-4" /></span>
              <span className="text-xs text-slate-500">{titulo}</span>
            </span>
            <p className={`mt-2 whitespace-nowrap text-lg font-bold ${cor}`}>{valor == null ? "—" : dinheiro(valor)}</p>
          </button>
        ))}
      </section>
      <section className="rounded-3xl border border-slate-200 bg-white p-4">
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
            <h2 className="text-lg font-semibold">Meus cartões</h2>
            <div className="flex flex-1 flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center lg:justify-end">
              <label className="relative min-w-0 flex-1 sm:max-w-xs">
                <span className="sr-only">Buscar cartão</span>
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Buscar cartão..." className="w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-sm" />
              </label>
              <div className="flex flex-wrap items-center gap-2">
                <button type="button" className="rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold" onClick={() => setFiltros((v) => !v)}>Filtros</button>
                <div className="flex rounded-xl border border-slate-200 p-1">
                  <button type="button" aria-label="Visualizar em cartões" aria-pressed={modo === "cartoes"} onClick={() => setModo("cartoes")} className={`rounded-lg px-3 py-2 text-sm font-semibold ${modo === "cartoes" ? "bg-emerald-600 text-white" : "text-slate-500"}`}><LayoutGrid className="mr-1 inline h-4 w-4" />Cartões</button>
                  <button type="button" aria-label="Visualizar em tabela" aria-pressed={modo === "tabela"} onClick={() => setModo("tabela")} className={`rounded-lg px-3 py-2 text-sm font-semibold ${modo === "tabela" ? "bg-emerald-600 text-white" : "text-slate-500"}`}><LayoutList className="mr-1 inline h-4 w-4" />Tabela</button>
                </div>
              </div>
            </div>
          </div>
        </div>
        {filtros && (
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            <label className="text-xs font-medium text-slate-600">Instituição
              <select value={instituicao} onChange={(e) => setInstituicao(e.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal">
                <option value="">Todas</option>
                {INSTITUICOES.map((item) => <option key={item.codigo} value={item.codigo}>{item.nome}</option>)}
              </select>
            </label>
            <label className="text-xs font-medium text-slate-600">Situação
              <select value={situacao} onChange={(e) => setSituacao(e.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal">
                <option value="todas">Todas</option>
                <option value="ativas">Ativas</option>
                <option value="inativas">Inativas</option>
              </select>
            </label>
          </div>
        )}
        {(busca || instituicao || situacao !== "ativas" || indicador) && (
          <button type="button" className="mt-2 text-sm font-semibold text-emerald-700" onClick={() => { setBusca(""); setInstituicao(""); setSituacao("ativas"); setIndicador(""); }}>Limpar filtros</button>
        )}
        {visiveis.length === 0 ? (
          <div className="px-4 py-12 text-center">
            <span className="mx-auto mb-3 flex h-16 w-16 items-center justify-center rounded-full bg-emerald-50 text-slate-400"><CreditCard className="h-8 w-8" /></span>
            <p className="text-lg font-bold">{vazio}</p>
          </div>
        ) : modo === "cartoes" ? (
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            {visiveis.map((cartao) => {
              const uso = Math.min(100, Math.max(0, Number(cartao.utilizacao || 0)));
              return (
                <article key={cartao.id} className="rounded-3xl border border-slate-200 p-4">
                  <div className="rounded-2xl p-4 text-white" style={{ background: `linear-gradient(135deg, ${cartao.cor}, ${escurecer(cartao.cor)})` }}>
                    <div className="flex items-start justify-between gap-2">
                      <MarcaInstituicao codigo={cartao.instituicao_codigo} nome={cartao.instituicao} />
                      <span className="[&_button]:text-white [&_button]:hover:bg-white/15">
                      <MenuFlutuante aberto={menu === cartao.id} onAbrir={() => setMenu(cartao.id)} onFechar={() => setMenu(null)} rotulo={`Ações de ${cartao.nome}`}>
                        {podeGerenciar && <ItemMenu onClick={() => abrirEdicao(cartao)}>Editar cartão</ItemMenu>}
                        <ItemMenu onClick={() => void abrirHistorico(cartao)}>Consultar histórico</ItemMenu>
                        {podeGerenciar && <ItemMenu onClick={() => { setMenu(null); setConfirmar({ cartao, acao: "situacao" }); }}>{cartao.ativo ? "Inativar cartão" : "Reativar cartão"}</ItemMenu>}
                        {podeGerenciar && (
                          <ItemMenu perigo disabled={!cartao.pode_excluir} title={cartao.pode_excluir ? "" : "Cartão com movimentações. Inative para preservar o histórico."} onClick={() => { setMenu(null); setConfirmar({ cartao, acao: "excluir" }); }}>
                            Excluir
                          </ItemMenu>
                        )}
                      </MenuFlutuante>
                      </span>
                    </div>
                    <p className="mt-5 text-lg font-semibold tracking-[0.22em]">•••• {cartao.final}</p>
                    <div className="mt-3 flex items-end justify-between gap-2">
                      <p className="text-sm">{cartao.titular} · {cartao.tipo_rotulo}</p>
                      <Bandeira nome={cartao.bandeira} />
                    </div>
                  </div>
                  <div className="mt-3 flex items-start justify-between gap-2">
                    <div>
                      <p className="text-xs text-slate-500">Fatura atual · {cartao.fatura_competencia}</p>
                      <p className="whitespace-nowrap text-2xl font-bold">{dinheiro(cartao.fatura_atual)}</p>
                    </div>
                    <span className="rounded-full bg-sky-50 px-2.5 py-1 text-xs font-semibold text-sky-800">{cartao.fatura_situacao}</span>
                  </div>
                  {cartao.limite && (
                    <>
                      <div className="mt-3 h-2.5 overflow-hidden rounded-full bg-slate-100">
                        <div className="h-full rounded-full" style={{ width: `${uso}%`, background: cartao.cor }} />
                      </div>
                      <div className="mt-2 flex items-start justify-between gap-2 text-sm text-slate-600">
                        <p>Utilizado: <span className="whitespace-nowrap">{dinheiro(cartao.limite_utilizado)}</span> de <span className="whitespace-nowrap">{dinheiro(cartao.limite)}</span></p>
                        <p className="whitespace-nowrap font-semibold">{String(cartao.utilizacao || "0").replace(".", ",")}%</p>
                      </div>
                      <p className="text-sm text-slate-600">Disponível: <span className="whitespace-nowrap font-semibold">{dinheiro(cartao.limite_disponivel)}</span></p>
                    </>
                  )}
                  <dl className="mt-3 space-y-1.5 text-sm">
                    <div className="flex items-center justify-between gap-2"><dt className="inline-flex items-center gap-2 text-slate-600"><CalendarDays className="h-4 w-4" />Fechamento</dt><dd>{dataBr(cartao.fechamento)}</dd></div>
                    <div className="flex items-center justify-between gap-2"><dt className="inline-flex items-center gap-2 text-slate-600"><CalendarDays className="h-4 w-4" />Vencimento</dt><dd>{dataBr(cartao.vencimento)}</dd></div>
                    <div className="flex items-center justify-between gap-2"><dt className="inline-flex items-center gap-2 text-slate-600"><CheckCircle2 className="h-4 w-4 text-emerald-600" />Melhor dia de compra (estimado)</dt><dd className="font-semibold text-emerald-700">{dataBr(cartao.melhor_dia)}</dd></div>
                  </dl>
                  <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <button type="button" disabled title="Disponível na próxima etapa" className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-slate-200 px-1.5 py-2 text-[11px] font-semibold text-slate-400 sm:text-xs"><ShoppingCart className="h-3.5 w-3.5 shrink-0" />Nova compra</button>
                    <button type="button" disabled title="Disponível na próxima etapa" className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-slate-200 px-1.5 py-2 text-[11px] font-semibold text-slate-400 sm:text-xs"><FileText className="h-3.5 w-3.5 shrink-0" />Faturas</button>
                    <button type="button" disabled title="Disponível na próxima etapa" className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-slate-200 px-1.5 py-2 text-[11px] font-semibold text-slate-400 sm:text-xs"><List className="h-3.5 w-3.5 shrink-0" />Compras</button>
                    <button type="button" onClick={() => abrirEdicao(cartao)} className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-slate-200 px-1.5 py-2 text-[11px] font-semibold text-slate-700 sm:text-xs"><Pencil className="h-3.5 w-3.5 shrink-0" />Editar</button>
                  </div>
                  <p className="mt-2 text-center text-[11px] text-slate-400">Compras, faturas e pagamentos ficam disponíveis nas próximas etapas.</p>
                </article>
              );
            })}
          </div>
        ) : (
          <div className="mt-4 w-full max-w-full overflow-x-auto">
            <table data-col-ajuste="conteudo" className="w-full min-w-[980px] text-sm">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="px-3 py-2" data-col-min="140">Cartão</th>
                  <th className="px-3 py-2" data-col-min="110">Titular</th>
                  <th className="px-3 py-2" data-col-min="100">Final</th>
                  <th className="col-valor-completo whitespace-nowrap px-3 py-2" data-col-min="132" data-col-ajuste="conteudo">Limite</th>
                  <th className="col-valor-completo whitespace-nowrap px-3 py-2" data-col-min="132" data-col-ajuste="conteudo">Utilizado</th>
                  <th className="col-valor-completo whitespace-nowrap px-3 py-2" data-col-min="132" data-col-ajuste="conteudo">Disponível</th>
                  <th className="col-valor-completo whitespace-nowrap px-3 py-2" data-col-min="132" data-col-ajuste="conteudo">Fatura atual</th>
                  <th className="px-3 py-2" data-col-min="112">Vencimento</th>
                  <th className="px-3 py-2" data-col-min="88">Situação</th>
                  <th className="px-3 py-2" data-col-min="80" />
                </tr>
              </thead>
              <tbody>
                {visiveis.map((cartao) => (
                  <tr key={cartao.id} className="border-t border-slate-100">
                    <td className="px-3 py-2 font-medium">{cartao.nome}</td>
                    <td className="px-3 py-2">{cartao.titular}</td>
                    <td className="whitespace-nowrap px-3 py-2">•••• {cartao.final}</td>
                    <td className="col-valor-completo whitespace-nowrap px-3 py-2">{cartao.limite ? dinheiro(cartao.limite) : "—"}</td>
                    <td className="col-valor-completo whitespace-nowrap px-3 py-2">{cartao.limite_utilizado ? dinheiro(cartao.limite_utilizado) : "—"}</td>
                    <td className="col-valor-completo whitespace-nowrap px-3 py-2">{cartao.limite_disponivel ? dinheiro(cartao.limite_disponivel) : "—"}</td>
                    <td className="col-valor-completo whitespace-nowrap px-3 py-2">{dinheiro(cartao.fatura_atual)}</td>
                    <td className="whitespace-nowrap px-3 py-2">{dataBr(cartao.vencimento)}</td>
                    <td className="px-3 py-2">{cartao.situacao}</td>
                    <td className="px-3 py-2"><button type="button" className="font-semibold text-emerald-700" onClick={() => abrirEdicao(cartao)}>Editar</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {formulario && (
        <JanelaFinanceira
          titulo={editando ? "Editar cartão" : "Novo cartão"}
          larga
          onFechar={() => setFormulario(null)}
          rodape={(
            <div className="flex justify-end gap-2">
              <button type="button" className="rounded-xl border px-4 py-2.5 text-sm font-semibold" onClick={() => setFormulario(null)}>Cancelar</button>
              <button type="button" disabled={salvando} className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void salvar(Boolean(confirmarLimite))}>{confirmarLimite ? "Confirmar limite" : "Salvar"}</button>
            </div>
          )}
        >
          {confirmarLimite && <p className="mb-3 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">{confirmarLimite}</p>}
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm">Nome de identificação
              <input value={formulario.nome} onChange={(e) => setFormulario({ ...formulario, nome: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" />
              {erros.nome && <span className="text-xs text-rose-600">{erros.nome}</span>}
            </label>
            <label className="text-sm">Instituição financeira
              <select value={formulario.instituicao_codigo} onChange={(e) => {
                const marca = INSTITUICOES.find((item) => item.codigo === e.target.value);
                setFormulario({ ...formulario, instituicao_codigo: e.target.value, instituicao: marca?.nome || formulario.instituicao, cor: marca?.cor || formulario.cor });
              }} className="mt-1 w-full rounded-xl border px-3 py-2">
                <option value="">Selecione</option>
                {INSTITUICOES.map((item) => <option key={item.codigo} value={item.codigo}>{item.nome}</option>)}
              </select>
            </label>
            {formulario.instituicao_codigo === "outros" && (
              <label className="text-sm sm:col-span-2">Nome da instituição
                <input value={formulario.instituicao} onChange={(e) => setFormulario({ ...formulario, instituicao: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" />
              </label>
            )}
            <label className="text-sm">Bandeira
              <select value={formulario.bandeira} onChange={(e) => setFormulario({ ...formulario, bandeira: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2">
                {BANDEIRAS_CARTAO.map((item) => <option key={item.id} value={item.id}>{item.rotulo}</option>)}
              </select>
            </label>
            <label className="text-sm">Titular na loja
              <select value={formulario.titular_usuario_id} onChange={(e) => {
                const pessoa = resumo.titulares.find((item) => String(item.id) === e.target.value);
                setFormulario({ ...formulario, titular_usuario_id: e.target.value, titular: pessoa?.nome || formulario.titular });
              }} className="mt-1 w-full rounded-xl border px-3 py-2">
                <option value="">Pessoa sem acesso</option>
                {resumo.titulares.map((item) => <option key={item.id} value={item.id}>{item.nome}</option>)}
              </select>
            </label>
            <label className="text-sm">Nome do titular
              <input value={formulario.titular} onChange={(e) => setFormulario({ ...formulario, titular: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" />
              {erros.titular && <span className="text-xs text-rose-600">{erros.titular}</span>}
            </label>
            <label className="text-sm">Últimos quatro dígitos
              <input value={formulario.final} onChange={(e) => setFormulario({ ...formulario, final: e.target.value.replace(/\D/g, "").slice(0, 4) })} className="mt-1 w-full rounded-xl border px-3 py-2" inputMode="numeric" maxLength={4} />
              {erros.final && <span className="text-xs text-rose-600">{erros.final}</span>}
            </label>
            <label className="text-sm">Tipo
              <select value={formulario.tipo} onChange={(e) => setFormulario({ ...formulario, tipo: e.target.value as FormularioCartao["tipo"], limite_modo: e.target.value === "principal" ? "individual" : formulario.limite_modo })} className="mt-1 w-full rounded-xl border px-3 py-2">
                {TIPOS_CARTAO.map((item) => <option key={item.id} value={item.id}>{item.rotulo}</option>)}
              </select>
            </label>
            {formulario.tipo !== "principal" && (
              <label className="text-sm">Cartão principal
                <select value={formulario.principal_id} onChange={(e) => setFormulario({ ...formulario, principal_id: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2">
                  <option value="">Selecione</option>
                  {resumo.principais.map((item) => <option key={item.id} value={item.id}>{item.nome} · {item.final}</option>)}
                </select>
                {erros.principal_id && <span className="text-xs text-rose-600">{erros.principal_id}</span>}
              </label>
            )}
            <label className="text-sm">Limite
              <select value={formulario.limite_modo} disabled={formulario.tipo === "principal"} onChange={(e) => setFormulario({ ...formulario, limite_modo: e.target.value as FormularioCartao["limite_modo"] })} className="mt-1 w-full rounded-xl border px-3 py-2">
                <option value="individual">Individual</option>
                <option value="compartilhado">Compartilhado</option>
              </select>
            </label>
            <label className="text-sm">Valor do limite
              <input value={formulario.limite} onChange={(e) => setFormulario({ ...formulario, limite: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" />
            </label>
            {formulario.tipo !== "principal" && (
              <label className="text-sm">Sublimite
                <input value={formulario.sublimite} onChange={(e) => setFormulario({ ...formulario, sublimite: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" />
              </label>
            )}
            <label className="text-sm">Dia de fechamento
              <input value={formulario.dia_fechamento} onChange={(e) => setFormulario({ ...formulario, dia_fechamento: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" inputMode="numeric" />
            </label>
            <label className="text-sm">Dia de vencimento
              <input value={formulario.dia_vencimento} onChange={(e) => setFormulario({ ...formulario, dia_vencimento: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" inputMode="numeric" />
            </label>
            <label className="text-sm">Conta para pagamento
              <select value={formulario.conta_pagamento_id} onChange={(e) => setFormulario({ ...formulario, conta_pagamento_id: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2">
                <option value="">A definir</option>
                {resumo.contas.map((item) => <option key={item.id} value={item.id}>{item.nome}</option>)}
              </select>
            </label>
            <label className="text-sm">Situação
              <select value={formulario.ativo ? "ativo" : "inativo"} onChange={(e) => setFormulario({ ...formulario, ativo: e.target.value === "ativo" })} className="mt-1 w-full rounded-xl border px-3 py-2">
                <option value="ativo">Ativo</option>
                <option value="inativo">Inativo</option>
              </select>
            </label>
            <div className="sm:col-span-2">
              <p className="text-sm">Cor do cartão</p>
              <div className="mt-2 flex flex-wrap gap-2">
                {CORES_CARTAO.map((cor) => (
                  <button key={cor} type="button" aria-label={`Cor ${cor}`} onClick={() => setFormulario({ ...formulario, cor })} className={`h-8 w-8 rounded-full ${formulario.cor === cor ? "ring-2 ring-slate-900 ring-offset-2" : ""}`} style={{ background: cor }} />
                ))}
              </div>
            </div>
            <label className="text-sm sm:col-span-2">Observações
              <textarea value={formulario.observacoes} onChange={(e) => setFormulario({ ...formulario, observacoes: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" rows={3} />
            </label>
          </div>
        </JanelaFinanceira>
      )}
      {historico && (
        <JanelaFinanceira titulo={`Histórico · ${historico.nome}`} onFechar={() => setHistorico(null)}>
          {(historico.historico || []).length === 0 ? <p className="text-sm text-slate-500">Nenhuma alteração registrada neste cartão.</p> : (
            <ol className="space-y-2 text-sm">
              {(historico.historico || []).map((item) => (
                <li key={item.id} className="rounded-xl border border-slate-200 p-3">
                  <p className="font-semibold">{item.acao}</p>
                  <p className="text-slate-500">{item.quando} · {item.usuario || "Sistema"}</p>
                </li>
              ))}
            </ol>
          )}
        </JanelaFinanceira>
      )}
      {confirmar && (
        <JanelaFinanceira
          titulo={confirmar.acao === "excluir" ? "Excluir cartão" : confirmar.cartao.ativo ? "Inativar cartão" : "Reativar cartão"}
          estreita
          onFechar={() => setConfirmar(null)}
          rodape={(
            <div className="flex justify-end gap-2">
              <button type="button" className="rounded-xl border px-4 py-2.5 text-sm font-semibold" onClick={() => setConfirmar(null)}>Cancelar</button>
              <button type="button" className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white" onClick={() => void executarConfirmacao()}>Confirmar</button>
            </div>
          )}
        >
          <p className="text-sm text-slate-700">
            {confirmar.acao === "excluir"
              ? `Excluir ${confirmar.cartao.nome}? Só é possível porque não há movimentações nem cartões vinculados.`
              : confirmar.cartao.ativo
                ? `Inativar ${confirmar.cartao.nome}? O histórico permanece.`
                : `Reativar ${confirmar.cartao.nome}?`}
          </p>
        </JanelaFinanceira>
      )}
    </div>
  );
}
