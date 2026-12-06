"use client";

import { useMemo, useState } from "react";
import { CalendarDays, Search } from "lucide-react";
import { useClinicaBelezaTheme } from "@/components/clinica-beleza/ClinicaBelezaThemeContext";
import { ConsultaTermoConsentimentoButton } from "@/components/clinica-beleza/consultas/ConsultaTermoConsentimentoButton";
import { getAgendaStatusColor } from "@/lib/shared/agenda/constants";
import { consultaPagamentoUi } from "@/hooks/clinica-beleza/consulta-detail-actions/consulta-detail-actions-utils";
import type { AgendaEventData } from "@/lib/clinica-beleza-agenda-types";
import { classeStatusPdv, horaCurta, podeMarcarPresente, rotuloStatusPdv, seloCaixaPdv } from "./pdv-utils";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import { TituloPainel } from "./PdvPecas";
import { campoPdv, painelPdv, rosa, type SeloFiltro } from "./pdv-tipos";

type ConsultaDia = Consulta & { appointment?: number | null };

const FILTROS: { id: SeloFiltro; label: string }[] = [
  { id: "todos", label: "Todos" },
  { id: "aguardando", label: "Aguardando" },
  { id: "presente", label: "Presentes" },
  { id: "atendimento", label: "Atendimento" },
  { id: "pago", label: "Pago" },
  { id: "prazo", label: "A prazo" },
  { id: "finalizada", label: "Finalizadas" },
  { id: "cancelado", label: "Cancelados" },
];

function combinaFiltro(status: string | undefined, selo: ReturnType<typeof seloCaixaPdv>, filtro: SeloFiltro): boolean {
  if (filtro === "todos") return true;
  if (filtro === "pago") return selo === "pago";
  if (filtro === "prazo") return selo === "prazo";
  if (filtro === "cancelado") return status === "CANCELLED" || status === "NO_SHOW";
  if (selo) return false;
  if (filtro === "presente") return status === "CONFIRMED";
  if (filtro === "atendimento") return status === "IN_PROGRESS";
  if (filtro === "finalizada") return status === "COMPLETED";
  if (filtro === "aguardando") return podeMarcarPresente(status);
  return true;
}

export function PdvListaAgenda({
  agendaHoje,
  consultas,
  selecionadoId,
  onSelecionar,
  onMarcarPresente,
}: {
  agendaHoje: AgendaEventData[];
  consultas: ConsultaDia[];
  selecionadoId: number | null;
  onSelecionar: (id: number) => void;
  onMarcarPresente: (id: number) => void;
}) {
  const { agendaStatusColors } = useClinicaBelezaTheme();
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState<SeloFiltro>("todos");
  const termo = busca.trim().toLocaleLowerCase("pt-BR");

  const visiveis = useMemo(
    () => agendaHoje.filter((evento) => {
      const id = Number(evento.extendedProps?.dbId);
      const consultaItem = consultas.find((item) => item.appointment === id);
      const nome = (evento.extendedProps?.patient_name || evento.title || "").toLocaleLowerCase("pt-BR");
      if (termo && !nome.includes(termo)) return false;
      return combinaFiltro(evento.extendedProps?.status, seloCaixaPdv(consultaItem), filtro);
    }),
    [agendaHoje, consultas, filtro, termo],
  );

  return (
    <section className={`${painelPdv} h-full min-h-0 sm:col-span-2 lg:col-span-1`}>
      <div className="shrink-0 space-y-1.5 border-b border-[#f0e4e6] p-2.5 dark:border-gray-700">
        <TituloPainel icone={<CalendarDays size={16} />}>Agenda de hoje</TituloPainel>
        <div className="flex gap-2">
          <label className="relative min-w-0 flex-1">
            <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              value={busca}
              onChange={(evento) => setBusca(evento.target.value)}
              placeholder="Buscar paciente"
              className={`${campoPdv} w-full py-2 pl-8 pr-3`}
            />
          </label>
          <select
            value={filtro}
            onChange={(evento) => setFiltro(evento.target.value as SeloFiltro)}
            aria-label="Filtrar por situação"
            className={`${campoPdv} w-[7.25rem] shrink-0 px-2 py-2`}
          >
            {FILTROS.map((item) => (
              <option key={item.id} value={item.id}>{item.label}</option>
            ))}
          </select>
        </div>
      </div>
      <div className="min-h-0 flex-1 space-y-1 overflow-y-auto p-2">
        {agendaHoje.length === 0 && <p className="px-2 py-3 text-sm text-gray-500 dark:text-gray-400">Nenhum agendamento hoje.</p>}
        {agendaHoje.length > 0 && visiveis.length === 0 && (
          <p className="px-2 py-3 text-sm text-gray-500 dark:text-gray-400">Nenhum atendimento com esse filtro.</p>
        )}
        {visiveis.map((evento) => {
          const id = Number(evento.extendedProps?.dbId);
          const status = evento.extendedProps?.status;
          const consultaItem = consultas.find((item) => item.appointment === id);
          const selo = seloCaixaPdv(consultaItem);
          const isento = Boolean(consultaItem && consultaPagamentoUi(consultaItem).mostrarIsento);
          const ativo = id === selecionadoId;
          const termoNoPdv = (status === "CONFIRMED" || status === "IN_PROGRESS")
            && Boolean(consultaItem?.id)
            && Boolean(consultaItem?.exige_termo_consentimento);
          return (
            <div
              key={evento.id}
              className={`flex w-full items-center gap-2 rounded-xl border px-2.5 py-2 text-left ${ativo ? "" : "border-transparent hover:bg-[#fbf6f4] dark:hover:bg-gray-700/40"}`}
              style={ativo ? { borderColor: rosa, backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 10%, transparent)" } : undefined}
            >
              <button type="button" onClick={() => onSelecionar(id)} className="flex min-w-0 flex-1 items-center gap-2 text-left">
                <span className="w-11 shrink-0 text-sm font-medium text-gray-500 dark:text-gray-400">{horaCurta(evento.start)}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold text-gray-900 dark:text-gray-100">{evento.extendedProps?.patient_name || evento.title}</span>
                  <span className="block truncate text-xs text-gray-500 dark:text-gray-400">{evento.extendedProps?.procedure_name || "Consulta"} • {evento.extendedProps?.professional_name || "Profissional"}</span>
                </span>
              </button>
              <span className="flex shrink-0 flex-col items-end gap-1">
                {isento || selo ? (
                  <span className={`rounded-full px-2 py-1 text-[11px] font-medium ${isento ? "bg-sky-100 text-sky-800 dark:bg-sky-950/50 dark:text-sky-200" : classeStatusPdv(status, selo)}`}>{isento ? "Isento" : rotuloStatusPdv(status, selo)}</span>
                ) : (
                  <span
                    className="rounded-full px-2 py-1 text-[11px] font-medium text-white"
                    style={{ backgroundColor: getAgendaStatusColor(status || "SCHEDULED", agendaStatusColors).bg }}
                  >
                    {rotuloStatusPdv(status, selo)}
                  </span>
                )}
                {podeMarcarPresente(status) ? (
                  <button type="button" onClick={() => onMarcarPresente(id)} className="rounded-full border px-2 py-1 text-[11px] font-medium" style={{ color: rosa, borderColor: rosa }}>Marcar presente</button>
                ) : null}
                {termoNoPdv && consultaItem?.id ? (
                  <ConsultaTermoConsentimentoButton
                    consultaId={consultaItem.id}
                    compacto
                    permitirAssinaturaProfissional={false}
                  />
                ) : null}
              </span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
