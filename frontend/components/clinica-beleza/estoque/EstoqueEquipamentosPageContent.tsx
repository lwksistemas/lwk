"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Building2, CalendarClock, Filter, History, Package, Pencil, Eye, RotateCcw, Receipt, MoreVertical, Users } from "lucide-react";
import { createPortal } from "react-dom";
import { ClinicaBelezaPageContent, ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { clinicaBelezaFetch } from "@/lib/clinica-beleza-api";
import { ESTOQUE_INPUT_CLASS } from "@/components/clinica-beleza/estoque/estoque-types";
import { EstoqueIndicadorChip } from "@/components/clinica-beleza/estoque/EstoqueIndicadorChip";
import { calcularPosicaoMenuAcoes, MENU_ACOES_LARGURA } from "@/lib/estoque-menu-posicao";
import { formatCurrency } from "@/lib/financeiro-helpers";

type Propriedade = "proprio" | "alugado" | "comodato" | "emprestado";
type Modo = "lista" | "novo" | "editar" | "ver" | "historico";
type Indicador = "total" | "proprios" | "terceiros" | "devolucoes" | null;

interface Uso {
  id: number;
  consulta_id: number | null;
  inicio: string | null;
  observacao: string;
}

interface Lancamento {
  id: number;
  descricao: string;
  valor: string;
  status: string;
  data_vencimento: string | null;
}

interface Anexo {
  id: number;
  nome: string;
  tipo: string;
  arquivo: string;
}

interface Equipamento {
  id: number;
  produto_id: number | null;
  fornecedor_id: number | null;
  fornecedor_nome: string;
  nome: string;
  propriedade: Propriedade;
  marca: string;
  modelo: string;
  numero_serie: string;
  registro_anvisa: string;
  proprietario_nome: string;
  proprietario_documento: string;
  data_entrada: string | null;
  previsao_devolucao: string | null;
  data_devolucao: string | null;
  valor: string;
  modalidade_locacao: string;
  situacao: string;
  numero_nota: string;
  numero_remessa: string;
  numero_contrato: string;
  chave_nfe: string;
  observacoes: string;
  de_terceiro: boolean;
  anexos: Anexo[];
  usos: Uso[];
  lancamentos: Lancamento[];
}

interface ProdutoEquipamento {
  id: number;
  nome: string;
}

const PROPRIEDADE: Record<Propriedade, string> = {
  proprio: "Próprio",
  alugado: "Alugado",
  comodato: "Comodato",
  emprestado: "Emprestado",
};

const SITUACAO: Record<string, string> = {
  disponivel: "Disponível",
  em_uso: "Em uso",
  manutencao: "Em manutenção",
  indisponivel: "Indisponível",
  baixado: "Baixado",
  a_devolver: "A devolver",
  devolvido: "Devolvido",
};

function situacoesDa(propriedade: Propriedade): [string, string][] {
  const base: [string, string][] = [
    ["disponivel", "Disponível"],
    ["em_uso", "Em uso"],
    ["manutencao", "Em manutenção"],
    ["indisponivel", "Indisponível"],
  ];
  if (propriedade === "proprio") return [...base, ["baixado", "Baixado"]];
  return [...base, ["a_devolver", "A devolver"], ["devolvido", "Devolvido"]];
}

const VAZIO = {
  nome: "",
  propriedade: "proprio" as Propriedade,
  marca: "",
  modelo: "",
  numero_serie: "",
  registro_anvisa: "",
  proprietario_nome: "",
  proprietario_documento: "",
  data_entrada: "",
  previsao_devolucao: "",
  valor: "",
  modalidade_locacao: "",
  situacao: "disponivel",
  fornecedor_id: "" as number | "",
  numero_nota: "",
  numero_remessa: "",
  numero_contrato: "",
  chave_nfe: "",
  observacoes: "",
  produto_id: "" as number | "",
};

const SECTION = "text-sm font-semibold text-[var(--cb-primary,#8B3D52)] mb-3";
const LABEL = "block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1";

function dataBr(valor: string | null | undefined): string {
  if (!valor) return "—";
  const [ano, mes, dia] = valor.slice(0, 10).split("-");
  if (!dia) return valor;
  return `${dia}/${mes}/${ano}`;
}

function devolucaoProxima(item: Equipamento): boolean {
  if (!item.previsao_devolucao || item.situacao === "devolvido" || item.situacao === "baixado") return false;
  const limite = new Date();
  limite.setDate(limite.getDate() + 30);
  const data = new Date(`${item.previsao_devolucao.slice(0, 10)}T00:00:00`);
  return data.getTime() <= limite.getTime();
}

function textoMoeda(valor: string): string {
  const numero = Number(valor || 0);
  if (!Number.isFinite(numero) || numero <= 0) return "—";
  return formatCurrency(numero);
}

export function EstoqueEquipamentosPageContent() {
  const slug = useParams().slug as string;
  const router = useRouter();
  const produtoParam = useSearchParams().get("produto");
  const basePath = useMemo(() => `/loja/${slug}/clinica-beleza/estoque`, [slug]);
  const [lista, setLista] = useState<Equipamento[]>([]);
  const [produtos, setProdutos] = useState<ProdutoEquipamento[]>([]);
  const [modo, setModo] = useState<Modo>("lista");
  const [atual, setAtual] = useState<Equipamento | null>(null);
  const [form, setForm] = useState(VAZIO);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const [busca, setBusca] = useState("");
  const [indicador, setIndicador] = useState<Indicador>("total");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [filtroPropriedade, setFiltroPropriedade] = useState("");
  const [filtroSituacao, setFiltroSituacao] = useState("");
  const [confirma, setConfirma] = useState<null | { tipo: "devolver" | "locacao"; item: Equipamento }>(null);
  const [fornecedores, setFornecedores] = useState<{ id: number; nome: string }[]>([]);
  const [exigeAnvisa, setExigeAnvisa] = useState(false);
  const abriuProduto = useRef(false);
  const terceiro = form.propriedade !== "proprio";
  const leitura = modo === "ver";

  const carregar = useCallback(async () => {
    const res = await clinicaBelezaFetch("/estoque/equipamentos/");
    const data = await res.json();
    if (res.ok && Array.isArray(data)) {
      setLista(data);
      return data as Equipamento[];
    }
    return [] as Equipamento[];
  }, []);

  useEffect(() => {
    void carregar();
    void clinicaBelezaFetch("/estoque/fornecedores/")
      .then((res) => res.json())
      .then((data) => {
        if (!Array.isArray(data)) return;
        setFornecedores(data.map((item) => ({
          id: item.id,
          nome: item.nome_fantasia || item.razao_social || `Fornecedor ${item.id}`,
        })));
      })
      .catch(() => setFornecedores([]));
    void clinicaBelezaFetch("/estoque/?tipo_item=equipamento&all=1")
      .then((res) => res.json())
      .then((data) => {
        const linhas = Array.isArray(data) ? data : data?.results;
        if (Array.isArray(linhas)) setProdutos(linhas.map((item) => ({ id: item.id, nome: item.nome })));
      })
      .catch(() => setProdutos([]));
  }, [carregar]);

  useEffect(() => {
    if (!produtoParam || abriuProduto.current) return;
    let ativo = true;
    void carregar().then((linhas) => {
      if (!ativo || abriuProduto.current) return;
      abriuProduto.current = true;
      const id = Number(produtoParam);
      const existente = linhas.find((item) => item.produto_id === id);
      if (existente) {
        setAtual(existente);
        setForm({
          ...VAZIO,
          nome: existente.nome,
          propriedade: existente.propriedade,
          marca: existente.marca,
          modelo: existente.modelo,
          numero_serie: existente.numero_serie,
          registro_anvisa: existente.registro_anvisa || "",
          proprietario_nome: existente.proprietario_nome,
          proprietario_documento: existente.proprietario_documento,
          data_entrada: existente.data_entrada || "",
          previsao_devolucao: existente.previsao_devolucao || "",
          valor: existente.valor && Number(existente.valor) > 0 ? existente.valor : "",
          modalidade_locacao: existente.modalidade_locacao,
          situacao: existente.situacao,
          numero_nota: existente.numero_nota,
          numero_remessa: existente.numero_remessa || "",
          numero_contrato: existente.numero_contrato || "",
          chave_nfe: existente.chave_nfe,
          observacoes: existente.observacoes,
          produto_id: existente.produto_id || "",
          fornecedor_id: existente.fornecedor_id || "",
        });
        setExigeAnvisa(Boolean(existente.registro_anvisa));
        setModo("editar");
        return;
      }
      const produto = produtos.find((item) => item.id === id);
      setAtual(null);
      setForm({ ...VAZIO, produto_id: id, nome: produto?.nome || "" });
      setExigeAnvisa(false);
      setModo("novo");
    });
    return () => {
      ativo = false;
    };
  }, [carregar, produtoParam, produtos]);

  useEffect(() => {
    if (modo !== "novo" || !produtoParam || form.nome) return;
    const produto = produtos.find((item) => item.id === Number(produtoParam));
    if (!produto) return;
    setForm((atualForm) => ({ ...atualForm, nome: atualForm.nome || produto.nome }));
  }, [form.nome, modo, produtoParam, produtos]);

  const resumo = useMemo(() => ({
    total: lista.length,
    proprios: lista.filter((item) => item.propriedade === "proprio").length,
    terceiros: lista.filter((item) => item.de_terceiro).length,
    devolucoes: lista.filter(devolucaoProxima).length,
  }), [lista]);

  const visiveis = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return lista.filter((item) => {
      if (indicador === "proprios" && item.propriedade !== "proprio") return false;
      if (indicador === "terceiros" && !item.de_terceiro) return false;
      if (indicador === "devolucoes" && !devolucaoProxima(item)) return false;
      if (filtroPropriedade && item.propriedade !== filtroPropriedade) return false;
      if (filtroSituacao && item.situacao !== filtroSituacao) return false;
      if (!termo) return true;
      return [item.nome, item.numero_serie, item.proprietario_nome, item.registro_anvisa]
        .some((campo) => (campo || "").toLowerCase().includes(termo));
    });
  }, [busca, filtroPropriedade, filtroSituacao, indicador, lista]);

  const preencher = (item: Equipamento) => {
    setAtual(item);
    setForm({
      nome: item.nome,
      propriedade: item.propriedade,
      marca: item.marca,
      modelo: item.modelo,
      numero_serie: item.numero_serie,
      registro_anvisa: item.registro_anvisa || "",
      fornecedor_id: item.fornecedor_id || "",
      proprietario_nome: item.proprietario_nome,
      proprietario_documento: item.proprietario_documento,
      data_entrada: item.data_entrada || "",
      previsao_devolucao: item.previsao_devolucao || "",
      valor: item.valor && Number(item.valor) > 0 ? item.valor : "",
      modalidade_locacao: item.modalidade_locacao,
      situacao: item.situacao,
      numero_nota: item.numero_nota,
      numero_remessa: item.numero_remessa || "",
      numero_contrato: item.numero_contrato || "",
      chave_nfe: item.chave_nfe,
      observacoes: item.observacoes,
      produto_id: item.produto_id || "",
    });
    setExigeAnvisa(Boolean(item.registro_anvisa));
  };

  const abrirNovo = () => {
    setModo("novo");
    setAtual(null);
    setForm(VAZIO);
    setExigeAnvisa(false);
    setErro("");
    setAviso("");
  };

  const salvar = async () => {
    setErro("");
    const res = await clinicaBelezaFetch(atual && modo === "editar" ? `/estoque/equipamentos/${atual.id}/` : "/estoque/equipamentos/", {
      method: atual && modo === "editar" ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...form,
        produto_id: form.produto_id || null,
        fornecedor_id: form.propriedade === "proprio" ? form.fornecedor_id || null : null,
        registro_anvisa: exigeAnvisa ? form.registro_anvisa : "",
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível salvar.");
      return;
    }
    setAviso("Equipamento salvo. O estoque de consumo não foi alterado.");
    setModo("lista");
    await carregar();
  };

  const executarConfirma = async () => {
    if (!confirma) return;
    setErro("");
    if (confirma.tipo === "devolver") {
      const res = await clinicaBelezaFetch(`/estoque/equipamentos/${confirma.item.id}/devolver/`, { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        setErro(data.error || "Não foi possível registrar a devolução.");
        return;
      }
      setAviso("Devolução registrada, sem baixa de estoque.");
    } else {
      const competencia = new Date().toISOString().slice(0, 7);
      const res = await clinicaBelezaFetch(`/estoque/equipamentos/${confirma.item.id}/locacao/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ competencia, vencimento: new Date().toISOString().slice(0, 10) }),
      });
      const data = await res.json();
      if (!res.ok) {
        setErro(data.error || "Não foi possível lançar a locação.");
        return;
      }
      setAviso(data.ja_existia ? "Essa locação já estava nas contas a pagar." : "Locação lançada nas contas a pagar.");
    }
    setConfirma(null);
    await carregar();
  };

  const anexar = async (arquivo: File, tipo: "fiscal" | "contrato") => {
    if (!atual) return;
    const body = new FormData();
    body.append("arquivo", arquivo);
    body.append("tipo", tipo);
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${atual.id}/anexos/`, { method: "POST", body });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível anexar.");
      return;
    }
    setAviso(tipo === "fiscal" ? "Documento fiscal anexado." : "Contrato anexado.");
    const linhas = await carregar();
    const renovado = linhas.find((linha) => linha.id === atual.id);
    if (renovado) setAtual(renovado);
  };

  const vazio = indicador === "devolucoes"
    ? "Nenhuma devolução prevista nos próximos 30 dias."
    : indicador === "proprios"
      ? "Nenhum equipamento próprio."
      : indicador === "terceiros"
        ? "Nenhum equipamento de terceiro."
        : busca || filtroPropriedade || filtroSituacao
          ? "Nenhum equipamento encontrado com essa pesquisa."
          : "Nenhum equipamento cadastrado.";

  const titulo = modo === "novo" ? "Novo equipamento" : modo === "editar" ? "Editar equipamento" : modo === "ver" ? "Equipamento" : modo === "historico" ? "Histórico do equipamento" : "Equipamentos";

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title={titulo}
        subtitle={modo === "lista" ? "Próprios e de terceiros" : "Ficha do equipamento"}
        icon={Package}
        onBack={() => {
          if (modo !== "lista") {
            setModo("lista");
            setErro("");
            return;
          }
          router.push(basePath);
        }}
        newLabel="Novo equipamento"
        onNew={modo === "lista" ? abrirNovo : undefined}
      />
      <ClinicaBelezaPageContent className={modo === "novo" || modo === "editar" || modo === "ver" ? "flex flex-col flex-1 min-h-0 !p-0" : undefined}>
        {modo === "lista" || modo === "historico" ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-stretch gap-2">
              <EstoqueIndicadorChip
                label="Total de equipamentos"
                value={resumo.total}
                icon={<Package size={15} />}
                ativo={indicador === "total"}
                onClick={() => setIndicador((atualIndicador) => (atualIndicador === "total" ? null : "total"))}
              />
              <EstoqueIndicadorChip
                label="Próprios"
                value={resumo.proprios}
                icon={<Building2 size={15} />}
                ativo={indicador === "proprios"}
                onClick={() => setIndicador((atualIndicador) => (atualIndicador === "proprios" ? null : "proprios"))}
              />
              <EstoqueIndicadorChip
                label="De terceiros"
                value={resumo.terceiros}
                icon={<Users size={15} />}
                ativo={indicador === "terceiros"}
                onClick={() => setIndicador((atualIndicador) => (atualIndicador === "terceiros" ? null : "terceiros"))}
              />
              <EstoqueIndicadorChip
                label="Devoluções próximas"
                value={resumo.devolucoes}
                icon={<CalendarClock size={15} />}
                toneClassName="text-amber-700 bg-amber-50 dark:text-amber-300 dark:bg-amber-950/40"
                ativo={indicador === "devolucoes"}
                onClick={() => setIndicador((atualIndicador) => (atualIndicador === "devolucoes" ? null : "devolucoes"))}
              />
            </div>
            <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2.5 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <input
                  value={busca}
                  onChange={(e) => setBusca(e.target.value)}
                  className={`${ESTOQUE_INPUT_CLASS} flex-1 min-w-[12rem]`}
                  placeholder="Pesquisar por nome, série, Anvisa ou proprietário"
                />
                <button
                  type="button"
                  onClick={() => setFiltrosAbertos((aberto) => !aberto)}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border text-sm"
                >
                  <Filter size={15} />
                  Filtros
                </button>
                {(filtroPropriedade || filtroSituacao || busca || (indicador && indicador !== "total")) ? (
                  <button
                    type="button"
                    className="text-sm text-gray-600 dark:text-gray-300 underline"
                    onClick={() => {
                      setBusca("");
                      setFiltroPropriedade("");
                      setFiltroSituacao("");
                      setIndicador("total");
                      setFiltrosAbertos(false);
                    }}
                  >
                    Limpar filtros
                  </button>
                ) : null}
              </div>
              {filtrosAbertos ? (
                <div className="flex flex-wrap gap-2">
                  <select className={ESTOQUE_INPUT_CLASS} value={filtroPropriedade} onChange={(e) => setFiltroPropriedade(e.target.value)}>
                    <option value="">Todas as propriedades</option>
                    {Object.entries(PROPRIEDADE).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                  </select>
                  <select className={ESTOQUE_INPUT_CLASS} value={filtroSituacao} onChange={(e) => setFiltroSituacao(e.target.value)}>
                    <option value="">Todas as situações</option>
                    {Object.entries(SITUACAO).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                  </select>
                </div>
              ) : null}
            </div>
            {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
            {aviso ? <p className="text-sm text-gray-600 dark:text-gray-300">{aviso}</p> : null}
            {confirma ? (
              <div className="rounded-lg border border-gray-200 dark:border-neutral-700 px-3 py-2 text-sm flex flex-wrap items-center gap-2">
                <span>
                  {confirma.tipo === "devolver"
                    ? `Registrar a devolução de ${confirma.item.nome}? O estoque não será baixado.`
                    : `Lançar a locação de ${confirma.item.nome} em contas a pagar? Se já existir, não duplica.`}
                </span>
                <button type="button" className="px-3 py-1 rounded-lg text-white text-sm" style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }} onClick={() => void executarConfirma()}>Confirmar</button>
                <button type="button" className="px-3 py-1 rounded-lg border text-sm" onClick={() => setConfirma(null)}>Cancelar</button>
              </div>
            ) : null}
            <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 overflow-hidden">
              <table className="w-full text-sm">
                <thead className="text-left text-[11px] uppercase tracking-wide text-gray-500 bg-gray-50 dark:bg-neutral-800/80">
                  <tr>
                    <th className="px-3 py-2 font-medium">Equipamento</th>
                    <th className="px-3 py-2 font-medium">Propriedade</th>
                    <th className="px-3 py-2 font-medium">Situação</th>
                    <th className="px-3 py-2 font-medium">Série</th>
                    <th className="px-3 py-2 font-medium">Previsão</th>
                    <th className="px-2 py-2 w-12" />
                  </tr>
                </thead>
                <tbody>
                  {visiveis.length === 0 ? (
                    <tr><td colSpan={6} className="px-3 py-8 text-center text-gray-500">{vazio}</td></tr>
                  ) : visiveis.map((item) => (
                    <tr key={item.id} className="border-t border-gray-100 dark:border-neutral-800">
                      <td className="px-3 py-2 min-w-0">
                        <span className="block font-medium text-gray-900 dark:text-gray-100 truncate" title={item.nome}>{item.nome}</span>
                        <span className="block text-xs text-gray-500 truncate">{item.fornecedor_nome || item.proprietario_nome || "Sem proprietário informado"}</span>
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap">{PROPRIEDADE[item.propriedade]}</td>
                      <td className="px-3 py-2 whitespace-nowrap">{SITUACAO[item.situacao] || item.situacao}</td>
                      <td className="px-3 py-2 whitespace-nowrap">{item.numero_serie || "—"}</td>
                      <td className="px-3 py-2 whitespace-nowrap">{dataBr(item.previsao_devolucao)}</td>
                      <td className="px-2 py-2 text-right">
                        <MenuEquipamento
                          item={item}
                          onVisualizar={() => { preencher(item); setModo("ver"); }}
                          onEditar={() => { preencher(item); setModo("editar"); setErro(""); }}
                          onHistorico={() => { setAtual(item); setModo("historico"); }}
                          onDevolver={() => setConfirma({ tipo: "devolver", item })}
                          onLocacao={() => setConfirma({ tipo: "locacao", item })}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {modo === "historico" && atual ? <PainelHistorico item={lista.find((linha) => linha.id === atual.id) || atual} /> : null}
          </div>
        ) : (
          <form
            className="flex flex-col flex-1 min-h-0"
            onSubmit={(e) => {
              e.preventDefault();
              if (!leitura) void salvar();
            }}
          >
            <div className="flex-1 min-h-0 overflow-y-auto p-4 md:p-6 space-y-4">
              {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
                  <p className={SECTION}>Identificação</p>
                  <label className={LABEL}>Nome *
                    <input required disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.nome} onChange={(e) => setForm({ ...form, nome: e.target.value })} />
                  </label>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <label className={LABEL}>Marca
                      <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.marca} onChange={(e) => setForm({ ...form, marca: e.target.value })} />
                    </label>
                    <label className={LABEL}>Modelo
                      <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.modelo} onChange={(e) => setForm({ ...form, modelo: e.target.value })} />
                    </label>
                  </div>
                  <label className={LABEL}>Número de série
                    <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.numero_serie} onChange={(e) => setForm({ ...form, numero_serie: e.target.value })} />
                  </label>
                  <label className="inline-flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
                    <input
                      type="checkbox"
                      disabled={leitura}
                      checked={exigeAnvisa}
                      onChange={(e) => {
                        setExigeAnvisa(e.target.checked);
                        if (!e.target.checked) setForm({ ...form, registro_anvisa: "" });
                      }}
                    />
                    Este equipamento exige registro Anvisa
                  </label>
                  {exigeAnvisa ? (
                    <label className={LABEL}>Registro Anvisa
                      <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.registro_anvisa} onChange={(e) => setForm({ ...form, registro_anvisa: e.target.value })} />
                    </label>
                  ) : null}
                </ClinicaBelezaPanel>
                <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
                  <p className={SECTION}>Propriedade e situação</p>
                  <label className={LABEL}>Propriedade
                    <select
                      disabled={leitura}
                      className={ESTOQUE_INPUT_CLASS}
                      value={form.propriedade}
                      onChange={(e) => {
                        const propriedade = e.target.value as Propriedade;
                        const permitidas = situacoesDa(propriedade).map(([valor]) => valor);
                        setForm({
                          ...form,
                          propriedade,
                          situacao: permitidas.includes(form.situacao) ? form.situacao : "disponivel",
                        });
                      }}
                    >
                      {Object.entries(PROPRIEDADE).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo === "Próprio" ? "Próprio da clínica" : rotulo}</option>)}
                    </select>
                  </label>
                  <label className={LABEL}>Situação
                    <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.situacao} onChange={(e) => setForm({ ...form, situacao: e.target.value })}>
                      {situacoesDa(form.propriedade).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                      {situacoesDa(form.propriedade).some(([valor]) => valor === form.situacao) ? null : (
                        <option value={form.situacao}>{SITUACAO[form.situacao] || form.situacao}</option>
                      )}
                    </select>
                  </label>
                  <label className={LABEL}>Produto do estoque classificado como equipamento
                    <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.produto_id} onChange={(e) => setForm({ ...form, produto_id: e.target.value ? Number(e.target.value) : "" })}>
                      <option value="">Sem vínculo</option>
                      {produtos.map((produto) => <option key={produto.id} value={produto.id}>{produto.nome}</option>)}
                    </select>
                  </label>
                  <p className="text-xs text-gray-500">Ao salvar, a ficha fica disponível nos procedimentos. Se nenhum produto for escolhido, o sistema cria o vínculo com quantidade e custo zerados, para o valor não entrar de novo no estoque de consumo.</p>
                </ClinicaBelezaPanel>
                <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
                  <p className={SECTION}>Dados de aquisição ou entrada e devolução</p>
                  {form.propriedade === "proprio" ? (
                    <>
                      <label className={LABEL}>Fornecedor
                        <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.fornecedor_id} onChange={(e) => setForm({ ...form, fornecedor_id: e.target.value ? Number(e.target.value) : "" })}>
                          <option value="">Escolha o fornecedor</option>
                          {fornecedores.map((fornecedor) => <option key={fornecedor.id} value={fornecedor.id}>{fornecedor.nome}</option>)}
                        </select>
                      </label>
                      <label className={LABEL}>Data de aquisição
                        <input type="date" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.data_entrada} onChange={(e) => setForm({ ...form, data_entrada: e.target.value })} />
                      </label>
                      <label className={LABEL}>Valor de aquisição
                        <input inputMode="decimal" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.valor} onChange={(e) => setForm({ ...form, valor: e.target.value })} />
                      </label>
                    </>
                  ) : (
                    <>
                      <label className={LABEL}>Proprietário
                        <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.proprietario_nome} onChange={(e) => setForm({ ...form, proprietario_nome: e.target.value })} />
                      </label>
                      <label className={LABEL}>CPF ou CNPJ do proprietário
                        <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.proprietario_documento} onChange={(e) => setForm({ ...form, proprietario_documento: e.target.value })} />
                      </label>
                      <label className={LABEL}>Data de entrada
                        <input type="date" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.data_entrada} onChange={(e) => setForm({ ...form, data_entrada: e.target.value })} />
                      </label>
                      <label className={LABEL}>Previsão de devolução
                        <input type="date" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.previsao_devolucao} onChange={(e) => setForm({ ...form, previsao_devolucao: e.target.value })} />
                      </label>
                      {form.propriedade === "alugado" ? (
                        <>
                          <label className={LABEL}>Valor da locação
                            <input inputMode="decimal" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.valor} onChange={(e) => setForm({ ...form, valor: e.target.value })} />
                          </label>
                          <label className={LABEL}>Modalidade da locação
                            <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.modalidade_locacao} onChange={(e) => setForm({ ...form, modalidade_locacao: e.target.value })}>
                              <option value="">Escolha</option>
                              <option value="mensal">Mensal</option>
                              <option value="periodo">Por período</option>
                              <option value="por_uso">Por uso</option>
                            </select>
                          </label>
                        </>
                      ) : null}
                      <p className="text-xs text-gray-500">Devolvido em {dataBr(atual?.data_devolucao)}. A devolução não baixa o estoque de consumo.</p>
                    </>
                  )}
                </ClinicaBelezaPanel>
                <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
                  <p className={SECTION}>Documentação</p>
                  <label className={LABEL}>Número da nota fiscal
                    <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.numero_nota} onChange={(e) => setForm({ ...form, numero_nota: e.target.value })} />
                  </label>
                  <label className={LABEL}>Chave da NF-e
                    <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.chave_nfe} onChange={(e) => setForm({ ...form, chave_nfe: e.target.value })} />
                  </label>
                  {terceiro ? (
                    <>
                      <label className={LABEL}>Documento de remessa
                        <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.numero_remessa} onChange={(e) => setForm({ ...form, numero_remessa: e.target.value })} />
                      </label>
                      <label className={LABEL}>Número do contrato
                        <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.numero_contrato} onChange={(e) => setForm({ ...form, numero_contrato: e.target.value })} />
                      </label>
                    </>
                  ) : null}
                  <label className={LABEL}>Observações
                    <textarea disabled={leitura} rows={3} className={ESTOQUE_INPUT_CLASS} value={form.observacoes} onChange={(e) => setForm({ ...form, observacoes: e.target.value })} />
                  </label>
                  {atual ? (
                    <div className="space-y-2 text-sm">
                      <p className="font-medium text-gray-800 dark:text-gray-100">Anexos</p>
                      {atual.anexos?.length ? (
                        <ul className="space-y-1">
                          {atual.anexos.map((anexo) => (
                            <li key={anexo.id}>
                              <a className="underline" href={anexo.arquivo} target="_blank" rel="noreferrer">{anexo.nome}</a>
                              <span className="text-gray-500"> · {anexo.tipo === "fiscal" ? "documento fiscal" : anexo.tipo === "contrato" ? "contrato" : anexo.tipo}</span>
                            </li>
                          ))}
                        </ul>
                      ) : <p className="text-xs text-gray-500">Nenhum anexo ainda.</p>}
                      {!leitura ? (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          <label className="text-xs text-gray-600 dark:text-gray-300">Documento fiscal
                            <input className="block mt-1 text-sm" type="file" onChange={(e) => e.target.files?.[0] && void anexar(e.target.files[0], "fiscal")} />
                          </label>
                          <label className="text-xs text-gray-600 dark:text-gray-300">Contrato
                            <input className="block mt-1 text-sm" type="file" onChange={(e) => e.target.files?.[0] && void anexar(e.target.files[0], "contrato")} />
                          </label>
                        </div>
                      ) : null}
                    </div>
                  ) : <p className="text-xs text-gray-500">Salve o equipamento para anexar a nota e o contrato.</p>}
                </ClinicaBelezaPanel>
              </div>
            </div>
            <div className="shrink-0 border-t border-gray-200 dark:border-neutral-700 px-4 md:px-6 py-3 flex justify-end gap-3 bg-white dark:bg-neutral-900">
              <button type="button" className="px-4 py-2 text-sm rounded-lg border" onClick={() => setModo("lista")}>Cancelar</button>
              {!leitura ? (
                <button type="submit" className="px-5 py-2 text-sm font-medium text-white rounded-lg" style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}>
                  {modo === "editar" ? "Salvar alterações" : "Cadastrar equipamento"}
                </button>
              ) : null}
            </div>
          </form>
        )}
      </ClinicaBelezaPageContent>
    </>
  );
}

