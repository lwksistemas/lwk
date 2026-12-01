"use client";

import { ClipboardList, Printer } from "lucide-react";
import { isProntuarioLocalTab } from "./prontuario-utils";
import { PRONTUARIO_TABS, type ProntuarioTabId } from "./prontuario-types";

interface ProntuarioTabBarProps {
  activeTab: ProntuarioTabId;
  onTabChange: (tabId: ProntuarioTabId) => void;
  onPrintSecao: () => void;
  onPrintCompleto: () => void;
  printando?: "secao" | "completo" | null;
  onAbrirProtocolo: () => void;
  /** Exibe a aba Financeiro (só quem pode ver financeiro). */
  showFinanceiroTab?: boolean;
}

const btnBase =
  "inline-flex items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors";

/** Abas inativas: neutro, sem sombra. */
const btnTabIdle =
  "border border-transparent bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-neutral-800 dark:text-gray-200 dark:hover:bg-neutral-700";

/**
 * Ações (download / protocolo): fundo neutro, borda fina, texto cinza-escuro.
 * Hover usa a cor principal da clínica (--cb-primary), sem preencher de rosa.
 */
const btnAcao =
  "border border-gray-300 bg-gray-50 text-gray-700 hover:border-[color:var(--cb-primary)] hover:bg-[color-mix(in_srgb,var(--cb-primary)_10%,transparent)] hover:text-[color:var(--cb-primary)] dark:border-neutral-600 dark:bg-neutral-900 dark:text-gray-300 dark:hover:border-[color:var(--cb-primary)] dark:hover:bg-[color-mix(in_srgb,var(--cb-primary)_16%,transparent)] dark:hover:text-[color:var(--cb-primary)] disabled:opacity-50";

export function ProntuarioTabBar({
  activeTab,
  onTabChange,
  onPrintSecao,
  onPrintCompleto,
  printando = null,
  onAbrirProtocolo,
  showFinanceiroTab = false,
}: ProntuarioTabBarProps) {
  const tabs = showFinanceiroTab
    ? PRONTUARIO_TABS
    : PRONTUARIO_TABS.filter((t) => t.id !== "financeiro");
  const secaoAtiva = tabs.find((t) => t.id === activeTab) || PRONTUARIO_TABS.find((t) => t.id === activeTab);
  const rotuloSecao = secaoAtiva?.label || "seção";
  const labelBaixarSecao =
    printando === "secao" ? "Gerando…" : `Baixar ${rotuloSecao}`;
  const labelBaixarCompleto =
    printando === "completo" ? "Gerando…" : "Baixar Prontuário";

  return (
    <div className="flex flex-wrap items-center gap-2">
      <nav
        aria-label="Seções do prontuário"
        className="flex min-w-0 flex-1 flex-wrap items-center gap-2"
      >
        {tabs.map(({ id, label, icon: Icon }) => {
          const ativo = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => onTabChange(id)}
              className={`${btnBase} ${ativo ? "text-white" : btnTabIdle}`}
              style={ativo ? { backgroundColor: "var(--cb-primary)" } : undefined}
              aria-current={ativo ? "page" : undefined}
            >
              <Icon size={16} className="shrink-0" />
              <span>{label}</span>
            </button>
          );
        })}
      </nav>

      <div className="flex flex-wrap items-center gap-2 sm:ms-auto">
        {!isProntuarioLocalTab(activeTab) ? (
          <button
            type="button"
            onClick={onPrintSecao}
            disabled={!!printando}
            className={`${btnBase} ${btnAcao}`}
            title={`Baixa o PDF da seção ${rotuloSecao} com o nome da cliente`}
          >
            <Printer size={16} className="shrink-0" />
            <span>{labelBaixarSecao}</span>
          </button>
        ) : null}

        <button
          type="button"
          onClick={onPrintCompleto}
          disabled={!!printando}
          className={`${btnBase} ${btnAcao}`}
          title="Baixa Prontuario_NOME.pdf (Chrome/PWA usam este nome)"
        >
          <Printer size={16} className="shrink-0" />
          <span>{labelBaixarCompleto}</span>
        </button>

        <button
          type="button"
          onClick={onAbrirProtocolo}
          className={`${btnBase} ${btnAcao}`}
        >
          <ClipboardList size={16} className="shrink-0" />
          <span>Protocolo personalizado</span>
        </button>
      </div>
    </div>
  );
}
