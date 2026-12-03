"use client";

import { useMemo, type ReactNode } from "react";
import { BookOpen, CalendarDays, Play } from "lucide-react";
import { EntityListTable } from "@/components/clinica-beleza/EntityListTable";
import { PacienteAvatar } from "@/components/clinica-beleza/PacienteAvatar";
import { ConsultaStatusBadge } from "./ConsultaStatusBadge";
import { DEFAULT_COLUNAS_CONSULTAS } from "@/lib/clinica-consultas-colunas-config";
import { toUpperCase } from "@/lib/format-br";
import { ConsultaPagamentoButton } from "./ConsultaPagamentoButton";
import { consultaProcedimentosNomes, type Consulta } from "./consultas-types";
import { prontuarioConsultaAtualAcoes } from "@/components/clinica-beleza/prontuario/prontuario-consultas-utils";
import {
  ConsultaAcoesMenu,
  type ConsultaListAction,
} from "@/components/clinica-beleza/consultas-page/ConsultaAcoesMenu";

type ColumnDef = {
  key: string;
  header: string;
  className?: string;
  render: (c: Consulta) => ReactNode;
};

interface Props {
  consultas: Consulta[];
  onSelect: (consulta: Consulta) => void;
  onReceber?: (consulta: Consulta) => void;
  onIniciar?: (consulta: Consulta) => void;
  onVerProntuario?: (consulta: Consulta) => void;
  onMenuAction?: (action: ConsultaListAction, consulta: Consulta) => void;
  acessoClinico?: boolean;
  podeVerFinanceiro?: boolean;
  recebendoConsultaId?: number | null;
  iniciandoConsultaId?: number | null;
  formatData: (d?: string | null) => string;
  colunasVisiveis?: string[];
}

function buildColumnRegistry(
  formatData: (d?: string | null) => string,
  onReceber?: (consulta: Consulta) => void,
  recebendoConsultaId: number | null = null,
): Record<string, ColumnDef> {
  return {
    numero: {
      key: "numero",
      header: "Nº",
      className: "w-16",
      render: (c) => (
        <span className="font-mono text-xs font-semibold text-gray-700 dark:text-gray-300 tabular-nums">
          {c.numero || "—"}
        </span>
      ),
    },
    patient: {
      key: "patient",
      header: "Cliente",
      className: "min-w-[14rem] w-[22%]",
      render: (c) => {
        const nome = toUpperCase(c.patient_name);
        return (
          <div className="flex items-center gap-2.5 min-w-0">
            <PacienteAvatar fotoUrl={c.patient_foto_url} name={c.patient_name} size="sm" />
            <span
              className="font-medium text-gray-900 dark:text-gray-100 uppercase text-[13px] truncate"
              title={nome || undefined}
            >
              {nome}
            </span>
          </div>
        );
      },
    },
    agenda: {
      key: "agenda",
      header: "Agenda",
      className: "hidden sm:table-cell",
      render: (c) => (
        <span className="text-gray-600 dark:text-gray-400 text-xs uppercase">
          {c.nome_agenda_name ? toUpperCase(c.nome_agenda_name) : "—"}
        </span>
      ),
    },
    procedure: {
      key: "procedure",
      header: "Procedimento",
      className: "min-w-[10rem] w-[18%]",
      render: (c) => {
        const nomes = consultaProcedimentosNomes(c);
        return (
          <span className="text-gray-700 dark:text-gray-300 truncate block" title={nomes || undefined}>
            {nomes}
          </span>
        );
      },
    },
    date: {
      key: "date",
      header: "Data e horário",
      className: "whitespace-nowrap min-w-[9.5rem]",
      render: (c) => (
        <span className="inline-flex items-center gap-1.5 text-gray-600 dark:text-gray-400 text-sm tabular-nums">
          <CalendarDays size={14} className="shrink-0 text-gray-400" />
          {formatData(c.appointment_date || c.data_inicio)}
        </span>
      ),
    },
    professional: {
      key: "professional",
      header: "Profissional",
      className: "min-w-[9rem] w-[14%]",
      render: (c) => {
        const nome = c.professional_name || "—";
        return (
          <span className="text-gray-600 dark:text-gray-400 truncate block" title={nome !== "—" ? nome : undefined}>
            {nome}
          </span>
        );
      },
    },
    pagamento: {
      key: "pagamento",
      header: "Pagamento",
      className: "whitespace-nowrap",
      render: (c) => (
        <ConsultaPagamentoButton
          consulta={c}
          onReceber={onReceber}
          loading={recebendoConsultaId === c.id}
        />
      ),
    },
    status: {
      key: "status",
      header: "Status",
      className: "whitespace-nowrap",
      render: (c) => <ConsultaStatusBadge consulta={c} />,
    },
  };
}

