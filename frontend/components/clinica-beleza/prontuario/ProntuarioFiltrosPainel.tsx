"use client";

import { useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { ChevronDown, ChevronUp, Filter } from "lucide-react";

export const PRONTUARIO_FILTRO_SELECT_CLASS =
  "w-full rounded-xl border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 outline-none dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-100";

/** Conta filtros com valor preenchido (string não vazia). */
export function contarFiltrosAtivos(
  valores: Record<string, string | number | boolean | null | undefined>,
): number {
  return Object.values(valores).filter((v) => {
    if (typeof v === "boolean") return v;
    if (typeof v === "number") return !Number.isNaN(v);
    return String(v ?? "").trim() !== "";
  }).length;
}

interface ProntuarioFiltrosPainelProps {
  ativos: number;
  onLimpar: () => void;
  children: ReactNode;
  /** Texto à esquerda (ex.: quantidade de registros). */
  resumo?: ReactNode;
  /** Inicia aberto (padrão: recolhido). */
  defaultAberto?: boolean;
  /** Quando informado, o botão sai da linha e entra nesse ponto (fim da barra de abas). */
  slotBotao?: HTMLElement | null;
}

/**
 * Filtros recolhidos por padrão: botão discreto à direita, painel sob demanda.
 * Valores aplicados permanecem ativos mesmo com o painel fechado.
 */
export function ProntuarioFiltrosPainel({
  ativos,
  onLimpar,
  children,
  resumo,
  defaultAberto = false,
  slotBotao = null,
}: ProntuarioFiltrosPainelProps) {
  const [aberto, setAberto] = useState(defaultAberto);

  const botoes = (
    <div className="flex shrink-0 flex-wrap items-center justify-end gap-2">
      {ativos > 0 ? (
        <button
          type="button"
          onClick={onLimpar}
          className="rounded-lg border border-gray-200 px-2.5 py-1.5 text-xs font-semibold text-gray-700 hover:bg-gray-50 dark:border-neutral-700 dark:text-gray-200 dark:hover:bg-neutral-800"
        >
          Limpar filtros
        </button>
      ) : null}
      <button
        type="button"
        onClick={() => setAberto((v) => !v)}
        aria-expanded={aberto}
        className="inline-flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-gray-700 hover:bg-gray-50 dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-200 dark:hover:bg-neutral-800"
      >
        <Filter className="h-3.5 w-3.5" aria-hidden />
        <span>Filtros</span>
        {ativos > 0 ? (
          <span
            className="inline-flex min-w-[1.25rem] items-center justify-center rounded-full px-1.5 py-0.5 text-[10px] font-bold text-white"
            style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
          >
            {ativos}
          </span>
        ) : null}
        {aberto ? (
          <ChevronUp className="h-3.5 w-3.5 opacity-70" aria-hidden />
        ) : (
          <ChevronDown className="h-3.5 w-3.5 opacity-70" aria-hidden />
        )}
      </button>
    </div>
  );

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1 text-xs text-gray-500 dark:text-gray-400">{resumo}</div>
        {slotBotao ? null : <div className="ml-auto">{botoes}</div>}
      </div>
      {slotBotao ? createPortal(botoes, slotBotao) : null}

      {aberto ? (
        <section className="rounded-2xl border border-gray-200/90 bg-white p-4 shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
          {children}
        </section>
      ) : null}
    </div>
  );
}
