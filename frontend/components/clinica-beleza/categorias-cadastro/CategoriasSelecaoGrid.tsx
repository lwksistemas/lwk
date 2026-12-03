"use client";

import type { LucideIcon } from "lucide-react";
import { FolderOpen, Settings2 } from "lucide-react";

export type CategoriaSelecaoCard = {
  id: string;
  label: string;
  count: number;
  cor?: string;
};

interface Props {
  categorias: CategoriaSelecaoCard[];
  loading?: boolean;
  textoItens: string;
  unidade: string;
  total?: number;
  iconeVerTodos: LucideIcon;
  onSelect: (id: string) => void;
  onVerTodos: () => void;
  onGerenciar?: () => void;
}

export function CategoriasSelecaoGrid({
  categorias,
  loading,
  textoItens,
  unidade,
  total,
  iconeVerTodos: IconeVerTodos,
  onSelect,
  onVerTodos,
  onGerenciar,
}: Props) {
  if (loading) {
    return (
      <div className="flex justify-center py-12">
        <div
          className="w-10 h-10 border-4 border-t-transparent rounded-full animate-spin"
          style={{ borderColor: "var(--cb-primary, #8B3D52)", borderTopColor: "transparent" }}
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-gray-600 dark:text-gray-400">
          Selecione uma categoria para ver os {textoItens}
          {typeof total === "number" ? ` · ${total} no total` : ""}
        </p>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onVerTodos}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg border border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-800"
          >
            <IconeVerTodos size={14} />
            Ver todos
          </button>
          {onGerenciar ? (
            <button
              type="button"
              onClick={onGerenciar}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg border border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-800"
            >
              <Settings2 size={14} />
              Gerenciar
            </button>
          ) : null}
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
        {categorias.map((cat) => {
          const cor = cat.cor || "#8B3D52";
          return (
            <button
              key={cat.id}
              type="button"
              onClick={() => onSelect(cat.id)}
              className="text-left p-4 rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 hover:border-[var(--cb-primary,#8B3D52)] hover:shadow-sm transition-all group"
            >
              <div className="flex items-start gap-3">
                <span
                  className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ring-1 ring-black/5 dark:ring-white/20 bg-[color-mix(in_srgb,var(--cat-cor)_20%,white)] dark:bg-[color-mix(in_srgb,var(--cat-cor)_38%,transparent)]"
                  style={{ ["--cat-cor" as string]: cor, color: cor }}
                >
                  <FolderOpen size={18} strokeWidth={2.25} />
                </span>
                <span className="min-w-0">
                  <span className="block font-semibold text-gray-900 dark:text-gray-100 truncate group-hover:text-[var(--cb-primary,#8B3D52)]">
                    {cat.label}
                  </span>
                  <span className="block text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                    {cat.count} {unidade}{cat.count !== 1 ? "s" : ""}
                  </span>
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {categorias.length === 0 && (
        <p className="text-center text-sm text-gray-500 py-8">
          {onGerenciar
            ? "Nenhuma categoria cadastrada. Clique em Gerenciar para criar."
            : "Nenhuma categoria cadastrada."}
        </p>
      )}
    </div>
  );
}
