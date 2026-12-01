"use client";

import { useMemo, useState } from "react";
import { Info, Play, Trash2 } from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ConsultaPagamentoButton } from "@/components/clinica-beleza/consultas/ConsultaPagamentoButton";
import { ConsultaStatusBadge } from "@/components/clinica-beleza/consultas/ConsultaStatusBadge";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { formatConsultaListDate } from "@/components/clinica-beleza/consultas-page/consultas-page-utils";
import { CLINICA_CONSULTA_STATUS_LABEL } from "@/lib/clinica-beleza-constants";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import {
  consultaProcedimentoLabel,
  prontuarioConsultaAtualAcoes,
} from "./prontuario-consultas-utils";
import {
  PRONTUARIO_FILTRO_SELECT_CLASS,
  ProntuarioFiltrosPainel,
  contarFiltrosAtivos,
} from "./ProntuarioFiltrosPainel";
import { formatarDataCurtaBr } from "./prontuario-utils";
import {
  RESUMO_FILTROS_VAZIOS,
  buildProntuarioResumoKpis,
  filtrarConsultasResumo,
  procedimentosDoHistorico,
  profissionaisDoHistorico,
  type ProntuarioResumoFiltros,
  type ResumoPeriodoFiltro,
} from "./prontuario-resumo-utils";

interface ProntuarioResumoSectionProps {
  consultas: Consulta[];
  loading: boolean;
  iniciandoId: number | null;
  excluindoId: number | null;
  recebendoId: number | null;
  mostrarFinanceiro?: boolean;
  onAbrirConsulta: (consultaId: number) => void;
  onIniciarConsulta: (consulta: Consulta) => void;
  onReceberConsulta: (consulta: Consulta) => void;
  onExcluirConsulta: (consulta: Consulta) => void;
}

type KpiTone = "neutral" | "green" | "amber";

function KpiCard({
  label,
  value,
  hint,
  tone = "neutral",
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: KpiTone;
}) {
  const shell =
    tone === "green"
      ? "border-emerald-200/80 bg-emerald-50/70 dark:border-emerald-900/50 dark:bg-emerald-950/30"
      : tone === "amber"
        ? "border-amber-200/80 bg-amber-50/70 dark:border-amber-900/50 dark:bg-amber-950/30"
        : "border-gray-200/90 bg-white dark:border-neutral-800 dark:bg-neutral-900";
  const labelTone =
    tone === "green"
      ? "text-emerald-800/80 dark:text-emerald-200/80"
      : tone === "amber"
        ? "text-amber-800/80 dark:text-amber-200/80"
        : "text-gray-500 dark:text-gray-400";
  const valueTone =
    tone === "green"
      ? "text-emerald-950 dark:text-emerald-100"
      : tone === "amber"
        ? "text-amber-950 dark:text-amber-100"
        : "text-gray-900 dark:text-gray-50";
  const infoTone =
    tone === "green"
      ? "text-emerald-700/80 hover:text-emerald-900 dark:text-emerald-300/80 dark:hover:text-emerald-100"
      : tone === "amber"
        ? "text-amber-700/80 hover:text-amber-900 dark:text-amber-300/80 dark:hover:text-amber-100"
        : "text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-300";

  return (
    <div className={`min-w-0 rounded-xl border px-2.5 py-2 ${shell}`}>
      <div className="flex items-center gap-1">
        <p className={`min-w-0 truncate text-[10px] font-medium uppercase tracking-wide ${labelTone}`}>
          {label}
        </p>
        {hint ? (
          <span
            className={`inline-flex shrink-0 rounded-full p-0.5 ${infoTone}`}
            title={hint}
            aria-label={hint}
          >
            <Info size={12} strokeWidth={2.25} aria-hidden />
          </span>
        ) : null}
      </div>
      <p className={`mt-0.5 truncate text-sm font-bold tabular-nums ${valueTone}`}>{value}</p>
    </div>
  );
}

function ProcedimentoCell({ texto }: { texto: string }) {
  const [aberto, setAberto] = useState(false);
  const longo = texto.length > 48;
  return (
    <div className="min-w-0">
      <p
        className={`leading-snug text-gray-800 dark:text-gray-200 ${aberto ? "" : "line-clamp-2"}`}
        title={texto}
      >
        {texto}
      </p>
      {longo ? (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            setAberto((v) => !v);
          }}
          className="mt-0.5 text-[11px] font-semibold"
          style={{ color: "var(--cb-primary, #8B3D52)" }}
        >
          {aberto ? "Recolher" : "Ver completo"}
        </button>
      ) : null}
    </div>
  );
}

