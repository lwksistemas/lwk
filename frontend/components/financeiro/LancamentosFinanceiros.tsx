"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  ArrowLeftRight, Ban, Check, ChevronDown, Copy, Eye, Paperclip, Pencil, Search, ShoppingCart, Undo2, Wallet,
} from "lucide-react";
import apiClient from "@/lib/api-client";
import { formatarDataHoraFinanceira, hojeNoFuso } from "@/lib/financeiro-hora";
import {
  alteraSaldo, classeSituacao, classeValor, filtrosAdicionaisAtivos, formasDoTipo, fraseLancamentos, mascaraReais, mensagemSaldo, reaisParaApi,
  saldoDepois, subcategoriasDa, PERIODOS_LANCAMENTO,
} from "@/lib/lancamento-financeiro";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { MarcaInstituicao } from "./ContaFormulario";
import { IconeCategoria } from "./CategoriasFinanceiras";
import { ItemMenu, MenuFlutuante } from "./MenuFlutuante";

type ContaOpcao = {
  id: number; nome: string; instituicao: string; instituicao_codigo: string; tipo: string;
  saldo_atual: string; data_saldo: string;
};
type SubOpcao = { id: number; nome: string; icone: string };
type CategoriaOpcao = { id: number; nome: string; tipo: string; cor: string; icone: string; subcategorias: SubOpcao[] };
type Indicador = { valor: string; quantidade?: number; base: string };
type Resumo = {
  periodo: { codigo: string; inicio: string; fim: string };
  indicadores: Record<string, Indicador>;
  lancamentos: LancamentoLinha[];
  contas: ContaOpcao[];
  categorias: CategoriaOpcao[];
};
type LancamentoLinha = {
  id: number; numero: number; tipo: string; tipo_rotulo: string; status: string; situacao: string;
  descricao: string; valor: string; valor_pago?: string; data_competencia: string; data_vencimento: string; data_pagamento: string;
  categoria: string; categoria_icone: string; categoria_cor: string; subcategoria: string;
  conta: string; instituicao: string; instituicao_codigo: string; conta_id: number | null;
  conta_destino_id: number | null; categoria_id: number | null; subcategoria_id: number | null;
  conta_destino: string; instituicao_destino: string; instituicao_destino_codigo: string; forma: string;
  forma_rotulo: string; observacoes: string; altera_saldo: boolean; criado_em: string; usuario?: string;
  comprovantes?: { id: number; nome: string; tipo: string; tamanho: number }[];
  historico?: { acao: string; quando: string; usuario: string; motivo?: string; origem?: number | null; efeito_origem?: string; efeito_destino?: string }[];
  estornos?: { motivo: string; data_efetiva: string; quando: string; usuario: string; efeito_origem: string; efeito_destino: string }[];
  saldo_origem?: string; saldo_destino?: string; mensagem_saldo?: string;
};
type Formulario = {
  tipo: "receita" | "despesa" | "transferencia";
  id: number | null;
  origemId: number | null;
  chave: string;
  descricao: string;
  valor: string;
  competencia: string;
  vencimento: string;
  efetiva: string;
  situacao: string;
  contaId: string;
  destinoId: string;
  categoriaId: string;
  subcategoriaId: string;
  forma: string;
  observacoes: string;
  confirmarNegativo: boolean;
  travado: boolean;
  comprovantes: Anexo[];
};
type Anexo = { nome: string; tipo: string; conteudo: string; tamanho: number };
type Baixa = {
  item: LancamentoLinha;
  data: string;
  contaId: string;
  forma: string;
  observacoes: string;
  comprovantes: Anexo[];
  confirmarNegativo: boolean;
};

const VAZIO: Resumo = {
  periodo: { codigo: "mes_atual", inicio: "", fim: "" },
  indicadores: {},
  lancamentos: [],
  contas: [],
  categorias: [],
};

function hoje(): string {
  return hojeNoFuso();
}

function novo(tipo: Formulario["tipo"]): Formulario {
  const dia = hoje();
  return {
    tipo, id: null, origemId: null, chave: crypto.randomUUID(), descricao: "", valor: "", competencia: dia, vencimento: dia,
    efetiva: "", situacao: tipo === "transferencia" ? "programada" : "previsto", contaId: "", destinoId: "",
    categoriaId: "", subcategoriaId: "", forma: "a_definir", observacoes: "", confirmarNegativo: false, travado: false, comprovantes: [],
  };
}

function realizado(formulario: Formulario): boolean {
  return ["recebido", "pago", "realizada"].includes(formulario.situacao);
}

