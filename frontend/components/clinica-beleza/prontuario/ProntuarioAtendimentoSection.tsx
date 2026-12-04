"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Camera,
  Eye,
  FileCheck,
  FileText,
  FlaskConical,
  FolderOpen,
  Pill,
  StickyNote,
} from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ConsultaStatusBadge } from "@/components/clinica-beleza/consultas/ConsultaStatusBadge";
import { CLINICA_CONSULTA_STATUS_LABEL } from "@/lib/clinica-beleza-constants";
import { ClinicaBelezaAPI, type PacienteFotoItem, type PrescricaoMemedItem } from "@/lib/clinica-beleza-api";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import {
  listarAtendimentosProntuario,
  numeroAtendimentoLabel,
} from "./prontuario-consultas-utils";
import {
  PRONTUARIO_FILTRO_SELECT_CLASS,
  ProntuarioFiltrosPainel,
  contarFiltrosAtivos,
} from "./ProntuarioFiltrosPainel";
import { formatProntuarioDate, formatarDataCurtaBr } from "./prontuario-utils";
import {
  descricaoProcedimentosAtendimento,
  procedimentosDoHistorico,
  profissionaisDoHistorico,
  type ResumoPeriodoFiltro,
} from "./prontuario-resumo-utils";
import {
  buildIndicadoresPorConsulta,
  indicadoresVazios,
  type AtendimentoIndicadores,
} from "./prontuario-atendimento-indicadores";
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

function Chip({
  icon: Icon,
  label,
}: {
  icon: typeof Camera;
  label: string;
}) {
  return (
    <span className="inline-flex items-center gap-1 rounded-md bg-gray-100 px-2 py-0.5 text-[11px] font-medium text-gray-700 dark:bg-neutral-800 dark:text-gray-300">
      <Icon size={12} aria-hidden />
      {label}
    </span>
  );
}

function IndicadoresChips({ ind }: { ind: AtendimentoIndicadores }) {
  return (
    <div className="flex flex-wrap gap-1.5 pt-1">
      {ind.evolucoes > 0 ? (
        <Chip
          icon={FileText}
          label={ind.evolucoes === 1 ? "1 evolução" : `${ind.evolucoes} evoluções`}
        />
      ) : null}
      {ind.fotos > 0 ? (
        <Chip icon={Camera} label={`${ind.fotos} foto${ind.fotos === 1 ? "" : "s"}`} />
      ) : null}
      {ind.receitas > 0 ? (
        <Chip
          icon={Pill}
          label={`${ind.receitas} receita${ind.receitas === 1 ? "" : "s"}`}
        />
      ) : null}
      {ind.exames > 0 ? (
        <Chip icon={FlaskConical} label={`${ind.exames} exame${ind.exames === 1 ? "" : "s"}`} />
      ) : null}
      {ind.atestados > 0 ? (
        <Chip
          icon={FileCheck}
          label={`${ind.atestados} atestado${ind.atestados === 1 ? "" : "s"}`}
        />
      ) : null}
      {ind.documentos > 0 ? (
        <Chip
          icon={FolderOpen}
          label={`${ind.documentos} doc${ind.documentos === 1 ? "" : "s"}`}
        />
      ) : null}
      {ind.notas ? <Chip icon={StickyNote} label="Notas" /> : null}
    </div>
  );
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
  const [indicadores, setIndicadores] = useState<Record<number, AtendimentoIndicadores>>({});

  const base = useMemo(() => listarAtendimentosProntuario(consultas), [consultas]);
  const profissionais = useMemo(() => profissionaisDoHistorico(base), [base]);
  const procedimentos = useMemo(() => procedimentosDoHistorico(base), [base]);
  const lista = useMemo(() => filtrarAtendimentos(base, filtros), [base, filtros]);
  const qtdFiltros = contarFiltrosAtivos(filtros);

  useEffect(() => {
    if (base.length === 0) {
      setIndicadores({});
      return;
    }
    let cancelled = false;
    const patientId = base[0]?.patient;
    const consultaRefId = base[0]?.id;
    if (!patientId || !consultaRefId) return;

    const load = async () => {
      const [fotosRes, presc, docsRes, examesPront] = await Promise.all([
        ClinicaBelezaAPI.consultas.fotos.list(consultaRefId).catch(() => ({ fotos: [] as PacienteFotoItem[] })),
        ClinicaBelezaAPI.memed.listarPrescricoesPaciente(patientId).catch(() => [] as PrescricaoMemedItem[]),
        ClinicaBelezaAPI.documentos.listPorPaciente(patientId).catch(() => ({ por_consulta: {} })),
        ClinicaBelezaAPI.prontuario.get(patientId, "pedido_exame").catch(() => null),
      ]);
      if (cancelled) return;

      const resultados = (examesPront?.pedido_exame || []).filter(
        (d) => d.source === "resultado_exame",
      );

      setIndicadores(
        buildIndicadoresPorConsulta({
          consultas: base,
          fotos: Array.isArray(fotosRes?.fotos) ? fotosRes.fotos : [],
          prescricoes: Array.isArray(presc) ? presc : [],
          documentosPorConsulta: docsRes?.por_consulta || {},
          resultadosExame: resultados,
        }),
      );
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [base]);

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
        <ul className="grid grid-cols-1 items-stretch gap-3 lg:grid-cols-2">
          {lista.map((c) => {
            const dataRef = c.data_inicio || c.appointment_date || c.data_fim;
            const statusLabel = CLINICA_CONSULTA_STATUS_LABEL[c.status] || c.status;
            const ind = indicadores[c.id] || indicadoresVazios(c);
            return (
              <li key={c.id} className="h-full min-w-0">
                <ClinicaBelezaPanel className="flex h-full flex-col p-4 sm:p-5">
                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
                        Atendimento #{numeroAtendimentoLabel(c)}
                      </p>
                      <ConsultaStatusBadge consulta={c} />
                    </div>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      {dataRef ? formatProntuarioDate(dataRef) : "—"}
                      {c.professional_name ? ` · ${c.professional_name}` : ""}
                    </p>
                    <p className="break-words text-sm text-gray-800 dark:text-gray-200">
                      {descricaoProcedimentosAtendimento(c)}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      Situação: {statusLabel}
                      {c.data_fim ? ` · Finalizado em ${formatarDataCurtaBr(c.data_fim)}` : ""}
                    </p>
                    <IndicadoresChips ind={ind} />
                  </div>
                  <div className="mt-3 flex justify-end">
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