function AcoesConsulta({
  consulta,
  todas,
  iniciando,
  excluindo,
  onAbrir,
  onIniciar,
  onExcluir,
}: {
  consulta: Consulta;
  todas: Consulta[];
  iniciando: boolean;
  excluindo: boolean;
  onAbrir: (id: number) => void;
  onIniciar: (consulta: Consulta) => void;
  onExcluir: (consulta: Consulta) => void;
}) {
  const acoes = prontuarioConsultaAtualAcoes(consulta, todas);
  const btn =
    "inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-xs font-medium whitespace-nowrap disabled:opacity-50";
  return (
    <div className="flex flex-wrap items-center justify-end gap-1.5">
      {acoes.podeExcluir && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onExcluir(consulta);
          }}
          disabled={excluindo || iniciando}
          className={`${btn} border border-red-300 dark:border-red-700 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20`}
        >
          <Trash2 size={12} />
          {excluindo ? "Excluindo…" : "Excluir"}
        </button>
      )}
      {acoes.podeIniciar && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onIniciar(consulta);
          }}
          disabled={iniciando || excluindo}
          className={`${btn} text-white`}
          style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
        >
          <Play size={12} />
          {iniciando ? "Iniciando…" : "Iniciar"}
        </button>
      )}
      {acoes.mostrarContinuar && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onAbrir(consulta.id);
          }}
          className={`${btn} text-white`}
          style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
        >
          <Play size={12} />
          Continuar
        </button>
      )}
      {!acoes.podeIniciar && !acoes.mostrarContinuar && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onAbrir(consulta.id);
          }}
          className={`${btn} text-white`}
          style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
        >
          Abrir
        </button>
      )}
    </div>
  );
}

