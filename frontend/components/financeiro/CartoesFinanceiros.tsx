"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  AlertTriangle,
  Ban,
  CalendarDays,
  CheckCircle2,
  CreditCard,
  FileText,
  History,
  LayoutGrid,
  LayoutList,
  List,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  ShoppingCart,
  Trash2,
  Wallet,
} from "lucide-react";
import apiClient from "@/lib/api-client";
import { CampoResponsavel } from "./CampoResponsavel";
import { sugerirTitular } from "@/lib/financeiro-visao";
import { dinheiro } from "@/lib/financeiro-tipos";
import { INSTITUICOES, buscarInstituicao } from "@/lib/instituicoes-financeiras";
import { mascaraReais, reaisParaApi } from "@/lib/lancamento-financeiro";
import {
  BANDEIRAS_CARTAO,
  CORES_CARTAO,
  DIAS_MES,
  ROTULO_HISTORICO,
  TIPOS_CARTAO,
  cartaoParaFormulario,
  dataBr,
  formularioCartaoVazio,
  type CartaoFinanceiro,
  type FormularioCartao,
  type ResumoCartoes,
} from "@/lib/cartao-financeiro";
import { HistoricoImportacoes } from "./HistoricoImportacoes";
import { ImportarFatura } from "./ImportarFatura";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { MarcaInstituicao } from "./ContaFormulario";
import { ItemMenu, MenuFlutuante } from "./MenuFlutuante";
import { SeletorLista } from "./SeletorLista";
import { combinaFiltroResponsavel } from "@/lib/financeiro-visao";
import { FiltroResponsavel } from "./FiltroResponsavel";
import { CompraCartaoJanela } from "./CompraCartaoJanela";
import { competenciaBr, type CategoriaCompra, type CompraCartao } from "@/lib/compra-financeiro";
import { aplicarLeituraCartao } from "@/lib/cartao-aplicacao";
import { avisoDuplicidade, cartoesSemelhantes } from "@/lib/cartao-duplicidade";
import type { CampoFotoCartao, LeituraCartao } from "@/lib/cartao-ocr";
import { PreencherCartaoFoto } from "./PreencherCartaoFoto";

const VAZIO: ResumoCartoes = {
  indicadores: { faturas_mes: "0.00", faturas_aberto: "0.00", faturas_vencidas: "0.00" },
  cartoes: [],
  contas: [],
  principais: [],
  titulares: [],
  bandeiras: BANDEIRAS_CARTAO,
};

