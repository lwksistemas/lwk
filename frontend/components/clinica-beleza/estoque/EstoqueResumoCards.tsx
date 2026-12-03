"use client";

import { AlertTriangle, CalendarClock, Package, Wallet } from "lucide-react";
import type { EstoqueResumo } from "@/components/clinica-beleza/estoque/estoque-types";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { EstoqueIndicadorChip } from "./EstoqueIndicadorChip";

export type EstoqueIndicador = "todos" | "estoque_baixo" | "validade_proxima" | null;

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
      <EstoqueIndicadorChip
        label="Total produtos"
        value={resumo?.total_produtos ?? 0}
        icon={<Package size={15} />}
        ativo={indicadorAtivo === "todos"}
        onClick={onIndicador ? () => onIndicador("todos") : undefined}
      />
      <EstoqueIndicadorChip
        label="Estoque baixo"
        value={resumo?.estoque_baixo ?? 0}
        icon={<AlertTriangle size={15} />}
        toneClassName="text-red-700 bg-red-50 dark:text-red-300 dark:bg-red-950/40"
        ativo={indicadorAtivo === "estoque_baixo"}
        onClick={onIndicador ? () => onIndicador("estoque_baixo") : undefined}
      />
      <EstoqueIndicadorChip
        label="Validade próxima"
        value={resumo?.validade_proxima ?? 0}
        icon={<CalendarClock size={15} />}
        toneClassName="text-amber-700 bg-amber-50 dark:text-amber-300 dark:bg-amber-950/40"
        ativo={indicadorAtivo === "validade_proxima"}
        onClick={onIndicador ? () => onIndicador("validade_proxima") : undefined}
      />
      <EstoqueIndicadorChip
        label="Valor do estoque"
        value={formatCurrency(resumo?.valor_total_estoque ?? 0)}
        icon={<Wallet size={15} />}
        toneClassName="text-emerald-700 bg-emerald-50 dark:text-emerald-300 dark:bg-emerald-950/40"
      />
    </div>
  );
}
