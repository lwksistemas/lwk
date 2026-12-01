"use client";

import { useMemo, useState } from "react";
import { Eye, FileText, StickyNote } from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ConsultaStatusBadge } from "@/components/clinica-beleza/consultas/ConsultaStatusBadge";
import { CLINICA_CONSULTA_STATUS_LABEL } from "@/lib/clinica-beleza-constants";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import {
  listarAtendimentosProntuario,
  numeroAtendimentoLabel,
  procedimentosConsultaLabel,
} from "./prontuario-consultas-utils";
import {
  PRONTUARIO_FILTRO_SELECT_CLASS,
  ProntuarioFiltrosPainel,
  contarFiltrosAtivos,
} from "./ProntuarioFiltrosPainel";
import { formatProntuarioDate, formatarDataCurtaBr } from "./prontuario-utils";
import {
  procedimentosDoHistorico,
  profissionaisDoHistorico,
  type ResumoPeriodoFiltro,
} from "./prontuario-resumo-utils";
import { ProntuarioAtendimentoDetalhe } from "./ProntuarioAtendimentoDetalhe";

type AtendimentoFiltros = {
  periodo: ResumoPeriodoFiltro;
  profissional: string;
  procedimento: string;
};

const FILTROS_VAZIOS: AtendimentoFiltros = {
  periodo: "",
  profissional: "",
  procedimento: "",
};

function consultaMs(c: Consulta): number {
  const raw = c.data_inicio || c.appointment_date || c.data_fim || "";
  const t = Date.parse(raw);
  return Number.isNaN(t) ? 0 : t;
}

function filtrarAtendimentos(
  consultas: Consulta[],
  filtros: AtendimentoFiltros,
  agora: Date = new Date(),
): Consulta[] {
  const dias = filtros.periodo ? Number(filtros.periodo) : 0;
  const corteMs = dias > 0 ? agora.getTime() - dias * 24 * 60 * 60 * 1000 : 0;
  const procFiltro = filtros.procedimento.trim().toLowerCase();
  const profFiltro = filtros.profissional.trim().toLowerCase();

  return consultas.filter((c) => {
    if (corteMs > 0) {
      const ms = consultaMs(c);
      if (!ms || ms < corteMs) return false;
    }
    if (profFiltro && (c.professional_name || "").trim().toLowerCase() !== profFiltro) {
      return false;
    }
    if (procFiltro) {
      const nomes = [
        ...(c.procedures_list || []).map((p) => (p.nome || "").toLowerCase()),
        (c.procedure_name || "").toLowerCase(),
      ];
      if (!nomes.some((n) => n === procFiltro || n.includes(procFiltro))) return false;
    }
    return true;
  });
}

function temNotas(c: Consulta): boolean {
  return Boolean((c.observacoes_gerais || c.protocolo_notas || "").trim());
}

interface ProntuarioAtendimentoSectionProps {
  consultas: Consulta[];
  loading: boolean;
  pacienteNome: string;
  onAbrirConsulta: (consultaId: number) => void;
}