function BandeiraCartao({ nome, claro = false }: { nome: string; claro?: boolean }) {
  if (nome === "mastercard") {
    return (
      <span className="inline-flex items-center" aria-label="Mastercard">
        <span className="h-6 w-6 rounded-full bg-[#EB001B]" />
        <span className="-ml-2.5 h-6 w-6 rounded-full bg-[#F79E1B]" />
      </span>
    );
  }
  if (nome === "visa") {
    return <span className={`text-sm font-black italic tracking-wide ${claro ? "text-white" : "text-[#1A1F71]"}`}>VISA</span>;
  }
  if (nome === "elo") {
    return <span className={`rounded px-1.5 py-0.5 text-[10px] font-black ${claro ? "bg-white text-slate-900" : "bg-slate-900 text-white"}`}>elo</span>;
  }
  if (nome === "amex") {
    return <span className={`text-[10px] font-black tracking-wide ${claro ? "text-white" : "text-[#2E77BC]"}`}>AMEX</span>;
  }
  if (nome === "hipercard") {
    return <span className={`text-[10px] font-black ${claro ? "text-white" : "text-[#B3131B]"}`}>Hipercard</span>;
  }
  return <span className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${claro ? "bg-white/20" : "bg-slate-100"}`}>{nome || "Outras"}</span>;
}

function quandoBr(iso: string): string {
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return iso || "—";
  return data.toLocaleString("pt-BR");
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

function FaceCartao({
  nome,
  instituicao,
  instituicaoCodigo,
  bandeira,
  titular,
  final,
  tipoRotulo,
  cor,
  acoes,
}: {
  nome: string;
  instituicao: string;
  instituicaoCodigo: string;
  bandeira: string;
  titular: string;
  final: string;
  tipoRotulo: string;
  cor: string;
  acoes?: ReactNode;
}) {
  return (
    <div className="flex aspect-[2.12/1] flex-col justify-between rounded-2xl p-3 text-white shadow-sm" style={{ background: `linear-gradient(135deg, ${cor || "#0B1F3A"}, ${escurecer(cor || "#0B1F3A")})` }}>
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <MarcaInstituicao codigo={instituicaoCodigo} nome={instituicao} />
          <p className="truncate text-sm font-semibold">{nome || instituicao || "Cartão"}</p>
        </div>
        {acoes}
      </div>
      <div>
        <div className="mb-2 h-5 w-8 rounded-md bg-gradient-to-br from-amber-200 to-amber-400/80" aria-hidden />
        <p className="text-base font-semibold tracking-[0.22em]">•••• {final || "••••"}</p>
        <div className="mt-1 flex items-end justify-between gap-2">
          <p className="truncate text-sm">{titular || "Titular"} · {tipoRotulo}</p>
          <BandeiraCartao nome={bandeira} claro />
        </div>
      </div>
    </div>
  );
}

export function CartoesFinanceiros({ slug = "", demonstracao }: { slug?: string; demonstracao: boolean }) {
  const [resumo, setResumo] = useState<ResumoCartoes>(VAZIO);
  const [erro, setErro] = useState("");
  const [busca, setBusca] = useState("");
  const [filtros, setFiltros] = useState(false);
  const [indicador, setIndicador] = useState("");
  const [instituicao, setInstituicao] = useState("");
  const [situacao, setSituacao] = useState("ativas");
  const [responsavel, setResponsavel] = useState("");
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
  const [compraCartao, setCompraCartao] = useState<string | null>(null);
  const [listaCompras, setListaCompras] = useState(false);
  const [filtroCompra, setFiltroCompra] = useState("");
  const [compras, setCompras] = useState<CompraCartao[]>([]);
  const [detalheCompra, setDetalheCompra] = useState<CompraCartao | null>(null);
  const [categorias, setCategorias] = useState<CategoriaCompra[]>([]);
  const [importar, setImportar] = useState(false);
  const [historicoImportacao, setHistoricoImportacao] = useState(false);
  const [camposFoto, setCamposFoto] = useState<CampoFotoCartao[]>([]);
  const [manuaisFoto, setManuaisFoto] = useState<Set<string>>(new Set());
  const [leituraPendente, setLeituraPendente] = useState<LeituraCartao | null>(null);
  const [conferenciaFoto, setConferenciaFoto] = useState(false);

  async function carregar() {
    if (demonstracao) return;
    const [cartoes, acesso] = await Promise.all([
      apiClient.get<ResumoCartoes>("/financeiro/cartoes/"),
      apiClient.get<{ permissoes?: Record<string, boolean> }>("/financeiro/eu/"),
    ]);
    setResumo(cartoes.data);
    setEu(acesso.data.permissoes || {});
    try {
      const lista = await apiClient.get<{ compras: CompraCartao[] }>("/financeiro/compras-cartao/");
      setCompras(lista.data.compras || []);
    } catch {
      setCompras([]);
    }
    try {
      const cats = await apiClient.get<{ categorias: CategoriaCompra[] }>("/financeiro/categorias/");
      setCategorias((cats.data.categorias || []).filter((item) => item.tipo === "despesa"));
    } catch {
      setCategorias([]);
    }
  }

  useEffect(() => {
    const salvo = window.localStorage.getItem("lwk-financeiro-cartoes-modo");
    if (salvo === "tabela" || salvo === "cartoes") setModo(salvo);
  }, []);

  useEffect(() => {
    window.localStorage.setItem("lwk-financeiro-cartoes-modo", modo);
  }, [modo]);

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
    if (!combinaFiltroResponsavel(responsavel, cartao)) return false;
    if (indicador === "utilizado" && Number(cartao.limite_utilizado || 0) <= 0) return false;
    if (indicador === "disponivel" && Number(cartao.limite_disponivel || 0) <= 0) return false;
    if (indicador === "faturas_mes" || indicador === "faturas_aberto" || indicador === "faturas_vencidas") return false;
    return true;
  }), [busca, indicador, instituicao, resumo.cartoes, responsavel, situacao]);

  const podeGerenciar = eu.gerenciar_cartoes !== false;
  const podeHistorico = eu.ver_historico_cartoes !== false;
  const podeComprar = eu.registrar_compras !== false;
  const comprasFiltradas = compras.filter((item) => {
    if (!filtroCompra) return true;
    if (String(item.cartao_id) === filtroCompra) return true;
    const cartao = resumo.cartoes.find((atual) => String(atual.id) === filtroCompra);
    return Boolean(cartao && !cartao.principal_id && cartao.tem_vinculados && String(item.principal_id || "") === filtroCompra);
  });
  const comprasVisiveis = listaCompras || filtroCompra ? comprasFiltradas : comprasFiltradas.slice(0, 5);
  const vazio = indicador.startsWith("faturas")
    ? "Nenhuma fatura neste indicador."
    : busca || instituicao || responsavel || situacao !== "ativas" || indicador
      ? "Nenhum cartão encontrado com estes filtros."
      : "Nenhum cartão cadastrado.";

  function limparFoto() {
    setCamposFoto([]);
    setManuaisFoto(new Set());
    setLeituraPendente(null);
    setConferenciaFoto(false);
  }

  function fecharFormulario() {
    setFormulario(null);
    limparFoto();
  }

  function marcarManual(campo: string) {
    setManuaisFoto((atual) => new Set(atual).add(campo));
    setCamposFoto((atual) => atual.filter((item) => item !== campo));
  }

  function classeFoto(campo: CampoFotoCartao) {
    return camposFoto.includes(campo) ? "rounded-xl ring-2 ring-emerald-400 ring-offset-1" : "";
  }

  function receberLeitura(leitura: LeituraCartao, sobrescrever = false) {
    if (!formulario) return;
    const resultado = aplicarLeituraCartao(formulario, leitura, manuaisFoto, sobrescrever);
    if (resultado.conflitos.length && !sobrescrever) {
      setLeituraPendente(leitura);
      return;
    }
    setFormulario(resultado.formulario);
    setCamposFoto(resultado.preenchidos);
    setConferenciaFoto(true);
    setLeituraPendente(null);
  }

  function abrirNovo() {
    setEditando(null);
    setFormulario(formularioCartaoVazio());
    setErros({});
    setConfirmarLimite("");
    limparFoto();
    apiClient.get<{ id?: number; nome?: string; visao?: { usuario_id?: number; responsaveis?: { id: number; nome: string }[] } }>("/financeiro/eu/")
      .then((resposta) => {
        const usuarioId = resposta.data.id || resposta.data.visao?.usuario_id;
        const pessoa = resposta.data.visao?.responsaveis?.find((item) => item.id === usuarioId);
        const nome = pessoa?.nome || resposta.data.nome || "";
        setFormulario((atual) => atual && !atual.titular.trim()
          ? { ...atual, titular: sugerirTitular(atual.titular, false, atual.compartilhado, nome) }
          : atual);
      })
      .catch(() => undefined);
  }

  function abrirEdicao(cartao: CartaoFinanceiro) {
    setMenu(null);
    setEditando(cartao);
    setFormulario(cartaoParaFormulario(cartao));
    setErros({});
    setConfirmarLimite("");
    limparFoto();
  }

  async function salvar(confirmarAjuste = false) {
    if (!formulario) return;
    if (!/^\d{4}$/.test(formulario.final)) {
      setErros({ final: "Informe exatamente quatro dígitos numéricos." });
      return;
    }
    setSalvando(true);
    setErros({});
    const corpo = {
      ...formulario,
      titular_usuario_id: formulario.titular_usuario_id || null,
      responsavel_usuario_id: formulario.compartilhado ? "" : formulario.responsavel_usuario_id,
      compartilhado: formulario.compartilhado,
      principal_id: formulario.tipo === "principal" || (formulario.tipo === "virtual" && !formulario.principal_id) ? null : (formulario.principal_id || null),
      sublimite: formulario.limite_modo === "compartilhado" && formulario.sublimite ? (reaisParaApi(formulario.sublimite) || formulario.sublimite) : null,
      limite: formulario.limite_modo === "compartilhado" ? (resumo.principais.find((item) => String(item.id) === formulario.principal_id)?.limite || formulario.limite) : (reaisParaApi(formulario.limite) || formulario.limite),
      conta_pagamento_id: formulario.conta_pagamento_id || null,
      confirmar_limite: confirmarAjuste,
    };
    try {
      if (editando) await apiClient.patch(`/financeiro/cartoes/${editando.id}/`, corpo);
      else await apiClient.post("/financeiro/cartoes/", corpo);
      fecharFormulario();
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

  function menuAcoes(cartao: CartaoFinanceiro, claro = false) {
    return (
      <span className={claro ? "[&_button]:text-white [&_button]:hover:bg-white/15" : ""}>
        <MenuFlutuante aberto={menu === cartao.id} onAbrir={() => setMenu(cartao.id)} onFechar={() => setMenu(null)} rotulo={`Ações de ${cartao.nome}`}>
          {podeComprar && cartao.ativo && <ItemMenu icone={<ShoppingCart className="h-4 w-4" />} onClick={() => { setMenu(null); setCompraCartao(String(cartao.id)); }}>Nova compra</ItemMenu>}
          <ItemMenu icone={<FileText className="h-4 w-4" />} onClick={() => { window.location.href = `/loja/${slug}/financeiro/faturas?cartao=${cartao.id}${cartao.fatura_id ? `&fatura=${cartao.fatura_id}` : ""}`; }}>Visualizar fatura</ItemMenu>
          <ItemMenu icone={<List className="h-4 w-4" />} onClick={() => { setMenu(null); setFiltroCompra(String(cartao.id)); setListaCompras(true); document.getElementById("compras-cartao")?.scrollIntoView({ behavior: "smooth", block: "start" }); }}>Consultar compras</ItemMenu>
          {podeGerenciar && <ItemMenu icone={<Pencil className="h-4 w-4" />} onClick={() => abrirEdicao(cartao)}>Editar cartão</ItemMenu>}
          {podeHistorico && <ItemMenu icone={<History className="h-4 w-4" />} onClick={() => void abrirHistorico(cartao)}>Consultar histórico</ItemMenu>}
          {podeGerenciar && <ItemMenu icone={cartao.ativo ? <Ban className="h-4 w-4" /> : <RotateCcw className="h-4 w-4" />} onClick={() => { setMenu(null); setConfirmar({ cartao, acao: "situacao" }); }}>{cartao.ativo ? "Inativar cartão" : "Reativar cartão"}</ItemMenu>}
          {podeGerenciar && (
            <ItemMenu perigo icone={<Trash2 className="h-4 w-4" />} disabled={!cartao.pode_excluir} title={cartao.pode_excluir ? "" : "Cartão com movimentações. Inative para preservar o histórico."} onClick={() => { setMenu(null); setConfirmar({ cartao, acao: "excluir" }); }}>
              Excluir
            </ItemMenu>
          )}
        </MenuFlutuante>
      </span>
    );
  }

  const indicadores = [
    ["total", "Limite total", resumo.indicadores.limite_total, "text-slate-900", "bg-sky-50 text-sky-700", Wallet],
    ["utilizado", "Limite utilizado", resumo.indicadores.limite_utilizado, "text-rose-700", "bg-rose-50 text-rose-600", CreditCard],
    ["disponivel", "Limite disponível", resumo.indicadores.limite_disponivel, "text-emerald-700", "bg-emerald-50 text-emerald-600", CheckCircle2],
    ["faturas_mes", resumo.indicadores.mes_faturas ? `Faturas do mês ${resumo.indicadores.mes_faturas}` : "Faturas do mês", resumo.indicadores.faturas_mes, "text-slate-900", "bg-violet-50 text-violet-600", CalendarDays],
    ["faturas_aberto", "Faturas em aberto", resumo.indicadores.faturas_aberto, "text-slate-900", "bg-slate-100 text-slate-600", FileText],
    ["faturas_vencidas", "Faturas vencidas", resumo.indicadores.faturas_vencidas, "text-rose-700", "bg-rose-50 text-rose-600", AlertTriangle],
  ];

  const tipoRotulo = TIPOS_CARTAO.find((item) => item.id === formulario?.tipo)?.rotulo || "Principal";

  return (
    <div className="min-w-0 space-y-4 pb-24 lg:pb-0">
      <style>{`.cartoes-col-fixa{position:sticky!important;left:0;z-index:20;background:#fff}.cartoes-col-acoes{position:sticky!important;right:0;z-index:20;background:#fff}`}</style>
      <section className="relative min-h-[7.5rem] overflow-hidden rounded-3xl bg-[#0B1F3A] px-5 py-5 text-white">
        <h1 className="text-2xl font-bold sm:text-3xl">Cartões de crédito</h1>
        <p className="mt-1 max-w-xl text-sm text-slate-200">Gerencie seus cartões, limites, compras e faturas.</p>
        <div className="pointer-events-none absolute -right-4 top-3 hidden h-24 w-40 rotate-12 rounded-2xl bg-gradient-to-br from-sky-400/40 to-indigo-500/20 sm:block" aria-hidden />
      </section>
      {erro && <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      <div className="flex flex-wrap justify-end gap-2">
        {podeComprar && (
          <>
            <button type="button" onClick={() => setHistoricoImportacao(true)} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800">
              Histórico de importações
            </button>
            <button type="button" onClick={() => setImportar(true)} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800">
              Importar fatura
            </button>
          </>
        )}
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
            onClick={() => {
              if (id === "faturas_mes" || id === "faturas_aberto" || id === "faturas_vencidas") {
                window.location.href = `/loja/${slug}/financeiro/faturas`;
                return;
              }
              setIndicador(indicador === id ? "" : id);
            }}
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
      {resumo.indicadores.base_faturas_mes ? <p className="text-xs text-slate-500">{resumo.indicadores.base_faturas_mes}</p> : null}
      <section className="rounded-3xl border border-slate-200 bg-white p-4">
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
        {filtros && (
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            <SeletorLista
              rotulo="Instituição"
              valor={instituicao}
              pesquisar
              rotuloBusca="Buscar instituição"
              opcoes={[{ valor: "", rotulo: "Todas" }, ...INSTITUICOES.map((item) => ({ valor: item.codigo, rotulo: item.nome, icone: <MarcaInstituicao codigo={item.codigo} nome={item.nome} /> }))]}
              onChange={setInstituicao}
            />
            <SeletorLista
              rotulo="Situação"
              valor={situacao}
              opcoes={[{ valor: "todas", rotulo: "Todas" }, { valor: "ativas", rotulo: "Ativas" }, { valor: "inativas", rotulo: "Inativas" }]}
              onChange={setSituacao}
            />
            <FiltroResponsavel valor={responsavel} itens={resumo.cartoes} onChange={setResponsavel} />
          </div>
        )}
        {(busca || instituicao || responsavel || situacao !== "ativas" || indicador) && (
          <button type="button" className="mt-2 text-sm font-semibold text-emerald-700" onClick={() => { setBusca(""); setInstituicao(""); setResponsavel(""); setSituacao("ativas"); setIndicador(""); }}>Limpar filtros</button>
        )}
        {visiveis.length === 0 ? (
          <div className="px-4 py-12 text-center">
            <span className="mx-auto mb-3 flex h-16 w-16 items-center justify-center rounded-full bg-emerald-50 text-slate-400"><CreditCard className="h-8 w-8" /></span>
            <p className="text-lg font-bold">{vazio}</p>
          </div>
        ) : modo === "cartoes" ? (
          <div className="mt-4 grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr))]">
            {visiveis.map((cartao) => {
              const uso = Math.min(100, Math.max(0, Number(cartao.utilizacao || 0)));
              return (
                <article key={cartao.id} className="rounded-3xl border border-slate-200 p-3">
                  <div className="mb-2 flex justify-end">
                    <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${cartao.ativo ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-600"}`}>{cartao.situacao}</span>
                  </div>
                  <FaceCartao
                    nome={cartao.nome}
                    instituicao={cartao.instituicao}
                    instituicaoCodigo={cartao.instituicao_codigo}
                    bandeira={cartao.bandeira}
                    titular={cartao.titular}
                    final={cartao.final}
                    tipoRotulo={cartao.tipo_rotulo}
                    cor={cartao.cor}
                    acoes={menuAcoes(cartao, true)}
                  />
                  {cartao.principal_id ? <p className="mt-2 text-xs text-slate-500">Vinculado a {cartao.principal_nome || "cartão principal"}{cartao.principal_final ? ` · ${cartao.principal_final}` : ""}</p> : null}
                  <div className="mt-3 flex items-start justify-between gap-2">
                    <div>
                      <p className="text-xs text-slate-500">{cartao.fatura_rotulo || "Fatura atual"} · {cartao.fatura_competencia}</p>
                      <p className="whitespace-nowrap text-2xl font-bold">{dinheiro(cartao.fatura_atual)}</p>
                    </div>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${cartao.fatura_situacao === "Vencida" ? "bg-rose-50 text-rose-800" : cartao.fatura_situacao === "Fechada" ? "bg-violet-50 text-violet-800" : cartao.fatura_situacao === "Paga" ? "bg-emerald-50 text-emerald-800" : cartao.fatura_situacao === "Parcialmente paga" ? "bg-orange-50 text-orange-800" : "bg-sky-50 text-sky-800"}`}>{cartao.fatura_situacao}</span>
                  </div>
                  {cartao.limite && (
                    <>
                      <p className="mt-3 text-xs font-semibold text-slate-500">{cartao.limite_rotulo || (cartao.limite_modo === "compartilhado" ? "Limite compartilhado" : "Limite individual")}</p>
                      <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-slate-100">
                        <div className="h-full rounded-full" style={{ width: `${uso}%`, background: cartao.cor }} />
                      </div>
                      <div className="mt-3 space-y-2 text-sm">
                        <div className="flex items-baseline justify-between gap-3"><p className="text-xs text-slate-500">{cartao.limite_rotulo === "Limite compartilhado" || cartao.limite_rotulo === "Limite do grupo" ? "Limite do grupo" : "Total"}</p><p className="whitespace-nowrap font-semibold">{dinheiro(cartao.limite)}</p></div>
                        <div className="flex items-baseline justify-between gap-3"><p className="text-xs text-slate-500">Utilizado</p><p className="whitespace-nowrap font-semibold">{dinheiro(cartao.limite_utilizado)}</p></div>
                        <div className="flex items-baseline justify-between gap-3"><p className="text-xs text-slate-500">Disponível</p><p className="whitespace-nowrap font-semibold">{dinheiro(cartao.limite_disponivel)}</p></div>
                        {cartao.principal_id && cartao.limite_disponivel_grupo ? (
                          <div className="flex items-baseline justify-between gap-3"><p className="text-xs text-slate-500">Disponível do grupo</p><p className="whitespace-nowrap font-semibold">{dinheiro(cartao.limite_disponivel_grupo)}</p></div>
                        ) : null}
                        {cartao.limite_composicao ? (
                          <div className="rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-600">
                            <p>Fatura atual {dinheiro(cartao.limite_composicao.fatura_atual)}</p>
                            <p>Parcelas futuras {dinheiro(cartao.limite_composicao.parcelas_futuras)}</p>
                            <p>Faturas anteriores {dinheiro(cartao.limite_composicao.faturas_anteriores)}</p>
                            {Number(cartao.limite_composicao.saldo_inicial || 0) > 0 ? <p>Saldo inicial comprometido {dinheiro(cartao.limite_composicao.saldo_inicial)}</p> : null}
                          </div>
                        ) : null}
                        {cartao.sublimite ? (
                          <>
                            <div className="flex items-baseline justify-between gap-3"><p className="text-xs text-slate-500">Sublimite</p><p className="whitespace-nowrap font-semibold">{dinheiro(cartao.sublimite)}</p></div>
                            <div className="flex items-baseline justify-between gap-3"><p className="text-xs text-slate-500">Sublimite disponível</p><p className="whitespace-nowrap font-semibold">{dinheiro(cartao.sublimite_disponivel)}</p></div>
                          </>
                        ) : null}
                      </div>
                    </>
                  )}
                  <dl className="mt-3 space-y-1.5 text-sm">
                    <div className="flex items-center justify-between gap-2"><dt className="inline-flex items-center gap-2 text-slate-600"><CalendarDays className="h-4 w-4" />Fechamento</dt><dd>{dataBr(cartao.fechamento)}</dd></div>
                    <div className="flex items-center justify-between gap-2"><dt className="inline-flex items-center gap-2 text-slate-600"><CalendarDays className="h-4 w-4" />Vencimento</dt><dd>{dataBr(cartao.vencimento)}</dd></div>
                    <div className="flex items-center justify-between gap-2"><dt className="inline-flex items-center gap-2 text-slate-600"><CheckCircle2 className="h-4 w-4 text-emerald-600" />Melhor dia de compra (estimado)</dt><dd className="font-semibold text-emerald-700">{dataBr(cartao.melhor_dia)}</dd></div>
                  </dl>
                  <div className="mt-4 grid grid-cols-2 gap-2">
                    <button type="button" disabled={!podeComprar || !cartao.ativo} onClick={() => setCompraCartao(String(cartao.id))} className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-slate-200 px-1.5 py-2 text-[11px] font-semibold text-slate-700 disabled:text-slate-400 sm:text-xs"><ShoppingCart className="h-3.5 w-3.5 shrink-0" />Nova compra</button>
                    <button type="button" onClick={() => { window.location.href = `/loja/${slug}/financeiro/faturas?cartao=${cartao.id}${cartao.fatura_id ? `&fatura=${cartao.fatura_id}` : ""}`; }} className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-slate-200 px-1.5 py-2 text-[11px] font-semibold text-slate-700 sm:text-xs"><FileText className="h-3.5 w-3.5 shrink-0" />Visualizar fatura</button>
                    <button type="button" onClick={() => { setFiltroCompra(String(cartao.id)); setListaCompras(true); document.getElementById("compras-cartao")?.scrollIntoView({ behavior: "smooth", block: "start" }); }} className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-slate-200 px-1.5 py-2 text-[11px] font-semibold text-slate-700 sm:text-xs"><List className="h-3.5 w-3.5 shrink-0" />Consultar compras</button>
                    <button type="button" onClick={() => abrirEdicao(cartao)} className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-slate-200 px-1.5 py-2 text-[11px] font-semibold text-slate-700 sm:text-xs"><Pencil className="h-3.5 w-3.5 shrink-0" />Editar</button>
                  </div>
                  <p className="mt-2 text-center text-[11px] text-slate-400">Pagamentos e estornos da fatura ficam disponíveis na próxima etapa.</p>
                </article>
              );
            })}
          </div>
        ) : (
          <div className="mt-4 w-full max-w-full overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="cartoes-col-fixa px-2 py-2">Cartão</th>
                  <th className="px-2 py-2">Titular</th>
                  <th className="px-2 py-2">Limite</th>
                  <th className="px-2 py-2">Fatura</th>
                  <th className="hidden px-2 py-2 lg:table-cell">Fechamento</th>
                  <th className="hidden px-2 py-2 xl:table-cell">Vencimento</th>
                  <th className="px-2 py-2">Situação</th>
                  <th className="cartoes-col-acoes px-2 py-2" />
                </tr>
              </thead>
              <tbody>
                {visiveis.map((cartao) => (
                  <tr key={cartao.id} className="border-t border-slate-100">
                    <td className="cartoes-col-fixa px-2 py-2">
                      <span className="inline-flex items-center gap-2">
                        <MarcaInstituicao codigo={cartao.instituicao_codigo} nome={cartao.instituicao} />
                        <span>
                          <span className="block font-medium">{cartao.nome} · {cartao.final}</span>
                          <span className="block text-xs text-slate-500">{cartao.tipo_rotulo} · {cartao.bandeira_rotulo || cartao.bandeira}{cartao.principal_id ? ` · vinculado a ${cartao.principal_nome || "principal"} ${cartao.principal_final || ""}` : ""}</span>
                        </span>
                      </span>
                    </td>
                    <td className="px-2 py-2">{cartao.titular}</td>
                    <td className="px-2 py-2">
                      <span className="block whitespace-nowrap">{cartao.limite ? dinheiro(cartao.limite) : "—"}</span>
                      <span className="block text-xs text-slate-500">{cartao.limite_rotulo || ""}</span>
                      {cartao.sublimite ? <span className="block text-xs text-slate-500">Sublimite {dinheiro(cartao.sublimite)} · disponível {dinheiro(cartao.sublimite_disponivel || cartao.sublimite)}</span> : null}
                    </td>
                    <td className="whitespace-nowrap px-2 py-2">
                      <span className="block">{dinheiro(cartao.fatura_atual)}</span>
                      <span className="block text-xs text-slate-500">{cartao.fatura_rotulo || "Fatura atual"}</span>
                    </td>
                    <td className="hidden whitespace-nowrap px-2 py-2 lg:table-cell">{dataBr(cartao.fechamento)}</td>
                    <td className="hidden whitespace-nowrap px-2 py-2 xl:table-cell">{dataBr(cartao.vencimento)}</td>
                    <td className="px-2 py-2">{cartao.situacao}</td>
                    <td className="cartoes-col-acoes px-2 py-2">{menuAcoes(cartao)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section id="compras-cartao" className="rounded-3xl border border-slate-200 bg-white p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <h2 className="text-lg font-semibold">{filtroCompra ? (resumo.cartoes.find((item) => String(item.id) === filtroCompra)?.tem_vinculados ? "Compras do grupo" : "Compras do cartão") : "Compras no cartão"}</h2>
          <div className="flex flex-wrap gap-2">
            {(comprasFiltradas.length > 5 || listaCompras || filtroCompra) && (
              <button type="button" className="rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold" onClick={() => { setFiltroCompra(""); setListaCompras(true); }}>Ver todas</button>
            )}
            {podeComprar && <button type="button" className="rounded-xl bg-emerald-600 px-3 py-2 text-sm font-semibold text-white" onClick={() => setCompraCartao("")}>Nova compra</button>}
          </div>
        </div>
        {comprasVisiveis.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-500">{filtroCompra ? (resumo.cartoes.find((item) => String(item.id) === filtroCompra)?.tem_vinculados ? "Nenhuma compra neste grupo." : "Nenhuma compra neste cartão.") : "Nenhuma compra registrada."}</p>
        ) : (
          <div className="mt-4 w-full max-w-full overflow-x-auto">
            <table data-col-ajuste="conteudo" className="w-full min-w-[860px] text-sm">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="cartoes-col-fixa px-3 py-2" data-col-min="160">Compra</th>
                  <th className="px-3 py-2" data-col-min="140">Cartão</th>
                  <th className="px-3 py-2" data-col-min="120">Estabelecimento</th>
                  <th className="px-3 py-2" data-col-min="110">Data</th>
                  <th className="px-3 py-2" data-col-min="110">Competência</th>
                  <th className="px-3 py-2" data-col-min="110">Tipo</th>
                  <th className="col-valor-completo whitespace-nowrap px-3 py-2" data-col-min="132">Valor</th>
                </tr>
              </thead>
              <tbody>
                {comprasVisiveis.map((compra) => (
                  <tr key={compra.id} className="cursor-pointer border-t border-slate-100" onClick={() => void apiClient.get<CompraCartao>(`/financeiro/compras-cartao/${compra.id}/`).then((resposta) => setDetalheCompra(resposta.data))}>
                    <td className="cartoes-col-fixa px-3 py-2 font-medium">{compra.descricao}</td>
                    <td className="px-3 py-2"><span className="inline-flex items-center gap-2 whitespace-nowrap"><MarcaInstituicao codigo={compra.instituicao_codigo} nome={compra.instituicao} />{compra.cartao} · {compra.cartao_final}</span></td>
                    <td className="px-3 py-2">{compra.estabelecimento || "—"}</td>
                    <td className="whitespace-nowrap px-3 py-2">{dataBr(compra.data_compra)}</td>
                    <td className="whitespace-nowrap px-3 py-2">{competenciaBr(compra.competencia)}</td>
                    <td className="px-3 py-2">{compra.tipo_rotulo}{compra.parcelas_qtd > 1 ? ` · ${compra.parcelas_qtd}x` : ""}</td>
                    <td className="col-valor-completo whitespace-nowrap px-3 py-2">{dinheiro(compra.valor_total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {listaCompras && filtroCompra ? <button type="button" className="mt-2 text-sm font-semibold text-emerald-700" onClick={() => { setFiltroCompra(""); setListaCompras(false); }}>Limpar filtros</button> : null}
      </section>
      {compraCartao !== null && (
        <CompraCartaoJanela
          cartoes={resumo.cartoes}
          categorias={categorias}
          cartaoInicial={compraCartao}
          onFechar={() => setCompraCartao(null)}
          onGravada={() => { setCompraCartao(null); void carregar(); }}
        />
      )}
      {detalheCompra && (
        <JanelaFinanceira titulo={`Compra · ${detalheCompra.descricao}`} larga onFechar={() => setDetalheCompra(null)}>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div><dt className="text-xs text-slate-500">Cartão</dt><dd className="inline-flex items-center gap-2 font-semibold"><MarcaInstituicao codigo={detalheCompra.instituicao_codigo} nome={detalheCompra.instituicao} />{detalheCompra.cartao} · {detalheCompra.cartao_final}</dd></div>
            <div><dt className="text-xs text-slate-500">Estabelecimento</dt><dd>{detalheCompra.estabelecimento || "—"}</dd></div>
            <div><dt className="text-xs text-slate-500">Data da compra</dt><dd>{dataBr(detalheCompra.data_compra)}</dd></div>
            <div><dt className="text-xs text-slate-500">Competência</dt><dd>{competenciaBr(detalheCompra.competencia)}</dd></div>
            <div><dt className="text-xs text-slate-500">Valor total</dt><dd className="font-semibold">{dinheiro(detalheCompra.valor_total)}</dd></div>
            <div><dt className="text-xs text-slate-500">Tipo</dt><dd>{detalheCompra.tipo_rotulo}</dd></div>
            <div><dt className="text-xs text-slate-500">Categoria</dt><dd>{detalheCompra.categoria || "Sem categoria"}{detalheCompra.subcategoria ? ` · ${detalheCompra.subcategoria}` : ""}</dd></div>
            <div><dt className="text-xs text-slate-500">Origem</dt><dd>{detalheCompra.origem_rotulo}</dd></div>
            <div className="sm:col-span-2"><dt className="text-xs text-slate-500">Observações</dt><dd>{detalheCompra.observacoes || "—"}</dd></div>
          </dl>
          <p className="mt-4 text-sm font-semibold">Parcelas</p>
          <ul className="mt-2 space-y-2 text-sm">
            {detalheCompra.parcelas.map((linha) => (
              <li key={linha.numero} className="grid grid-cols-2 gap-1 rounded-xl bg-slate-50 px-3 py-2 sm:grid-cols-5">
                <span>Parcela {linha.rotulo}</span>
                <span>Comp. {competenciaBr(linha.competencia)}</span>
                <span>Fatura {linha.fatura}</span>
                <span>Venc. {dataBr(linha.vencimento)}</span>
                <span>{dinheiro(linha.valor)}</span>
              </li>
            ))}
          </ul>
        </JanelaFinanceira>
      )}
      {formulario && (
        <JanelaFinanceira
          titulo={editando ? "Editar cartão" : "Novo cartão de crédito"}
          larga
          onFechar={fecharFormulario}
          rodape={(
            <div className="flex justify-end gap-2">
              <button type="button" className="rounded-xl border px-4 py-2.5 text-sm font-semibold" onClick={fecharFormulario}>Cancelar</button>
              <button type="button" disabled={salvando} className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void salvar(Boolean(confirmarLimite))}>{confirmarLimite ? "Confirmar limite" : editando ? "Salvar" : "Salvar cartão"}</button>
            </div>
          )}
        >
          {confirmarLimite && <p className="mb-3 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">{confirmarLimite}</p>}
          {!editando && <PreencherCartaoFoto onLeitura={(leitura) => receberLeitura(leitura)} />}
          {leituraPendente && (
            <div className="mb-3 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">
              <p>Alguns campos já foram preenchidos manualmente. Deseja substituí-los pelos dados da foto?</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" className="rounded-xl bg-slate-900 px-3 py-1.5 text-sm font-semibold text-white" onClick={() => receberLeitura(leituraPendente, true)}>Substituir</button>
                <button type="button" className="rounded-xl border px-3 py-1.5 text-sm font-semibold" onClick={() => setLeituraPendente(null)}>Manter o que digitei</button>
              </div>
            </div>
          )}
          {conferenciaFoto && <p className="mb-3 rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-900">Confira os dados identificados e complete as informações restantes antes de salvar.</p>}
          {formulario && avisoDuplicidade(cartoesSemelhantes(formulario, resumo.cartoes.filter((item) => item.id !== editando?.id))) && (
            <p className="mb-3 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">{avisoDuplicidade(cartoesSemelhantes(formulario, resumo.cartoes.filter((item) => item.id !== editando?.id)))}</p>
          )}
          <div className="mx-auto mb-4 max-w-sm">
            <p className="mb-2 text-center text-sm font-medium text-slate-600">Prévia do cartão</p>
            <FaceCartao
              nome={formulario.nome}
              instituicao={formulario.instituicao || buscarInstituicao(formulario.instituicao_codigo)?.nome || ""}
              instituicaoCodigo={formulario.instituicao_codigo}
              bandeira={formulario.bandeira}
              titular={formulario.titular}
              final={formulario.final}
              tipoRotulo={tipoRotulo}
              cor={formulario.cor}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className={`text-sm ${classeFoto("nome")}`}>Nome de identificação
              <input value={formulario.nome} onChange={(e) => { marcarManual("nome"); setFormulario({ ...formulario, nome: e.target.value }); }} className="mt-1 w-full rounded-xl border px-3 py-2" />
              {camposFoto.includes("nome") && <span className="text-xs text-emerald-700">Preenchido pela foto</span>}
              {erros.nome && <span className="text-xs text-rose-600">{erros.nome}</span>}
            </label>
            <div className={classeFoto("instituicao_codigo")}>
            <SeletorLista
              rotulo="Instituição financeira"
              valor={formulario.instituicao_codigo}
              pesquisar
              rotuloBusca="Buscar instituição"
              placeholder="Selecione ou pesquise"
              opcoes={INSTITUICOES.map((item) => ({ valor: item.codigo, rotulo: item.nome, icone: <MarcaInstituicao codigo={item.codigo} nome={item.nome} /> }))}
              onChange={(codigo) => {
                const marca = buscarInstituicao(codigo);
                const principal = resumo.principais.find((item) => String(item.id) === formulario.principal_id);
                const mesma = principal && ((codigo !== "outros" && principal.instituicao_codigo === codigo) || (codigo === "outros" && (principal.instituicao || "") === formulario.instituicao));
                marcarManual("instituicao_codigo");
                setFormulario({
                  ...formulario,
                  instituicao_codigo: codigo,
                  instituicao: codigo === "outros" ? formulario.instituicao : (marca?.nome || ""),
                  cor: marca?.cor || formulario.cor,
                  principal_id: mesma ? formulario.principal_id : "",
                });
              }}
            />
            {camposFoto.includes("instituicao_codigo") && <span className="text-xs text-emerald-700">Preenchido pela foto</span>}
            </div>
            {formulario.instituicao_codigo === "outros" && (
              <label className="text-sm sm:col-span-2">Nome da instituição
                <input value={formulario.instituicao} onChange={(e) => setFormulario({ ...formulario, instituicao: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" />
              </label>
            )}
            <div className={classeFoto("bandeira")}>
            <SeletorLista
              rotulo="Bandeira"
              valor={formulario.bandeira}
              opcoes={BANDEIRAS_CARTAO.map((item) => ({ valor: item.id, rotulo: item.rotulo, icone: <BandeiraCartao nome={item.id} /> }))}
              onChange={(bandeira) => { marcarManual("bandeira"); setFormulario({ ...formulario, bandeira }); }}
            />
            {camposFoto.includes("bandeira") && <span className="text-xs text-emerald-700">Preenchido pela foto</span>}
            </div>
            <SeletorLista
              rotulo="Titular na loja"
              valor={formulario.titular_usuario_id}
              pesquisar
              rotuloBusca="Buscar usuário"
              opcoes={[{ valor: "", rotulo: "Pessoa sem acesso" }, ...resumo.titulares.map((item) => ({ valor: String(item.id), rotulo: item.nome }))]}
              onChange={(id) => {
                const pessoa = resumo.titulares.find((item) => String(item.id) === id);
                setFormulario({ ...formulario, titular_usuario_id: id, titular: pessoa?.nome || formulario.titular });
              }}
            />
            <label className={`text-sm ${classeFoto("titular")}`}>Nome do titular
              <input value={formulario.titular} onChange={(e) => { marcarManual("titular"); setFormulario({ ...formulario, titular: e.target.value }); }} className="mt-1 w-full rounded-xl border px-3 py-2" />
              {camposFoto.includes("titular") && <span className="text-xs text-emerald-700">Preenchido pela foto</span>}
              {erros.titular && <span className="text-xs text-rose-600">{erros.titular}</span>}
            </label>
            <CampoResponsavel
              valor={formulario.responsavel_usuario_id}
              compartilhado={formulario.compartilhado}
              preservarVazio={Boolean(editando && !formulario.responsavel_usuario_id && !formulario.compartilhado)}
              onChange={(proximo) => setFormulario({
                ...formulario,
                responsavel_usuario_id: proximo.responsavel_usuario_id,
                compartilhado: proximo.compartilhado,
                titular: sugerirTitular(formulario.titular, manuaisFoto.has("titular") || Boolean(editando), proximo.compartilhado, proximo.nome || ""),
              })}
            />
            <label className={`text-sm ${classeFoto("final")}`}>Últimos quatro dígitos
              <input
                value={formulario.final}
                onChange={(e) => {
                  const final = e.target.value.replace(/\D/g, "").slice(0, 4);
                  marcarManual("final");
                  setFormulario({ ...formulario, final });
                  if (/^\d{4}$/.test(final)) setErros((atual) => ({ ...atual, final: "" }));
                }}
                className="mt-1 w-full rounded-xl border px-3 py-2"
                inputMode="numeric"
                autoComplete="off"
                maxLength={4}
              />
              <span className={`text-xs ${erros.final ? "text-rose-600" : "text-slate-500"}`}>{erros.final || "Informe exatamente quatro dígitos, inclusive zeros à esquerda."}</span>
              {camposFoto.includes("final") && <span className="block text-xs text-emerald-700">Preenchido pela foto</span>}
            </label>
            <SeletorLista
              rotulo="Tipo de cartão"
              valor={formulario.tipo}
              opcoes={TIPOS_CARTAO.map((item) => ({ valor: item.id, rotulo: item.rotulo }))}
              onChange={(tipo) => setFormulario({
                ...formulario,
                tipo: tipo as FormularioCartao["tipo"],
                principal_id: tipo === "principal" ? "" : formulario.principal_id,
                limite_modo: tipo === "principal" || (tipo === "virtual" && !formulario.principal_id) ? "individual" : formulario.limite_modo,
              })}
            />
            {formulario.tipo !== "principal" && (
              <SeletorLista
                rotulo={formulario.tipo === "virtual" ? "Cartão principal (opcional)" : "Cartão principal"}
                valor={formulario.principal_id}
                placeholder={formulario.tipo === "virtual" ? "Independente, com fatura própria" : "Selecione"}
                opcoes={[
                  ...(formulario.tipo === "virtual" ? [{ valor: "", rotulo: "Sem vínculo · faturamento próprio" }] : []),
                  ...resumo.principais.filter((item) => {
                    const mesmaInstituicao = formulario.instituicao_codigo && item.instituicao_codigo
                      ? (formulario.instituicao_codigo === "outros" || item.instituicao_codigo === "outros"
                        ? (item.instituicao || "") === (formulario.instituicao || "")
                        : item.instituicao_codigo === formulario.instituicao_codigo)
                      : true;
                    return mesmaInstituicao && (!item.bandeira || item.bandeira === formulario.bandeira);
                  }).map((item) => ({ valor: String(item.id), rotulo: `${item.nome} · ${item.final}` })),
                ]}
                onChange={(principal_id) => {
                  const principal = resumo.principais.find((item) => String(item.id) === principal_id);
                  setFormulario({
                    ...formulario,
                    principal_id,
                    bandeira: principal?.bandeira || formulario.bandeira,
                    limite_modo: principal_id ? formulario.limite_modo : "individual",
                    dia_fechamento: principal?.dia_fechamento ? String(principal.dia_fechamento) : formulario.dia_fechamento,
                    dia_vencimento: principal?.dia_vencimento ? String(principal.dia_vencimento) : formulario.dia_vencimento,
                    limite: principal?.limite && formulario.limite_modo === "compartilhado" ? dinheiro(principal.limite) : formulario.limite,
                  });
                }}
              />
            )}
            <div className="rounded-2xl border border-slate-200 p-3 sm:col-span-2">
              <p className="text-sm font-semibold text-slate-700">Limite</p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {(formulario.tipo === "principal" || formulario.principal_id) && formulario.tipo !== "principal" ? (
                  <SeletorLista
                    rotulo="Tipo de limite"
                    valor={formulario.limite_modo}
                    opcoes={[{ valor: "individual", rotulo: "Individual" }, { valor: "compartilhado", rotulo: "Compartilhado" }]}
                    onChange={(limite_modo) => setFormulario({ ...formulario, limite_modo: limite_modo as FormularioCartao["limite_modo"] })}
                  />
                ) : (
                  <p className="self-center text-sm text-slate-600">Limite individual</p>
                )}
                {formulario.limite_modo !== "compartilhado" && (
                  <label className="text-sm">Valor do limite
                    <input value={formulario.limite} onChange={(e) => setFormulario({ ...formulario, limite: mascaraReais(e.target.value) })} className="mt-1 w-full rounded-xl border px-3 py-2" inputMode="numeric" placeholder="R$ 0,00" />
                  </label>
                )}
                {formulario.limite_modo === "compartilhado" && (
                  <label className="text-sm">Sublimite opcional
                    <input value={formulario.sublimite} onChange={(e) => setFormulario({ ...formulario, sublimite: mascaraReais(e.target.value) })} className="mt-1 w-full rounded-xl border px-3 py-2" inputMode="numeric" placeholder="R$ 0,00" />
                  </label>
                )}
              </div>
            </div>
            {!formulario.principal_id && (
              <>
                <SeletorLista
                  rotulo="Dia de fechamento"
                  valor={formulario.dia_fechamento}
                  opcoes={DIAS_MES.map((dia) => ({ valor: dia, rotulo: `Dia ${dia}` }))}
                  onChange={(dia_fechamento) => setFormulario({ ...formulario, dia_fechamento })}
                />
                <SeletorLista
                  rotulo="Dia de vencimento"
                  valor={formulario.dia_vencimento}
                  opcoes={DIAS_MES.map((dia) => ({ valor: dia, rotulo: `Dia ${dia}` }))}
                  onChange={(dia_vencimento) => setFormulario({ ...formulario, dia_vencimento })}
                />
              </>
            )}
            {formulario.principal_id ? <p className="text-sm text-slate-500 sm:col-span-2">O faturamento segue o cartão principal: fechamento no dia {formulario.dia_fechamento} e vencimento no dia {formulario.dia_vencimento}.</p> : null}
            <SeletorLista
              rotulo="Conta para pagamento"
              valor={formulario.conta_pagamento_id}
              pesquisar
              rotuloBusca="Buscar conta ou instituição"
              placeholder="A definir"
              opcoes={[{ valor: "", rotulo: "A definir" }, ...resumo.contas.map((item) => ({
                valor: String(item.id),
                rotulo: item.nome,
                detalhe: item.instituicao,
                busca: `${item.nome} ${item.instituicao}`,
                icone: <MarcaInstituicao codigo={item.instituicao_codigo} nome={item.instituicao || item.nome} />,
              }))]}
              onChange={(conta_pagamento_id) => setFormulario({ ...formulario, conta_pagamento_id })}
            />
            <SeletorLista
              rotulo="Situação"
              valor={formulario.ativo ? "ativo" : "inativo"}
              opcoes={[{ valor: "ativo", rotulo: "Ativo" }, { valor: "inativo", rotulo: "Inativo" }]}
              onChange={(valor) => setFormulario({ ...formulario, ativo: valor === "ativo" })}
            />
            <div className={`sm:col-span-2 ${classeFoto("cor")}`}>
              <p className="text-sm">Cor do cartão</p>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                {CORES_CARTAO.map((cor) => (
                  <button key={cor} type="button" aria-label={`Cor ${cor}`} onClick={() => { marcarManual("cor"); setFormulario({ ...formulario, cor }); }} className={`h-8 w-8 rounded-full ${formulario.cor.toUpperCase() === cor ? "ring-2 ring-slate-900 ring-offset-2" : ""}`} style={{ background: cor }} />
                ))}
                <label className="inline-flex items-center gap-2 text-sm text-slate-600">
                  Personalizada
                  <input type="color" value={/^#[0-9A-Fa-f]{6}$/.test(formulario.cor) ? formulario.cor : "#0B1F3A"} onChange={(e) => { marcarManual("cor"); setFormulario({ ...formulario, cor: e.target.value.toUpperCase() }); }} className="h-8 w-10 cursor-pointer rounded border border-slate-200 bg-white" />
                </label>
              </div>
              {camposFoto.includes("cor") && <span className="text-xs text-emerald-700">Preenchido pela foto</span>}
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
                  <p className="font-semibold">{ROTULO_HISTORICO[item.acao] || item.acao}</p>
                  <p className="text-slate-500">{quandoBr(item.quando)} · {item.usuario || "Sistema"}</p>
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
      {importar && (
        <ImportarFatura
          cartoes={resumo.cartoes}
          onFechar={() => setImportar(false)}
          onConcluido={() => { void carregar(); }}
        />
      )}
      {historicoImportacao && (
        <HistoricoImportacoes onFechar={() => setHistoricoImportacao(false)} onAtualizado={() => { void carregar(); }} />
      )}
    </div>
  );
}
