"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Archive,
  Copy,
  Eye,
  History,
  ListTree,
  MoreVertical,
  Pencil,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { EntityListLoadMore } from "@/components/clinica-beleza/EntityListLoadMore";
import type { TermoConsentimentoTemplateItem } from "@/lib/clinica-beleza-api/types-entities";

export type TermoListAction =
  | "edit"
  | "pdf"
  | "historico"
  | "procedimentos"
  | "duplicar"
  | "arquivar"
  | "reativar"
  | "excluir";

interface Props {
  termos: TermoConsentimentoTemplateItem[];
  loading: boolean;
  page: number;
  totalPages: number;
  pageSize: number;
  totalCount: number;
  onPageChange: (page: number) => void;
  onAction: (action: TermoListAction, t: TermoConsentimentoTemplateItem) => void;
  expandidoId: number | null;
  onToggleProcedimentos: (id: number | null) => void;
}

function TermoAcoesMenu({
  termo,
  onAction,
}: {
  termo: TermoConsentimentoTemplateItem;
  onAction: (action: TermoListAction, t: TermoConsentimentoTemplateItem) => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const item = (action: TermoListAction, label: string, icon: ReactNode, danger = false) => (
    <button
      type="button"
      key={action}
      className={`w-full flex items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-neutral-800 ${
        danger ? "text-red-600" : "text-gray-800 dark:text-gray-100"
      }`}
      onClick={() => {
        setOpen(false);
        onAction(action, termo);
      }}
    >
      {icon}
      {label}
    </button>
  );

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="p-2 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-neutral-800"
        aria-label="Ações"
      >
        <MoreVertical size={16} />
      </button>
      {open ? (
        <div className="absolute right-0 z-20 mt-1 w-56 rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-lg py-1">
          {item("edit", "Editar termo", <Pencil size={14} />)}
          {item("pdf", "Visualizar PDF", <Eye size={14} />)}
          {item("historico", "Histórico de versões", <History size={14} />)}
          {item("procedimentos", "Procedimentos vinculados", <ListTree size={14} />)}
          {item("duplicar", "Duplicar modelo", <Copy size={14} />)}
          {termo.is_active
            ? item("arquivar", "Arquivar termo", <Archive size={14} />)
            : item("reativar", "Reativar termo", <RotateCcw size={14} />)}
          {termo.pode_excluir !== false
            ? item("excluir", "Excluir termo", <Trash2 size={14} />, true)
            : null}
        </div>
      ) : null}
    </div>
  );
}

export function TermosConsentimentoListView({
  termos,
  loading,
  page,
  totalPages,
  pageSize,
  totalCount,
  onPageChange,
  onAction,
  expandidoId,
  onToggleProcedimentos,
}: Props) {
  return (
    <>
      {loading ? (
        <p className="text-sm text-gray-500 py-8 text-center">Carregando termos…</p>
      ) : termos.length === 0 ? (
        <p className="text-sm text-gray-500 py-8 text-center">
          Nenhum termo encontrado com os filtros atuais.
        </p>
      ) : (
        <ul className="divide-y divide-gray-100 dark:divide-neutral-800 rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900">
          {termos.map((t) => {
            const n = t.procedimentos_count ?? t.procedimentos?.length ?? 0;
            const semVinculo = n === 0;
            const aberto = expandidoId === t.id;
            return (
              <li
                key={t.id}
                className={`px-4 py-3 ${
                  semVinculo
                    ? "bg-amber-50/40 dark:bg-amber-950/10 border-l-2 border-l-amber-400/70"
                    : ""
                } ${!t.is_active ? "opacity-75" : ""}`}
              >
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-medium text-gray-900 dark:text-gray-100 truncate">
                        {t.nome}
                      </p>
                      {!t.is_active ? (
                        <span className="text-[10px] uppercase tracking-wide text-gray-500 border border-gray-300 dark:border-neutral-600 rounded px-1.5 py-0.5">
                          Arquivado
                        </span>
                      ) : null}
                      {semVinculo ? (
                        <span className="text-[10px] uppercase tracking-wide text-amber-700 dark:text-amber-400">
                          Sem procedimentos
                        </span>
                      ) : null}
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-gray-500">
                      <span>{t.tipo === "interativo" ? "TCLE Interativo" : "Termo simples"}</span>
                      <span>{t.obrigatorio ? "Obrigatório" : "Informativo"}</span>
                      <button
                        type="button"
                        className="underline-offset-2 hover:underline"
                        onClick={() => onToggleProcedimentos(aberto ? null : t.id)}
                      >
                        {n} procedimento{n === 1 ? "" : "s"}
                      </button>
                      <span>{t.versao_atual?.versao ? `v${t.versao_atual.versao}` : "Sem versão"}</span>
                    </div>
                  </div>
                  <TermoAcoesMenu termo={t} onAction={onAction} />
                </div>
                {aberto ? (
                  <ul className="mt-2 ml-1 text-xs text-gray-600 dark:text-gray-300 space-y-0.5">
                    {(t.procedimentos || []).length === 0 ? (
                      <li>Nenhum procedimento vinculado.</li>
                    ) : (
                      (t.procedimentos || []).map((p) => <li key={p.id}>· {p.nome}</li>)
                    )}
                  </ul>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
      <EntityListLoadMore
        page={page}
        totalPages={totalPages}
        pageSize={pageSize}
        totalCount={totalCount}
        onPageChange={onPageChange}
      />
    </>
  );
}
