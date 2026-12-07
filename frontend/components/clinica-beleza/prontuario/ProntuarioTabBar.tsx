"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ChevronDown, ClipboardList, Download } from "lucide-react";
import { PRONTUARIO_TABS, type ProntuarioTabId } from "./prontuario-types";

/** Opções de PDF do cabeçalho — reutilizam as mesmas seções da API. */
export const PRONTUARIO_PDF_MENU = [
  { secao: undefined, label: "Prontuário completo" },
  { secao: "anamnese" as const, label: "Anamnese" },
  { secao: "evolucao" as const, label: "Evolução" },
  { secao: "receituario" as const, label: "Receitas" },
  { secao: "pedido_exame" as const, label: "Exames" },
  { secao: "atestado" as const, label: "Atestados e declarações" },
] as const;

export type ProntuarioPdfSecao = (typeof PRONTUARIO_PDF_MENU)[number]["secao"];

interface ProntuarioTabBarProps {
  activeTab: ProntuarioTabId;
  onTabChange: (tabId: ProntuarioTabId) => void;
  /** Exibe a aba Financeiro (só quem pode ver financeiro). */
  showFinanceiroTab?: boolean;
  /** Conteúdo no fim da linha, depois de Evolução. */
  fim?: ReactNode;
}

interface ProntuarioCabecalhoAcoesProps {
  onBaixarPdf: (secao?: ProntuarioPdfSecao) => void;
  printando?: "secao" | "completo" | null;
  onAbrirProtocolo: () => void;
}

const btnBase =
  "inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl px-3 py-2 text-sm font-medium transition-colors";

/** Abas inativas: neutro, sem sombra. */
const btnTabIdle =
  "border border-transparent bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-neutral-800 dark:text-gray-200 dark:hover:bg-neutral-700";

/**
 * Ações (download / protocolo): fundo neutro, borda fina, texto cinza-escuro.
 * Hover usa a cor principal da clínica (--cb-primary), sem preencher de rosa.
 */
const btnAcao =
  "border border-gray-300 bg-gray-50 text-gray-700 hover:border-[color:var(--cb-primary)] hover:bg-[color-mix(in_srgb,var(--cb-primary)_10%,transparent)] hover:text-[color:var(--cb-primary)] dark:border-neutral-600 dark:bg-neutral-900 dark:text-gray-300 dark:hover:border-[color:var(--cb-primary)] dark:hover:bg-[color-mix(in_srgb,var(--cb-primary)_16%,transparent)] dark:hover:text-[color:var(--cb-primary)] disabled:opacity-50";

export function ProntuarioCabecalhoAcoes({
  onBaixarPdf,
  printando = null,
  onAbrirProtocolo,
}: ProntuarioCabecalhoAcoesProps) {
  const [menuAberto, setMenuAberto] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const menuId = useId();

  useEffect(() => {
    if (!menuAberto) return;
    const fechar = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) {
        setMenuAberto(false);
      }
    };
    const tecla = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuAberto(false);
    };
    document.addEventListener("mousedown", fechar);
    document.addEventListener("keydown", tecla);
    return () => {
      document.removeEventListener("mousedown", fechar);
      document.removeEventListener("keydown", tecla);
    };
  }, [menuAberto]);

  const baixar = (secao?: ProntuarioPdfSecao) => {
    setMenuAberto(false);
    onBaixarPdf(secao);
  };

  return (
    <>
      <div className="relative" ref={menuRef}>
        <button
          type="button"
          onClick={() => setMenuAberto((v) => !v)}
          disabled={!!printando}
          className={`${btnBase} ${btnAcao}`}
          aria-haspopup="menu"
          aria-expanded={menuAberto}
          aria-controls={menuId}
          title="Baixar PDF do prontuário ou de uma seção"
        >
          <Download size={16} className="shrink-0" />
          <span>{printando ? "Gerando…" : "Baixar PDF"}</span>
          <ChevronDown size={14} className="shrink-0 opacity-70" aria-hidden />
        </button>

        {menuAberto ? (
          <div
            id={menuId}
            role="menu"
            aria-label="Opções de PDF"
            className="absolute left-0 z-50 mt-1.5 min-w-[14rem] overflow-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-lg dark:border-neutral-700 dark:bg-neutral-900"
          >
            {PRONTUARIO_PDF_MENU.map((opcao) => (
              <button
                key={opcao.label}
                type="button"
                role="menuitem"
                disabled={!!printando}
                onClick={() => baixar(opcao.secao)}
                className="flex w-full items-center px-3 py-2 text-left text-sm text-gray-700 hover:bg-gray-100 hover:text-[color:var(--cb-primary)] disabled:opacity-50 dark:text-gray-200 dark:hover:bg-neutral-800"
              >
                {opcao.label}
              </button>
            ))}
          </div>
        ) : null}
      </div>

      <button type="button" onClick={onAbrirProtocolo} className={`${btnBase} ${btnAcao}`}>
        <ClipboardList size={16} className="shrink-0" />
        <span>Pacotes e protocolos</span>
      </button>
    </>
  );
}

export function ProntuarioTabBar({
  activeTab,
  onTabChange,
  showFinanceiroTab = false,
  fim,
}: ProntuarioTabBarProps) {
  const tabs = showFinanceiroTab
    ? PRONTUARIO_TABS
    : PRONTUARIO_TABS.filter((t) => t.id !== "financeiro");

  return (
    <nav
      aria-label="Seções do prontuário"
      className="flex flex-nowrap items-center gap-1.5 overflow-x-auto"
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
      {fim ? <div className="ml-auto shrink-0 pl-2">{fim}</div> : null}
    </nav>
  );
}
