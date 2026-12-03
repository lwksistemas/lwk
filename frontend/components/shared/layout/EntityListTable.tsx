"use client";

import type { ReactNode } from "react";

export interface EntityListColumn<T> {
  key: string;
  header: string;
  className?: string;
  headerClassName?: string;
  /** Largura CSS da coluna (ex.: "18%", "7rem"). Usada com table-layout: fixed. */
  width?: string;
  /** Largura mínima (ex.: "6.75rem") — evita corte de custo/data/lote em table-fixed. */
  minWidth?: string;
  render: (row: T) => ReactNode;
  /** Texto completo no hover da célula, quando o conteúdo visível é abreviado. */
  cellTitle?: (row: T) => string | undefined;
}

interface Props<T> {
  columns: EntityListColumn<T>[];
  rows: T[];
  onRowClick?: (row: T) => void;
  rowKey: (row: T) => string | number;
  emptyMessage?: ReactNode;
  trailingCell?: (row: T) => ReactNode;
  /** Largura da coluna de ações (table-layout fixed). */
  trailingWidth?: string;
  /** Mantém o cabeçalho visível na rolagem vertical do container. */
  stickyHeader?: boolean;
  /** Linhas e paddings mais compactos (listagens densas). */
  dense?: boolean;
  /**
   * Distribui as colunas pela largura do container (evita espaço vazio à direita
   * e truncamento indevido de células numéricas).
   */
  layoutFixed?: boolean;
  /** Evita barra horizontal quando as colunas cabem na tela. */
  allowOverflowX?: boolean;
  /** Fixa a coluna de ações à direita (⋮ sempre visível). */
  stickyTrailing?: boolean;
}

export function EntityListTable<T>({
  columns,
  rows,
  onRowClick,
  rowKey,
  emptyMessage,
  trailingCell,
  trailingWidth = "2.75rem",
  stickyHeader = false,
  dense = false,
  layoutFixed = false,
  allowOverflowX = true,
  stickyTrailing = false,
}: Props<T>) {
  if (rows.length === 0 && emptyMessage) {
    return <>{emptyMessage}</>;
  }

  const cellPad = dense ? "px-1.5 py-1.5" : "px-3 sm:px-4 md:px-6 py-3 sm:py-4";
  const headPad = dense ? "px-1.5 py-2" : "px-3 sm:px-4 md:px-6 py-2.5";
  const trailingPad = dense ? "px-0.5 py-1.5" : cellPad;
  const stickyTrailCls = stickyTrailing
    ? "sticky right-0 z-[1] bg-white dark:bg-neutral-800 shadow-[-6px_0_8px_-6px_rgba(0,0,0,0.12)]"
    : "";
  const stickyHeadTrailCls = stickyTrailing
    ? "sticky right-0 z-[2] bg-gray-50 dark:bg-neutral-900 shadow-[-6px_0_8px_-6px_rgba(0,0,0,0.12)]"
    : "";

  return (
    <div
      className={`max-w-full min-w-0 w-full ${
        allowOverflowX ? "overflow-x-auto overscroll-x-contain" : "overflow-x-hidden"
      }`}
    >
      <table
        className={`w-full text-sm ${layoutFixed ? "table-fixed" : "table-auto min-w-full"}`}
      >
        {layoutFixed ? (
          <colgroup>
            {columns.map((col) => (
              <col
                key={col.key}
                style={{
                  ...(col.width ? { width: col.width } : {}),
                  ...(col.minWidth ? { minWidth: col.minWidth } : {}),
                }}
              />
            ))}
            {trailingCell ? (
              <col style={{ width: trailingWidth, minWidth: trailingWidth }} />
            ) : null}
          </colgroup>
        ) : null}
        <thead
          className={`bg-gray-50 dark:bg-neutral-900 text-gray-600 dark:text-gray-300 border-b border-gray-200 dark:border-neutral-700 ${
            stickyHeader ? "sticky top-0 z-10 shadow-sm" : ""
          }`}
        >
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                className={`text-left ${headPad} font-semibold ${col.headerClassName || "whitespace-nowrap"} ${col.className || ""}`}
                style={col.width || col.minWidth ? { width: col.width, minWidth: col.minWidth } : undefined}
                title={col.header}
              >
                {col.header}
              </th>
            ))}
            {trailingCell && (
              <th
                className={`${dense ? "px-0.5" : "px-2"} ${headPad} text-right overflow-visible ${stickyHeadTrailCls}`}
                style={{ width: trailingWidth, minWidth: trailingWidth, maxWidth: trailingWidth }}
                aria-label="Ações"
              />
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
                  style={col.width || col.minWidth ? { width: col.width, minWidth: col.minWidth } : undefined}
                  title={col.cellTitle?.(row)}
                >
                  {col.render(row)}
                </td>
              ))}
              {trailingCell && (
                <td
                  className={`${trailingPad} text-gray-400 align-middle text-right whitespace-nowrap overflow-visible ${stickyTrailCls}`}
                  style={{ width: trailingWidth, minWidth: trailingWidth, maxWidth: trailingWidth }}
                >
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