function PainelHistorico({ item }: { item: Equipamento }) {
  return (
    <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-4 !bg-white dark:!bg-neutral-900">
      <p className={SECTION}>{item.nome}</p>
      <div>
        <p className="text-sm font-medium">Usos no atendimento</p>
        {item.usos?.length ? (
          <ul className="mt-1 text-sm text-gray-600 dark:text-gray-300 space-y-1">
            {item.usos.map((uso) => (
              <li key={uso.id}>{uso.inicio?.slice(0, 16).replace("T", " ") || "—"} · consulta {uso.consulta_id || "—"} · {uso.observacao}</li>
            ))}
          </ul>
        ) : <p className="text-sm text-gray-500">Nenhum uso registrado. O atendimento não reduz a quantidade.</p>}
      </div>
      <div>
        <p className="text-sm font-medium">Lançamentos financeiros</p>
        {item.lancamentos?.length ? (
          <ul className="mt-1 text-sm text-gray-600 dark:text-gray-300 space-y-1">
            {item.lancamentos.map((lancamento) => (
              <li key={lancamento.id}>{lancamento.descricao} · {textoMoeda(lancamento.valor)} · {lancamento.status} · venc. {dataBr(lancamento.data_vencimento)}</li>
            ))}
          </ul>
        ) : <p className="text-sm text-gray-500">Nenhum lançamento vinculado. A remessa não gera conta a pagar.</p>}
      </div>
    </ClinicaBelezaPanel>
  );
}

