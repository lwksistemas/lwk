"use client";

import type { ReactNode } from "react";

/** Chip de indicador compacto — padrão Estoque / Fornecedores / Pedidos. */
export function EstoqueIndicadorChip({
  label,
  value,
  icon,
  ativo = false,
  onClick,
  toneClassName,
}: {
  label: string;
  value: ReactNode;
  icon?: ReactNode;
  ativo?: boolean;
  onClick?: () => void;
  /** Ícone / fundo do ícone; quando omitido usa a cor primária da loja. */
  toneClassName?: string;
}) {
  const iconTone =
    toneClassName ||
    "text-[var(--cb-primary,#8B3D52)] bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_12%,white)] dark:bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_25%,transparent)]";

  const shell = `rounded-xl border bg-white dark:bg-neutral-900 px-3 py-2 inline-flex items-center gap-2 w-auto max-w-full transition-colors ${
    ativo
      ? "border-[var(--cb-primary,#8B3D52)] shadow-sm ring-1 ring-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_35%,transparent)]"
      : "border-gray-200 dark:border-neutral-700"
  } ${onClick ? "hover:border-gray-300 dark:hover:border-neutral-500 text-left cursor-pointer" : ""}`;

  const body = (
    <>
      {icon ? (
        <span className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${iconTone}`}>
          {icon}
        </span>
      ) : null}
      <span className="inline-flex items-baseline gap-1.5 min-w-0">
        <span className="text-xs sm:text-sm text-gray-600 dark:text-gray-300 whitespace-nowrap">{label}</span>
        <span className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100 tabular-nums whitespace-nowrap">
          {value}
        </span>
      </span>
    </>
  );

  if (onClick) {
    return (
      <button type="button" onClick={onClick} aria-pressed={ativo} className={shell}>
        {body}
      </button>
    );
  }
  return <div className={shell}>{body}</div>;
}
