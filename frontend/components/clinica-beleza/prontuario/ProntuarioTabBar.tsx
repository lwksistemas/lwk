"use client";

import { ClipboardList, Printer, Wallet } from "lucide-react";
import { isProntuarioLocalTab } from "./prontuario-utils";
import { PRONTUARIO_TABS, type ProntuarioTabId } from "./prontuario-types";

interface ProntuarioTabBarProps {
  activeTab: ProntuarioTabId;
  onTabChange: (tabId: ProntuarioTabId) => void;
  onPrintSecao: () => void;
  onPrintCompleto: () => void;
  printando?: "secao" | "completo" | null;
  onAbrirProtocolo: () => void;
  showPrazoButton?: boolean;
  prazoAberto?: boolean;
  onTogglePrazo?: () => void;
}

const btnBase =
  "inline-flex items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors";
const btnMuted =
  "bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-neutral-800 dark:text-gray-200 dark:hover:bg-neutral-700";

export function ProntuarioTabBar({
  activeTab,
  onTabChange,
  onPrintSecao,
  onPrintCompleto,
  printando = null,
  onAbrirProtocolo,
  showPrazoButton = false,
  prazoAberto = false,
  onTogglePrazo,
}: ProntuarioTabBarProps) {
  const secaoAtiva = PRONTUARIO_TABS.find((t) => t.id === activeTab);
  const rotuloSecao = secaoAtiva?.label || "seção";
  const labelBaixarSecao =
    printando === "secao" ? "Gerando…" : `Baixar ${rotuloSecao}`;
  const labelBaixarCompleto =
    printando === "completo" ? "Gerando…" : "Baixar Prontuário";

  return (
    <div className="flex flex-col gap-3">
      {/* Navegação do prontuário — quebra de linha, sem esconder abas */}
      <nav
        aria-label="Seções do prontuário"
        className="flex flex-wrap items-center gap-2"
      >
        {PRONTUARIO_TABS.map(({ id, label, icon: Icon }) => {
          const ativo = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => onTabChange(id)}
              className={`${btnBase} ${
                ativo
                  ? "text-white shadow-sm"
                  : btnMuted
              }`}
              style={ativo ? { backgroundColor: "var(--cb-primary, #8B3D52)" } : undefined}
              aria-current={ativo ? "page" : undefined}
            >
              <Icon size={16} className="shrink-0" />
              <span>{label}</span>
            </button>
          );
        })}
      </nav>

      {/* Ações — grupo separado, sempre visível */}
      <div className="flex flex-wrap items-center gap-2 border-t border-gray-100 pt-3 dark:border-neutral-800">
        <p className="mr-1 hidden text-[11px] font-semibold uppercase tracking-wide text-gray-400 sm:block">
          Ações
        </p>

        {!isProntuarioLocalTab(activeTab) ? (
          <button
            type="button"
            onClick={onPrintSecao}
            disabled={!!printando}
            className={`${btnBase} ${btnMuted} disabled:opacity-50`}
            title={`Baixa o PDF da seção ${rotuloSecao} com o nome da cliente`}
          >
            <Printer size={16} className="shrink-0" />
            <span>{labelBaixarSecao}</span>
          </button>
        ) : null}

        {showPrazoButton ? (
          <button
            type="button"
            onClick={onTogglePrazo}
            aria-pressed={prazoAberto}
            className={`${btnBase} ${
              prazoAberto ? "text-white shadow-sm" : btnMuted
            }`}
            style={prazoAberto ? { backgroundColor: "var(--cb-primary, #8B3D52)" } : undefined}
            title="Financeiro da cliente: prazo e procedimentos anteriores"
          >
            <Wallet size={16} className="shrink-0" />
            <span>Financeiro</span>
          </button>
        ) : null}

        <button
          type="button"
          onClick={onPrintCompleto}
          disabled={!!printando}
          className={`${btnBase} text-white shadow-sm disabled:opacity-50`}
          style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
          title="Baixa Prontuario_NOME.pdf (Chrome/PWA usam este nome)"
        >
          <Printer size={16} className="shrink-0" />
          <span>{labelBaixarCompleto}</span>
        </button>

        <button
          type="button"
          onClick={onAbrirProtocolo}
          className={`${btnBase} text-white shadow-sm`}
          style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
        >
          <ClipboardList size={16} className="shrink-0" />
          <span>Protocolo personalizado</span>
        </button>
      </div>
    </div>
  );
}