function MenuEquipamento({
  item,
  onVisualizar,
  onEditar,
  onHistorico,
  onDevolver,
  onLocacao,
}: {
  item: Equipamento;
  onVisualizar: () => void;
  onEditar: () => void;
  onHistorico: () => void;
  onDevolver: () => void;
  onLocacao: () => void;
}) {
  const [aberto, setAberto] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; flipUp: boolean; maxHeight: number } | null>(null);
  const botao = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);

  const posicionar = () => {
    const el = botao.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    setCoords(calcularPosicaoMenuAcoes(
      { top: rect.top, bottom: rect.bottom, right: rect.right },
      { width: window.innerWidth, height: window.innerHeight },
      menu.current?.scrollHeight || 220,
    ));
  };

  useEffect(() => {
    if (!aberto) return;
    posicionar();
    const id = requestAnimationFrame(() => posicionar());
    const fechar = (evento: MouseEvent) => {
      const alvo = evento.target as Node;
      if (botao.current?.contains(alvo) || menu.current?.contains(alvo)) return;
      setAberto(false);
    };
    document.addEventListener("mousedown", fechar);
    return () => {
      cancelAnimationFrame(id);
      document.removeEventListener("mousedown", fechar);
    };
  }, [aberto]);

  const opcoes = [
    { id: "ver", label: "Visualizar", icon: Eye, run: onVisualizar },
    { id: "editar", label: "Editar", icon: Pencil, run: onEditar },
    { id: "historico", label: "Consultar histórico", icon: History, run: onHistorico },
    { id: "financeiro", label: "Consultar lançamento", icon: Receipt, run: onHistorico },
  ];
  if (item.de_terceiro && item.situacao !== "devolvido" && item.situacao !== "baixado") {
    opcoes.push({ id: "devolver", label: "Registrar devolução", icon: RotateCcw, run: onDevolver });
  }
  if (item.propriedade === "alugado" && item.situacao !== "devolvido") {
    opcoes.push({ id: "locacao", label: "Lançar locação", icon: Receipt, run: onLocacao });
  }

  return (
    <>
      <button
        type="button"
        aria-label={`Ações de ${item.nome}`}
        className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-800"
        ref={botao}
        onClick={() => {
          setAberto((valor) => !valor);
          posicionar();
        }}
      >
        <MoreVertical size={16} />
      </button>
      {aberto && coords ? createPortal(
        <div
          ref={menu}
          className="fixed z-50 rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-lg py-1 overflow-auto"
          style={{
            top: coords.top,
            left: coords.left,
            width: MENU_ACOES_LARGURA,
            maxHeight: coords.maxHeight,
            transform: coords.flipUp ? "translateY(-100%)" : undefined,
          }}
        >
          {opcoes.map((opcao) => (
            <button
              key={opcao.id}
              type="button"
              className="w-full px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-neutral-800 inline-flex items-center gap-2"
              onClick={() => {
                setAberto(false);
                opcao.run();
              }}
            >
              <opcao.icon size={15} />
              {opcao.label}
            </button>
          ))}
        </div>,
        document.body,
      ) : null}
    </>
  );
}
