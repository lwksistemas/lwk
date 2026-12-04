import type { HorarioTrabalho } from "@/lib/clinica-beleza-work-hours";
import type { ProtocoloAgendaResumo, ProtocoloFormaCobranca } from "./criar-agendamento-builders";
import type { UseCriarAgendamentoOptions } from "./criar-agendamento-types";

export interface ProtocoloClientePendente {
  id: number;
  nome: string;
  modalidade?: "pacote" | "protocolo";
  sessoes: number;
  intervalo_quantidade: number;
  intervalo_unidade: "dias" | "semanas" | "meses";
  tempo_minutos: number;
  valor_total: string;
  valores_sessoes?: string[];
  procedimentos_disponiveis?: Array<{
    id: number;
    nome: string;
    quantidade: number;
    tempo_estimado?: number;
  }>;
}

export interface CriarAgendamentoSubmitContext {
  isConsulta: boolean;
  validateBase: () => string | null;
  resetForm: () => void;
  patientId: number | "";
  professionalId: number | "";
  convenioId: number | "";
  selectedProcedures: number[];
  resumo: { duracao: number; valor: number };
  dateInput: string;
  time: string;
  notes: string;
  nomeAgendaId: number | "";
  localAtendimentoId: number | "";
  retornoProcedureId: number | "";
  horariosProfissional: HorarioTrabalho[];
  protocolos: ProtocoloAgendaResumo[];
  protocolosCarregando: boolean;
  formaCobranca: ProtocoloFormaCobranca;
  protocoloClienteId: number | "";
  protocoloModeloId: number | "";
  protocolosDaCliente: ProtocoloClientePendente[];
  setProtocoloClienteId: (id: number | "") => void;
  procedimentosVisita?: number[];
  createLoading: boolean;
  disponibilidadeError: string;
  setCreateLoading: (v: boolean) => void;
  setCreateError: (v: string) => void;
  setTime: (v: string) => void;
  setDateInput: (v: string) => void;
  setNotes: (v: string) => void;
  setNomeAgendaId: (v: number | "") => void;
  setLocalAtendimentoId: (v: number | "") => void;
}

export type CriarAgendamentoSubmitOptions = UseCriarAgendamentoOptions;
