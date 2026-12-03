"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Copy, Eye, FileText, MoreVertical, Pencil, Power, Trash2 } from "lucide-react";
import { EntityListLoadMore } from "@/components/clinica-beleza/EntityListLoadMore";
import type { DocumentTemplateItem, DocumentTemplateResumo } from "@/lib/clinica-beleza-api";
import { FORM_INPUT_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";
import {
  emptyTemplatesMessage,
  formatTemplateUpdatedAt,
  TEMPLATE_FILTER_TIPO_OPTIONS,
  TEMPLATE_SITUACAO_OPTIONS,
  templateTipoLabel,
  type TemplateIndicador,
  type TemplateListAction,
  type TemplateSituacaoFiltro,
} from "./templates-page-utils";

function TemplateAcoesMenu({
  template,
  onAction,
}: {
  template: DocumentTemplateItem;
  onAction: (action: TemplateListAction, t: DocumentTemplateItem) => void;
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

  const item = (action: TemplateListAction, label: string, icon: ReactNode, danger = false) => (
    <button
      type="button"
      key={action}
      className={`w-full flex items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-neutral-800 ${
        danger ? "text-red-600" : "text-gray-800 dark:text-gray-100"
      }`}
      onClick={() => {
        setOpen(false);
        onAction(action, template);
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
          {item("editar", "Editar", <Pencil size={14} />)}
          {item("duplicar", "Duplicar modelo", <Copy size={14} />)}
          {template.is_active
            ? item("inativar", "Inativar", <Power size={14} />)
            : item("ativar", "Ativar", <Power size={14} />)}
          {item("excluir", "Excluir", <Trash2 size={14} />, true)}
        </div>
      ) : null}
    </div>
  );
}

interface Props {
  busca: string;
  onBuscaChange: (v: string) => void;
  filtroTipo: string;
  onFiltroTipoChange: (v: string) => void;
  situacao: TemplateSituacaoFiltro;
  onSituacaoChange: (v: TemplateSituacaoFiltro) => void;
  indicador: TemplateIndicador;
  onIndicador: (v: TemplateIndicador) => void;
  onLimparFiltros: () => void;
  resumo: DocumentTemplateResumo | null;
  templates: DocumentTemplateItem[];
  loading: boolean;
  page: number;
  totalPages: number;
  pageSize: number;
  totalCount: number;
  onPageChange: (page: number) => void;
  onAction: (action: TemplateListAction, t: DocumentTemplateItem) => void;
  onVisualizar: (t: DocumentTemplateItem) => void;
}

export function TemplatesListView({
  busca,
  onBuscaChange,
  filtroTipo,
  onFiltroTipoChange,
  situacao,
  onSituacaoChange,
  indicador,
  onIndicador,
  onLimparFiltros,
  resumo,
  templates,
  loading,
  page,
  totalPages,
  pageSize,
  totalCount,
  onPageChange,
  onAction,
  onVisualizar,
}: Props) {
  const temFiltros = Boolean(busca || filtroTipo || situacao !== "ativos" || indicador);

  const indicadores: { key: TemplateIndicador; label: string; value: number }[] = [
    { key: "total", label: "Total de modelos", value: resumo?.total ?? 0 },
    { key: "ativos", label: "Ativos", value: resumo?.ativos ?? 0 },
    { key: "inativos", label: "Inativos", value: resumo?.inativos ?? 0 },
  ];

  return (
    <>
      <div className="flex flex-wrap gap-2 mb-4">
        {indicadores.map((card) => {
          const ativo = indicador === card.key;
          return (
            <button
              key={card.key}
              type="button"
              onClick={() => onIndicador(ativo ? null : card.key)}
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm transition-colors ${
                ativo
                  ? "border-[var(--cb-primary,#8B3D52)] bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_12%,transparent)] text-[var(--cb-primary,#8B3D52)]"
                  : "border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-800"
              }`}
            >
              <span>{card.label}</span>
              <span className="font-semibold tabular-nums">{card.value}</span>
            </button>
          );
        })}
      </div>

      <div className="mb-4 flex flex-col sm:flex-row sm:flex-wrap gap-2 sm:items-center">
        <input
          value={busca}
          onChange={(e) => onBuscaChange(e.target.value)}
          className={`${FORM_INPUT_CLASS} w-full sm:flex-1 sm:min-w-[14rem]`}
          placeholder="Pesquisar modelo por nome…"
        />
        <select
          value={filtroTipo}
          onChange={(e) => onFiltroTipoChange(e.target.value)}
          className={`${FORM_INPUT_CLASS} w-full sm:w-auto sm:min-w-[10rem]`}
        >
          {TEMPLATE_FILTER_TIPO_OPTIONS.map((opt) => (
            <option key={opt.value || "all"} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        <select
          value={situacao}
          onChange={(e) => onSituacaoChange(e.target.value as TemplateSituacaoFiltro)}
          className={`${FORM_INPUT_CLASS} w-full sm:w-auto sm:min-w-[9rem]`}
        >
          {TEMPLATE_SITUACAO_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        {temFiltros ? (
          <button
            type="button"
            onClick={onLimparFiltros}
            className="text-sm text-gray-600 dark:text-gray-300 underline-offset-2 hover:underline px-1 py-2"
          >
            Limpar filtros
          </button>
        ) : null}
      </div>

      {loading ? (
        <div className="text-center py-12 text-gray-500 dark:text-gray-400">Carregando…</div>
      ) : templates.length === 0 ? (
        <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-8 text-center text-gray-500 dark:text-gray-400">
          {emptyTemplatesMessage({ busca, tipo: filtroTipo, situacao })}
        </div>
      ) : (
        <ul className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          {templates.map((t) => (
            <li
              key={t.id}
              className={`rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-4 py-3 h-full ${
                !t.is_active ? "opacity-80" : ""
              }`}
            >
              <div className="flex items-start gap-3">
                <div
                  className="mt-0.5 shrink-0 w-9 h-9 rounded-lg flex items-center justify-center"
                  style={{
                    backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 12%, transparent)",
                    color: "var(--cb-primary, #8B3D52)",
                  }}
                >
                  <FileText size={16} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-gray-900 dark:text-gray-100 truncate">
                        {t.nome}
                      </p>
                      <p className="mt-0.5 text-xs text-gray-500">
                        {templateTipoLabel(t.tipo)}
                        <span className="mx-1.5 text-gray-300 dark:text-neutral-600">·</span>
                        Atualizado em {formatTemplateUpdatedAt(t.updated_at)}
                      </p>
                      {t.descricao ? (
                        <p className="mt-1 text-xs text-gray-500 line-clamp-2">{t.descricao}</p>
                      ) : null}
                    </div>
                    <span
                      className={`shrink-0 text-[10px] uppercase tracking-wide rounded-full px-2 py-0.5 font-medium ${
                        t.is_active
                          ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300"
                          : "bg-gray-100 text-gray-600 dark:bg-neutral-800 dark:text-gray-300"
                      }`}
                    >
                      {t.is_active ? "Ativo" : "Inativo"}
                    </span>
                  </div>
                  <div className="mt-3 flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => onVisualizar(t)}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-200 dark:border-neutral-600 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-800"
                    >
                      <Eye size={13} />
                      Visualizar
                    </button>
                    <div className="ml-auto">
                      <TemplateAcoesMenu template={t} onAction={onAction} />
                    </div>
                  </div>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}

      <EntityListLoadMore
        page={page}
        totalPages={totalPages}
        totalCount={totalCount}
        pageSize={pageSize}
        onPageChange={onPageChange}
      />
    </>
  );
}
