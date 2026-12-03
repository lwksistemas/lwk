"use client";

import { Filter, Search, X } from "lucide-react";
import type { EstoqueCategoria } from "@/components/clinica-beleza/estoque/estoque-types";

export type EstoqueFinalidadeFilter =
  | ""
  | "todas"
  | "procedimento"
  | "interno"
  | "venda"
  | "nao_definida";

export type EstoqueTipoItemFilter = "" | "consumo" | "equipamento";

interface Props {
  searchTerm: string;
  onSearchChange: (value: string) => void;
  categoriaFilter: string;
  onCategoriaChange: (value: string) => void;
  finalidadeFilter: EstoqueFinalidadeFilter;
  onFinalidadeChange: (value: EstoqueFinalidadeFilter) => void;
  tipoItemFilter: EstoqueTipoItemFilter;
  onTipoItemChange: (value: EstoqueTipoItemFilter) => void;
  categorias?: EstoqueCategoria[];
  filtrosAbertos: boolean;
  onToggleFiltros: () => void;
  temFiltrosAtivos: boolean;
  onLimparFiltros: () => void;
  categoriaNome?: string | null;
  emptyHint?: string | null;
}

const FINALIDADE_OPTIONS: { value: EstoqueFinalidadeFilter; label: string }[] = [
  { value: "", label: "Todas as finalidades" },
  { value: "procedimento", label: "Uso em procedimentos" },
  { value: "interno", label: "Uso interno" },
  { value: "venda", label: "Venda ao cliente" },
  { value: "nao_definida", label: "Finalidade não definida ou pendente de revisão" },
];

export function EstoqueFilters({
  searchTerm,
  onSearchChange,
  categoriaFilter,
  onCategoriaChange,
  finalidadeFilter,
  onFinalidadeChange,
  tipoItemFilter,
  onTipoItemChange,
  categorias,
  filtrosAbertos,
  onToggleFiltros,
  temFiltrosAtivos,
  onLimparFiltros,
  categoriaNome,
}: Props) {
  const options = (categorias || []).map((c) => ({ value: c.slug, label: c.nome }));
  const finalidadeAtiva = Boolean(finalidadeFilter && finalidadeFilter !== "todas");
  const tipoAtivo = Boolean(tipoItemFilter);

  return (
    <div className="space-y-2 mb-4">
      {categoriaNome ? (
        <p className="text-sm text-gray-600 dark:text-gray-400">
          Categoria:{" "}
          <span className="font-medium text-gray-900 dark:text-gray-100">{categoriaNome}</span>
        </p>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            type="search"
            placeholder="Pesquisar produto por nome, código ou código de barras..."
            value={searchTerm}
            onChange={(e) => onSearchChange(e.target.value)}
            className="w-full pl-9 pr-3 py-2 border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-gray-900 dark:text-gray-100 text-sm"
          />
        </div>
        <button
          type="button"
          onClick={onToggleFiltros}
          className={`inline-flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg border ${
            filtrosAbertos || categoriaFilter || finalidadeAtiva || tipoAtivo
              ? "border-[var(--cb-primary,#8B3D52)] text-[var(--cb-primary,#8B3D52)] bg-white dark:bg-neutral-800"
              : "border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-800 text-gray-700 dark:text-gray-300"
          } hover:bg-gray-50 dark:hover:bg-neutral-700`}
          aria-expanded={filtrosAbertos}
        >
          <Filter size={16} />
          Filtros
        </button>
        {temFiltrosAtivos ? (
          <button
            type="button"
            onClick={onLimparFiltros}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-700"
          >
            <X size={14} />
            Limpar filtros
          </button>
        ) : null}
      </div>

      {filtrosAbertos ? (
        <div className="flex flex-wrap items-end gap-3">
          <div className="space-y-1">
            <label htmlFor="estoque-filtro-categoria" className="text-xs font-medium text-gray-600 dark:text-gray-400">
              Categoria
            </label>
            <select
              id="estoque-filtro-categoria"
              value={categoriaFilter}
              onChange={(e) => onCategoriaChange(e.target.value)}
              className="min-w-[12rem] max-w-full px-2.5 py-1.5 border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-gray-900 dark:text-gray-100 text-sm"
            >
              <option value="">Todas as categorias</option>
              {options.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="estoque-filtro-tipo" className="text-xs font-medium text-gray-600 dark:text-gray-400">
              Tipo de item
            </label>
            <select
              id="estoque-filtro-tipo"
              value={tipoItemFilter}
              onChange={(e) => onTipoItemChange(e.target.value as EstoqueTipoItemFilter)}
              className="min-w-[12rem] max-w-full px-2.5 py-1.5 border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-gray-900 dark:text-gray-100 text-sm"
            >
              <option value="">Todos os tipos</option>
              <option value="consumo">Produto de consumo</option>
              <option value="equipamento">Equipamento / bem durável</option>
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="estoque-filtro-finalidade" className="text-xs font-medium text-gray-600 dark:text-gray-400">
              Finalidade
            </label>
            <select
              id="estoque-filtro-finalidade"
              value={finalidadeFilter === "todas" ? "" : finalidadeFilter}
              onChange={(e) => onFinalidadeChange((e.target.value || "") as EstoqueFinalidadeFilter)}
              className="min-w-[12rem] max-w-full px-2.5 py-1.5 border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-gray-900 dark:text-gray-100 text-sm"
            >
              {FINALIDADE_OPTIONS.map((o) => (
                <option key={o.value || "todas"} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      ) : null}
    </div>
  );
}
