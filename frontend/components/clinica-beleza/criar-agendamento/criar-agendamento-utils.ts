import { formatDateInputValue } from "@/lib/shared/agenda/datetime";
import type { LocalAtendimentoItem, NomeAgendaItem } from "@/lib/clinica-beleza-api";
import {
  findNomeAgendaByTipo,
  normalizarTipoAgendaNome,
  TIPO_AGENDA_CONSULTA,
  TIPO_AGENDA_RETORNO,
} from "@/lib/clinica-beleza-tipo-agenda";

export type ModalCriarAgendamentoMode = "agenda" | "consulta";

export interface CriarAgendamentoProfessional {
  id: number;
  name?: string;
  nome?: string;
  specialty?: string;
  especialidade?: string;
  tempo_consulta_minutos?: number | null;
  intervalo_agenda_minutos?: number | null;
}

export function formatTimeFromDate(date: Date): string {
  return `${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
}

/** Opções de horário em intervalos de 15 min (mais estável que input type=time no Android). */
export function buildTimeSlotOptions(
  startHour = 6,
  endHour = 22,
  stepMinutes = 15,
): string[] {
  const opts: string[] = [];
  for (let h = startHour; h <= endHour; h++) {
    for (let m = 0; m < 60; m += stepMinutes) {
      if (h === endHour && m > 0) break;
      opts.push(`${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`);
    }
  }
  return opts;
}

export const CRIAR_AGENDAMENTO_TIME_SLOTS = buildTimeSlotOptions();

export function resolveDefaultNomeAgendaId(items: NomeAgendaItem[]): number | "" {
  if (items.length === 0) return "";
  const consulta = findNomeAgendaByTipo(items, TIPO_AGENDA_CONSULTA);
  const padrao = items.find((n) => n.is_padrao);
  return consulta?.id ?? padrao?.id ?? items[0].id;
}

/** Consulta e Retorno acompanham o prazo. Protocolo, Pacote e tipos da clínica permanecem. */
export function resolveNomeAgendaIdParaRetorno(
  items: NomeAgendaItem[],
  currentId: number | "",
  elegivel: boolean,
): number | "" {
  const current = items.find((n) => n.id === currentId);
  const atual = normalizarTipoAgendaNome(current?.nome || "");
  if (current && atual !== TIPO_AGENDA_CONSULTA && atual !== TIPO_AGENDA_RETORNO) {
    return currentId;
  }
  if (elegivel) {
    const retorno = findNomeAgendaByTipo(items, TIPO_AGENDA_RETORNO);
    if (retorno) return retorno.id;
  }
  return resolveDefaultNomeAgendaId(items);
}

export function resolveDefaultLocalId(items: LocalAtendimentoItem[]): number | "" {
  if (items.length === 0) return "";
  const padrao = items.find((l) => l.is_padrao);
  return padrao?.id ?? items[0].id;
}

export { formatDateInputValue };

/**
 * Foco dos campos do modal — a cor vem de `.cb-theme-focus` em globals.css
 * (sobrescreve o anel azul global sem borda dupla).
 */
export const CRIAR_AGENDAMENTO_FOCUS_CLASS = "outline-none";

export const CRIAR_AGENDAMENTO_INPUT_CLASS =
  `w-full px-2.5 py-1.5 text-sm border border-[#E9D5E3] dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-gray-900 dark:text-gray-100 min-h-[34px] ${CRIAR_AGENDAMENTO_FOCUS_CLASS}`;