export function ProntuarioAtendimentoSection({
  consultas,
  loading,
  pacienteNome,
  onAbrirConsulta,
}: ProntuarioAtendimentoSectionProps) {
  const [filtros, setFiltros] = useState<AtendimentoFiltros>(FILTROS_VAZIOS);
  const [detalhe, setDetalhe] = useState<Consulta | null>(null);

  const base = useMemo(() => listarAtendimentosProntuario(consultas), [consultas]);
  const profissionais = useMemo(() => profissionaisDoHistorico(base), [base]);
  const procedimentos = useMemo(() => procedimentosDoHistorico(base), [base]);
  const lista = useMemo(() => filtrarAtendimentos(base, filtros), [base, filtros]);
  const qtdFiltros = contarFiltrosAtivos(filtros);

  if (loading) {
    return (
      <ClinicaBelezaPanel className="p-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Carregando atendimentos…
      </ClinicaBelezaPanel>
    );
  }

  if (base.length === 0) {
    return (
      <ClinicaBelezaPanel className="p-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Nenhum atendimento realizado ainda. Quando a consulta for concluída, ela aparece aqui
        (mais recente → mais antigo).
      </ClinicaBelezaPanel>
    );
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-gray-500 dark:text-gray-400">
        Histórico de atendimentos concluídos. Visualização somente leitura; edição no fluxo da
        consulta.
      </p>

      <ProntuarioFiltrosPainel
        ativos={qtdFiltros}
        onLimpar={() => setFiltros(FILTROS_VAZIOS)}
        resumo={
          <span className="font-medium text-gray-700 dark:text-gray-200">
            {lista.length} atendimento{lista.length === 1 ? "" : "s"}
            {qtdFiltros > 0 ? " com os filtros atuais" : ""}
          </span>
        }
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Período
            <select
              className={`mt-1 ${PRONTUARIO_FILTRO_SELECT_CLASS}`}
              value={filtros.periodo}
              onChange={(e) =>
                setFiltros((f) => ({ ...f, periodo: e.target.value as ResumoPeriodoFiltro }))
              }
            >
              <option value="">Todos</option>
              <option value="30">Últimos 30 dias</option>
              <option value="90">Últimos 90 dias</option>
              <option value="365">Último ano</option>
            </select>
          </label>
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Profissional
            <select
              className={`mt-1 ${PRONTUARIO_FILTRO_SELECT_CLASS}`}
              value={filtros.profissional}
              onChange={(e) => setFiltros((f) => ({ ...f, profissional: e.target.value }))}
            >
              <option value="">Todos</option>
              {profissionais.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Procedimento
            <select
              className={`mt-1 ${PRONTUARIO_FILTRO_SELECT_CLASS}`}
              value={filtros.procedimento}
              onChange={(e) => setFiltros((f) => ({ ...f, procedimento: e.target.value }))}
            >
              <option value="">Todos</option>
              {procedimentos.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
        </div>
      </ProntuarioFiltrosPainel>

      {lista.length === 0 ? (
        <ClinicaBelezaPanel className="p-8 text-center text-sm text-gray-500 dark:text-gray-400">
          Nenhum atendimento com esses filtros.
        </ClinicaBelezaPanel>
      ) : (
        <ul className="space-y-3">
          {lista.map((c) => {
            const dataRef = c.data_inicio || c.appointment_date || c.data_fim;
            const statusLabel = CLINICA_CONSULTA_STATUS_LABEL[c.status] || c.status;
            const evolucoes = Number(c.total_evolucoes || 0);
            const notas = temNotas(c);
            return (
              <li key={c.id}>
                <ClinicaBelezaPanel className="p-4 sm:p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
                          Atendimento #{numeroAtendimentoLabel(c)}
                        </p>
                        <ConsultaStatusBadge status={c.status} />
                      </div>
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        {dataRef ? formatProntuarioDate(dataRef) : "—"}
                        {c.professional_name ? ` · ${c.professional_name}` : ""}
                      </p>
                      <p className="text-sm text-gray-800 dark:text-gray-200">
                        {procedimentosConsultaLabel(c)}
                      </p>
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        Situação: {statusLabel}
                        {c.data_fim ? ` · Finalizado em ${formatarDataCurtaBr(c.data_fim)}` : ""}
                      </p>
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {evolucoes > 0 ? (
                          <span className="inline-flex items-center gap-1 rounded-md bg-gray-100 px-2 py-0.5 text-[11px] font-medium text-gray-700 dark:bg-neutral-800 dark:text-gray-300">
                            <FileText size={12} aria-hidden />
                            {evolucoes} evolução{evolucoes === 1 ? "" : "ões"}
                          </span>
                        ) : null}
                        {notas ? (
                          <span className="inline-flex items-center gap-1 rounded-md bg-gray-100 px-2 py-0.5 text-[11px] font-medium text-gray-700 dark:bg-neutral-800 dark:text-gray-300">
                            <StickyNote size={12} aria-hidden />
                            Notas
                          </span>
                        ) : null}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setDetalhe(c)}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold text-white"
                      style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
                    >
                      <Eye size={14} />
                      Visualizar atendimento
                    </button>
                  </div>
                </ClinicaBelezaPanel>
              </li>
            );
          })}
        </ul>
      )}

      {detalhe ? (
        <ProntuarioAtendimentoDetalhe
          consulta={detalhe}
          pacienteNome={pacienteNome || detalhe.patient_name || "Paciente"}
          onClose={() => setDetalhe(null)}
          onAbrirConsulta={onAbrirConsulta}
        />
      ) : null}
    </div>
  );
}
