"use client";

import { Lock, ShoppingCart } from "lucide-react";
import { ClinicaBelezaPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { rosa } from "./pdv-tipos";

export function PdvCabecalho({
  caixaAberto,
  caixaResponsavel,
  onAbrirCaixa,
  onFecharCaixa,
}: {
  caixaAberto: boolean;
  caixaResponsavel: string;
  onAbrirCaixa: () => void;
  onFecharCaixa: () => void;
}) {
  return (
    <ClinicaBelezaPageHeader>
      <div className="flex min-w-0 items-center gap-2">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white" style={{ backgroundColor: rosa }}>
          <ShoppingCart size={18} />
        </span>
        <h1 className="shrink-0 text-base font-semibold text-gray-900 dark:text-gray-100">PDV / Caixa</h1>
        <span
          className={`inline-flex min-w-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${
            caixaAberto
              ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300"
              : "bg-white text-gray-700 dark:bg-gray-900 dark:text-gray-200"
          }`}
          style={caixaAberto ? undefined : { borderColor: rosa, color: rosa }}
          title={caixaAberto && caixaResponsavel ? caixaResponsavel : undefined}
        >
          <Lock size={11} className="shrink-0" />
          <span className="truncate">{caixaAberto ? "Caixa aberto" : "Caixa fechado"}</span>
        </span>
        {caixaAberto && caixaResponsavel ? (
          <span className="hidden max-w-[7rem] truncate text-xs text-gray-500 sm:inline dark:text-gray-300">{caixaResponsavel}</span>
        ) : null}
        <span className="ml-auto shrink-0">
          {caixaAberto ? (
            <button
              type="button"
              onClick={onFecharCaixa}
              className="inline-flex items-center gap-1.5 rounded-lg border bg-white px-3.5 py-2 text-sm font-medium dark:bg-gray-900"
              style={{ borderColor: rosa, color: rosa }}
            >
              <Lock size={15} /> Fechar caixa
            </button>
          ) : (
            <button
              type="button"
              onClick={onAbrirCaixa}
              className="inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-medium text-white"
              style={{ backgroundColor: rosa }}
            >
              <Lock size={15} /> Abrir caixa
            </button>
          )}
        </span>
      </div>
    </ClinicaBelezaPageHeader>
  );
}