export function LancamentosFinanceiros({ perfil, demonstracao, onAtualizado }: { perfil: string; demonstracao: boolean; onAtualizado?: () => void }) {
  const [resumo, setResumo] = useState<Resumo>(VAZIO);
  const [periodo, setPeriodo] = useState("mes_atual");
  const [inicio, setInicio] = useState("");
  const [fim, setFim] = useState("");
  const [busca, setBusca] = useState("");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [tipoData, setTipoData] = useState("movimento");
  const [tipo, setTipo] = useState("");
  const [contaId, setContaId] = useState("");
  const [categoriaId, setCategoriaId] = useState("");
  const [subcategoriaId, setSubcategoriaId] = useState("");
  const [situacao, setSituacao] = useState("");
  const [exibirCancelados, setExibirCancelados] = useState(false);
  const [menu, setMenu] = useState<number | null>(null);
  const [formulario, setFormulario] = useState<Formulario | null>(null);
  const [detalhe, setDetalhe] = useState<LancamentoLinha | null>(null);
  const [confirmando, setConfirmando] = useState<Baixa | null>(null);
  const [estornando, setEstornando] = useState<LancamentoLinha | null>(null);
  const [cancelando, setCancelando] = useState<LancamentoLinha | null>(null);
  const [motivoCancelamento, setMotivoCancelamento] = useState("");
  const [motivo, setMotivo] = useState("");
  const gravacao = useRef(false);
  const [dataEstorno, setDataEstorno] = useState(hoje());
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const [salvando, setSalvando] = useState(false);
  const adicionais = filtrosAdicionaisAtivos({ tipoData, tipo, contaId, categoriaId, subcategoriaId, situacao, exibirCancelados });

  function carregar() {
    if (demonstracao) return Promise.resolve(true);
    return apiClient.get<Resumo>("/financeiro/lancamentos/", {
      params: { periodo, inicio, fim, busca, tipo_data: tipoData, tipo, conta_id: contaId, categoria_id: categoriaId, subcategoria_id: subcategoriaId, situacao, exibir_cancelados: exibirCancelados ? "1" : "" },
    }).then((resposta) => {
      setResumo(resposta.data);
      return true;
    }).catch((falha: { response?: { status?: number } }) => {
      setErro(falha.response?.status === 403 ? "Seu usuário não tem permissão para ver os lançamentos." : "Não foi possível carregar os lançamentos.");
      return false;
    });
  }

  useEffect(() => { carregar(); }, [periodo, inicio, fim, busca, tipoData, tipo, contaId, categoriaId, subcategoriaId, situacao, exibirCancelados, demonstracao]);

  const subsFiltro = subcategoriasDa(resumo.categorias, categoriaId);
  const categoriasDoTipo = formulario ? resumo.categorias.filter((item) => item.tipo === formulario.tipo) : [];
  const subsFormulario = formulario ? subcategoriasDa(categoriasDoTipo, formulario.categoriaId) : [];
  const contaEscolhida = resumo.contas.find((item) => String(item.id) === formulario?.contaId);
  const destinoEscolhido = resumo.contas.find((item) => String(item.id) === formulario?.destinoId);
  const valorNumero = Number(reaisParaApi(formulario?.valor || "")) || 0;
  const mudaSaldo = formulario ? alteraSaldo(realizado(formulario), formulario.efetiva, contaEscolhida?.data_saldo || "") : false;
  const saldoAtual = Number(contaEscolhida?.saldo_atual || 0);
  const saldoPosterior = formulario ? saldoDepois(saldoAtual, formulario.tipo, valorNumero, mudaSaldo) : saldoAtual;
  const destinoAtual = Number(destinoEscolhido?.saldo_atual || 0);
  const destinoMuda = formulario ? alteraSaldo(realizado(formulario), formulario.efetiva, destinoEscolhido?.data_saldo || "") : false;
  const dataSimulacao = formulario ? (realizado(formulario) ? formulario.efetiva : formulario.vencimento) : "";
  const origemProjetada = formulario ? saldoDepois(saldoAtual, formulario.tipo, valorNumero, alteraSaldo(true, dataSimulacao, contaEscolhida?.data_saldo || "")) : saldoAtual;
  const destinoProjetado = formulario ? saldoDepois(destinoAtual, formulario.tipo, valorNumero, alteraSaldo(true, dataSimulacao, destinoEscolhido?.data_saldo || ""), true) : destinoAtual;
  const negativo = Boolean(formulario && formulario.tipo !== "receita" && mudaSaldo && saldoPosterior < 0);
  const textoSaldo = formulario ? mensagemSaldo(formulario.tipo, realizado(formulario), mudaSaldo, negativo) : "";

  function payload(extra: Partial<Formulario> = {}) {
    if (!formulario) return {};
    const atual = { ...formulario, ...extra };
    return {
      tipo: atual.tipo, descricao: atual.descricao, valor: reaisParaApi(atual.valor), situacao: atual.situacao,
      data_competencia: atual.competencia, data_vencimento: atual.tipo === "transferencia" ? atual.efetiva || atual.vencimento : atual.vencimento,
      data: atual.tipo === "transferencia" ? (atual.efetiva || atual.vencimento) : undefined,
      data_pagamento: realizado(atual) ? atual.efetiva : "",
      conta_id: atual.contaId, conta_destino_id: atual.destinoId || null,
      categoria_id: atual.categoriaId || null, subcategoria_id: atual.subcategoriaId || null,
      forma: atual.tipo === "transferencia" ? "" : atual.forma, observacoes: atual.observacoes,
      comprovantes: atual.comprovantes, confirmar_negativo: atual.confirmarNegativo, chave_idempotencia: atual.chave,
      origem_id: atual.origemId || undefined,
    };
  }

  async function salvar(confirmarNegativo = false) {
    if (!formulario || gravacao.current) return;
    gravacao.current = true;
    setSalvando(true);
    setErro("");
    try {
      const corpo = payload({ confirmarNegativo });
      if (formulario.id) await apiClient.patch(`/financeiro/lancamentos/${formulario.id}/`, corpo);
      else await apiClient.post("/financeiro/lancamentos/", corpo);
      setFormulario(null);
      if (await carregar()) {
        onAtualizado?.();
        setAviso("Lançamento gravado.");
      }
    } catch (falha: unknown) {
      const resposta = (falha as { response?: { status?: number; data?: { detail?: string; exige_confirmacao?: boolean; valor?: string } } }).response;
      if (resposta?.status === 409 && resposta.data?.exige_confirmacao) setFormulario({ ...formulario, confirmarNegativo: true });
      else setErro(resposta?.data?.detail || resposta?.data?.valor || "Não foi possível gravar o lançamento.");
    } finally {
      gravacao.current = false;
      setSalvando(false);
    }
  }

  async function abrirDetalhe(id: number) {
    setMenu(null);
    const resposta = await apiClient.get<LancamentoLinha>(`/financeiro/lancamentos/${id}/`);
    setDetalhe(resposta.data);
  }

  async function acao(caminho: string, corpo: object, fechar: () => void, avisoOperacao = "Operação registrada no histórico.") {
    if (gravacao.current) return;
    gravacao.current = true;
    setSalvando(true);
    setErro("");
    try {
      await apiClient.post(caminho, corpo);
      fechar();
      if (await carregar()) {
        onAtualizado?.();
        setAviso(avisoOperacao);
      }
    } catch (falha: unknown) {
      const resposta = (falha as { response?: { status?: number; data?: { detail?: string; motivo?: string; valor_efetivo?: string; exige_confirmacao?: boolean } } }).response;
      if (resposta?.status === 409 && resposta.data?.exige_confirmacao) {
        setConfirmando((atual) => atual ? { ...atual, confirmarNegativo: true } : atual);
        setErro("A conta de origem ficará negativa. Confirme novamente para concluir.");
        return;
      }
      setErro(mensagemErro(resposta?.data, "Não foi possível concluir a operação."));
    } finally {
      gravacao.current = false;
      setSalvando(false);
    }
  }

  async function baixar(id: number, nome: string, visualizar: boolean) {
    const resposta = await apiClient.get(`/financeiro/comprovantes/${id}/${visualizar ? "" : "?baixar=1"}`, { responseType: "blob" });
    const url = URL.createObjectURL(resposta.data);
    if (visualizar) window.open(url, "_blank", "noopener");
    else {
      const link = document.createElement("a");
      link.href = url;
      link.download = nome;
      link.click();
    }
  }

  const indicadores = resumo.indicadores;
  const cartoes = [
    ["Receitas realizadas", "Recebimento efetivo", indicadores.receitas_realizadas, "border-emerald-100 bg-emerald-50 text-emerald-800", <Wallet className="h-4 w-4" />],
    ["Despesas realizadas", "Pagamento efetivo", indicadores.despesas_realizadas, "border-rose-100 bg-rose-50 text-rose-800", <ShoppingCart className="h-4 w-4" />],
    ["Resultado do período", "Receitas menos despesas", indicadores.resultado, "border-slate-200 bg-slate-50 text-slate-700", <span className="text-sm font-bold">=</span>],
    ["Transferências realizadas", "Fora do resultado", indicadores.transferencias_realizadas, "border-blue-100 bg-blue-50 text-blue-800", <ArrowLeftRight className="h-4 w-4" />],
    ["Receitas previstas em aberto", "Vencimento em aberto", indicadores.receitas_previstas, "border-emerald-100 bg-emerald-50/60 text-emerald-800", <Wallet className="h-4 w-4" />],
    ["Despesas previstas em aberto", "Vencimento em aberto", indicadores.despesas_previstas, "border-rose-100 bg-rose-50/60 text-rose-800", <ShoppingCart className="h-4 w-4" />],
  ] as const;

  return (
    <div className="min-w-0 space-y-4" onClick={() => setMenu(null)}>
      <section className="sm:relative sm:overflow-hidden sm:rounded-3xl sm:bg-[#0B3A4A] sm:text-white sm:shadow-sm">
        <div className="absolute inset-y-0 right-0 hidden w-[46%] sm:block" aria-hidden>
          <img src="/financeiro/banner.jpg" alt="" className="h-full w-full object-cover object-right" />
          <div className="absolute inset-0 bg-gradient-to-r from-[#0B3A4A] via-[#0B3A4A]/50 to-transparent" />
        </div>
        <div className="relative z-10 sm:w-[60%] sm:p-6">
          <h1 className="text-2xl font-bold text-slate-900 sm:text-3xl sm:text-white">Lançamentos</h1>
          <p className="mt-1 text-sm text-slate-500 sm:text-cyan-50">{fraseLancamentos(perfil)}</p>
        </div>
      </section>
      <div className="grid grid-cols-1 gap-2 sm:flex sm:justify-end">
        <button type="button" className="rounded-xl bg-emerald-600 px-4 py-3 text-sm font-semibold text-white" onClick={() => { setErro(""); setFormulario(novo("receita")); }}>Nova receita</button>
        <button type="button" className="rounded-xl bg-rose-600 px-4 py-3 text-sm font-semibold text-white" onClick={() => { setErro(""); setFormulario(novo("despesa")); }}>Nova despesa</button>
        <button type="button" className="rounded-xl bg-blue-700 px-4 py-3 text-sm font-semibold text-white" onClick={() => { setErro(""); setFormulario(novo("transferencia")); }}>Nova transferência</button>
      </div>
      {(aviso || erro) && !formulario && <p className={`rounded-xl px-3 py-2 text-sm ${erro ? "bg-rose-50 text-rose-800" : "bg-emerald-50 text-emerald-900"}`}>{erro || aviso}</p>}
      <section className="grid grid-cols-2 gap-2 lg:grid-cols-3">
        {cartoes.map(([titulo, curto, dados, classe, icone]) => (
          <article key={titulo} className={`rounded-2xl border p-2 sm:p-3 ${classe}`}>
            <div className="flex items-center gap-1.5">{icone}<p className="text-[11px] font-semibold leading-tight sm:text-sm">{titulo}</p></div>
            <p className="mt-1 whitespace-nowrap text-base font-bold tabular-nums text-slate-950 sm:text-2xl">{dinheiro(dados?.valor)}</p>
            <p className="truncate text-[10px] text-slate-500 sm:hidden">{curto}</p>
            <p className="hidden text-[11px] leading-snug text-slate-500 sm:block">{dados?.quantidade != null ? `${dados.quantidade} lançamento${dados.quantidade === 1 ? "" : "s"} · ` : ""}{dados?.base}</p>
          </article>
        ))}
      </section>
      <section className="rounded-3xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <Campo rotulo="Período">
            <select aria-label="Período" value={periodo} onChange={(evento) => setPeriodo(evento.target.value)} className={seletor}>
              {PERIODOS_LANCAMENTO.map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
            </select>
          </Campo>
          {periodo === "personalizado" && (
            <>
              <Campo rotulo="Data inicial"><input type="date" aria-label="Data inicial" value={inicio} onChange={(evento) => setInicio(evento.target.value)} className={seletor} /></Campo>
              <Campo rotulo="Data final"><input type="date" aria-label="Data final" value={fim} onChange={(evento) => setFim(evento.target.value)} className={seletor} /></Campo>
            </>
          )}
          <label className="relative block sm:ml-auto sm:w-72">
            <span className="sr-only">Buscar descrição ou número</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input value={busca} onChange={(evento) => setBusca(evento.target.value)} placeholder="Buscar descrição ou nº..." className="w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-sm" />
          </label>
          <button type="button" className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold" onClick={() => setFiltrosAbertos((valor) => !valor)}>
            Filtros {adicionais > 0 && <span className="ml-1 rounded-full bg-emerald-100 px-2 py-0.5 text-xs text-emerald-800">{adicionais}</span>}
          </button>
        </div>
        {filtrosAbertos && (
          <div className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            <Campo rotulo="Tipo de data">
              <select aria-label="Tipo de data" value={tipoData} onChange={(evento) => setTipoData(evento.target.value)} className={seletor}>
                <option value="movimento">Data do movimento</option><option value="competencia">Competência</option><option value="vencimento">Vencimento</option><option value="realizacao">Realização</option>
              </select>
            </Campo>
            <Campo rotulo="Tipo de lançamento">
              <select aria-label="Tipo de lançamento" value={tipo} onChange={(evento) => setTipo(evento.target.value)} className={seletor}>
                <option value="">Todos</option><option value="receita">Receita</option><option value="despesa">Despesa</option><option value="transferencia">Transferência</option>
              </select>
            </Campo>
            <Campo rotulo="Conta bancária">
              <select aria-label="Conta bancária" value={contaId} onChange={(evento) => setContaId(evento.target.value)} className={seletor}>
                <option value="">Todas</option>
                {resumo.contas.map((conta) => <option key={conta.id} value={conta.id}>{conta.nome}</option>)}
              </select>
            </Campo>
            <Campo rotulo="Categoria">
              <select aria-label="Categoria" value={categoriaId} onChange={(evento) => { setCategoriaId(evento.target.value); setSubcategoriaId(""); }} className={seletor}>
                <option value="">Todas</option>
                {resumo.categorias.map((categoria) => <option key={categoria.id} value={categoria.id}>{categoria.nome}</option>)}
              </select>
            </Campo>
            <Campo rotulo="Subcategoria">
              <select aria-label="Subcategoria" value={subcategoriaId} onChange={(evento) => setSubcategoriaId(evento.target.value)} className={seletor}>
                <option value="">Todas</option>
                {subsFiltro.map((sub) => <option key={sub.id} value={sub.id}>{sub.nome}</option>)}
              </select>
            </Campo>
            <Campo rotulo="Situação">
              <select aria-label="Situação" value={situacao} onChange={(evento) => setSituacao(evento.target.value)} className={seletor}>
                <option value="">Todas</option><option value="Previsto">Previsto</option><option value="Programada">Programada</option><option value="Recebido">Recebido</option><option value="Pago">Pago</option><option value="Transferido">Transferido</option><option value="Vencido">Vencido</option><option value="Cancelado">Cancelado</option>
              </select>
            </Campo>
            <label className="flex items-center gap-2 self-end pb-2 text-sm text-slate-700">
              <input type="checkbox" checked={exibirCancelados} onChange={(evento) => setExibirCancelados(evento.target.checked)} />
              Exibir lançamentos cancelados
            </label>
          </div>
        )}
        {(adicionais > 0 || busca || periodo !== "mes_atual") && (
          <button type="button" className="mt-2 text-sm font-semibold text-emerald-700" onClick={() => { setBusca(""); setPeriodo("mes_atual"); setInicio(""); setFim(""); setTipoData("movimento"); setTipo(""); setContaId(""); setCategoriaId(""); setSubcategoriaId(""); setSituacao(""); setExibirCancelados(false); }}>Limpar filtros</button>
        )}
        <div className="mt-4 hidden md:block">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500"><tr><th className="py-2">Descrição</th><th>Datas</th><th>Classificação</th><th>Conta</th><th>Situação</th><th>Valor</th><th /></tr></thead>
            <tbody>
              {resumo.lancamentos.map((item) => (
                <tr key={item.id} className="border-t border-slate-100">
                  <td className="py-3"><b>{item.descricao}</b><br /><span className="text-xs text-slate-500">nº {item.numero}</span><br /><Selo item={item} /></td>
                  <td>{datas(item)}</td>
                  <td>{item.categoria || "Sem categoria"}{item.subcategoria ? <><br />{item.subcategoria}</> : null}</td>
                  <td><ContaResumo item={item} /></td>
                  <td><Selo item={item} situacao /></td>
                  <td className={classeValor(item.status, item.tipo)}>{dinheiro(item.valor)}</td>
                  <td><MenuAcoes item={item} aberto={menu === item.id} onAbrir={() => setMenu(menu === item.id ? null : item.id)} onFechar={() => setMenu(null)} onDetalhe={() => void abrirDetalhe(item.id)} onEditar={() => prepararEdicao(item, setFormulario, setMenu)} onConfirmar={() => abrirConfirmacao(item, setConfirmando, setMenu)} onDuplicar={() => prepararDuplicacao(item, setFormulario, setMenu)} onCancelar={() => abrirCancelamento(item, setCancelando, setMotivoCancelamento, setMenu, setErro)} onEstornar={() => { setMenu(null); setEstornando(item); setMotivo(""); }} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 space-y-2 md:hidden">
          {resumo.lancamentos.map((item) => (
            <article key={item.id} className="flex items-start gap-3 border-t border-slate-100 py-3">
              <span className={`mt-0.5 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-white ${fundoTipo(item.tipo)}`} style={item.categoria_cor ? { background: item.categoria_cor } : undefined}><IconeCategoria id={item.categoria_icone || ""} /></span>
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold">{item.descricao}</p>
                <p className="text-xs text-slate-500">nº {item.numero}</p>
                <p className="truncate text-xs text-slate-500">{item.categoria || item.tipo_rotulo} · {item.conta}{item.conta_destino ? ` → ${item.conta_destino}` : ""}</p>
                <p className="text-xs text-slate-500"><span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${classeSituacao(item.situacao)}`}>{item.situacao}</span> · {dataPrincipal(item)}</p>
              </div>
              <div className="text-right">
                <p className={`whitespace-nowrap font-bold ${classeValor(item.status, item.tipo)}`}>{dinheiro(item.valor)}</p>
                <MenuAcoes item={item} aberto={menu === item.id} onAbrir={() => setMenu(menu === item.id ? null : item.id)} onFechar={() => setMenu(null)} onDetalhe={() => void abrirDetalhe(item.id)} onEditar={() => prepararEdicao(item, setFormulario, setMenu)} onConfirmar={() => abrirConfirmacao(item, setConfirmando, setMenu)} onDuplicar={() => prepararDuplicacao(item, setFormulario, setMenu)} onCancelar={() => abrirCancelamento(item, setCancelando, setMotivoCancelamento, setMenu, setErro)} onEstornar={() => { setMenu(null); setEstornando(item); setMotivo(""); }} />
              </div>
            </article>
          ))}
        </div>
        {resumo.lancamentos.length === 0 && <p className="py-10 text-center text-sm text-slate-500">{exibirCancelados ? "Nenhum lançamento neste período." : "Nenhum lançamento em aberto neste período. Os cancelados ficam ocultos."}</p>}
      </section>

      {formulario && (
        <Janela titulo={formulario.id ? (formulario.tipo === "transferencia" ? "Editar transferência" : "Editar lançamento") : formulario.tipo === "receita" ? "Nova receita" : formulario.tipo === "despesa" ? "Nova despesa" : "Nova transferência"} onFechar={() => setFormulario(null)} rodape={<div className="flex justify-end gap-2"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setFormulario(null)}>Cancelar</button><button type="button" disabled={salvando} className={`rounded-xl px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60 ${formulario.tipo === "receita" ? "bg-emerald-600" : formulario.tipo === "despesa" ? "bg-rose-600" : "bg-blue-700"}`} onClick={() => void salvar(formulario.confirmarNegativo || negativo)}>{rotuloSalvar(formulario, negativo)}</button></div>}>
          {formulario.origemId ? <p className="mb-3 rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-600">Cópia do lançamento nº {formulario.origemId}. Nada é gravado até salvar, e o novo registro nasce {formulario.tipo === "transferencia" ? "programado" : "previsto"}.</p> : null}
          <div className="grid gap-3 sm:grid-cols-2">
            <Campo rotulo="Descrição"><input value={formulario.descricao} onChange={(evento) => setFormulario({ ...formulario, descricao: evento.target.value })} className={seletor} /></Campo>
            <Campo rotulo="Valor"><input inputMode="numeric" aria-label="Valor" value={formulario.valor} disabled={formulario.travado} onChange={(evento) => setFormulario({ ...formulario, valor: mascaraReais(evento.target.value) })} className={seletor} /></Campo>
            {formulario.tipo !== "transferencia" ? (
              <>
                <Campo rotulo="Competência"><input type="date" value={formulario.competencia} disabled={formulario.travado} onChange={(evento) => setFormulario({ ...formulario, competencia: evento.target.value })} className={seletor} /></Campo>
                <Campo rotulo="Vencimento"><input type="date" value={formulario.vencimento} disabled={formulario.travado} onChange={(evento) => setFormulario({ ...formulario, vencimento: evento.target.value })} className={seletor} /></Campo>
                <Campo rotulo="Situação">
                  <select aria-label="Situação do lançamento" value={formulario.situacao} disabled={formulario.travado || Boolean(formulario.origemId)} onChange={(evento) => setFormulario({ ...formulario, situacao: evento.target.value, efetiva: evento.target.value === "previsto" ? formulario.efetiva : (formulario.efetiva || hoje()) })} className={seletor}>
                    <option value="previsto">Previsto</option>
                    <option value={formulario.tipo === "receita" ? "recebido" : "pago"}>{formulario.tipo === "receita" ? "Recebido" : "Pago"}</option>
                  </select>
                </Campo>
                {realizado(formulario) && <Campo rotulo={formulario.tipo === "receita" ? "Recebido em" : "Pago em"}><input type="date" aria-label="Data efetiva" value={formulario.efetiva} disabled={formulario.travado} onChange={(evento) => setFormulario({ ...formulario, efetiva: evento.target.value })} className={seletor} /></Campo>}
                <SeletorConta rotulo="Conta bancária" contas={resumo.contas} valor={formulario.contaId} desabilitado={formulario.travado} onChange={(valor) => setFormulario({ ...formulario, contaId: valor })} />
                <Campo rotulo="Categoria">
                  <select aria-label="Categoria do lançamento" value={formulario.categoriaId} onChange={(evento) => setFormulario({ ...formulario, categoriaId: evento.target.value, subcategoriaId: "" })} className={seletor}>
                    <option value="">Sem classificação</option>
                    {categoriasDoTipo.map((categoria) => <option key={categoria.id} value={categoria.id}>{categoria.nome}</option>)}
                  </select>
                </Campo>
                <Campo rotulo="Subcategoria">
                  <select aria-label="Subcategoria do lançamento" value={formulario.subcategoriaId} disabled={!formulario.categoriaId} onChange={(evento) => setFormulario({ ...formulario, subcategoriaId: evento.target.value })} className={seletor}>
                    <option value="">{formulario.categoriaId ? "Opcional" : "Selecione a categoria"}</option>
                    {subsFormulario.map((sub) => <option key={sub.id} value={sub.id}>{sub.nome}</option>)}
                  </select>
                </Campo>
                <Campo rotulo={formulario.tipo === "receita" ? "Forma de recebimento" : "Forma de pagamento"}>
                  <select aria-label="Forma" value={formulario.forma} onChange={(evento) => setFormulario({ ...formulario, forma: evento.target.value })} className={seletor}>
                    {formasDoTipo(formulario.tipo).map(([codigo, rotulo]) => <option key={codigo} value={codigo}>{rotulo}</option>)}
                  </select>
                  <span className="mt-1 block text-[11px] font-normal text-slate-500">Forma deste lançamento. Transferência entre contas próprias fica em Nova transferência.</span>
                </Campo>
              </>
            ) : (
              <>
                <Campo rotulo="Situação">
                  <select aria-label="Situação da transferência" value={formulario.situacao} disabled={formulario.travado || Boolean(formulario.origemId)} onChange={(evento) => setFormulario({ ...formulario, situacao: evento.target.value, efetiva: evento.target.value === "realizada" ? (formulario.efetiva || formulario.vencimento || hoje()) : formulario.efetiva })} className={seletor}>
                    <option value="programada">Programada</option><option value="realizada">Transferido</option>
                  </select>
                </Campo>
                <Campo rotulo={realizado(formulario) ? "Data efetiva" : "Data prevista"}><input type="date" disabled={formulario.travado} value={realizado(formulario) ? formulario.efetiva : formulario.vencimento} onChange={(evento) => setFormulario(realizado(formulario) ? { ...formulario, efetiva: evento.target.value } : { ...formulario, vencimento: evento.target.value })} className={seletor} /></Campo>
                <SeletorConta rotulo="Conta de origem" contas={resumo.contas} valor={formulario.contaId} desabilitado={formulario.travado} onChange={(valor) => setFormulario({ ...formulario, contaId: valor, destinoId: formulario.destinoId === valor ? "" : formulario.destinoId })} />
                <SeletorConta rotulo="Conta de destino" contas={resumo.contas.filter((conta) => String(conta.id) !== formulario.contaId)} valor={formulario.destinoId} desabilitado={formulario.travado} onChange={(valor) => setFormulario({ ...formulario, destinoId: valor })} />
                {formulario.contaId && formulario.destinoId && formulario.contaId === formulario.destinoId && <p className="text-sm text-rose-700 sm:col-span-2">A origem e o destino precisam ser contas diferentes.</p>}
                <div className="grid gap-3 sm:col-span-2 sm:grid-cols-2">
                  {contaEscolhida && <CartaoTransferencia conta={contaEscolhida} sentido="saida" valor={valorNumero} projetado={origemProjetada} legenda={legendaTransferencia(realizado(formulario), mudaSaldo)} aviso={origemProjetada < 0} />}
                  {destinoEscolhido && <CartaoTransferencia conta={destinoEscolhido} sentido="entrada" valor={valorNumero} projetado={destinoProjetado} legenda={legendaTransferencia(realizado(formulario), destinoMuda)} />}
                </div>
              </>
            )}
            <label className="block text-sm sm:col-span-2">Observações<textarea value={formulario.observacoes} onChange={(evento) => setFormulario({ ...formulario, observacoes: evento.target.value })} rows={2} className={`${seletor} mt-1`} /></label>
            {formulario.tipo !== "transferencia" && (
              <ComprovantesCampo anexos={formulario.comprovantes} onChange={(anexos) => setFormulario({ ...formulario, comprovantes: anexos })} onInvalido={setErro} />
            )}
          </div>
          {formulario.travado && <p className="mt-3 rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-600">Valor, conta e datas de um lançamento realizado permanecem. A correção do dinheiro é feita pelo estorno.</p>}
          <p className={`mt-3 rounded-xl px-3 py-2 text-sm ${negativo ? "bg-amber-50 text-amber-900" : "text-slate-600"}`}>{textoSaldo}</p>
          {erro && <p className="mt-2 text-sm text-rose-700">{erro}</p>}
        </Janela>
      )}

      {detalhe && (
        <Janela titulo="Detalhes do lançamento" onFechar={() => setDetalhe(null)} estreita rodape={<div className="flex justify-end"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setDetalhe(null)}>Fechar</button></div>}>
          <dl className="grid gap-3 sm:grid-cols-2">
            <Leitura rotulo="Número">{detalhe.numero}</Leitura>
            <Leitura rotulo="Descrição">{detalhe.descricao}</Leitura>
            <Leitura rotulo="Valor previsto"><span className={classeValor(detalhe.status, detalhe.tipo)}>{dinheiro(detalhe.valor)}</span></Leitura>
            {detalhe.status === "realizado" && <Leitura rotulo="Valor efetivo">{dinheiro(detalhe.valor_pago || detalhe.valor)}</Leitura>}
            <Leitura rotulo="Situação"><span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${classeSituacao(detalhe.situacao)}`}>{detalhe.situacao}</span></Leitura>
            <Leitura rotulo="Tipo">{detalhe.tipo_rotulo}</Leitura>
            <Leitura rotulo="Conta bancária"><ContaResumo item={detalhe} /></Leitura>
            {detalhe.conta_destino ? <Leitura rotulo="Conta de destino"><span className="inline-flex items-center gap-2"><MarcaInstituicao codigo={detalhe.instituicao_destino_codigo} nome={detalhe.instituicao_destino || detalhe.conta_destino} />{detalhe.conta_destino}</span></Leitura> : null}
            <Leitura rotulo="Categoria">{detalhe.categoria || "Sem categoria"}</Leitura>
            <Leitura rotulo="Subcategoria">{detalhe.subcategoria || "—"}</Leitura>
            <Leitura rotulo={detalhe.tipo === "receita" ? "Forma de recebimento" : "Forma de pagamento"}>{detalhe.forma_rotulo || "—"}</Leitura>
            <Leitura rotulo="Competência">{formatar(detalhe.data_competencia)}</Leitura>
            <Leitura rotulo={detalhe.tipo === "transferencia" ? "Data prevista" : "Vencimento"}>{formatar(detalhe.data_vencimento)}</Leitura>
            <Leitura rotulo="Data efetiva">{formatar(detalhe.data_pagamento)}</Leitura>
            <div className="sm:col-span-2"><Leitura rotulo="Observações">{detalhe.observacoes || "—"}</Leitura></div>
          </dl>
          <h3 className="mt-4 text-sm font-semibold">Comprovantes</h3>
          {detalhe.comprovantes && detalhe.comprovantes.length > 0 ? (
            <ul className="mt-2 space-y-2">{detalhe.comprovantes.map((anexo) => <ComprovanteSalvo key={anexo.id} nome={anexo.nome} tipo={anexo.tipo} tamanho={anexo.tamanho} onVer={() => void baixar(anexo.id, anexo.nome, true)} onBaixar={() => void baixar(anexo.id, anexo.nome, false)} />)}</ul>
          ) : <p className="mt-1 text-sm text-slate-500">Nenhum comprovante.</p>}
          <h3 className="mt-4 text-sm font-semibold">Histórico</h3>
          {detalhe.historico && detalhe.historico.length > 0 ? (
            <ol className="mt-2 space-y-2 border-l border-slate-200 pl-3">
              {detalhe.historico.map((evento, indice) => (
                <li key={indice} className="text-sm">
                  <p className={`font-semibold ${evento.acao === "estornada" ? "text-amber-800" : evento.acao === "cancelada" ? "text-slate-500" : "text-slate-800"}`}>{textoEvento(evento)}</p>
                  <p className="text-slate-500">{formatarDataHoraFinanceira(evento.quando)} · {evento.usuario || "usuário"}</p>
                  {evento.motivo ? <p className="text-slate-600">Motivo: {evento.motivo}</p> : null}
                  {evento.acao === "estornada" && evento.efeito_origem ? <p className="text-slate-600">Efeito na origem {dinheiro(evento.efeito_origem)}{evento.efeito_destino && evento.efeito_destino !== "0.00" ? ` e no destino ${dinheiro(evento.efeito_destino)}` : ""}.</p> : null}
                </li>
              ))}
            </ol>
          ) : <p className="mt-1 text-sm text-slate-500">Incluído por {detalhe.usuario || "usuário"} em {formatarDataHoraFinanceira(detalhe.criado_em)}.</p>}
        </Janela>
      )}

      {confirmando && (
        <Janela titulo={confirmando.item.tipo === "receita" ? "Confirmar recebimento" : confirmando.item.tipo === "despesa" ? "Confirmar pagamento" : "Confirmar transferência"} onFechar={() => setConfirmando(null)} estreita rodape={<div className="flex justify-end gap-2"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setConfirmando(null)}>Cancelar</button><button type="button" disabled={salvando} className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void acao(`/financeiro/lancamentos/${confirmando.item.id}/confirmar/`, { data_efetiva: confirmando.data, valor_efetivo: confirmando.item.valor, conta_id: confirmando.contaId || undefined, forma: confirmando.item.tipo === "transferencia" ? undefined : confirmando.forma, observacoes: confirmando.observacoes, comprovantes: confirmando.comprovantes, confirmar_negativo: confirmando.confirmarNegativo }, () => setConfirmando(null))}>{confirmando.confirmarNegativo ? "Confirmar mesmo assim" : "Confirmar"}</button></div>}>
          <p className="font-semibold">{confirmando.item.descricao}</p>
          <p className="mt-2 text-sm">Valor previsto {dinheiro(confirmando.item.valor)}. Nesta etapa a baixa é integral: o valor realizado permanece igual ao previsto e o histórico do valor original é preservado.</p>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <Campo rotulo="Data efetiva"><input type="date" aria-label="Data da confirmação" value={confirmando.data} onChange={(evento) => setConfirmando({ ...confirmando, data: evento.target.value })} className={seletor} /></Campo>
            <Campo rotulo="Valor efetivo"><input aria-label="Valor efetivo" value={dinheiro(confirmando.item.valor)} readOnly className={seletor} /></Campo>
            {confirmando.item.tipo === "transferencia" ? (
              <p className="text-sm sm:col-span-2">{confirmando.item.conta} → {confirmando.item.conta_destino}. A transferência só altera os saldos nesta confirmação.</p>
            ) : (
              <>
                <SeletorConta rotulo="Conta bancária" contas={resumo.contas} valor={confirmando.contaId} onChange={(valor) => setConfirmando({ ...confirmando, contaId: valor })} />
                <Campo rotulo={confirmando.item.tipo === "receita" ? "Forma de recebimento" : "Forma de pagamento"}>
                  <select aria-label="Forma da confirmação" value={confirmando.forma} onChange={(evento) => setConfirmando({ ...confirmando, forma: evento.target.value })} className={seletor}>
                    {formasDoTipo(confirmando.item.tipo).map(([codigo, rotulo]) => <option key={codigo} value={codigo}>{rotulo}</option>)}
                  </select>
                </Campo>
              </>
            )}
            <label className="block text-sm sm:col-span-2">Observações<textarea aria-label="Observações da confirmação" value={confirmando.observacoes} onChange={(evento) => setConfirmando({ ...confirmando, observacoes: evento.target.value })} rows={2} className={`${seletor} mt-1`} /></label>
            {confirmando.item.tipo !== "transferencia" && (
              <ComprovantesCampo anexos={confirmando.comprovantes} onChange={(anexos) => setConfirmando({ ...confirmando, comprovantes: anexos })} onInvalido={setErro} />
            )}
          </div>
          {erro && <p className="mt-2 text-sm text-rose-700">{erro}</p>}
        </Janela>
      )}

      {cancelando && (
        <Janela titulo={cancelando.tipo === "transferencia" ? "Cancelar transferência" : "Cancelar lançamento"} onFechar={() => setCancelando(null)} estreita rodape={<div className="flex justify-end gap-2"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setCancelando(null)}>Voltar</button><button type="button" disabled={salvando || !motivoCancelamento.trim()} className="rounded-xl bg-red-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void acao(`/financeiro/lancamentos/${cancelando.id}/cancelar/`, { motivo: motivoCancelamento }, () => setCancelando(null), "Lançamento cancelado.")}>Confirmar cancelamento</button></div>}>
          <dl className="grid gap-3 sm:grid-cols-2">
            <Leitura rotulo="Número">{cancelando.numero}</Leitura>
            <Leitura rotulo="Descrição">{cancelando.descricao}</Leitura>
            <Leitura rotulo="Valor">{dinheiro(cancelando.valor)}</Leitura>
            <Leitura rotulo="Conta bancária"><ContaResumo item={cancelando} /></Leitura>
            <Leitura rotulo={cancelando.tipo === "transferencia" ? "Data prevista" : "Vencimento"}>{formatar(cancelando.data_vencimento)}</Leitura>
          </dl>
          <p className="mt-3 text-sm text-slate-600">O registro permanece no histórico e o saldo bancário não muda. O valor sai dos previstos em aberto.</p>
          <Campo rotulo="Motivo do cancelamento"><textarea aria-label="Motivo do cancelamento" value={motivoCancelamento} onChange={(evento) => setMotivoCancelamento(evento.target.value)} rows={2} className={`${seletor} mt-1`} /></Campo>
          {erro && <p className="mt-2 text-sm text-rose-700">{erro}</p>}
        </Janela>
      )}

      {estornando && (
        <Janela titulo={estornando.tipo === "transferencia" ? "Estornar transferência" : "Estornar lançamento"} onFechar={() => setEstornando(null)} estreita rodape={<div className="flex justify-end gap-2"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setEstornando(null)}>Cancelar</button><button type="button" disabled={salvando || !motivo.trim()} className="rounded-xl bg-red-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void acao(`/financeiro/lancamentos/${estornando.id}/estornar/`, { motivo, data_efetiva: dataEstorno }, () => setEstornando(null))}>Confirmar estorno</button></div>}>
          <p className="text-sm">{estornando.descricao} · {dinheiro(estornando.valor)}. O lançamento original permanece e a obrigação volta a ficar em aberto. Não é criado outro lançamento.</p>
          {estornando.tipo === "transferencia" && <p className="mt-2 text-sm">As duas contas são revertidas juntas.</p>}
          <Campo rotulo="Data efetiva do estorno"><input type="date" value={dataEstorno} onChange={(evento) => setDataEstorno(evento.target.value)} className={seletor} /></Campo>
          <Campo rotulo="Motivo"><textarea aria-label="Motivo do estorno" value={motivo} onChange={(evento) => setMotivo(evento.target.value)} rows={2} className={`${seletor} mt-1`} /></Campo>
          <p className="mt-2 text-sm text-slate-600">O valor sai dos indicadores realizados e volta para os previstos em aberto, se o vencimento estiver no período.</p>
          {erro && <p className="mt-2 text-sm text-rose-700">{erro}</p>}
        </Janela>
      )}
    </div>
  );
}

const seletor = "mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-normal text-slate-900 disabled:bg-slate-100";

function Campo({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return <label className="block text-xs font-medium text-slate-600">{rotulo}{children}</label>;
}

function SeletorConta({ rotulo, contas, valor, onChange, desabilitado = false }: { rotulo: string; contas: ContaOpcao[]; valor: string; onChange: (valor: string) => void; desabilitado?: boolean }) {
  const [aberto, setAberto] = useState(false);
  const [busca, setBusca] = useState("");
  const [caixa, setCaixa] = useState({ topo: 0, esquerda: 0, largura: 280 });
  const botao = useRef<HTMLButtonElement>(null);
  const escolhida = contas.find((conta) => String(conta.id) === valor);
  const termo = busca.trim().toLocaleLowerCase("pt-BR");
  const visiveis = contas.filter((conta) => `${conta.nome} ${conta.instituicao}`.toLocaleLowerCase("pt-BR").includes(termo));

  useEffect(() => {
    if (!aberto) return;
    function fechar(evento: Event) {
      const alvo = evento.target;
      if (alvo instanceof Node && botao.current?.contains(alvo)) return;
      if (alvo instanceof Element && alvo.closest("[data-seletor-conta]")) return;
      setAberto(false);
    }
    function aoMover() { setAberto(false); }
    document.addEventListener("mousedown", fechar);
    window.addEventListener("resize", aoMover);
    window.addEventListener("scroll", aoMover, true);
    return () => {
      document.removeEventListener("mousedown", fechar);
      window.removeEventListener("resize", aoMover);
      window.removeEventListener("scroll", aoMover, true);
    };
  }, [aberto]);

  function abrir() {
    const rect = botao.current?.getBoundingClientRect();
    if (!rect) return;
    setBusca("");
    setCaixa({ topo: rect.bottom + 4, esquerda: rect.left, largura: Math.max(rect.width, 280) });
    setAberto(true);
  }

  return (
    <div className="text-xs font-medium text-slate-600">
      {rotulo}
      <button ref={botao} type="button" aria-label={rotulo} disabled={desabilitado} className="mt-1 flex w-full items-center gap-2 rounded-xl border border-slate-300 px-3 py-2 text-left text-sm font-normal text-slate-900 disabled:bg-slate-100" onClick={() => (aberto ? setAberto(false) : abrir())}>
        {escolhida ? <MarcaInstituicao codigo={escolhida.instituicao_codigo} nome={escolhida.instituicao || escolhida.nome} /> : null}
        <span className="min-w-0 flex-1 truncate">{escolhida ? `${escolhida.nome}${escolhida.instituicao ? ` · ${escolhida.instituicao}` : ""}` : "Escolha a conta"}</span>
        <ChevronDown className="h-4 w-4" />
      </button>
      {aberto && !desabilitado && createPortal(
        <div data-seletor-conta className="fixed z-[80] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl" style={{ top: caixa.topo, left: caixa.esquerda, width: caixa.largura }}>
          <div className="border-b border-slate-100 p-2">
            <input autoFocus aria-label="Buscar conta ou instituição" value={busca} onChange={(evento) => setBusca(evento.target.value)} placeholder="Buscar conta ou instituição" className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          </div>
          <div className="max-h-52 overflow-y-auto">
            {visiveis.map((conta) => (
              <button key={conta.id} type="button" className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-slate-50" onClick={() => { onChange(String(conta.id)); setAberto(false); }}>
                <MarcaInstituicao codigo={conta.instituicao_codigo} nome={conta.instituicao || conta.nome} />
                <span><b>{conta.nome}</b><br /><span className="text-xs text-slate-500">{conta.instituicao || "Sem instituição"}</span></span>
              </button>
            ))}
            {visiveis.length === 0 && <p className="px-3 py-3 text-sm text-slate-500">Nenhuma conta encontrada.</p>}
          </div>
        </div>,
        document.body,
      )}
    </div>
  );
}

function ComprovantesCampo({ anexos, onChange, onInvalido }: { anexos: Anexo[]; onChange: (anexos: Anexo[]) => void; onInvalido?: (mensagem: string) => void }) {
  const entrada = useRef<HTMLInputElement>(null);
  const troca = useRef<number | null>(null);
  async function incluir(lista: FileList | null) {
    if (!lista) return;
    const indice = troca.current;
    troca.current = null;
    const lidos: Anexo[] = [];
    for (const arquivo of Array.from(lista)) {
      const tipoArquivo = arquivo.type === "image/jpg" ? "image/jpeg" : arquivo.type;
      if (!["application/pdf", "image/jpeg", "image/png"].includes(tipoArquivo) || arquivo.size > 5_000_000) {
        onInvalido?.("O comprovante precisa ser PDF, JPG ou PNG de até 5 MB.");
        continue;
      }
      const conteudo = await new Promise<string>((resolver, rejeitar) => {
        const leitor = new FileReader();
        leitor.onload = () => resolver(String(leitor.result).split(",")[1] || "");
        leitor.onerror = () => rejeitar(leitor.error);
        leitor.readAsDataURL(arquivo);
      });
      lidos.push({ nome: arquivo.name, tipo: tipoArquivo, conteudo, tamanho: arquivo.size });
    }
    if (indice !== null && lidos[0]) onChange(anexos.map((anexo, posicao) => posicao === indice ? lidos[0] : anexo));
    else onChange([...anexos, ...lidos].slice(0, 3));
  }
  return (
    <div className="space-y-2 sm:col-span-2">
      <button type="button" disabled={anexos.length >= 3} className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-800 disabled:opacity-50" onClick={() => { troca.current = null; entrada.current?.click(); }}>
        <Paperclip className="h-4 w-4" /> Anexar comprovante
      </button>
      <input ref={entrada} type="file" accept="application/pdf,image/jpeg,image/png" multiple className="sr-only" onChange={(evento) => { void incluir(evento.target.files); evento.target.value = ""; }} />
      <p className="text-xs text-slate-500">PDF, JPG ou PNG, até 5 MB. Até 3 comprovantes por lançamento.</p>
      {anexos.map((anexo, indice) => (
        <article key={`${anexo.nome}-${indice}`} className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm">
          <Paperclip className="h-4 w-4 text-slate-500" />
          <div className="min-w-0 flex-1">
            <p className="truncate font-semibold">{anexo.nome}</p>
            <p className="text-xs text-slate-500">{formatoArquivo(anexo.tipo, anexo.nome)} · {tamanhoLegivel(anexo.tamanho)}</p>
          </div>
          <button type="button" className="font-semibold text-emerald-700" onClick={() => verAnexo(anexo)}>Visualizar</button>
          <button type="button" className="font-semibold text-slate-700" onClick={() => { troca.current = indice; entrada.current?.click(); }}>Substituir</button>
          <button type="button" className="font-semibold text-rose-700" onClick={() => onChange(anexos.filter((_, posicao) => posicao !== indice))}>Remover</button>
        </article>
      ))}
    </div>
  );
}

function ComprovanteSalvo({ nome, tipo, tamanho, onVer, onBaixar }: { nome: string; tipo: string; tamanho: number; onVer: () => void; onBaixar: () => void }) {
  return (
    <li className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm">
      <Paperclip className="h-4 w-4 text-slate-500" />
      <div className="min-w-0 flex-1">
        <p className="truncate font-semibold">{nome}</p>
        <p className="text-xs text-slate-500">{formatoArquivo(tipo, nome)} · {tamanhoLegivel(tamanho)}</p>
      </div>
      <button type="button" className="font-semibold text-emerald-700" onClick={onVer}>Visualizar</button>
      <button type="button" className="font-semibold text-emerald-700" onClick={onBaixar}>Baixar</button>
    </li>
  );
}

function legendaTransferencia(realizada: boolean, altera: boolean) {
  if (!realizada) return "O saldo real permanece até a confirmação.";
  return altera ? "Este valor entra no saldo nesta gravação." : "A data é anterior à referência. O saldo desta conta não muda.";
}

function CartaoTransferencia({ conta, sentido, valor, projetado, legenda, aviso = false }: { conta: ContaOpcao; sentido: "saida" | "entrada"; valor: number; projetado: number; legenda: string; aviso?: boolean }) {
  return (
    <article className="rounded-2xl border border-slate-200 p-3">
      <div className="flex items-center gap-2">
        <MarcaInstituicao codigo={conta.instituicao_codigo} nome={conta.instituicao || conta.nome} />
        <div className="min-w-0">
          <p className="text-xs text-slate-500">{sentido === "saida" ? "Origem" : "Destino"}</p>
          <p className="truncate font-semibold">{conta.nome}</p>
        </div>
      </div>
      <p className="mt-2 text-sm">Saldo atual {dinheiro(conta.saldo_atual)}</p>
      <p className="text-sm">{sentido === "saida" ? "Saída" : "Entrada"} {dinheiro(valor.toFixed(2))}</p>
      <p className="text-sm font-semibold">Saldo projetado {dinheiro(projetado.toFixed(2))}</p>
      <p className="mt-1 text-xs text-slate-500">{legenda}</p>
      {aviso && <p className="mt-1 text-xs font-semibold text-amber-800">O saldo projetado fica negativo.</p>}
    </article>
  );
}

function formatoArquivo(tipo: string, nome: string) {
  const texto = `${tipo} ${nome}`.toLowerCase();
  if (texto.includes("pdf")) return "PDF";
  if (texto.includes("png")) return "PNG";
  return "JPG";
}

function tamanhoLegivel(bytes: number) {
  if (!bytes) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function verAnexo(anexo: Anexo) {
  const binario = Uint8Array.from(atob(anexo.conteudo), (caractere) => caractere.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([binario], { type: anexo.tipo }));
  window.open(url, "_blank", "noopener");
}

function MenuAcoes({ item, aberto, onAbrir, onFechar, onDetalhe, onEditar, onConfirmar, onDuplicar, onCancelar, onEstornar }: {
  item: LancamentoLinha; aberto: boolean; onAbrir: () => void; onFechar: () => void; onDetalhe: () => void; onEditar: () => void;
  onConfirmar: () => void; onDuplicar: () => void; onCancelar: () => void; onEstornar: () => void;
}) {
  const transferencia = item.tipo === "transferencia";
  const duplicar = transferencia ? "Duplicar transferência" : "Duplicar lançamento";
  const confirmar = item.tipo === "receita" ? "Confirmar recebimento" : item.tipo === "despesa" ? "Confirmar pagamento" : "Confirmar transferência";
  const estornar = item.tipo === "receita" ? "Estornar recebimento" : item.tipo === "despesa" ? "Estornar pagamento" : "Estornar transferência";
  const icone = "h-4 w-4";
  return (
    <MenuFlutuante aberto={aberto} onAbrir={onAbrir} onFechar={onFechar} rotulo={`Ações de ${item.descricao}`}>
      <ItemMenu icone={<Eye className={icone} />} onClick={() => { onFechar(); onDetalhe(); }}>Visualizar detalhes</ItemMenu>
      {item.status === "previsto" && <ItemMenu icone={<Pencil className={icone} />} onClick={() => { onFechar(); onEditar(); }}>{transferencia ? "Editar transferência" : "Editar lançamento"}</ItemMenu>}
      {item.status === "previsto" && <ItemMenu tom="confirmar" icone={<Check className={icone} />} onClick={() => { onFechar(); onConfirmar(); }}>{confirmar}</ItemMenu>}
      <ItemMenu icone={<Copy className={icone} />} onClick={() => { onFechar(); onDuplicar(); }}>{duplicar}</ItemMenu>
      {item.status === "previsto" && <ItemMenu tom="cancelar" icone={<Ban className={icone} />} onClick={() => { onFechar(); onCancelar(); }}>{transferencia ? "Cancelar transferência" : "Cancelar lançamento"}</ItemMenu>}
      {item.status === "realizado" && <ItemMenu tom="estorno" icone={<Undo2 className={icone} />} onClick={() => { onFechar(); onEstornar(); }}>{estornar}</ItemMenu>}
    </MenuFlutuante>
  );
}

function Janela({ titulo, onFechar, children, estreita = false, rodape }: { titulo: string; onFechar: () => void; children: ReactNode; estreita?: boolean; rodape?: ReactNode }) {
  return <JanelaFinanceira titulo={titulo} onFechar={onFechar} estreita={estreita} rodape={rodape}>{children}</JanelaFinanceira>;
}

function prepararEdicao(item: LancamentoLinha, definir: (valor: Formulario) => void, fecharMenu: (valor: number | null) => void) {
  fecharMenu(null);
  definir({
    tipo: item.tipo as Formulario["tipo"], id: item.id, origemId: null, chave: "", descricao: item.descricao, valor: dinheiro(item.valor),
    competencia: item.data_competencia, vencimento: item.data_vencimento, efetiva: item.data_pagamento,
    situacao: item.tipo === "transferencia" ? (item.status === "realizado" ? "realizada" : "programada") : item.status === "realizado" ? (item.tipo === "receita" ? "recebido" : "pago") : "previsto",
    contaId: item.conta_id ? String(item.conta_id) : "", destinoId: item.conta_destino_id ? String(item.conta_destino_id) : "",
    categoriaId: item.categoria_id ? String(item.categoria_id) : "", subcategoriaId: item.subcategoria_id ? String(item.subcategoria_id) : "",
    forma: item.forma || "a_definir", observacoes: item.observacoes || "", confirmarNegativo: false,
    travado: item.status === "realizado", comprovantes: [],
  });
}

function prepararDuplicacao(item: LancamentoLinha, definir: (valor: Formulario) => void, fecharMenu: (valor: number | null) => void) {
  fecharMenu(null);
  definir({
    tipo: item.tipo as Formulario["tipo"], id: null, origemId: item.id, chave: crypto.randomUUID(),
    descricao: item.descricao, valor: dinheiro(item.valor), competencia: item.data_competencia, vencimento: item.data_vencimento,
    efetiva: "", situacao: item.tipo === "transferencia" ? "programada" : "previsto",
    contaId: item.conta_id ? String(item.conta_id) : "", destinoId: item.conta_destino_id ? String(item.conta_destino_id) : "",
    categoriaId: item.categoria_id ? String(item.categoria_id) : "", subcategoriaId: item.subcategoria_id ? String(item.subcategoria_id) : "",
    forma: item.forma || "a_definir", observacoes: item.observacoes || "", confirmarNegativo: false, travado: false, comprovantes: [],
  });
}

function abrirCancelamento(
  item: LancamentoLinha,
  definir: (valor: LancamentoLinha | null) => void,
  definirMotivo: (valor: string) => void,
  fecharMenu: (valor: number | null) => void,
  definirErro: (valor: string) => void,
) {
  fecharMenu(null);
  definirErro("");
  definirMotivo("");
  definir(item);
}

function abrirConfirmacao(item: LancamentoLinha, definir: (valor: Baixa) => void, fecharMenu: (valor: number | null) => void) {
  fecharMenu(null);
  definir({
    item, data: hoje(), contaId: item.conta_id ? String(item.conta_id) : "", forma: item.forma || "a_definir",
    observacoes: item.observacoes || "", comprovantes: [], confirmarNegativo: false,
  });
}

function Selo({ item, situacao = false }: { item: LancamentoLinha; situacao?: boolean }) {
  const classe = situacao
    ? classeSituacao(item.situacao)
    : item.tipo === "receita" ? "bg-emerald-100 text-emerald-800" : item.tipo === "despesa" ? "bg-rose-100 text-rose-800" : "bg-blue-100 text-blue-800";
  return <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${classe}`}>{situacao ? item.situacao : item.tipo_rotulo}</span>;
}
function fundoTipo(tipo: string) { return tipo === "receita" ? "bg-emerald-600" : tipo === "despesa" ? "bg-rose-600" : "bg-blue-700"; }
function datas(item: LancamentoLinha) { return <span>Comp. {formatar(item.data_competencia)}<br />Venc. {formatar(item.data_vencimento)}<br />{item.data_pagamento ? formatar(item.data_pagamento) : "Sem realização"}</span>; }
function dataPrincipal(item: LancamentoLinha) { return formatar(item.data_pagamento || item.data_vencimento); }
function Leitura({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return <div><dt className="text-xs font-medium text-slate-500">{rotulo}</dt><dd className="mt-0.5 text-sm text-slate-900">{children}</dd></div>;
}
function formatar(valor?: string) { if (!valor) return "—"; const [ano, mes, dia] = valor.slice(0, 10).split("-"); return dia && mes && ano ? `${dia}/${mes}/${ano}` : "—"; }
function dinheiro(valor?: string) { const numero = Number(String(valor || "0").replace(",", ".")); return numero.toLocaleString("pt-BR", { style: "currency", currency: "BRL" }); }
function rotuloAcao(acao: string) { return ({ criada: "Inclusão", alterada: "Edição", confirmada: "Confirmação", cancelada: "Cancelamento", estornada: "Estorno", duplicada: "Duplicação" } as Record<string, string>)[acao] || acao; }
function textoEvento(evento: { acao: string; origem?: number | null }) {
  const base = rotuloAcao(evento.acao);
  return evento.origem ? `${base} do lançamento nº ${evento.origem}` : base;
}
function rotuloSalvar(formulario: Formulario, negativo: boolean) {
  if (negativo) return "Confirmar saldo negativo";
  if (formulario.id) return "Salvar alterações";
  if (formulario.tipo === "receita") return "Salvar receita";
  if (formulario.tipo === "despesa") return "Salvar despesa";
  return "Salvar transferência";
}
function mensagemErro(dados: unknown, padrao: string) {
  if (typeof dados === "string" && dados.trim()) return dados;
  if (!dados || typeof dados !== "object") return padrao;
  const registro = dados as Record<string, unknown>;
  for (const chave of ["detail", "motivo", "valor_efetivo", "descricao", "origem_id"]) {
    const valor = registro[chave];
    if (typeof valor === "string" && valor.trim()) return valor;
    if (Array.isArray(valor) && typeof valor[0] === "string") return valor[0];
  }
  return padrao;
}
function ContaResumo({ item }: { item: LancamentoLinha }) {
  return <span className="inline-flex items-center gap-2"><MarcaInstituicao codigo={item.instituicao_codigo} nome={item.instituicao || item.conta} />{item.conta}{item.conta_destino ? ` → ${item.conta_destino}` : ""}</span>;
}
