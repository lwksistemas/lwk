"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  CheckCircle2,
  ClipboardCheck,
  Copy,
  Eye,
  File,
  FileText,
  Filter,
  FlaskConical,
  MoreVertical,
  Pencil,
  Pill,
  Power,
  PowerOff,
  Trash2,
  X,
} from "lucide-react";
import { EntityListLoadMore } from "@/components/clinica-beleza/EntityListLoadMore";
import type { DocumentTemplateItem, DocumentTemplateResumo } from "@/lib/clinica-beleza-api";
import { FORM_INPUT_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";
import {
  emptyTemplatesMessage,
  formatTemplateUpdatedAt,
  TEMPLATE_FILTER_TIPO_OPTIONS,
  TEMPLATE_SITUACAO_OPTIONS,
  TEMPLATE_TIPO_INDICADOR_LABEL,
  templateTipoLabel,
  type TemplateListAction,
  type TemplateSituacaoFiltro,
  type TemplateSituacaoIndicador,
  type TemplateTipoIndicador,
} from "./templates-page-utils";

function IndicadorCard({
  label,
  value,
  icon,
  tone,
  ativo,
  onClick,
}: {
  label: string;
  value: number;
  icon: ReactNode;
  tone: "pink" | "green" | "muted" | "blue" | "amber" | "violet";
  ativo?: boolean;
  onClick: () => void;
}) {
  const toneCls =
    tone === "pink"
      ? "text-[var(--cb-primary,#8B3D52)] bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_12%,white)] dark:bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_25%,transparent)]"
      : tone === "green"
        ? "text-emerald-700 bg-emerald-50 dark:text-emerald-300 dark:bg-emerald-950/40"
        : tone === "blue"
          ? "text-sky-700 bg-sky-50 dark:text-sky-300 dark:bg-sky-950/40"
          : tone === "amber"
            ? "text-amber-700 bg-amber-50 dark:text-amber-300 dark:bg-amber-950/40"
            : tone === "violet"
              ? "text-violet-700 bg-violet-50 dark:text-violet-300 dark:bg-violet-950/40"
              : "text-gray-600 bg-gray-100 dark:text-gray-300 dark:bg-neutral-800";

  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={Boolean(ativo)}
      className={`rounded-xl border bg-white dark:bg-neutral-900 px-3 py-2 inline-flex items-center gap-2 w-auto max-w-full text-left cursor-pointer transition-colors hover:border-gray-300 dark:hover:border-neutral-500 ${
        ativo
          ? "border-gray-900 dark:border-gray-100 shadow-sm"
          : "border-gray-200 dark:border-neutral-700"
      }`}
    >
      <span className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${toneCls}`}>
        {icon}
      </span>
      <span className="inline-flex items-baseline gap-1.5 min-w-0">
        <span className="text-xs sm:text-sm text-gray-600 dark:text-gray-300 whitespace-nowrap">
          {label}
        </span>
        <span className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100 tabular-nums whitespace-nowrap">
          {value}
        </span>
      </span>
    </button>
  );
}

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
  situacaoIndicador: TemplateSituacaoIndicador | null;
  tipoIndicador: TemplateTipoIndicador | null;
  onToggleSituacao: (v: TemplateSituacaoIndicador) => void;
  onToggleTipo: (v: TemplateTipoIndicador) => void;
  filtrosAbertos: boolean;
  onToggleFiltros: () => void;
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
  situacaoIndicador,
  tipoIndicador,
  onToggleSituacao,
  onToggleTipo,
  filtrosAbertos,
  onToggleFiltros,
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
  const temFiltros = Boolean(busca || filtroTipo || situacao !== "todos");
  const filtrosAvancadosCount = (filtroTipo ? 1 : 0) + (situacao !== "todos" ? 1 : 0);

  return (
    <>
      <div className="flex flex-wrap items-stretch gap-2 mb-3">
        <IndicadorCard
          label="Ativos"
          value={resumo?.ativos ?? 0}
          icon={<CheckCircle2 size={15} />}
          tone="green"
          ativo={situacaoIndicador === "ativos"}
          onClick={() => onToggleSituacao("ativos")}
        />
        <IndicadorCard
          label="Inativos"
          value={resumo?.inativos ?? 0}
          icon={<PowerOff size={15} />}
          tone="muted"
          ativo={situacaoIndicador === "inativos"}
          onClick={() => onToggleSituacao("inativos")}
        />
        <IndicadorCard
          label={TEMPLATE_TIPO_INDICADOR_LABEL.receituario}
          value={resumo?.receituario ?? 0}
          icon={<Pill size={15} />}
          tone="pink"
          ativo={tipoIndicador === "receituario"}
          onClick={() => onToggleTipo("receituario")}
        />
        <IndicadorCard
          label={TEMPLATE_TIPO_INDICADOR_LABEL.pedido_exame}
          value={resumo?.pedido_exame ?? 0}
          icon={<FlaskConical size={15} />}
          tone="blue"
          ativo={tipoIndicador === "pedido_exame"}
          onClick={() => onToggleTipo("pedido_exame")}
        />
        <IndicadorCard
          label={TEMPLATE_TIPO_INDICADOR_LABEL.atestado}
          value={resumo?.atestado ?? 0}
          icon={<ClipboardCheck size={15} />}
          tone="amber"
          ativo={tipoIndicador === "atestado"}
          onClick={() => onToggleTipo("atestado")}
        />
        <IndicadorCard
          label={TEMPLATE_TIPO_INDICADOR_LABEL.documento_personalizado}
          value={resumo?.documento_personalizado ?? 0}
          icon={<File size={15} />}
          tone="violet"
          ativo={tipoIndicador === "documento_personalizado"}
          onClick={() => onToggleTipo("documento_personalizado")}
        />
      </div>

      <div className="mb-3 rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2.5 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <input
            value={busca}
            onChange={(e) => onBuscaChange(e.target.value)}
            className={`${FORM_INPUT_CLASS} flex-1 min-w-[14rem] sm:min-w-[18rem]`}
            placeholder="Pesquisar modelo por nome…"
          />
          <button
            type="button"
            onClick={onToggleFiltros}
            className={`inline-flex items-center gap-1.5 px-3 py-2.5 rounded-lg border text-sm font-medium ${
              filtrosAvancadosCount > 0 || filtrosAbertos
                ? "border-gray-400 dark:border-neutral-500 bg-gray-50 dark:bg-neutral-800 text-gray-900 dark:text-gray-100"
                : "border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-800"
            }`}
            aria-expanded={filtrosAbertos}
          >
            <Filter size={15} />
            Filtros
            {filtrosAvancadosCount > 0 ? (
              <span className="ml-0.5 inline-flex min-w-[1.25rem] h-5 items-center justify-center rounded-full bg-gray-900 dark:bg-gray-100 text-white dark:text-gray-900 text-[11px] px-1.5 tabular-nums">
                {filtrosAvancadosCount}
              </span>
            ) : null}
          </button>
          {temFiltros ? (
            <button
              type="button"
              onClick={onLimparFiltros}
              className="inline-flex items-center gap-1 px-2.5 py-2 text-xs font-medium text-gray-600 dark:text-gray-300 hover:text-gray-900 dark:hover:text-white"
            >
              <X size={13} />
              Limpar filtros
            </button>
          ) : null}
        </div>

        {filtrosAbertos ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-2 border-t border-gray-100 dark:border-neutral-800">
            <select
              value={situacao}
              onChange={(e) => onSituacaoChange(e.target.value as TemplateSituacaoFiltro)}
              className={FORM_INPUT_CLASS}
              aria-label="Situação"
            >
              {TEMPLATE_SITUACAO_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <select
              value={filtroTipo}
              onChange={(e) => onFiltroTipoChange(e.target.value)}
              className={FORM_INPUT_CLASS}
              aria-label="Tipo de documento"
            >
              {TEMPLATE_FILTER_TIPO_OPTIONS.map((opt) => (
                <option key={opt.value || "all"} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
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
