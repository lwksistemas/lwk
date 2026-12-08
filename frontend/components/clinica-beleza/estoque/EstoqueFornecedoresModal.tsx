"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileStack,
  Loader2,
  Plus,
  Search,
  Truck,
  X,
} from "lucide-react";
import { EntityListTable, type EntityListColumn } from "@/components/clinica-beleza/EntityListTable";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api/client";
import type { FornecedorItem } from "@/lib/clinica-beleza-api/client-ops";
import { consultaCnpj, formatCpfCnpj, resolverCepDadosCnpj } from "@/lib/consulta-cnpj";
import { ESTOQUE_INPUT_CLASS, extractEstoqueApiError } from "./estoque-types";
import { EstoqueCatalogoImportModal } from "./EstoqueCatalogoImportModal";
import {
  EstoqueFornecedorAcoesMenu,
  type FornecedorListAction,
} from "./EstoqueFornecedorAcoesMenu";
import { EstoqueIndicadorChip } from "./EstoqueIndicadorChip";

const EMPTY: Omit<FornecedorItem, "id" | "is_active"> & { is_active: boolean } = {
  cnpj: "",
  razao_social: "",
  nome_fantasia: "",
  inscricao_estadual: "",
  email: "",
  telefone: "",
  cep: "",
  logradouro: "",
  numero: "",
  complemento: "",
  bairro: "",
  municipio: "",
  uf: "",
  is_active: true,
};

const SECTION_TITLE =
  "text-sm font-semibold text-[var(--cb-primary,#8B3D52)] mb-3";
const LABEL = "block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1";
const CARD =
  "rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-3 sm:p-4";

