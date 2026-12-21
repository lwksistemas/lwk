"use client";

import { useEffect, useState, type ReactNode } from "react";
import {
  Baby, Briefcase, Building2, Car, Check, ChevronDown, Coins, Droplets, FileText, Gift,
  GraduationCap, HandHeart, Heart, Home, Landmark, Layers, MoreVertical, Palmtree, PawPrint,
  Pill, Plane, Plus, Receipt, Repeat, Search, Shield, ShoppingBasket, ShoppingCart, TrendingUp,
  Truck, User, Users, Utensils, Wallet, Wifi, X, Zap, type LucideIcon,
} from "lucide-react";
import apiClient from "@/lib/api-client";
import {
  CORES_CATEGORIA,
  ICONES_CATEGORIA,
  type CategoriaFinanceira,
  type ResumoCategorias,
  type SugestaoCategoria,
  type TipoCategoria,
  contagemSelecao,
  filtrarCategorias,
  fraseCategorias,
  idsExpandidosPelaBusca,
  nomeCategoria,
  payloadImportacao,
  selecaoInicial,
} from "@/lib/categoria-financeira";

const VAZIO: ResumoCategorias = { total: 0, receitas: 0, despesas: 0, inativas: 0, categorias: [] };

const ICONE_VISUAL: Record<string, LucideIcon> = {
  casa: Home, compras: ShoppingCart, mercado: ShoppingBasket, restaurante: Utensils, carro: Car,
  saude: Heart, farmacia: Pill, educacao: GraduationCap, contas: Zap, energia: Zap, agua: Droplets,
  internet: Wifi, trabalho: Briefcase, grafico: TrendingUp, renda: Coins, doc: FileText, filhos: Baby,
  pessoal: User, lazer: Palmtree, viagem: Plane, assinatura: Repeat, pet: PawPrint, presente: Gift,
  doacao: HandHeart, financeiro: Landmark, banco: Building2, imposto: Receipt, seguro: Shield,
  folha: Users, fornecedor: Truck,
};

export function IconeCategoria({ id, className = "h-4 w-4" }: { id: string; className?: string }) {
  const Icone = ICONE_VISUAL[id] || FileText;
  return <Icone className={className} />;
}

type Formulario = {
  id: number | null;
  paiId: number | null;
  paiNome: string;
  nome: string;
  tipo: TipoCategoria;
  cor: string;
  icone: string;
  descricao: string;
  ativa: boolean;
  podeMudarTipo: boolean;
};

function formularioNovo(): Formulario {
  return { id: null, paiId: null, paiNome: "", nome: "", tipo: "despesa", cor: "#7C3AED", icone: "casa", descricao: "", ativa: true, podeMudarTipo: true };
}