export function ProntuarioResumoSection({
  consultas,
  loading,
  iniciandoId,
  excluindoId,
  recebendoId,
  mostrarFinanceiro = false,
  onAbrirConsulta,
  onIniciarConsulta,
  onReceberConsulta,
  onExcluirConsulta,
}: ProntuarioResumoSectionProps) {
  const [filtros, setFiltros] = useState<ProntuarioResumoFiltros>(RESUMO_FILTROS_VAZIOS);

  const profissionais = useMemo(() => profissionaisDoHistorico(consultas), [consultas]);
  const procedimentos = useMemo(() => procedimentosDoHistorico(consultas), [consultas]);
  const lista = useMemo(() => filtrarConsultasResumo(consultas, filtros), [consultas, filtros]);
  const qtdFiltrosAtivos = contarFiltrosAtivos(filtros);
  const filtrosAtivos = qtdFiltrosAtivos > 0;
  const kpis = useMemo(
    () => buildProntuarioResumoKpis(filtrosAtivos ? lista : consultas),
    [consultas, lista, filtrosAtivos],
  );
  const escopoIndicadores = filtrosAtivos
    ? `Indicadores do filtro (${lista.length} de ${consultas.length})`
    : "Indicadores de todo o histórico";

  if (loading) {
    return (
      <div className="py-16 text-center text-sm text-gray-500 dark:text-gray-400">
        Carregando consultas...
      </div>
    );
  }

  if (consultas.length === 0) {
    return (
      <ClinicaBelezaPanel className="p-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Nenhum atendimento ainda. Agende na Agenda para iniciar.
        Fotos e demais registros entram somente dentro do atendimento.
      </ClinicaBelezaPanel>
    );
  }

  return (
    <div className="space-y-4">
      <p className="text-xs font-medium text-gray-500 dark:text-gray-400">{escopoIndicadores}</p>

      <section
        className={`grid gap-2 ${
          mostrarFinanceiro
            ? "grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-7"
            : "grid-cols-2 sm:grid-cols-3 lg:grid-cols-5"
        }`}
      >
        <KpiCard label="Total" value={String(kpis.total)} />
        <KpiCard
          label="Finalizados"
          value={String(kpis.finalizados)}
          hint={kpis.retornos > 0 ? `Inclui ${kpis.retornos} retorno(s)` : undefined}
        />
        <KpiCard
          label="Retornos"
          value={String(kpis.retornos)}
          hint="Já incluídos em Finalizados"
        />
        <KpiCard label="Cancelados" value={String(kpis.cancelados)} />
        <KpiCard
          label="Último atendimento"
          value={formatarDataCurtaBr(kpis.ultimoEm) || "—"}
          hint="Somente realizados"
        />
        {mostrarFinanceiro ? (
          <>
            <KpiCard
              label="Total recebido"
              value={formatCurrency(kpis.totalRecebido)}
              tone="green"
              hint="Valores efetivamente recebidos (após descontos e estornos). A coluna Valor da tabela mostra o valor do atendimento."
            />
            <KpiCard
              label="A receber"
              value={formatCurrency(kpis.aReceber)}
              tone="amber"
              hint="Somente obrigações financeiras válidas (exclui cancelados)."
            />
          </>
        ) : null}
      </section>

      <ProntuarioFiltrosPainel
        ativos={qtdFiltrosAtivos}
        onLimpar={() => setFiltros(RESUMO_FILTROS_VAZIOS)}
        resumo={
          <span className="font-medium">
            {lista.length} atendimento{lista.length === 1 ? "" : "s"}
            {filtrosAtivos ? ` (de ${consultas.length})` : " no histórico"}
          </span>
        }
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="block min-w-0 text-xs font-medium text-gray-500 dark:text-gray-400">
            Período
            <select
              className={`${PRONTUARIO_FILTRO_SELECT_CLASS} mt-1`}
              value={filtros.periodo}
              onChange={(e) =>
                setFiltros((f) => ({ ...f, periodo: e.target.value as ResumoPeriodoFiltro }))
              }
            >
              <option value="">Todo o histórico</option>
              <option value="30">Últimos 30 dias</option>
              <option value="90">Últimos 90 dias</option>
              <option value="365">Último ano</option>
            </select>
          </label>
          <label className="block min-w-0 text-xs font-medium text-gray-500 dark:text-gray-400">
            Profissional
            <select
              className={`${PRONTUARIO_FILTRO_SELECT_CLASS} mt-1`}
              value={filtros.profissional}
              onChange={(e) => setFiltros((f) => ({ ...f, profissional: e.target.value }))}
            >
              <option value="">Todos</option>
              {profissionais.map((nome) => (
                <option key={nome} value={nome}>
                  {nome}
                </option>
              ))}
            </select>
          </label>
          <label className="block min-w-0 text-xs font-medium text-gray-500 dark:text-gray-400">
            Procedimento
            <select
              className={`${PRONTUARIO_FILTRO_SELECT_CLASS} mt-1`}
              value={filtros.procedimento}
              onChange={(e) => setFiltros((f) => ({ ...f, procedimento: e.target.value }))}
            >
              <option value="">Todos</option>
              {procedimentos.map((nome) => (
                <option key={nome} value={nome}>
                  {nome}
                </option>
              ))}
            </select>
          </label>
          <label className="block min-w-0 text-xs font-medium text-gray-500 dark:text-gray-400">
            Status
            <select
              className={`${PRONTUARIO_FILTRO_SELECT_CLASS} mt-1`}
              value={filtros.status}
              onChange={(e) => setFiltros((f) => ({ ...f, status: e.target.value }))}
            >
              <option value="">Todos</option>
              <option value="IN_PROGRESS">{CLINICA_CONSULTA_STATUS_LABEL.IN_PROGRESS}</option>
              <option value="RECEBER">{CLINICA_CONSULTA_STATUS_LABEL.RECEBER}</option>
              <option value="SCHEDULED">{CLINICA_CONSULTA_STATUS_LABEL.SCHEDULED}</option>
              <option value="COMPLETED">{CLINICA_CONSULTA_STATUS_LABEL.COMPLETED}</option>
              <option value="RETORNO">Retorno</option>
              <option value="CANCELLED">{CLINICA_CONSULTA_STATUS_LABEL.CANCELLED}</option>
            </select>
          </label>
        </div>
      </ProntuarioFiltrosPainel>

      <section className="overflow-hidden rounded-2xl border border-gray-200/90 bg-white shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
        <div className="max-h-[min(70vh,40rem)] overflow-auto">
          <table className="w-full border-separate border-spacing-0 text-sm">
            <thead className="sticky top-0 z-20 border-b border-gray-200 shadow-sm dark:border-neutral-700 [&>tr>th]:bg-gray-50 dark:[&>tr>th]:bg-neutral-800">
              <tr>
                <th className="bg-gray-50 px-4 py-3 text-left font-semibold dark:bg-neutral-800">Nº</th>
                <th className="bg-gray-50 px-4 py-3 text-left font-semibold dark:bg-neutral-800">Data</th>
                <th className="hidden bg-gray-50 px-4 py-3 text-left font-semibold dark:bg-neutral-800 sm:table-cell">
                  Profissional
                </th>
                <th className="bg-gray-50 px-4 py-3 text-left font-semibold dark:bg-neutral-800">
                  Procedimento
                </th>
                <th className="hidden bg-gray-50 px-4 py-3 text-right font-semibold dark:bg-neutral-800 md:table-cell">
                  Valor
                </th>
                <th className="bg-gray-50 px-4 py-3 text-left font-semibold dark:bg-neutral-800">
                  Pagamento
                </th>
                <th className="bg-gray-50 px-4 py-3 text-left font-semibold dark:bg-neutral-800">
                  Status
                </th>
                <th className="bg-gray-50 px-4 py-3 dark:bg-neutral-800" />
              </tr>
            </thead>
            <tbody>
              {lista.length === 0 ? (
                <tr>
                  <td
                    colSpan={8}
                    className="px-4 py-10 text-center text-sm text-gray-500 dark:text-gray-400"
                  >
                    Nenhum atendimento com esses filtros.
                  </td>
                </tr>
              ) : (
                lista.map((c) => {
                  const acoes = prontuarioConsultaAtualAcoes(c, consultas);
                  const procedimento = consultaProcedimentoLabel(c);
                  return (
                    <tr
                      key={c.id}
                      onClick={() => onAbrirConsulta(c.id)}
                      className={`cursor-pointer border-b border-gray-100 hover:bg-gray-50 dark:border-neutral-800 dark:hover:bg-neutral-800/50 ${
                        c.status === "IN_PROGRESS"
                          ? "bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_6%,transparent)]"
                          : ""
                      }`}
                    >
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-semibold text-gray-700 dark:text-gray-300">
                        {c.numero ? `#${c.numero}` : "—"}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-gray-600 dark:text-gray-400">
                        {formatConsultaListDate(c.data_inicio || c.appointment_date)}
                      </td>
                      <td className="hidden px-4 py-3 text-gray-700 dark:text-gray-300 sm:table-cell">
                        {c.professional_name || "—"}
                      </td>
                      <td className="max-w-[240px] px-4 py-3">
                        <ProcedimentoCell texto={procedimento} />
                        {acoes.bloqueadaPorOutraEmAndamento && (
                          <span className="mt-0.5 block text-xs text-amber-700 dark:text-amber-400">
                            Finalize a consulta em andamento antes de iniciar esta.
                          </span>
                        )}
                      </td>
                      <td className="hidden whitespace-nowrap px-4 py-3 text-right font-medium md:table-cell">
                        {formatCurrency(Number(c.valor_pagamento ?? c.valor_consulta) || 0)}
                        {c.payment_status === "PARTIAL" && Number(c.valor_restante ?? 0) > 0 && (
                          <span className="block text-xs font-normal text-orange-600 dark:text-orange-400">
                            Falta {formatCurrency(Number(c.valor_restante))}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <ConsultaPagamentoButton
                          consulta={c}
                          onReceber={onReceberConsulta}
                          size="sm"
                          loading={recebendoId === c.id}
                        />
                      </td>
                      <td className="px-4 py-3">
                        <ConsultaStatusBadge consulta={c} />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <AcoesConsulta
                          consulta={c}
                          todas={consultas}
                          iniciando={iniciandoId === c.id}
                          excluindo={excluindoId === c.id}
                          onAbrir={onAbrirConsulta}
                          onIniciar={onIniciarConsulta}
                          onExcluir={onExcluirConsulta}
                        />
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        Para incluir fotos, evolução ou documentos, abra a consulta atual.
      </p>
    </div>
  );
}