export function EstoqueFornecedoresModal({
  open,
  onClose,
  asPage = false,
  showForm: showFormControlled,
  onShowFormChange,
  onNovoReady,
  retornoEquipamento = false,
  onFornecedorCriado,
  onCancelarRetorno,
}: {
  open: boolean;
  onClose: () => void;
  /** Renderiza o conteúdo sem overlay (página exclusiva). */
  asPage?: boolean;
  showForm?: boolean;
  onShowFormChange?: (open: boolean) => void;
  onNovoReady?: (abrirNovo: () => void) => void;
  retornoEquipamento?: boolean;
  onFornecedorCriado?: (fornecedor: FornecedorItem) => void;
  onCancelarRetorno?: () => void;
}) {
  const [lista, setLista] = useState<FornecedorItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [form, setForm] = useState({ ...EMPTY });
  const [editingId, setEditingId] = useState<number | null>(null);
  const [showFormInternal, setShowFormInternal] = useState(false);
  const [buscandoCnpj, setBuscandoCnpj] = useState(false);
  const [importForn, setImportForn] = useState<FornecedorItem | null>(null);
  const [busca, setBusca] = useState("");
  const [indicador, setIndicador] = useState<"todos" | "catalogo">("todos");

  const showForm = showFormControlled ?? showFormInternal;
  const setShowForm = (v: boolean) => {
    setShowFormInternal(v);
    onShowFormChange?.(v);
  };

  const carregar = useCallback(async (opts?: { abrirFormSeVazio?: boolean }) => {
    setLoading(true);
    try {
      const data = await ClinicaBelezaAPI.estoque.fornecedores.list();
      setLista(data);
      if (opts?.abrirFormSeVazio && data.length === 0) setShowForm(true);
    } catch (err) {
      setError(extractEstoqueApiError(err, "Erro ao carregar fornecedores."));
    } finally {
      setLoading(false);
    }
  }, []);

  const abrirNovo = useCallback(() => {
    setEditingId(null);
    setForm({ ...EMPTY });
    setError("");
    setSuccess("");
    setShowForm(true);
  }, []);

  useEffect(() => {
    onNovoReady?.(abrirNovo);
  }, [abrirNovo, onNovoReady]);

  useEffect(() => {
    if (!open) return;
    setError("");
    setSuccess("");
    setForm({ ...EMPTY });
    setEditingId(null);
    if (retornoEquipamento) setShowForm(true);
    else setShowForm(false);
    void carregar({ abrirFormSeVazio: !asPage && !retornoEquipamento });
  }, [open, carregar, asPage, retornoEquipamento]);

  const set = (k: string, v: string | boolean) => setForm((f) => ({ ...f, [k]: v }));

  const buscarCnpj = async () => {
    const digits = form.cnpj.replace(/\D/g, "");
    if (digits.length === 11) {
      setError("A consulta automática vale para CNPJ. O CPF da pessoa física é preenchido manualmente.");
      return;
    }
    if (digits.length !== 14) {
      setError("Informe um CNPJ com 14 dígitos para consultar, ou um CPF com 11 dígitos.");
      return;
    }
    setBuscandoCnpj(true);
    setError("");
    try {
      const dados = await consultaCnpj(form.cnpj);
      if (!dados) {
        setError("CNPJ não encontrado na consulta.");
        return;
      }
      const cep = await resolverCepDadosCnpj(dados);
      setForm((f) => ({
        ...f,
        cnpj: formatCpfCnpj(digits),
        razao_social: dados.razao_social || f.razao_social,
        nome_fantasia: dados.nome_fantasia || f.nome_fantasia,
        email: dados.email || f.email,
        cep: cep || dados.cep || f.cep,
        logradouro: dados.logradouro || f.logradouro,
        numero: dados.numero || f.numero,
        complemento: dados.complemento || f.complemento,
        bairro: dados.bairro || f.bairro,
        municipio: dados.municipio || f.municipio,
        uf: dados.uf || f.uf,
      }));
    } finally {
      setBuscandoCnpj(false);
    }
  };

  const cancelarForm = () => {
    if (onCancelarRetorno) {
      onCancelarRetorno();
      return;
    }
    setEditingId(null);
    setForm({ ...EMPTY });
    setShowForm(false);
    setError("");
  };

  const salvar = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const salvo = editingId
        ? await ClinicaBelezaAPI.estoque.fornecedores.update(editingId, form)
        : await ClinicaBelezaAPI.estoque.fornecedores.create(form);
      if (!editingId && onFornecedorCriado) {
        onFornecedorCriado(salvo);
        return;
      }
      setForm({ ...EMPTY });
      setEditingId(null);
      setShowForm(false);
      await carregar();
    } catch (err) {
      setError(extractEstoqueApiError(err, "Erro ao salvar fornecedor."));
    } finally {
      setSaving(false);
    }
  };

  const excluir = async (f: FornecedorItem) => {
    const nome = f.nome_fantasia || f.razao_social;
    if (!confirm(`Excluir o fornecedor "${nome}"?`)) return;
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      await ClinicaBelezaAPI.estoque.fornecedores.delete(f.id);
      if (editingId === f.id) {
        setEditingId(null);
        setForm({ ...EMPTY });
        setShowForm(false);
      }
      await carregar();
    } catch (err) {
      setError(extractEstoqueApiError(err, "Não foi possível excluir o fornecedor."));
    } finally {
      setSaving(false);
    }
  };

  const excluirCatalogo = async (f: FornecedorItem) => {
    const nome = f.nome_fantasia || f.razao_social;
    if (
      !confirm(
        `Excluir só o catálogo de "${nome}"? O cadastro do fornecedor permanece. Pedidos já feitos não são alterados.`,
      )
    ) {
      return;
    }
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const result = await ClinicaBelezaAPI.estoque.fornecedores.deleteCatalogo(f.id);
      const n = Number(result?.removidos ?? 0);
      setSuccess(
        n > 0
          ? `Catálogo excluído: ${n} produto(s). O cadastro de "${nome}" e os pedidos foram mantidos.`
          : `O catálogo de "${nome}" já estava vazio. O fornecedor e os pedidos foram mantidos.`,
      );
      await carregar();
    } catch (err) {
      setError(extractEstoqueApiError(err, "Não foi possível excluir o catálogo."));
    } finally {
      setSaving(false);
    }
  };

  const handleAction = (action: FornecedorListAction, f: FornecedorItem) => {
    if (action === "catalogo") {
      setImportForn(f);
      return;
    }
    if (action === "editar") {
      setEditingId(f.id);
      setForm({ ...f });
      setShowForm(true);
      setError("");
      setSuccess("");
      return;
    }
    if (action === "excluir_catalogo") {
      void excluirCatalogo(f);
      return;
    }
    void excluir(f);
  };

  const indicadores = useMemo(() => {
    const comCatalogo = lista.filter((f) => (f.produtos_count ?? 0) > 0).length;
    return { total: lista.length, comCatalogo };
  }, [lista]);

  const filtrados = useMemo(() => {
    const q = busca.trim().toLowerCase();
    return lista.filter((f) => {
      if (indicador === "catalogo" && (f.produtos_count ?? 0) <= 0) return false;
      if (!q) return true;
      return (
        (f.nome_fantasia || "").toLowerCase().includes(q) ||
        (f.razao_social || "").toLowerCase().includes(q) ||
        (f.cnpj || "").includes(q)
      );
    });
  }, [lista, busca, indicador]);

  const columns: EntityListColumn<FornecedorItem>[] = [
    {
      key: "nome",
      header: "Fornecedor",
      className: "min-w-[12rem]",
      render: (f) => (
        <div className="min-w-0">
          <div className="font-medium text-gray-900 dark:text-gray-100">
            {f.nome_fantasia || f.razao_social}
          </div>
          {f.nome_fantasia && f.razao_social ? (
            <div className="text-xs text-gray-500 truncate">{f.razao_social}</div>
          ) : null}
        </div>
      ),
    },
    {
      key: "cnpj",
      header: "CPF/CNPJ",
      className: "whitespace-nowrap",
      render: (f) => f.cnpj || "—",
    },
    {
      key: "contato",
      header: "Contato",
      className: "min-w-0",
      render: (f) => (
        <span className="block truncate" title={f.email || f.telefone || undefined}>
          {f.email || f.telefone || "—"}
        </span>
      ),
    },
    {
      key: "catalogo",
      header: "Catálogo",
      className: "text-right whitespace-nowrap",
      render: (f) => `${f.produtos_count ?? 0} produto${(f.produtos_count ?? 0) === 1 ? "" : "s"}`,
    },
  ];

  if (!open) return null;

  const formUi = (
    <form onSubmit={salvar} className="flex flex-col flex-1 min-h-0">
      <div className="flex-1 min-h-0 overflow-y-auto space-y-3 pb-3">
        <div className={CARD}>
          <h3 className={SECTION_TITLE}>Dados da empresa</h3>
          <div className="grid grid-cols-1 md:grid-cols-12 gap-2.5">
            <div className="md:col-span-4">
              <label className={LABEL}>CPF ou CNPJ *</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.cnpj}
                onChange={(e) => set("cnpj", formatCpfCnpj(e.target.value))}
                placeholder="CPF da pessoa física ou CNPJ da empresa"
                required
              />
            </div>
            <div className="md:col-span-3 md:pt-[1.35rem]">
              <button
                type="button"
                onClick={() => void buscarCnpj()}
                disabled={buscandoCnpj}
                className="w-full px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-neutral-600 whitespace-nowrap"
              >
                {buscandoCnpj ? <Loader2 size={16} className="animate-spin inline" /> : "Buscar CNPJ"}
              </button>
            </div>
            <div className="md:col-span-5">
              <label className={LABEL}>Inscrição estadual</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.inscricao_estadual}
                onChange={(e) => set("inscricao_estadual", e.target.value)}
              />
            </div>
            <div className="md:col-span-6">
              <label className={LABEL}>Razão social *</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.razao_social}
                onChange={(e) => set("razao_social", e.target.value)}
                required
              />
            </div>
            <div className="md:col-span-6">
              <label className={LABEL}>Nome fantasia</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.nome_fantasia}
                onChange={(e) => set("nome_fantasia", e.target.value)}
              />
            </div>
          </div>
        </div>

        <div className={CARD}>
          <h3 className={SECTION_TITLE}>Contato</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            <div>
              <label className={LABEL}>E-mail</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.email}
                onChange={(e) => set("email", e.target.value)}
              />
            </div>
            <div>
              <label className={LABEL}>Telefone/WhatsApp</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.telefone}
                onChange={(e) => set("telefone", e.target.value)}
              />
            </div>
          </div>
        </div>

        <div className={CARD}>
          <h3 className={SECTION_TITLE}>Endereço</h3>
          <div className="grid grid-cols-1 md:grid-cols-12 gap-2.5">
            <div className="md:col-span-2">
              <label className={LABEL}>CEP</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.cep}
                onChange={(e) => set("cep", e.target.value)}
              />
            </div>
            <div className="md:col-span-8">
              <label className={LABEL}>Logradouro</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.logradouro}
                onChange={(e) => set("logradouro", e.target.value)}
              />
            </div>
            <div className="md:col-span-2">
              <label className={LABEL}>Número</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.numero}
                onChange={(e) => set("numero", e.target.value)}
              />
            </div>
            <div className="md:col-span-3">
              <label className={LABEL}>Complemento</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.complemento}
                onChange={(e) => set("complemento", e.target.value)}
              />
            </div>
            <div className="md:col-span-3">
              <label className={LABEL}>Bairro</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.bairro}
                onChange={(e) => set("bairro", e.target.value)}
              />
            </div>
            <div className="md:col-span-4">
              <label className={LABEL}>Município</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.municipio}
                onChange={(e) => set("municipio", e.target.value)}
              />
            </div>
            <div className="md:col-span-2">
              <label className={LABEL}>UF</label>
              <input
                className={ESTOQUE_INPUT_CLASS}
                value={form.uf}
                maxLength={2}
                onChange={(e) => set("uf", e.target.value.toUpperCase())}
              />
            </div>
          </div>
        </div>
      </div>

      <div className="shrink-0 border-t border-gray-200 dark:border-neutral-700 px-0 py-3 flex flex-wrap items-center justify-end gap-3 bg-white dark:bg-neutral-900">
        <button
          type="button"
          onClick={cancelarForm}
          className="px-4 py-2 text-sm rounded-lg border border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-200"
        >
          Cancelar
        </button>
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-1.5 px-5 py-2 text-sm font-medium rounded-lg text-white disabled:opacity-50"
          style={{ background: "var(--cb-primary, #8B3D52)" }}
        >
          {saving ? <Loader2 size={16} className="animate-spin" /> : <Plus size={16} />}
          {editingId ? "Salvar alterações" : "Salvar fornecedor"}
        </button>
      </div>
    </form>
  );

  const listUi = (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <EstoqueIndicadorChip
          label="Fornecedores"
          value={indicadores.total}
          icon={<Truck size={15} />}
          ativo={indicador === "todos"}
          onClick={() => setIndicador("todos")}
        />
        <EstoqueIndicadorChip
          label="Com catálogo"
          value={indicadores.comCatalogo}
          icon={<FileStack size={15} />}
          ativo={indicador === "catalogo"}
          onClick={() => setIndicador("catalogo")}
        />
      </div>

      <div className="relative w-full">
        <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
        <input
          type="search"
          value={busca}
          onChange={(e) => setBusca(e.target.value)}
          placeholder="Pesquisar por nome ou CNPJ…"
          className="w-full pl-9 pr-3 py-2 border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-sm"
        />
      </div>

      {loading ? (
        <div className="flex justify-center py-12">
          <Loader2 className="animate-spin text-gray-400" />
        </div>
      ) : (
        <div className="bg-white dark:bg-neutral-800 rounded-xl border border-gray-200 dark:border-neutral-700 overflow-hidden w-full min-w-0">
          <EntityListTable
            dense
            layoutFixed
            allowOverflowX={false}
            trailingWidth="2.5rem"
            columns={columns.map((c) =>
              c.key === "nome"
                ? { ...c, width: "34%" }
                : c.key === "cnpj"
                  ? { ...c, width: "18%" }
                  : c.key === "contato"
                    ? { ...c, width: "30%", className: "min-w-0" }
                    : { ...c, width: "14%" },
            )}
            rows={filtrados}
            rowKey={(f) => f.id}
            emptyMessage={
              <div className="py-10 text-center text-sm text-gray-500">
                {busca.trim() || indicador === "catalogo"
                  ? "Nenhum fornecedor encontrado para o filtro."
                  : "Nenhum fornecedor cadastrado."}
              </div>
            }
            trailingCell={(f) => (
              <EstoqueFornecedorAcoesMenu
                fornecedor={f}
                disabled={saving}
                onAction={handleAction}
              />
            )}
          />
        </div>
      )}

      {!asPage && !showForm ? (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={abrirNovo}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg text-white"
            style={{ background: "var(--cb-primary, #8B3D52)" }}
          >
            <Plus size={16} /> Novo fornecedor
          </button>
        </div>
      ) : null}
    </div>
  );

  const body = (
    <div
      className={`flex-1 min-h-0 ${showForm ? "flex flex-col" : "overflow-y-auto space-y-4"} ${
        asPage ? "px-0 py-0" : "px-6 py-4"
      }`}
    >
      {error && (
        <div className="p-3 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-600 text-sm flex gap-2 mb-3">
          <AlertCircle size={16} className="shrink-0 mt-0.5" />
          {error}
        </div>
      )}
      {success && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 text-emerald-800 dark:text-emerald-200 text-sm flex gap-2 mb-3">
          <CheckCircle2 size={16} className="shrink-0 mt-0.5" />
          {success}
        </div>
      )}
      {showForm ? formUi : listUi}
    </div>
  );

  const catalogModal = (
    <EstoqueCatalogoImportModal
      fornecedor={importForn}
      onClose={() => {
        setImportForn(null);
        void carregar();
      }}
    />
  );

  if (asPage) {
    return (
      <>
        {body}
        {catalogModal}
      </>
    );
  }

  return (
    <>
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
        <div className="bg-white dark:bg-neutral-900 rounded-xl shadow-xl w-full max-w-3xl max-h-[90vh] flex flex-col">
          <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-neutral-700">
            <div>
              <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
                {showForm ? (editingId ? "Editar fornecedor" : "Novo fornecedor") : "Fornecedores"}
              </h2>
              <p className="text-xs text-gray-500 mt-0.5">
                Cadastro com CNPJ. O catálogo não altera o estoque.
              </p>
            </div>
            <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-800">
              <X size={20} className="text-gray-500" />
            </button>
          </div>
          {body}
        </div>
      </div>
      {catalogModal}
    </>
  );
}