export function CategoriasFinanceiras({ perfil, demonstracao }: { perfil: string; demonstracao: boolean }) {
  const [resumo, setResumo] = useState<ResumoCategorias>(VAZIO);
  const [busca, setBusca] = useState("");
  const [tipo, setTipo] = useState("");
  const [situacao, setSituacao] = useState("todas");
  const [abertas, setAbertas] = useState<number[]>([]);
  const [fechadasNaBusca, setFechadasNaBusca] = useState<number[]>([]);
  const [buscaIcone, setBuscaIcone] = useState("");
  const [menu, setMenu] = useState<string | null>(null);
  const [formulario, setFormulario] = useState<Formulario | null>(null);
  const [erros, setErros] = useState<Record<string, string>>({});
  const [salvando, setSalvando] = useState(false);
  const [aviso, setAviso] = useState("");
  const [erro, setErro] = useState("");
  const [confirmar, setConfirmar] = useState<{ id: number; nome: string; acao: "excluir" | "situacao"; ativa: boolean } | null>(null);
  const [importacao, setImportacao] = useState<{ itens: SugestaoCategoria[]; selecao: Record<string, string[]>; abertas: string[]; resumo: ResumoImportado | null } | null>(null);

  async function carregar() {
    if (demonstracao) return;
    const resposta = await apiClient.get<ResumoCategorias>("/financeiro/categorias/");
    setResumo(resposta.data);
  }

  useEffect(() => {
    let ativo = true;
    if (demonstracao) return;
    apiClient.get<ResumoCategorias>("/financeiro/categorias/").then((resposta) => {
      if (ativo) setResumo(resposta.data);
    }).catch((falha: { response?: { status?: number } }) => {
      if (!ativo) return;
      setErro(falha.response?.status === 403 ? "Seu usuário não tem permissão para ver as categorias." : "Não foi possível carregar as categorias.");
    });
    return () => { ativo = false; };
  }, [demonstracao]);

  const visiveis = filtrarCategorias(resumo.categorias, busca, tipo, situacao);
  const expandidasPelaBusca = idsExpandidosPelaBusca(visiveis, busca);
  useEffect(() => { setFechadasNaBusca([]); }, [busca]);
  const filtrando = Boolean(busca || tipo || situacao !== "todas");
  const termoBusca = nomeCategoria(busca).toLocaleLowerCase("pt-BR");

  function categoriaAberta(id: number): boolean {
    if (expandidasPelaBusca.includes(id)) return !fechadasNaBusca.includes(id);
    return abertas.includes(id);
  }

  function alternarAberta(id: number) {
    if (expandidasPelaBusca.includes(id)) {
      setFechadasNaBusca(fechadasNaBusca.includes(id) ? fechadasNaBusca.filter((item) => item !== id) : [...fechadasNaBusca, id]);
      return;
    }
    setAbertas(abertas.includes(id) ? abertas.filter((item) => item !== id) : [...abertas, id]);
  }

  function abrirNova() {
    setErros({});
    setBuscaIcone("");
    setFormulario(formularioNovo());
  }

  function abrirEdicao(categoria: CategoriaFinanceira) {
    setMenu(null);
    setErros({});
    setBuscaIcone("");
    setFormulario({
      id: categoria.id, paiId: null, paiNome: "", nome: categoria.nome, tipo: categoria.tipo,
      cor: categoria.cor, icone: categoria.icone, descricao: categoria.descricao, ativa: categoria.ativa,
      podeMudarTipo: categoria.pode_mudar_tipo,
    });
  }

  function abrirSub(categoria: CategoriaFinanceira, subId: number | null = null) {
    setMenu(null);
    setErros({});
    setBuscaIcone("");
    const sub = categoria.subcategorias.find((item) => item.id === subId);
    setFormulario({
      id: sub?.id ?? null, paiId: categoria.id, paiNome: categoria.nome, nome: sub?.nome ?? "",
      tipo: categoria.tipo, cor: categoria.cor, icone: sub?.icone ?? "doc", descricao: sub?.descricao ?? "",
      ativa: sub?.ativa ?? true, podeMudarTipo: false,
    });
  }

  async function salvar() {
    if (!formulario) return;
    setSalvando(true);
    setErros({});
    const corpo = {
      nome: formulario.nome, tipo: formulario.tipo, cor: formulario.cor, icone: formulario.icone,
      descricao: formulario.descricao, ativa: formulario.ativa, pai_id: formulario.paiId,
    };
    try {
      if (formulario.id) await apiClient.patch(`/financeiro/categorias/${formulario.id}/`, corpo);
      else await apiClient.post("/financeiro/categorias/", corpo);
      setFormulario(null);
      setAviso(formulario.paiId ? "Subcategoria salva." : "Categoria salva.");
      await carregar();
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: Record<string, string> } }).response?.data;
      if (dados && typeof dados === "object") {
        const mensagens: Record<string, string> = {};
        for (const [chave, valor] of Object.entries(dados)) {
          if (typeof valor === "string") mensagens[chave] = valor;
        }
        setErros(mensagens.detail ? { ...mensagens, nome: mensagens.nome || mensagens.detail } : mensagens);
      } else setErros({ detail: "Não foi possível salvar." });
    } finally {
      setSalvando(false);
    }
  }

  async function executarConfirmacao() {
    if (!confirmar) return;
    if (confirmar.acao === "excluir") await apiClient.delete(`/financeiro/categorias/${confirmar.id}/`);
    else await apiClient.post(`/financeiro/categorias/${confirmar.id}/situacao/`, { ativa: !confirmar.ativa });
    setConfirmar(null);
    setAviso(confirmar.acao === "excluir" ? "Categoria excluída." : confirmar.ativa ? "Categoria inativada. O histórico permanece." : "Categoria reativada.");
    await carregar();
  }

  async function abrirImportacao() {
    const resposta = await apiClient.get<{ categorias: SugestaoCategoria[] }>("/financeiro/categorias/sugestoes/");
    setImportacao({ itens: resposta.data.categorias, selecao: selecaoInicial(resposta.data.categorias), abertas: [], resumo: null });
  }

  function alternarCategoria(item: SugestaoCategoria) {
    if (!importacao || item.existente) return;
    const selecionada = item.chave in importacao.selecao;
    const selecao = { ...importacao.selecao };
    if (selecionada) delete selecao[item.chave];
    else selecao[item.chave] = item.subcategorias.filter((sub) => !sub.existente).map((sub) => sub.chave);
    setImportacao({ ...importacao, selecao });
  }

  function alternarSub(item: SugestaoCategoria, chave: string) {
    if (!importacao) return;
    const atuais = new Set(importacao.selecao[item.chave] || []);
    if (atuais.has(chave)) atuais.delete(chave);
    else atuais.add(chave);
    const selecao = { ...importacao.selecao };
    if (atuais.size === 0 && item.existente) delete selecao[item.chave];
    else selecao[item.chave] = [...atuais];
    setImportacao({ ...importacao, selecao });
  }

  async function revisarImportacao() {
    if (!importacao) return;
    const resposta = await apiClient.post<ResumoImportado>("/financeiro/categorias/importar/", {
      confirmar: false,
      selecao: payloadImportacao(importacao.selecao),
    });
    setImportacao({ ...importacao, resumo: resposta.data });
  }

  async function confirmarImportacao() {
    if (!importacao?.resumo) return;
    setSalvando(true);
    try {
      await apiClient.post("/financeiro/categorias/importar/", {
        confirmar: true,
        selecao: payloadImportacao(importacao.selecao),
      });
      setImportacao(null);
      setAviso("Sugestões importadas. As categorias que você já tinha permanecem como estavam.");
      await carregar();
    } finally {
      setSalvando(false);
    }
  }

  return (
    <div className="min-w-0 space-y-4" onClick={() => setMenu(null)}>
      <section className="sm:relative sm:overflow-hidden sm:rounded-3xl sm:bg-[#0B3A4A] sm:text-white sm:shadow-sm">
        <div className="absolute inset-y-0 right-0 hidden w-[46%] sm:block" aria-hidden>
          <img src="/financeiro/banner.jpg" alt="" className="h-full w-full object-cover object-right" />
          <div className="absolute inset-0 bg-gradient-to-r from-[#0B3A4A] via-[#0B3A4A]/50 to-transparent" />
        </div>
        <div className="relative z-10 sm:w-[60%] sm:p-6">
          <h1 className="text-2xl font-bold text-slate-900 sm:text-3xl sm:text-white">Categorias</h1>
          <p className="mt-1 text-sm text-slate-500 sm:text-cyan-50">{fraseCategorias(perfil)}</p>
        </div>
      </section>

      <div className="flex flex-col gap-2 sm:flex-row sm:justify-end">
        <button type="button" onClick={() => void abrirImportacao()} className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-semibold">Sugestões do perfil</button>
        <button type="button" onClick={abrirNova} className="inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-3 text-sm font-semibold text-white"><Plus className="h-4 w-4" /> Nova categoria</button>
      </div>

      {(aviso || erro) && <p className={`rounded-xl px-3 py-2 text-sm ${erro ? "bg-rose-50 text-rose-800" : "bg-emerald-50 text-emerald-900"}`}>{erro || aviso}</p>}

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Indicador titulo="Total de categorias" valor={resumo.total} nota="Só as categorias principais." icone={<Layers className="h-5 w-5" />} classe="border-slate-200 bg-slate-50 text-slate-700" />
        <Indicador titulo="Receitas" valor={resumo.receitas} nota="Somente receitas ativas." icone={<Wallet className="h-5 w-5" />} classe="border-emerald-100 bg-emerald-50 text-emerald-700" />
        <Indicador titulo="Despesas" valor={resumo.despesas} nota="Somente despesas ativas." icone={<ShoppingCart className="h-5 w-5" />} classe="border-rose-100 bg-rose-50 text-rose-700" />
        <Indicador titulo="Inativas" valor={resumo.inativas} nota="Receitas e despesas inativas." icone={<FileText className="h-5 w-5" />} classe="border-slate-200 bg-slate-50 text-slate-700" />
      </section>

      <section className="rounded-3xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <h2 className="text-lg font-semibold">Minhas categorias</h2>
          <label className="relative block sm:ml-auto sm:w-72">
            <span className="sr-only">Buscar categoria</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input value={busca} onChange={(evento) => setBusca(evento.target.value)} placeholder="Buscar categoria..." className="w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-sm" />
          </label>
        </div>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          <label className="block text-xs font-medium text-slate-600">Tipo
            <select aria-label="Filtrar por tipo" value={tipo} onChange={(evento) => setTipo(evento.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal text-slate-900">
              <option value="">Todas</option>
              <option value="receita">Receitas</option>
              <option value="despesa">Despesas</option>
            </select>
          </label>
          <label className="block text-xs font-medium text-slate-600">Situação
            <select aria-label="Filtrar por situação" value={situacao} onChange={(evento) => setSituacao(evento.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal text-slate-900">
              <option value="todas">Todas</option>
              <option value="ativas">Ativas</option>
              <option value="inativas">Inativas</option>
            </select>
          </label>
        </div>
        {filtrando && <button type="button" className="mt-2 text-sm font-semibold text-emerald-700" onClick={() => { setBusca(""); setTipo(""); setSituacao("todas"); }}>Limpar filtros</button>}

        {visiveis.length === 0 ? (
          <div className="px-4 py-12 text-center">
            <p className="text-lg font-bold">{filtrando ? "Nenhuma categoria encontrada" : "Nenhuma categoria cadastrada"}</p>
            <p className="mx-auto mt-1 max-w-sm text-sm text-slate-500">{filtrando ? "A pesquisa ou os filtros não encontraram categorias." : "Cadastre uma categoria ou importe as sugestões do seu perfil."}</p>
          </div>
        ) : (
          <div className="mt-4">
            {(["receita", "despesa"] as const).map((grupo) => {
              const itens = visiveis.filter((item) => item.tipo === grupo);
              if (!itens.length) return null;
              return (
                <div key={grupo} className="mt-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">{grupo === "receita" ? "Receitas" : "Despesas"}</h3>
                  {itens.map((categoria) => {
                    const aberta = categoriaAberta(categoria.id);
                    return (
                      <div key={categoria.id} className={categoria.ativa ? "" : "opacity-70"}>
                        <div className="flex items-center gap-3 border-t border-slate-100 py-3">
                          <button type="button" aria-expanded={aberta} aria-label={`Subcategorias de ${categoria.nome}`} className="rounded-lg p-1 text-slate-500" onClick={() => alternarAberta(categoria.id)}>
                            <ChevronDown className={`h-4 w-4 transition ${aberta ? "rotate-180" : ""}`} />
                          </button>
                          <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-white" style={{ background: categoria.cor }}><IconeCategoria id={categoria.icone} /></span>
                          <div className="min-w-0 flex-1">
                            <p className="truncate font-semibold">{categoria.nome} <span className="ml-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">{categoria.subcategorias.length}</span> {!categoria.ativa && <span className="ml-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-600">Inativa</span>}</p>
                            <p className="truncate text-xs text-slate-500">{categoria.tipo_rotulo} · {categoria.subcategorias.length} subcategorias</p>
                          </div>
                          <MenuAcoes
                            nome={categoria.nome}
                            aberto={menu === `c-${categoria.id}`}
                            ativa={categoria.ativa}
                            podeExcluir={categoria.pode_excluir}
                            motivo={categoria.motivo_bloqueio}
                            onAbrir={() => setMenu(menu === `c-${categoria.id}` ? null : `c-${categoria.id}`)}
                            onEditar={() => abrirEdicao(categoria)}
                            onSub={() => abrirSub(categoria)}
                            onSituacao={() => { setMenu(null); setConfirmar({ id: categoria.id, nome: categoria.nome, acao: "situacao", ativa: categoria.ativa }); }}
                            onExcluir={() => { setMenu(null); setConfirmar({ id: categoria.id, nome: categoria.nome, acao: "excluir", ativa: categoria.ativa }); }}
                          />
                        </div>
                        {aberta && categoria.subcategorias.map((sub) => (
                          <div key={sub.id} className={`ml-8 flex items-center gap-3 border-t border-dashed border-slate-200 py-2 sm:ml-12 ${sub.ativa ? "" : "opacity-70"} ${termoBusca && sub.nome.toLocaleLowerCase("pt-BR").includes(termoBusca) ? "rounded-lg bg-emerald-50" : ""}`}>
                            <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-white" style={{ background: categoria.cor }}><IconeCategoria id={sub.icone} className="h-3.5 w-3.5" /></span>
                            <div className="min-w-0 flex-1">
                              <p className="truncate text-sm font-medium">{sub.nome}</p>
                              <p className="truncate text-xs text-slate-500">{categoria.tipo_rotulo} · {sub.ativa ? "Ativa" : "Inativa"}</p>
                            </div>
                            <MenuAcoes
                              nome={sub.nome}
                              aberto={menu === `s-${sub.id}`}
                              ativa={sub.ativa}
                              podeExcluir={sub.pode_excluir}
                              motivo={sub.motivo_bloqueio}
                              sub
                              onAbrir={() => setMenu(menu === `s-${sub.id}` ? null : `s-${sub.id}`)}
                              onEditar={() => abrirSub(categoria, sub.id)}
                              onSituacao={() => { setMenu(null); setConfirmar({ id: sub.id, nome: sub.nome, acao: "situacao", ativa: sub.ativa }); }}
                              onExcluir={() => { setMenu(null); setConfirmar({ id: sub.id, nome: sub.nome, acao: "excluir", ativa: sub.ativa }); }}
                            />
                          </div>
                        ))}
                      </div>
                    );
                  })}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {formulario && (
        <Janela titulo={formulario.paiId ? (formulario.id ? "Editar subcategoria" : "Nova subcategoria") : (formulario.id ? "Editar categoria" : "Nova categoria")} onFechar={() => setFormulario(null)}>
          <form onSubmit={(evento) => { evento.preventDefault(); void salvar(); }}>
            <div className="space-y-4">
              {formulario.paiId && (
                <section>
                  <h3 className="mb-2 text-sm font-semibold text-slate-700">Categoria principal</h3>
                  <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
                    <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-white" style={{ background: formulario.cor }}><IconeCategoria id={formulario.icone} /></span>
                    <div>
                      <p className="font-semibold">{formulario.paiNome}</p>
                      <p className="text-xs text-slate-500">{formulario.tipo === "receita" ? "Receita" : "Despesa"} · a subcategoria permanece neste tipo e nesta cor</p>
                    </div>
                  </div>
                </section>
              )}
              <section>
                <h3 className="mb-2 text-sm font-semibold text-slate-700">Identificação</h3>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="block text-sm">Nome
                    <input value={formulario.nome} onChange={(evento) => setFormulario({ ...formulario, nome: evento.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" maxLength={80} required />
                    {erros.nome && <span className="text-xs text-rose-600">{erros.nome}</span>}
                  </label>
                  {!formulario.paiId && (
                    <label className="block text-sm">Tipo
                      <select value={formulario.tipo} disabled={!formulario.podeMudarTipo} onChange={(evento) => setFormulario({ ...formulario, tipo: evento.target.value as TipoCategoria })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 disabled:bg-slate-100">
                        <option value="despesa">Despesa</option>
                        <option value="receita">Receita</option>
                      </select>
                    </label>
                  )}
                </div>
                <p className="mt-2 text-xs text-slate-500">{formulario.paiId ? "O tipo e a cor acompanham a categoria principal." : "A categoria não movimenta dinheiro. As subcategorias usam este mesmo tipo e esta mesma cor."}</p>
                {!formulario.podeMudarTipo && !formulario.paiId && <p className="mt-1 text-xs text-amber-800">O tipo permanece porque já existe lançamento nesta categoria ou em uma subcategoria.</p>}
              </section>
              {!formulario.paiId && (
                <section>
                  <h3 className="mb-2 text-sm font-semibold text-slate-700">Cor</h3>
                  <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Cor">
                    {CORES_CATEGORIA.map(([cor, nome]) => {
                      const selecionada = formulario.cor === cor;
                      return (
                        <button key={cor} type="button" role="radio" aria-checked={selecionada} onClick={() => setFormulario({ ...formulario, cor })} className={`flex items-center gap-2 rounded-full border px-1 py-1 pr-3 text-xs font-semibold ${selecionada ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 text-slate-600"}`}>
                          <span className="inline-flex h-7 w-7 items-center justify-center rounded-full ring-2 ring-white" style={{ background: cor }}>{selecionada && <Check className="h-4 w-4 text-white" />}</span>
                          {nome}
                        </button>
                      );
                    })}
                  </div>
                  <p className="mt-2 text-xs text-slate-500">Cor selecionada: {CORES_CATEGORIA.find(([cor]) => cor === formulario.cor)?.[1] || formulario.cor}</p>
                </section>
              )}
              <section>
                <h3 className="mb-2 text-sm font-semibold text-slate-700">Ícone</h3>
                <input value={buscaIcone} onChange={(evento) => setBuscaIcone(evento.target.value)} placeholder="Buscar ícone..." aria-label="Buscar ícone" className="mb-2 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
                <div className="max-h-36 overflow-y-auto rounded-xl border border-slate-200 p-2">
                  <div className="grid grid-cols-4 gap-1 sm:grid-cols-6">
                    {ICONES_CATEGORIA.filter(([, rotulo]) => rotulo.toLocaleLowerCase("pt-BR").includes(buscaIcone.trim().toLocaleLowerCase("pt-BR"))).map(([id, rotulo]) => (
                      <button key={id} type="button" aria-label={rotulo} aria-pressed={formulario.icone === id} title={rotulo} onClick={() => setFormulario({ ...formulario, icone: id })} className={`flex flex-col items-center gap-1 rounded-lg border px-1 py-2 text-[10px] ${formulario.icone === id ? "border-emerald-600 bg-emerald-50 font-semibold" : "border-transparent hover:bg-slate-50"}`}>
                        <IconeCategoria id={id} />
                        <span className="max-w-full truncate">{rotulo}</span>
                      </button>
                    ))}
                  </div>
                </div>
                <p className="mt-2 text-xs text-slate-500">Ícone selecionado: {ICONES_CATEGORIA.find(([id]) => id === formulario.icone)?.[1] || "Documento"}</p>
              </section>
              <label className="block text-sm">Descrição <span className="text-slate-400">(opcional)</span>
                <textarea value={formulario.descricao} onChange={(evento) => setFormulario({ ...formulario, descricao: evento.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" rows={2} maxLength={500} />
              </label>
              <fieldset className="flex gap-4 text-sm">
                <legend className="mb-1 font-medium">Situação</legend>
                <label className="inline-flex items-center gap-2"><input type="radio" checked={formulario.ativa} onChange={() => setFormulario({ ...formulario, ativa: true })} /> Ativa</label>
                <label className="inline-flex items-center gap-2"><input type="radio" checked={!formulario.ativa} onChange={() => setFormulario({ ...formulario, ativa: false })} /> Inativa</label>
              </fieldset>
              {erros.detail && <p className="text-sm text-rose-600">{erros.detail}</p>}
            </div>
            <footer className="mt-4 flex flex-col-reverse gap-2 border-t border-slate-200 pt-3 sm:flex-row sm:justify-end">
              <button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setFormulario(null)}>Cancelar</button>
              <button type="submit" disabled={salvando} className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60">{salvando ? "Salvando..." : formulario.paiId ? "Salvar subcategoria" : "Salvar categoria"}</button>
            </footer>
          </form>
        </Janela>
      )}

      {importacao && (
        <Janela titulo="Importar categorias sugeridas" larga onFechar={() => setImportacao(null)}>
          {importacao.resumo ? (
            <div className="space-y-3 text-sm">
              <p className="text-slate-600">Nada é gravado até esta confirmação. Categorias já cadastradas não mudam de nome, cor, ícone ou situação.</p>
              <p><b>{importacao.resumo.categorias_novas.length}</b> categorias novas e <b>{importacao.resumo.subcategorias_novas.length}</b> subcategorias novas.</p>
              <ul className="max-h-64 space-y-1 overflow-y-auto">
                {importacao.resumo.categorias_novas.map((nome) => <li key={nome}>Nova categoria: {nome}</li>)}
                {importacao.resumo.subcategorias_novas.map((item) => <li key={`${item.categoria}-${item.nome}`}>Nova subcategoria: {item.categoria} · {item.nome}</li>)}
              </ul>
              {importacao.resumo.preservadas.length > 0 && <p className="text-xs text-slate-500">{importacao.resumo.preservadas.length} registros já existentes permanecem como estão.</p>}
              <footer className="flex flex-col-reverse gap-2 border-t border-slate-200 pt-3 sm:flex-row sm:justify-end">
                <button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setImportacao({ ...importacao, resumo: null })}>Voltar</button>
                <button type="button" disabled={salvando || importacao.resumo.total_novos === 0} className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void confirmarImportacao()}>Confirmar importação</button>
              </footer>
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-sm text-slate-600">{fraseCategorias(perfil)} Você escolhe o que entra. A personalização já feita permanece. Transferências, aplicações e resgates do principal não fazem parte das sugestões.</p>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm font-semibold text-emerald-700">
                <button type="button" onClick={() => setImportacao({ ...importacao, selecao: selecaoInicial(importacao.itens) })}>Selecionar todas as sugestões novas</button>
                <button type="button" onClick={() => setImportacao({ ...importacao, selecao: {} })}>Desmarcar todas</button>
                <button type="button" onClick={() => setImportacao({ ...importacao, abertas: importacao.itens.map((item) => item.chave) })}>Expandir todas</button>
                <button type="button" onClick={() => setImportacao({ ...importacao, abertas: [] })}>Recolher todas</button>
              </div>
              <div className="max-h-[50vh] overflow-y-auto">
                {importacao.itens.map((item) => {
                  const aberta = importacao.abertas.includes(item.chave);
                  const marcada = item.chave in importacao.selecao;
                  return (
                    <div key={item.chave} className="border-t border-slate-100 py-2">
                      <div className="flex items-center gap-2">
                        <input type="checkbox" aria-label={item.nome} checked={item.existente || marcada} disabled={item.existente} onChange={() => alternarCategoria(item)} />
                        <button type="button" className="rounded p-1" aria-expanded={aberta} onClick={() => setImportacao({ ...importacao, abertas: aberta ? importacao.abertas.filter((chave) => chave !== item.chave) : [...importacao.abertas, item.chave] })}><ChevronDown className={`h-4 w-4 ${aberta ? "rotate-180" : ""}`} /></button>
                        <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-white" style={{ background: item.cor }}><IconeCategoria id={item.icone} /></span>
                        <div className="min-w-0">
                          <p className="font-semibold">{item.nome}</p>
                          <p className="text-xs text-slate-500">{item.tipo === "receita" ? "Receita" : "Despesa"}{item.existente ? " · Já cadastrada. A personalização permanece." : ""}</p>
                        </div>
                      </div>
                      {aberta && item.subcategorias.map((sub) => (
                        <label key={sub.chave} className="ml-10 mt-1 flex items-center gap-2 text-sm">
                          <input type="checkbox" checked={sub.existente || (importacao.selecao[item.chave] || []).includes(sub.chave)} disabled={sub.existente} onChange={() => alternarSub(item, sub.chave)} />
                          {sub.nome}
                          {sub.existente && <span className="text-xs text-emerald-700">Já cadastrada</span>}
                        </label>
                      ))}
                    </div>
                  );
                })}
              </div>
              <footer className="flex flex-col gap-2 border-t border-slate-200 pt-3 sm:flex-row sm:items-center sm:justify-end">
                <p className="text-sm text-slate-600 sm:mr-auto">{rotuloContagem(contagemSelecao(importacao.itens, importacao.selecao))}</p>
                <button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setImportacao(null)}>Cancelar</button>
                <button type="button" disabled={payloadImportacao(importacao.selecao).length === 0} className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void revisarImportacao()}>Ver resumo</button>
              </footer>
            </div>
          )}
        </Janela>
      )}

      {confirmar && (
        <Janela titulo={confirmar.acao === "excluir" ? "Excluir categoria" : confirmar.ativa ? "Inativar categoria" : "Reativar categoria"} onFechar={() => setConfirmar(null)}>
          <p className="text-sm text-slate-600">
            {confirmar.acao === "excluir"
              ? `${confirmar.nome} será excluída. Isso só é possível sem subcategorias e sem lançamentos.`
              : confirmar.ativa
                ? `${confirmar.nome} deixa de receber lançamentos novos. O histórico e a situação de cada subcategoria permanecem.`
                : `${confirmar.nome} volta a receber lançamentos. Cada subcategoria continua na situação em que estava.`}
          </p>
          <footer className="mt-4 flex justify-end gap-2">
            <button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setConfirmar(null)}>Cancelar</button>
            <button type="button" className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white" onClick={() => void executarConfirmacao()}>Confirmar</button>
          </footer>
        </Janela>
      )}
    </div>
  );
}

type ResumoImportado = {
  categorias_novas: string[];
  subcategorias_novas: { categoria: string; nome: string }[];
  preservadas: { nome: string; motivo: string }[];
  total_novos: number;
};

function Indicador({ titulo, valor, nota, icone, classe }: { titulo: string; valor: number; nota: string; icone: ReactNode; classe: string }) {
  return (
    <article className={`rounded-2xl border p-4 ${classe}`}>
      <div className="flex items-center gap-3">
        <span className="rounded-xl bg-white p-2">{icone}</span>
        <div>
          <p className="text-sm">{titulo}</p>
          <p className="text-2xl font-bold text-slate-950">{valor}</p>
          <p className="text-xs text-slate-500">{nota}</p>
        </div>
      </div>
    </article>
  );
}

function MenuAcoes({
  nome, aberto, ativa, podeExcluir, motivo, sub, onAbrir, onEditar, onSub, onSituacao, onExcluir,
}: {
  nome: string;
  aberto: boolean;
  ativa: boolean;
  podeExcluir: boolean;
  motivo: string;
  sub?: boolean;
  onAbrir: () => void;
  onEditar: () => void;
  onSub?: () => void;
  onSituacao: () => void;
  onExcluir: () => void;
}) {
  return (
    <div className="relative" onClick={(evento) => evento.stopPropagation()}>
      <button type="button" aria-label={`Ações de ${nome}`} aria-expanded={aberto} className="rounded-lg p-1 hover:bg-slate-100" onClick={onAbrir}>
        <MoreVertical className="h-4 w-4" />
      </button>
      {aberto && (
        <div className="absolute right-0 z-20 w-56 rounded-xl border border-slate-200 bg-white py-1 text-sm shadow-xl">
          <button type="button" className="block w-full px-3 py-2 text-left hover:bg-slate-50" onClick={onEditar}>Editar</button>
          {!sub && <button type="button" className="block w-full px-3 py-2 text-left hover:bg-slate-50" onClick={onSub}>Nova subcategoria</button>}
          <button type="button" className="block w-full px-3 py-2 text-left hover:bg-slate-50" onClick={onSituacao}>{ativa ? "Inativar" : "Reativar"}</button>
          <button type="button" className="block w-full px-3 py-2 text-left text-rose-700 hover:bg-rose-50 disabled:text-slate-400" disabled={!podeExcluir} title={motivo} onClick={onExcluir}>Excluir</button>
          {!podeExcluir && motivo && <p className="px-3 pb-2 text-[11px] text-slate-500">{motivo}</p>}
        </div>
      )}
    </div>
  );
}

function rotuloContagem(contagem: { categorias: number; subcategorias: number }) {
  const categorias = contagem.categorias === 1 ? "1 categoria" : `${contagem.categorias} categorias`;
  const subcategorias = contagem.subcategorias === 1 ? "1 subcategoria" : `${contagem.subcategorias} subcategorias`;
  return `${categorias} e ${subcategorias} selecionadas`;
}

function Janela({ titulo, onFechar, children, larga = false }: { titulo: string; onFechar: () => void; children: React.ReactNode; larga?: boolean }) {
  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center bg-slate-900/50 sm:items-center sm:p-4">
      <div role="dialog" aria-modal="true" aria-label={titulo} className={`max-h-[94vh] w-full overflow-y-auto rounded-t-3xl bg-white p-4 shadow-2xl sm:rounded-3xl sm:p-5 ${larga ? "sm:max-w-3xl" : "sm:max-w-xl"}`}>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-bold">{titulo}</h2>
          <button type="button" aria-label="Fechar" className="rounded-full p-2 hover:bg-slate-100" onClick={onFechar}><X className="h-5 w-5" /></button>
        </div>
        {children}
      </div>
    </div>
  );
}
