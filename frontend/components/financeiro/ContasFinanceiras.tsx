"use client";

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { BarChart3, Building2, Landmark, Layers, LayoutGrid, LayoutList, Plus, Search, Wallet } from "lucide-react";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { ItemMenu, MenuFlutuante } from "./MenuFlutuante";
import apiClient from "@/lib/api-client";
import { dinheiro } from "@/lib/financeiro-tipos";
import { classeSaldo } from "@/lib/saldo-financeiro";
import {
  type ContaFinanceira,
  type ExtratoConta,
  type FormularioConta,
  type ResumoContas,
  contaParaFormulario,
  filtrarContas,
  filtroContasVazio,
  formularioVazio,
  resumoVazio,
  rotuloAuditoria,
  TIPOS_CONTA,
  type FiltroContas,
} from "@/lib/conta-financeira";
import { INSTITUICOES } from "@/lib/instituicoes-financeiras";
import { FiltroResponsavel } from "./FiltroResponsavel";
import { ContaFormulario, IconeContaVisual, MarcaInstituicao } from "./ContaFormulario";
import { CampoDataFinanceira } from "./CampoDataFinanceira";

function dataBr(iso: string): string {
  const [ano, mes, dia] = (iso || "").slice(0, 10).split("-");
  if (!dia) return "—";
  return `${dia}/${mes}/${ano}`;
}

function rotuloMovimento(item: { natureza: string; sentido: string; parcial?: boolean }): string {
  if (item.natureza === "estorno") return "Estorno";
  if (item.natureza === "transferencia") return item.sentido === "entrada" ? "Transferência de entrada" : "Transferência de saída";
  if (item.natureza === "recebimento") return item.parcial ? "Recebimento parcial" : "Recebimento";
  return item.parcial ? "Pagamento parcial" : "Pagamento";
}

