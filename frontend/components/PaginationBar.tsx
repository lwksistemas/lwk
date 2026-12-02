'use client';

import { ChevronLeft, ChevronRight } from 'lucide-react';

export interface PaginationBarProps {
  page: number;
  totalPages: number;
  totalCount: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  loading?: boolean;
  itemLabel?: string;
}

/** Barra padrão de paginação: contador sempre visível; Anterior/Próxima só com mais de uma página. */
export default function PaginationBar({
  page,
  totalPages,
  totalCount,
  pageSize,
  onPageChange,
  loading = false,
  itemLabel = 'registros',
}: PaginationBarProps) {
  if (totalCount <= 0) return null;

  const inicio = (page - 1) * pageSize + 1;
  const fim = Math.min(page * pageSize, totalCount);
  const showNav = totalPages > 1;

  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 min-w-0 max-w-full px-1">
      <p className="text-sm text-gray-600 dark:text-gray-400 break-words">
        Mostrando {inicio}–{fim} de {totalCount} {itemLabel}
      </p>
      {showNav ? (
        <div className="flex items-center gap-2 shrink-0 flex-wrap">
          <button
            type="button"
            disabled={page <= 1 || loading}
            onClick={() => onPageChange(page - 1)}
            className="inline-flex items-center gap-1 px-3 py-2 text-sm font-medium rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-40 disabled:cursor-not-allowed transition"
            aria-label="Página anterior"
          >
            <ChevronLeft size={18} aria-hidden />
            Anterior
          </button>
          <span className="text-sm text-gray-600 dark:text-gray-400 px-2 min-w-[5rem] text-center">
            {page} / {totalPages}
          </span>
          <button
            type="button"
            disabled={page >= totalPages || loading}
            onClick={() => onPageChange(page + 1)}
            className="inline-flex items-center gap-1 px-3 py-2 text-sm font-medium rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-40 disabled:cursor-not-allowed transition"
            aria-label="Próxima página"
          >
            Próxima
            <ChevronRight size={18} aria-hidden />
          </button>
        </div>
      ) : null}
    </div>
  );
}