export function ConsultasListTable({
  consultas,
  onSelect,
  onReceber,
  onIniciar,
  onVerProntuario,
  onMenuAction,
  acessoClinico = true,
  podeVerFinanceiro = false,
  recebendoConsultaId = null,
  iniciandoConsultaId = null,
  formatData,
  colunasVisiveis,
}: Props) {
  const columns = useMemo(() => {
    const registry = buildColumnRegistry(formatData, onReceber, recebendoConsultaId);
    const keys =
      colunasVisiveis && colunasVisiveis.length > 0
        ? colunasVisiveis
        : DEFAULT_COLUNAS_CONSULTAS;
    return keys.map((key) => registry[key]).filter(Boolean);
  }, [colunasVisiveis, formatData, onReceber, recebendoConsultaId]);

  const btn =
    "inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap disabled:opacity-50";

  return (
    <EntityListTable
      rows={consultas}
      rowKey={(c) => c.id}
      onRowClick={acessoClinico ? onSelect : undefined}
      stickyHeader
      trailingCell={(c) => {
        const acoes = prontuarioConsultaAtualAcoes(c, consultas);
        const iniciando = iniciandoConsultaId === c.id;
        const finalizada = c.status === "COMPLETED";

        return (
          <div className="flex items-center justify-end gap-1">
            {acessoClinico && onIniciar && acoes.podeIniciar ? (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onIniciar(c);
                }}
                disabled={iniciando}
                className={`${btn} text-white`}
                style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
              >
                <Play size={12} />
                {iniciando ? "Iniciando…" : "Iniciar atendimento"}
              </button>
            ) : null}
            {acessoClinico && onIniciar && acoes.bloqueadaPorOutraEmAndamento ? (
              <button
                type="button"
                disabled
                title="Este profissional já está em atendimento neste local. Finalize esse atendimento ou inicie em outro local."
                className={`${btn} text-white opacity-50 cursor-not-allowed`}
                style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
              >
                <Play size={12} />
                Iniciar atendimento
              </button>
            ) : null}
            {acessoClinico && acoes.mostrarContinuar ? (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onSelect(c);
                }}
                className={`${btn} text-white`}
                style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
              >
                <Play size={12} />
                Continuar atendimento
              </button>
            ) : null}
            {acessoClinico && finalizada && onVerProntuario ? (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onVerProntuario(c);
                }}
                className={`${btn} border border-gray-300 dark:border-neutral-600 text-gray-800 dark:text-gray-100 hover:bg-gray-50 dark:hover:bg-neutral-800`}
              >
                <BookOpen size={12} />
                Ver prontuário
              </button>
            ) : null}
            {onMenuAction ? (
              <ConsultaAcoesMenu
                consulta={c}
                todas={consultas}
                acessoClinico={acessoClinico}
                podeVerFinanceiro={podeVerFinanceiro}
                esconderProntuario={Boolean(
                  acessoClinico && finalizada && onVerProntuario,
                )}
                onAction={onMenuAction}
              />
            ) : null}
          </div>
        );
      }}
      columns={columns}
    />
  );
}
