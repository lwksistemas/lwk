"use client";

import type { ReactNode } from "react";

export interface EntityListColumn<T> {
  key: string;
  header: string;
  className?: string;
  render: (row: T) => ReactNode;
}

interface Props<T> {
  columns: EntityListColumn<T>[];
  rows: T[];
  onRowClick?: (row: T) => void;
  rowKey: (row: T) => string | number;
  emptyMessage?: ReactNode;
  trailingCell?: (row: T) => ReactNode;
  /** Mantém o cabeçalho visível na rolagem vertical do container. */
  stickyHeader?: boolean;
  /** Linhas e paddings mais compactos (listagens densas). */
  dense?: boolean;
}

export function EntityListTable<T>({
  columns,
  rows,
  onRowClick,
  rowKey,
  emptyMessage,
  trailingCell,
  stickyHeader = false,
  dense = false,
}: Props<T>) {
  if (rows.length === 0 && emptyMessage) {
    return <>{emptyMessage}</>;
  }

  const cellPad = dense ? "px-2 sm:px-3 py-1.5" : "px-3 sm:px-4 md:px-6 py-3 sm:py-4";
  const headPad = dense ? "px-2 sm:px-3 py-2" : "px-3 sm:px-4 md:px-6 py-2.5";

  return (
    <div className="overflow-x-auto max-w-full min-w-0 overscroll-x-contain">
      <table className="w-full min-w-full text-sm table-auto">
        <thead
          className={`bg-gray-50 dark:bg-neutral-900/80 text-gray-600 dark:text-gray-400 border-b border-gray-200 dark:border-neutral-700 ${
            stickyHeader ? "sticky top-0 z-10 shadow-sm" : ""
          }`}
        >
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                className={`text-left ${headPad} font-semibold whitespace-nowrap ${col.className || ""}`}
              >
                {col.header}
              </th>
            ))}
            {trailingCell && (
              <th className={`w-10 ${dense ? "px-1" : "px-2"} text-right`} aria-label="Ações" />
            )}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={`border-t border-gray-100 dark:border-neutral-700/80 transition-colors ${
                onRowClick
                  ? "hover:bg-[#F5E6EA]/40 dark:hover:bg-neutral-700/30 cursor-pointer"
                  : ""
              }`}
            >
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={`${cellPad} align-middle ${col.className || ""}`}
                >
                  {col.render(row)}
                </td>
              ))}
              {trailingCell && (
                <td className={`${cellPad} text-gray-400 align-middle text-right`}>
                  {trailingCell(row)}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