export function ContasFinanceiras({ perfil, demonstracao }: { perfil: string; demonstracao: boolean }) {
  const [resumo, setResumo] = useState<ResumoContas>(resumoVazio);
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState<FiltroContas>(filtroContasVazio());
  const [modo, setModo] = useState<"cartoes" | "lista">("cartoes");
  const [aviso, setAviso] = useState("");
  const [erro, setErro] = useState("");
  const [menu, setMenu] = useState<number | null>(null);
  const [formulario, setFormulario] = useState<FormularioConta | null>(null);
  const [editando, setEditando] = useState<ContaFinanceira | null>(null);
  const [erros, setErros] = useState<Record<string, string>>({});
  const [salvando, setSalvando] = useState(false);
  const [confirmarAjuste, setConfirmarAjuste] = useState(false);
  const [detalhe, setDetalhe] = useState<ContaFinanceira | null>(null);
  const [extrato, setExtrato] = useState<{ conta: ContaFinanceira; dados: ExtratoConta } | null>(null);
  const [extratoInicio, setExtratoInicio] = useState("");
  const [extratoFim, setExtratoFim] = useState("");
  const [origem, setOrigem] = useState<Record<string, string> | null>(null);
  const [confirmar, setConfirmar] = useState<{ conta: ContaFinanceira; acao: "excluir" | "situacao" } | null>(null);
  const [substitutaId, setSubstitutaId] = useState("");
  const consulta = useSearchParams();
  const contaPedida = consulta.get("conta");
  const extratoAberto = useRef(false);

  async function carregar() {
    if (demonstracao) return;
    const resposta = await apiClient.get<ResumoContas>("/financeiro/contas/");
    setResumo(resposta.data);
  }

  useEffect(() => {
    let ativo = true;
    if (demonstracao) return;
    const atualizar = () => {
      apiClient.get<ResumoContas>("/financeiro/contas/").then((resposta) => {
        if (ativo) setResumo(resposta.data);
      }).catch((falha: { response?: { status?: number } }) => {
        if (!ativo) return;
        setErro(falha.response?.status === 403 ? "Seu usuário não tem permissão para ver as contas." : "Não foi possível carregar as contas.");
      });
    };
    atualizar();
    const aoVoltar = () => { if (document.visibilityState === "visible") atualizar(); };
    document.addEventListener("visibilitychange", aoVoltar);
    window.addEventListener("focus", atualizar);
    return () => {
      ativo = false;
      document.removeEventListener("visibilitychange", aoVoltar);
      window.removeEventListener("focus", atualizar);
    };
  }, [demonstracao]);

  useEffect(() => {
    if (extratoAberto.current || !contaPedida || demonstracao || resumo.contas.length === 0) return;
    const conta = resumo.contas.find((item) => String(item.id) === contaPedida);
    if (!conta) return;
    extratoAberto.current = true;
    void abrirExtrato(conta);
  }, [contaPedida, demonstracao, resumo.contas]);

  const visiveis = filtrarContas(resumo.contas, busca, filtro);
  const titulares = [...new Set(resumo.contas.map((conta) => conta.titular).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt-BR"));
  const filtrando = Boolean(busca || filtro.instituicao || filtro.tipo || filtro.titular || filtro.responsavel || filtro.situacao !== "todas");
  function abrirNova() {
    setEditando(null);
    setErros({});
    setConfirmarAjuste(false);
    setFormulario(formularioVazio());
  }

  function abrirEdicao(conta: ContaFinanceira) {
    setMenu(null);
    setEditando(conta);
    setErros({});
    setConfirmarAjuste(false);
    setFormulario(contaParaFormulario(conta));
  }

  async function salvar(confirmarAjusteSaldo: boolean) {
    if (!formulario) return;
    setSalvando(true);
    setErros({});
    try {
      const corpo = { ...formulario, confirmar_ajuste: confirmarAjusteSaldo };
      if (editando) await apiClient.patch(`/financeiro/contas/${editando.id}/`, corpo);
      else await apiClient.post("/financeiro/contas/", corpo);
      setFormulario(null);
      setAviso(editando ? "Conta atualizada." : "Conta cadastrada. O saldo disponível do dashboard acompanha este cadastro.");
      await carregar();
    } catch (falha: unknown) {
      const resposta = (falha as { response?: { status?: number; data?: Record<string, string | boolean> } }).response;
      if (resposta?.status === 409 && resposta.data?.exige_confirmacao) {
        setConfirmarAjuste(true);
      } else if (resposta?.data && typeof resposta.data === "object") {
        const mensagens: Record<string, string> = {};
        for (const [chave, valor] of Object.entries(resposta.data)) {
          if (typeof valor === "string") mensagens[chave] = valor;
        }
        setErros(mensagens);
      } else setErros({ detail: "Não foi possível salvar a conta." });
    } finally {
      setSalvando(false);
    }
  }

  async function abrirDetalhe(conta: ContaFinanceira) {
    setMenu(null);
    if (demonstracao) {
      setDetalhe(conta);
      return;
    }
    const resposta = await apiClient.get<ContaFinanceira>(`/financeiro/contas/${conta.id}/`);
    setDetalhe(resposta.data);
  }

  async function abrirExtrato(conta: ContaFinanceira, inicio = extratoInicio, fim = extratoFim) {
    setMenu(null);
    const parametros = new URLSearchParams();
    if (inicio) parametros.set("inicio", inicio);
    if (fim) parametros.set("fim", fim);
    const consulta = parametros.toString();
    const resposta = await apiClient.get<ExtratoConta>(`/financeiro/contas/${conta.id}/extrato/${consulta ? `?${consulta}` : ""}`);
    await carregar();
    setExtrato({ conta: { ...conta, saldo_atual: resposta.data.saldo_atual }, dados: resposta.data });
  }

  async function executarConfirmacao() {
    if (!confirmar) return;
    const { conta, acao } = confirmar;
    if (acao === "excluir") {
      await apiClient.delete(`/financeiro/contas/${conta.id}/`, {
        data: conta.exige_substituta ? { conta_substituta_id: Number(substitutaId) } : {},
      });
    } else await apiClient.post(`/financeiro/contas/${conta.id}/situacao/`, { ativa: !conta.ativa });
    setConfirmar(null);
    setSubstitutaId("");
    setAviso(acao === "excluir" ? "Conta excluída." : conta.ativa ? "Conta inativada. O saldo permanece no patrimônio." : "Conta reativada.");
    await carregar();
  }

  function abrirExclusao(conta: ContaFinanceira) {
    const opcoes = conta.contas_substitutas || [];
    setSubstitutaId(opcoes.length === 1 ? String(opcoes[0].id) : "");
    setConfirmar({ conta, acao: "excluir" });
  }

  return (
    <div className="min-w-0 space-y-4" onClick={() => setMenu(null)}>
      <section className="sm:relative sm:min-h-[7.5rem] sm:overflow-hidden sm:rounded-3xl sm:bg-[#0B3A4A] sm:text-white sm:shadow-sm">
        <div className="absolute inset-y-0 right-0 hidden w-[46%] sm:block" aria-hidden>
          <img src="/financeiro/banner.jpg" alt="" className="h-full w-full object-cover object-right" />
          <div className="absolute inset-0 bg-gradient-to-r from-[#0B3A4A] via-[#0B3A4A]/50 to-transparent" />
        </div>
        <div className="relative z-10 sm:w-[60%] sm:p-6">
          <h1 className="text-2xl font-bold text-slate-900 sm:text-3xl sm:text-white">Contas bancárias e carteiras</h1>
          <p className="mt-1 text-sm text-slate-500 sm:text-cyan-50">Gerencie suas contas e acompanhe seus saldos.</p>
        </div>
      </section>

      <div className="flex sm:justify-end">
        <button type="button" onClick={abrirNova} className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-3 text-sm font-semibold text-white shadow-sm sm:w-auto">
          <Plus className="h-4 w-4" /> Nova conta
        </button>
      </div>

      {(aviso || erro) && (
        <p className={`rounded-xl px-3 py-2 text-sm ${erro ? "bg-rose-50 text-rose-800" : "bg-emerald-50 text-emerald-900"}`}>{erro || aviso}</p>
      )}

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <article className="rounded-2xl border border-emerald-100 bg-emerald-50 p-4">
          <div className="flex items-center gap-3">
            <span className="rounded-xl bg-white p-2 text-emerald-600"><Wallet className="h-5 w-5" /></span>
            <div>
              <p className="text-sm text-emerald-900">Saldo disponível</p>
              <p className={`text-2xl font-bold ${classeSaldo(resumo.saldo_disponivel)}`}>{dinheiro(resumo.saldo_disponivel)}</p>
            </div>
          </div>
        </article>
        <article className="rounded-2xl border border-sky-100 bg-sky-50 p-4">
          <div className="flex items-center gap-3">
            <span className="rounded-xl bg-white p-2 text-sky-600"><Building2 className="h-5 w-5" /></span>
            <div>
              <p className="text-sm text-sky-900">Contas ativas</p>
              <p className="text-2xl font-bold text-sky-950">{resumo.contas_ativas}</p>
            </div>
          </div>
        </article>
        <article className="rounded-2xl border border-violet-100 bg-violet-50 p-4">
          <div className="flex items-center gap-3">
            <span className="rounded-xl bg-white p-2 text-violet-600"><BarChart3 className="h-5 w-5" /></span>
            <div>
              <p className="text-sm text-violet-900">Saldo em investimentos</p>
              <p className="text-2xl font-bold text-violet-950">{dinheiro(resumo.saldo_investimentos)}</p>
            </div>
          </div>
        </article>
        <article className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
          <div className="flex items-center gap-3">
            <span className="rounded-xl bg-white p-2 text-slate-700"><Layers className="h-5 w-5" /></span>
            <div>
              <p className="text-sm text-slate-700">Patrimônio financeiro</p>
              <p className={`text-2xl font-bold ${classeSaldo(resumo.patrimonio)}`}>{dinheiro(resumo.patrimonio)}</p>
              <p className="text-xs text-slate-500">Soma das contas, inclusive investimentos e inativas, sem repetir valores.</p>
            </div>
          </div>
        </article>
      </section>

      <section className="rounded-3xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <h2 className="text-lg font-semibold">Minhas contas</h2>
          <div className="flex flex-1 items-center gap-2 sm:justify-end">
            <label className="relative block min-w-0 flex-1 sm:max-w-xs">
              <span className="sr-only">Buscar conta</span>
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Buscar conta..." className="w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-sm" />
            </label>
            <div className="flex rounded-xl border border-slate-200 p-1" role="group" aria-label="Modo de visualização">
              <button type="button" aria-label="Visualizar em lista" aria-pressed={modo === "lista"} onClick={() => setModo("lista")} className={`rounded-lg p-2 ${modo === "lista" ? "bg-emerald-600 text-white" : "text-slate-500"}`}><LayoutList className="h-4 w-4" /></button>
              <button type="button" aria-label="Visualizar em cartões" aria-pressed={modo === "cartoes"} onClick={() => setModo("cartoes")} className={`rounded-lg p-2 ${modo === "cartoes" ? "bg-emerald-600 text-white" : "text-slate-500"}`}><LayoutGrid className="h-4 w-4" /></button>
            </div>
          </div>
        </div>
        <div className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
          <label className="block text-xs font-medium text-slate-600">
            Instituição financeira
            <select aria-label="Filtrar por instituição financeira" value={filtro.instituicao} onChange={(e) => setFiltro({ ...filtro, instituicao: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal text-slate-900">
              <option value="">Todas</option>
              {INSTITUICOES.filter((item) => item.codigo !== "outros").map((item) => <option key={item.codigo} value={item.codigo}>{item.nome}</option>)}
              <option value="outros">Outros</option>
            </select>
          </label>
          <label className="block text-xs font-medium text-slate-600">
            Tipo de conta
            <select aria-label="Filtrar por tipo de conta" value={filtro.tipo} onChange={(e) => setFiltro({ ...filtro, tipo: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal text-slate-900">
              <option value="">Todos</option>
              {TIPOS_CONTA.map((tipo) => <option key={tipo.id} value={tipo.id}>{tipo.rotulo}</option>)}
            </select>
          </label>
          <label className="block text-xs font-medium text-slate-600">
            Titular
            <select aria-label="Filtrar por titular" value={filtro.titular} onChange={(e) => setFiltro({ ...filtro, titular: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal text-slate-900">
              <option value="">Todos</option>
              {titulares.map((titular) => <option key={titular} value={titular}>{titular}</option>)}
            </select>
          </label>
          <FiltroResponsavel valor={filtro.responsavel} itens={resumo.contas} onChange={(valor) => setFiltro({ ...filtro, responsavel: valor })} />
          <label className="block text-xs font-medium text-slate-600">
            Situação
            <select aria-label="Filtrar por situação" value={filtro.situacao} onChange={(e) => setFiltro({ ...filtro, situacao: e.target.value as FiltroContas["situacao"] })} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal text-slate-900">
              <option value="todas">Todas</option>
              <option value="ativas">Ativas</option>
              <option value="inativas">Inativas</option>
            </select>
          </label>
        </div>
        {filtrando && (
          <button type="button" className="mt-2 text-sm font-semibold text-emerald-700" onClick={() => { setBusca(""); setFiltro(filtroContasVazio()); }}>Limpar filtros</button>
        )}

        {visiveis.length === 0 ? (
          <div className="px-4 py-12 text-center">
            <span className="mx-auto mb-3 flex h-16 w-16 items-center justify-center rounded-full bg-emerald-50 text-slate-400"><Landmark className="h-8 w-8" /></span>
            <p className="text-lg font-bold">{filtrando ? "Nenhuma conta encontrada" : "Nenhuma conta cadastrada"}</p>
            <p className="mx-auto mt-1 max-w-sm text-sm text-slate-500">
              {filtrando ? "A pesquisa ou os filtros não encontraram contas." : "Cadastre sua primeira conta para iniciar seu controle financeiro."}
            </p>
            {!filtrando && (
              <button type="button" onClick={abrirNova} className="mt-4 inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white">
                <Plus className="h-4 w-4" /> Nova conta
              </button>
            )}
          </div>
        ) : modo === "cartoes" ? (
          <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {visiveis.map((conta) => (
              <article key={conta.id} className="rounded-2xl border border-slate-200 p-4" style={{ borderTopColor: conta.cor, borderTopWidth: 4 }}>
                <div className="flex items-start gap-3">
                  {conta.instituicao_codigo ? (
                    <MarcaInstituicao codigo={conta.instituicao_codigo} nome={conta.instituicao || conta.nome} />
                  ) : (
                    <span className="rounded-xl p-2 text-white" style={{ background: conta.cor }}><IconeContaVisual id={conta.icone} /></span>
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{conta.nome}</p>
                    <p className="truncate text-xs text-slate-500">{conta.tipo_rotulo}{conta.instituicao ? ` · ${conta.instituicao}` : ""}</p>
                  </div>
                  <MenuConta conta={conta} aberto={menu === conta.id} onAbrir={() => setMenu(menu === conta.id ? null : conta.id)} onFechar={() => setMenu(null)} onDetalhe={() => abrirDetalhe(conta)} onEditar={() => abrirEdicao(conta)} onExtrato={() => { setExtratoInicio(""); setExtratoFim(""); void abrirExtrato(conta, "", ""); }} onSituacao={() => { setMenu(null); setConfirmar({ conta, acao: "situacao" }); }} onExcluir={() => { setMenu(null); abrirExclusao(conta); }} />
                </div>
                <p className={`mt-3 text-2xl font-bold ${classeSaldo(conta.saldo_atual)}`}>{dinheiro(conta.saldo_atual)}</p>
                <p className="text-xs text-slate-500">{conta.ativa ? "Ativa" : "Inativa — saldo preservado no patrimônio"}{conta.titular ? ` · ${conta.titular}` : ""}</p>
              </article>
            ))}
          </div>
        ) : (
          <ul className="mt-4 divide-y divide-slate-100">
            {visiveis.map((conta) => (
              <li key={conta.id} className="flex items-center gap-3 py-3">
                <MarcaInstituicao codigo={conta.instituicao_codigo} nome={conta.instituicao || conta.nome} />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{conta.nome}</p>
                  <p className="truncate text-xs text-slate-500">{conta.tipo_rotulo}{conta.titular ? ` · ${conta.titular}` : ""} · {conta.ativa ? "Ativa" : "Inativa"}</p>
                </div>
                <p className={`font-semibold ${classeSaldo(conta.saldo_atual)}`}>{dinheiro(conta.saldo_atual)}</p>
                <MenuConta conta={conta} aberto={menu === conta.id} onAbrir={() => setMenu(menu === conta.id ? null : conta.id)} onFechar={() => setMenu(null)} onDetalhe={() => abrirDetalhe(conta)} onEditar={() => abrirEdicao(conta)} onExtrato={() => { setExtratoInicio(""); setExtratoFim(""); void abrirExtrato(conta, "", ""); }} onSituacao={() => { setMenu(null); setConfirmar({ conta, acao: "situacao" }); }} onExcluir={() => { setMenu(null); abrirExclusao(conta); }} />
              </li>
            ))}
          </ul>
        )}
      </section>

      {formulario && (
        <ContaFormulario
          titulo={editando ? "Editar conta" : "Nova conta"}
          formulario={formulario}
          erros={erros}
          perfil={perfil}
          salvando={salvando}
          confirmarAjuste={confirmarAjuste}
          onChange={setFormulario}
          onFechar={() => setFormulario(null)}
          onSalvar={salvar}
        />
      )}

      {detalhe && (
        <Janela titulo="Detalhes da conta" onFechar={() => setDetalhe(null)}>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            {[
              ["Nome", detalhe.nome],
              ["Tipo", detalhe.tipo_rotulo],
              ["Instituição", detalhe.instituicao || "—"],
              ["Titular", detalhe.titular || "—"],
              ["Agência", detalhe.agencia || "—"],
              ["Número", detalhe.numero || "—"],
              ["Saldo inicial", dinheiro(detalhe.saldo_inicial)],
              ["Data de referência", dataBr(detalhe.data_saldo)],
              ["Saldo atual", detalhe.saldo_atual],
              ["Situação", detalhe.ativa ? "Ativa" : "Inativa"],
              ["No saldo disponível", detalhe.no_disponivel ? "Sim" : "Não"],
            ].map(([rotulo, valor]) => (
              <div key={rotulo}>
                <dt className="text-slate-500">{rotulo}</dt>
                <dd className={`font-medium ${rotulo === "Saldo atual" ? classeSaldo(String(valor)) : ""}`}>{rotulo === "Saldo atual" ? dinheiro(String(valor)) : valor}</dd>
              </div>
            ))}
          </dl>
          {detalhe.observacoes && <p className="mt-3 text-sm text-slate-600">{detalhe.observacoes}</p>}
          <div className="mt-4">
            <h3 className="text-sm font-semibold">Auditoria</h3>
            {(detalhe.auditoria || []).length === 0 ? <p className="text-sm text-slate-500">Nenhuma alteração registrada.</p> : (
              <ul className="mt-2 space-y-2 text-sm">
                {detalhe.auditoria?.map((item, indice) => (
                  <li key={`${item.acao}-${item.quando}-${indice}`} className="rounded-xl bg-slate-50 px-3 py-2">
                    <p className="font-medium">{rotuloAuditoria(item.acao)}</p>
                    <p className="text-xs text-slate-500">{dataBr(item.quando)}{item.usuario ? ` · ${item.usuario}` : ""}</p>
                    {item.acao === "saldo_inicial" && <p className="text-xs">De {dinheiro(String(item.antes.saldo_inicial || 0))} para {dinheiro(String(item.depois.saldo_inicial || 0))}</p>}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Janela>
      )}

      {extrato && (
        <Janela titulo={`Extrato · ${extrato.conta.nome}`} onFechar={() => setExtrato(null)}>
          <div className="mb-3 flex items-center gap-3">
            {extrato.conta.instituicao_codigo ? (
              <MarcaInstituicao codigo={extrato.conta.instituicao_codigo} nome={extrato.conta.instituicao || extrato.conta.nome} />
            ) : (
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-white" style={{ background: extrato.conta.cor }}><IconeContaVisual id={extrato.conta.icone} /></span>
            )}
            <div className="min-w-0">
              <p className="truncate font-semibold">{extrato.conta.nome}</p>
              <p className="truncate text-xs text-slate-500">{extrato.conta.instituicao || extrato.conta.tipo_rotulo}</p>
            </div>
          </div>
          <p className="text-sm text-slate-600">Saldo inicial em {dataBr(extrato.dados.data_saldo)}: {dinheiro(extrato.dados.saldo_inicial)}. Este valor não é receita.</p>
          <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
            <label className="text-xs text-slate-500">Data inicial
              <CampoDataFinanceira rotulo="Data inicial do extrato" valor={extratoInicio} onChange={setExtratoInicio} />
            </label>
            <label className="text-xs text-slate-500">Data final
              <CampoDataFinanceira rotulo="Data final do extrato" valor={extratoFim} onChange={setExtratoFim} />
            </label>
            <button type="button" className="self-end rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold" onClick={() => void abrirExtrato(extrato.conta, extratoInicio, extratoFim)}>Filtrar</button>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <article className="rounded-xl bg-slate-50 px-3 py-2"><p className="text-xs text-slate-500">Saldo inicial do período</p><p className="font-semibold">{dinheiro(extrato.dados.saldo_periodo_inicial || extrato.dados.saldo_inicial)}</p></article>
            <article className="rounded-xl bg-slate-50 px-3 py-2"><p className="text-xs text-slate-500">Total de entradas</p><p className="font-semibold text-emerald-700">{dinheiro(extrato.dados.total_entradas || "0")}</p></article>
            <article className="rounded-xl bg-slate-50 px-3 py-2"><p className="text-xs text-slate-500">Total de saídas</p><p className="font-semibold text-rose-700">{dinheiro(extrato.dados.total_saidas || "0")}</p></article>
            <article className="rounded-xl bg-slate-50 px-3 py-2"><p className="text-xs text-slate-500">Saldo final do período</p><p className="font-semibold">{dinheiro(extrato.dados.saldo_periodo_final || extrato.dados.saldo_atual)}</p></article>
          </div>
          {extrato.dados.itens.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500">Nenhuma movimentação vinculada a esta conta.</p>
          ) : (
            <ul className="mt-3 divide-y divide-slate-100 text-sm">
              {extrato.dados.itens.map((item) => (
                <li key={item.chave || item.id} className={`flex items-start gap-2 py-2 ${item.entra_no_saldo ? "" : "opacity-70"}`}>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{item.descricao}</p>
                    <p className="text-xs text-slate-500">
                      {dataBr(item.data)} · {rotuloMovimento(item)} · Lançamento nº {item.numero || item.id}
                      {item.baixa_id ? ` · Baixa nº ${item.baixa_id}` : ""} · Saldo {dinheiro(item.saldo)}
                    </p>
                    {!item.entra_no_saldo && <p className="text-xs text-amber-800">Anterior à data de referência. Não compõe o saldo calculado.</p>}
                    <button type="button" className="mt-1 text-xs font-semibold text-emerald-800" onClick={() => void apiClient.get<Record<string, string>>(`/financeiro/lancamentos/${item.id}/`).then((resposta) => setOrigem(resposta.data))}>Ver lançamento</button>
                  </div>
                  <span className={item.sentido === "entrada" ? "font-semibold text-emerald-700" : "font-semibold text-rose-700"}>
                    {item.sentido === "entrada" ? "+" : "−"} {dinheiro(item.valor)}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-sm font-semibold">Saldo atual da conta {dinheiro(extrato.dados.saldo_atual)}</p>
          {(extrato.dados.inicio || extrato.dados.fim) && extrato.dados.saldo_periodo_final !== extrato.dados.saldo_atual ? (
            <p className="mt-1 text-xs text-slate-500">O saldo final do período filtrado pode diferir do saldo atual da conta.</p>
          ) : null}
          <p className="mt-2 text-xs text-slate-500">{extrato.dados.mensagem}</p>
        </Janela>
      )}

      {origem && (
        <Janela titulo={`Lançamento nº ${origem.numero || origem.id}`} onFechar={() => setOrigem(null)}>
          <dl className="grid gap-2 text-sm sm:grid-cols-2">
            <div><dt className="text-xs text-slate-500">Descrição</dt><dd className="font-medium">{origem.descricao}</dd></div>
            <div><dt className="text-xs text-slate-500">Situação</dt><dd>{origem.situacao}</dd></div>
            <div><dt className="text-xs text-slate-500">Valor</dt><dd>{dinheiro(origem.valor)}</dd></div>
            <div><dt className="text-xs text-slate-500">Vencimento</dt><dd>{dataBr(origem.data_vencimento)}</dd></div>
            <div><dt className="text-xs text-slate-500">Data efetiva</dt><dd>{dataBr(origem.data_pagamento)}</dd></div>
            <div><dt className="text-xs text-slate-500">Conta</dt><dd>{origem.conta || "—"}</dd></div>
          </dl>
        </Janela>
      )}

      {confirmar && (
        <Janela titulo={confirmar.acao === "excluir" ? "Excluir conta" : confirmar.conta.ativa ? "Inativar conta" : "Reativar conta"} onFechar={() => { setConfirmar(null); setSubstitutaId(""); }} rodape={<div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2 text-sm" onClick={() => { setConfirmar(null); setSubstitutaId(""); }}>Cancelar</button><button type="button" disabled={confirmar.acao === "excluir" && (!confirmar.conta.pode_excluir || (Boolean(confirmar.conta.exige_substituta) && !substitutaId))} className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50" onClick={() => executarConfirmacao().catch((falha: { response?: { data?: { detail?: string; conta_substituta_id?: string } } }) => setErro(falha.response?.data?.detail || falha.response?.data?.conta_substituta_id || "Não foi possível concluir a operação."))}>Confirmar</button></div>}>
          <p className="text-sm text-slate-700">
            {confirmar.acao === "excluir"
              ? confirmar.conta.exige_substituta
                ? `Excluir ${confirmar.conta.nome}? Os lançamentos previstos e as recorrências passam para a conta escolhida. Pagamento realizado impede a exclusão.`
                : `Excluir ${confirmar.conta.nome}? Esta conta ainda não tem pagamento nem recebimento realizado.`
              : confirmar.conta.ativa
                ? confirmar.conta.no_disponivel
                ? `Inativar ${confirmar.conta.nome}? O saldo de ${dinheiro(confirmar.conta.saldo_atual)} continua no patrimônio e sai do saldo disponível.`
                : `Inativar ${confirmar.conta.nome}? O saldo de ${dinheiro(confirmar.conta.saldo_atual)} permanece no patrimônio e não entra no saldo disponível.`
                : `Reativar ${confirmar.conta.nome}?`}
          </p>
          {confirmar.acao === "excluir" && confirmar.conta.exige_substituta && (
            <label className="mt-3 block text-sm text-slate-700">
              Passar os lançamentos para
              <select className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" value={substitutaId} onChange={(evento) => setSubstitutaId(evento.target.value)}>
                <option value="">Escolha a conta</option>
                {(confirmar.conta.contas_substitutas || []).map((item) => (
                  <option key={item.id} value={item.id}>{item.nome}</option>
                ))}
              </select>
            </label>
          )}
          {confirmar.acao === "excluir" && !confirmar.conta.pode_excluir && (
            <p className="mt-2 text-sm text-rose-700">{confirmar.conta.motivo_bloqueio || "Esta conta tem pagamento ou recebimento realizado. Use a inativação para preservar o histórico."}</p>
          )}
        </Janela>
      )}
    </div>
  );
}

function MenuConta({
  conta, aberto, onAbrir, onFechar, onDetalhe, onEditar, onExtrato, onSituacao, onExcluir,
}: {
  conta: ContaFinanceira;
  aberto: boolean;
  onAbrir: () => void;
  onFechar: () => void;
  onDetalhe: () => void;
  onEditar: () => void;
  onExtrato: () => void;
  onSituacao: () => void;
  onExcluir: () => void;
}) {
  return (
    <MenuFlutuante aberto={aberto} onAbrir={onAbrir} onFechar={onFechar} rotulo={`Ações de ${conta.nome}`}>
      <ItemMenu onClick={onDetalhe}>Visualizar detalhes</ItemMenu>
      <ItemMenu onClick={onEditar}>Editar</ItemMenu>
      <ItemMenu onClick={onExtrato}>Consultar extrato</ItemMenu>
      <ItemMenu onClick={onSituacao}>{conta.ativa ? "Inativar" : "Reativar"}</ItemMenu>
      <ItemMenu perigo disabled={!conta.pode_excluir} title={conta.pode_excluir ? "" : (conta.motivo_bloqueio || "Conta com pagamento realizado. Inative para preservar o histórico.")} onClick={onExcluir}>Excluir</ItemMenu>
      {!conta.pode_excluir && conta.motivo_bloqueio && <p className="px-3 pb-2 text-[11px] text-slate-500">{conta.motivo_bloqueio}</p>}
    </MenuFlutuante>
  );
}

function Janela({ titulo, onFechar, children, rodape }: { titulo: string; onFechar: () => void; children: React.ReactNode; rodape?: React.ReactNode }) {
  return <JanelaFinanceira titulo={titulo} onFechar={onFechar} estreita rodape={rodape}>{children}</JanelaFinanceira>;
}
