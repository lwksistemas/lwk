"use client";

import type { ReactNode } from "react";
import { AlertTriangle, CalendarClock, Package, Wallet } from "lucide-react";
import type { EstoqueResumo } from "@/components/clinica-beleza/estoque/estoque-types";
import { formatCurrency } from "@/lib/financeiro-helpers";

export type EstoqueIndicador = "todos" | "estoque_baixo" | "validade_proxima" | null;

function IndicadorCard({
  label,
  value,
  icon,
  tone,
  ativo,
  onClick,
}: {
  label: string;
  value: ReactNode;
  icon: ReactNode;
  tone: "pink" | "red" | "amber" | "green";
  ativo?: boolean;
  onClick?: () => void;
}) {
  const toneCls =
    tone === "pink"
      ? "text-[var(--cb-primary,#8B3D52)] bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_12%,white)] dark:bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_25%,transparent)]"
      : tone === "red"
        ? "text-red-700 bg-red-50 dark:text-red-300 dark:bg-red-950/40"
        : tone === "amber"
          ? "text-amber-700 bg-amber-50 dark:text-amber-300 dark:bg-amber-950/40"
          : "text-emerald-700 bg-emerald-50 dark:text-emerald-300 dark:bg-emerald-950/40";

  const shell = `rounded-xl border bg-white dark:bg-neutral-900 px-3 py-2 inline-flex items-center gap-2 w-auto max-w-full ${
    ativo ? "border-gray-900 dark:border-gray-100 shadow-sm" : "border-gray-200 dark:border-neutral-700"
  } ${onClick ? "hover:border-gray-300 dark:hover:border-neutral-500 transition-colors text-left cursor-pointer" : ""}`;

  const body = (
    <>
      <span className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${toneCls}`}>
        {icon}
      </span>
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
      <button type="button" onClick={onClick} aria-pressed={Boolean(ativo)} className={shell}>
        {body}
      </button>
    );
  }
  return <div className={shell}>{body}</div>;
}

export function EstoqueResumoCards({
  resumo,
  indicadorAtivo = null,
  onIndicador,
}: {
  resumo: EstoqueResumo | null;
  indicadorAtivo?: EstoqueIndicador;
  onIndicador?: (id: EstoqueIndicador) => void;
}) {
  return (
    <div className="flex flex-wrap items-stretch gap-2 mb-3">
      <IndicadorCard
        label="Total produtos"
        value={resumo?.total_produtos ?? 0}
        icon={<Package size={15} />}
        tone="pink"
        ativo={indicadorAtivo === "todos"}
        onClick={onIndicador ? () => onIndicador("todos") : undefined}
      />
      <IndicadorCard
        label="Estoque baixo"
        value={resumo?.estoque_baixo ?? 0}
        icon={<AlertTriangle size={15} />}
        tone="red"
        ativo={indicadorAtivo === "estoque_baixo"}
        onClick={onIndicador ? () => onIndicador("estoque_baixo") : undefined}
      />
      <IndicadorCard
        label="Validade próxima"
        value={resumo?.validade_proxima ?? 0}
        icon={<CalendarClock size={15} />}
        tone="amber"
        ativo={indicadorAtivo === "validade_proxima"}
        onClick={onIndicador ? () => onIndicador("validade_proxima") : undefined}
      />
      <IndicadorCard
        label="Valor do estoque"
        value={formatCurrency(resumo?.valor_total_estoque ?? 0)}
        icon={<Wallet size={15} />}
        tone="green"
      />
    </div>
  );
}
