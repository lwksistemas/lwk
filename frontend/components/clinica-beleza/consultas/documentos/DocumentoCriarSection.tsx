import { ChevronDown, ExternalLink, FileText, Layers, PenLine, Plus } from "lucide-react";
import type { DocumentoAcao, DocumentoTipo } from "./documentos-types";
import { DOCUMENTO_BUTTONS } from "./documentos-types";

export function DocumentoCriarSection({
  consultaAtiva,
  openDropdown,
  onToggleDropdown,
  onAcao,
  permiteMemed = true,
  opcoesOcultas = false,
  ultimaAcaoLabel = null,
  onMostrarOpcoes,
}: {
  consultaAtiva: boolean;
  openDropdown: DocumentoTipo | null;
  onToggleDropdown: (tipo: DocumentoTipo) => void;
  onAcao: (tipo: DocumentoTipo, acao: DocumentoAcao) => void;
  permiteMemed?: boolean;
  /** Após escolher Memed/template/manual, esconde o grid de opções. */
  opcoesOcultas?: boolean;
  ultimaAcaoLabel?: string | null;
  onMostrarOpcoes?: () => void;
}) {
  if (consultaAtiva && opcoesOcultas) {
    return (
      <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-800/80 px-4 py-3 md:px-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <FileText size={18} className="text-gray-600 dark:text-gray-400 shrink-0" />
          <div className="min-w-0">
            <h3 className="font-semibold text-gray-900 dark:text-gray-100 text-sm">Documentos</h3>
            {ultimaAcaoLabel ? (
              <p className="text-xs text-gray-500 dark:text-gray-400 truncate">
                Opção escolhida: {ultimaAcaoLabel}
              </p>
            ) : null}
          </div>
        </div>
        <button
          type="button"
          onClick={onMostrarOpcoes}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium border border-gray-200 dark:border-neutral-600 bg-gray-50 dark:bg-neutral-700 text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-neutral-600 transition-colors"
        >
          <Plus size={14} />
          Criar outro documento
        </button>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-800/80 p-4 md:p-6">
      <div className="flex items-center gap-2 mb-4">
        <FileText size={18} className="text-gray-600 dark:text-gray-400" />
        <h3 className="font-semibold text-gray-900 dark:text-gray-100">Documentos</h3>
      </div>

      {!permiteMemed && (
        <p className="text-sm text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-lg px-3 py-2 mb-4">
          Memed disponível apenas no plano Completo. Use template ou digitação manual, ou faça upgrade.
        </p>
      )}

      {consultaAtiva ? (
        <>
          <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
            Crie receituários, pedidos de exame, atestados e outros documentos clínicos para esta consulta.
          </p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {DOCUMENTO_BUTTONS.map((btn) => {
              const Icon = btn.icon;
              const isOpen = openDropdown === btn.tipo;
              return (
                <div key={btn.tipo} className="relative">
                  <button
                    type="button"
                    onClick={() => onToggleDropdown(btn.tipo)}
                    className={`w-full flex items-center justify-center gap-2 px-3 py-3 rounded-lg text-sm font-medium transition-colors border ${
                      isOpen
                        ? "border-[var(--cb-primary)] bg-[var(--cb-primary-light)] text-[var(--cb-primary)]"
                        : "border-gray-200 dark:border-neutral-600 bg-gray-50 dark:bg-neutral-700 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-neutral-600"
                    }`}
                  >
                    <Icon size={16} />
                    <span className="hidden sm:inline">{btn.label}</span>
                    <span className="sm:hidden">
                      {btn.label.length > 8 ? `${btn.label.slice(0, 6)}…` : btn.label}
                    </span>
                    <ChevronDown size={14} className={`transition-transform ${isOpen ? "rotate-180" : ""}`} />
                  </button>

                  {isOpen && (
                    <div className="absolute top-full left-0 right-0 z-20 mt-1 bg-white dark:bg-neutral-800 border border-gray-200 dark:border-neutral-600 rounded-lg shadow-lg overflow-hidden">
                      {btn.hasMemed && permiteMemed && (
                        <button
                          type="button"
                          onClick={() => onAcao(btn.tipo, "memed")}
                          className="w-full flex items-center gap-2 px-3 py-2.5 text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-700 transition-colors"
                        >
                          <ExternalLink size={14} className="text-blue-500" />
                          Usar Memed
                        </button>
                      )}
                      {btn.hasMemed && !permiteMemed && (
                        <div className="px-3 py-2.5 text-xs text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/40">
                          Memed: plano Completo
                        </div>
                      )}
                      <button
                        type="button"
                        onClick={() => onAcao(btn.tipo, "template")}
                        className="w-full flex items-center gap-2 px-3 py-2.5 text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-700 transition-colors"
                      >
                        <Layers size={14} className="text-purple-500" />
                        Usar modelo
                      </button>
                      <button
                        type="button"
                        onClick={() => onAcao(btn.tipo, "manual")}
                        className="w-full flex items-center gap-2 px-3 py-2.5 text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-700 transition-colors"
                      >
                        <PenLine size={14} className="text-green-500" />
                        Digitar manualmente
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </>
      ) : (
        <p className="text-sm text-gray-500 dark:text-gray-400">
          Documentos só podem ser criados enquanto a consulta está em andamento.
        </p>
      )}
    </div>
  );
}
