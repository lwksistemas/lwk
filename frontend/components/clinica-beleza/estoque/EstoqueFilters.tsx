"use client";

import { Filter, Search, X } from "lucide-react";
import type { EstoqueCategoria } from "@/components/clinica-beleza/estoque/estoque-types";

interface Props {
  searchTerm: string;
  onSearchChange: (value: string) => void;
  categoriaFilter: string;
  onCategoriaChange: (value: string) => void;
  categorias?: EstoqueCategoria[];
  filtrosAbertos: boolean;
  onToggleFiltros: () => void;
  temFiltrosAtivos: boolean;
  onLimparFiltros: () => void;
  categoriaNome?: string | null;
  emptyHint?: string | null;
}

export function EstoqueFilters({
  searchTerm,
  onSearchChange,
  categoriaFilter,
  onCategoriaChange,
  categorias,
  filtrosAbertos,
  onToggleFiltros,
  temFiltrosAtivos,
  onLimparFiltros,
  categoriaNome,
}: Props) {
  const options = (categorias || []).map((c) => ({ value: c.slug, label: c.nome }));

  return (
    <div className="space-y-3 mb-4">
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
          className="inline-flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-800 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-700"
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
        <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-3 sm:p-4">
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
            Categoria
          </label>
          <select
            value={categoriaFilter}
            onChange={(e) => onCategoriaChange(e.target.value)}
            className="w-full max-w-sm px-3 py-2 border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-gray-900 dark:text-gray-100 text-sm"
          >
            <option value="">Todas as categorias</option>
            {options.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </div>
      ) : null}
    </div>
  );
}
