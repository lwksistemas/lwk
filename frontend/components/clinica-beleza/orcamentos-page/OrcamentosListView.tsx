"use client";

import type { ReactNode } from "react";
import { Ban, CheckCircle2, CircleDollarSign, Clock, Filter, Wallet, X } from "lucide-react";
import { EntityListLoadMore } from "@/components/clinica-beleza/EntityListLoadMore";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { PacienteAvatar } from "@/components/clinica-beleza/PacienteAvatar";
import type { ClinicaProfessionalOption } from "@/lib/clinica-beleza-cadastros-api";
import { entityName } from "@/lib/clinica-beleza-entities";
import { FORM_INPUT_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { toUpperCase } from "@/lib/format-br";
import { OrcamentoAcoesMenu } from "./OrcamentoAcoesMenu";
import { OrcamentoSituacaoBadges, OrcamentosListTable } from "./OrcamentosListTable";
import {
  PAGE_SIZE_OPTIONS,
  emptyMessageOrcamentos,
  formatDataValidade,
  type OrcamentoListAction,
  type OrcamentoLista,
  type OrcamentosIndicador,
  type OrcamentosPeriodo,
  type OrcamentosResumo,
  type OrcamentosVista,
} from "./orcamentos-page-utils";

interface OrcamentosListViewProps {
  orcamentos: OrcamentoLista[];
  loading: boolean;
  page: number;
  totalPages: number;
  totalCount: number;
  pageSize: number;
  onPageSizeChange: (n: number) => void;
  onPageChange: (page: number) => void;
  busca: string;
  onBusca: (v: string) => void;
  profissionais: ClinicaProfessionalOption[];
  filtroProfissionalId: number | null;
  onFiltroProfissional: (id: number | null) => void;
  periodo: OrcamentosPeriodo;
  onPeriodo: (periodo: OrcamentosPeriodo) => void;
  periodoInicio: string;
  periodoFim: string;
  onPeriodoInicio: (valor: string) => void;
  onPeriodoFim: (valor: string) => void;
  filtrosAbertos: boolean;
  onToggleFiltros: () => void;
  filtrosAvancadosCount: number;
  temFiltrosAtivos: boolean;
  onLimparFiltros: () => void;
  resumo?: OrcamentosResumo;
  indicadorAtivo: OrcamentosIndicador;
  onIndicador: (ind: Exclude<OrcamentosIndicador, null>) => void;
  vista: OrcamentosVista;
  erro?: string | null;
  acessoClinico?: boolean;
  onNovoOrcamento: () => void;
  onVisualizar: (o: OrcamentoLista) => void;
  onMenuAction: (action: OrcamentoListAction, o: OrcamentoLista) => void;
}

function IndicadorCard({
  label,
  value,
  icon,
  tone,
  ativo,
  onClick,
}: {
  label: string;
  value: ReactNode;
  icon: ReactNode;
  tone: "pink" | "green" | "money" | "debt";
  ativo?: boolean;
  onClick?: () => void;
}) {
  const toneCls =
    tone === "pink"
      ? "text-[var(--cb-primary,#8B3D52)] bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_12%,white)] dark:bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_25%,transparent)]"
      : tone === "green" || tone === "money"
        ? "text-emerald-700 bg-emerald-50 dark:text-emerald-300 dark:bg-emerald-950/40"
        : "text-red-700 bg-red-50 dark:text-red-300 dark:bg-red-950/40";

  const shell = `rounded-xl border bg-white dark:bg-neutral-900 px-3 py-2 inline-flex items-center gap-2 w-auto max-w-full ${
    ativo ? "border-gray-900 dark:border-gray-100 shadow-sm" : "border-gray-200 dark:border-neutral-700"
  } ${onClick ? "hover:border-gray-300 dark:hover:border-neutral-500 transition-colors text-left cursor-pointer" : ""}`;

  const body = (
    <>
      <span className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${toneCls}`}>
        {icon}
      </span>
      <span className="inline-flex items-baseline gap-1.5 min-w-0">
        <span className="text-xs sm:text-sm text-gray-600 dark:text-gray-300 whitespace-nowrap">{label}</span>
        <span className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100 tabular-nums whitespace-nowrap">
          {value}
        </span>
      </span>
    </>
  );

  if (onClick) {
    return (
      <button type="button" onClick={onClick} aria-pressed={Boolean(ativo)} className={shell}>
        {body}
      </button>
    );
  }
  return <div className={shell}>{body}</div>;
}

export function OrcamentosListView({
  orcamentos,
  loading,
  page,
  totalPages,
  totalCount,
  pageSize,
  onPageSizeChange,
  onPageChange,
  busca,
  onBusca,
  profissionais,
  filtroProfissionalId,
  onFiltroProfissional,
  periodo,
  onPeriodo,
  periodoInicio,
  periodoFim,
  onPeriodoInicio,
  onPeriodoFim,
  filtrosAbertos,
  onToggleFiltros,
  filtrosAvancadosCount,
  temFiltrosAtivos,
  onLimparFiltros,
  resumo,
  indicadorAtivo,
  onIndicador,
  vista,
  erro,
  acessoClinico = true,
  onNovoOrcamento,
  onVisualizar,
  onMenuAction,
}: OrcamentosListViewProps) {
  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Orçamentos"
        subtitle="Gerencie os orçamentos da clínica"
        onNew={onNovoOrcamento}
        newLabel="Novo orçamento"
      />
      <ClinicaBelezaPageContent>
        <div className="flex flex-wrap items-stretch gap-2 mb-3">
          <IndicadorCard
            label="Pendentes"
            value={resumo?.pendentes ?? 0}
            icon={<Clock size={15} />}
            tone="pink"
            ativo={indicadorAtivo === "pendentes"}
            onClick={() => onIndicador("pendentes")}
          />
          <IndicadorCard
            label="Aceitos"
            value={resumo?.aceitos ?? 0}
            icon={<CheckCircle2 size={15} />}
            tone="green"
            ativo={indicadorAtivo === "aceitos"}
            onClick={() => onIndicador("aceitos")}
          />
          <IndicadorCard
            label="Recusados"
            value={resumo?.recusados ?? 0}
            icon={<Ban size={15} />}
            tone="debt"
            ativo={indicadorAtivo === "recusados"}
            onClick={() => onIndicador("recusados")}
          />
          <IndicadorCard
            label="Total em aberto"
            value={formatCurrency(resumo?.total_em_aberto ?? 0)}
            icon={<Wallet size={15} />}
            tone="pink"
          />
          <IndicadorCard
            label="Total aceito"
            value={formatCurrency(resumo?.total_aceito ?? 0)}
            icon={<CircleDollarSign size={15} />}
            tone="money"
          />
        </div>

        <div className="mb-3 rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2.5 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={busca}
              onChange={(e) => onBusca(e.target.value)}
              className={`${FORM_INPUT_CLASS} flex-1 min-w-[14rem] sm:min-w-[18rem]`}
              placeholder="Pesquisar cliente, CPF, telefone ou nº do orçamento…"
            />
            <select
              value={filtroProfissionalId ?? ""}
              onChange={(e) => onFiltroProfissional(e.target.value ? Number(e.target.value) : null)}
              className={`${FORM_INPUT_CLASS} w-full sm:w-auto sm:min-w-[11rem]`}
              aria-label="Profissional"
            >
              <option value="">Todos os profissionais</option>
              {profissionais.map((p) => (
                <option key={p.id} value={p.id}>
                  {entityName(p)}
                </option>
              ))}
            </select>
            <select
              value={periodo}
              onChange={(e) => onPeriodo(e.target.value as OrcamentosPeriodo)}
              className={`${FORM_INPUT_CLASS} w-full sm:w-auto sm:min-w-[10rem]`}
              aria-label="Período"
            >
              <option value="hoje">Hoje</option>
              <option value="mes_atual">Mês atual</option>
              <option value="mes_passado">Mês passado</option>
              <option value="periodo">Por período</option>
              <option value="historico">Todos os períodos</option>
            </select>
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
            {temFiltrosAtivos ? (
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

          {filtrosAbertos || periodo === "periodo" ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-2 border-t border-gray-100 dark:border-neutral-800">
              <label className="text-xs text-gray-500 dark:text-gray-400 space-y-1">
                <span>Data início</span>
                <input
                  type="date"
                  value={periodoInicio}
                  onChange={(e) => {
                    onPeriodoInicio(e.target.value);
                    if (periodo !== "periodo") onPeriodo("periodo");
                  }}
                  className={FORM_INPUT_CLASS}
                />
              </label>
              <label className="text-xs text-gray-500 dark:text-gray-400 space-y-1">
                <span>Data fim</span>
                <input
                  type="date"
                  value={periodoFim}
                  onChange={(e) => {
                    onPeriodoFim(e.target.value);
                    if (periodo !== "periodo") onPeriodo("periodo");
                  }}
                  className={FORM_INPUT_CLASS}
                />
              </label>
            </div>
          ) : null}
        </div>

        {erro ? (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100"
          >
            {erro}
          </div>
        ) : null}

        <div className="rounded-xl bg-white/80 dark:bg-neutral-800/80 border border-gray-200 dark:border-neutral-700 shadow-sm overflow-visible w-full max-w-full min-w-0">
          {loading ? (
            <div className="text-center py-16 text-gray-500 dark:text-gray-400">Carregando...</div>
          ) : erro ? (
            <div className="p-10 text-center text-sm text-amber-800 dark:text-amber-200">
              Não foi possível carregar os orçamentos. Tente novamente ou limpe os filtros.
            </div>
          ) : orcamentos.length === 0 ? (
            <div className="p-10 text-center text-gray-500 dark:text-gray-400 text-sm">
              {emptyMessageOrcamentos({
                vista,
                search: busca,
                profissionalId: filtroProfissionalId,
              })}
            </div>
          ) : (
            <>
              <div className="hidden sm:block max-w-full min-w-0">
                <OrcamentosListTable
                  orcamentos={orcamentos}
                  acessoClinico={acessoClinico}
                  onVisualizar={onVisualizar}
                  onMenuAction={onMenuAction}
                />
              </div>
              <ul className="sm:hidden divide-y divide-gray-100 dark:divide-neutral-700">
                {orcamentos.map((o) => (
                  <li key={o.id} className="flex items-center gap-1 pr-1">
                    <button
                      type="button"
                      onClick={() => onVisualizar(o)}
                      className="flex-1 flex items-center gap-3 px-3 py-2.5 text-left min-w-0"
                    >
                      <PacienteAvatar fotoUrl={o.patient_foto_url} name={o.patient_name} size="sm" />
                      <div className="min-w-0 flex-1 space-y-1">
                        <p
                          className="font-medium text-gray-900 dark:text-gray-100 truncate uppercase text-[13px]"
                          title={o.patient_name || undefined}
                        >
                          <span className="font-mono text-[11px] text-gray-500 mr-1.5 normal-case">
                            Nº {o.id}
                          </span>
                          {toUpperCase(o.patient_name)}
                        </p>
                        <p className="text-xs text-gray-500 truncate">
                          {formatCurrency(o.valor_total)} · até {formatDataValidade(o.data_validade)}
                        </p>
                        <OrcamentoSituacaoBadges orcamento={o} />
                      </div>
                    </button>
                    <OrcamentoAcoesMenu orcamento={o} acessoClinico={acessoClinico} onAction={onMenuAction} />
                  </li>
                ))}
              </ul>
            </>
          )}

          <div className="px-3 sm:px-4 py-2.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-t border-gray-100 dark:border-neutral-700">
            <EntityListLoadMore
              page={page}
              totalPages={totalPages}
              totalCount={totalCount}
              pageSize={pageSize}
              loading={loading}
              onPageChange={onPageChange}
              itemLabel="orçamentos"
            />
            <label className="inline-flex items-center gap-2 text-xs text-gray-500 shrink-0">
              Por página
              <select
                value={pageSize}
                onChange={(e) => onPageSizeChange(Number(e.target.value))}
                className="text-sm border border-gray-200 dark:border-neutral-600 rounded-lg px-2 py-1.5 bg-white dark:bg-neutral-800"
              >
                {PAGE_SIZE_OPTIONS.map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
      </ClinicaBelezaPageContent>
    </>
  );
}
