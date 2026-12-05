import type { RetornoVerificacaoResult } from "@/lib/clinica-beleza-api";
import type { LocalAtendimentoItem } from "@/lib/clinica-beleza-api";
import { resolveProcedureCategoriaSlug } from "@/lib/clinica-beleza-categories";

export type ProtocoloFormaCobranca = "POR_CONSULTA" | "TOTAL";

export interface ProtocoloAgendaResumo {
  id: number;
  nome: string;
  procedure: number;
  sessoes: number;
  tempo_estimado: number;
  intervalo_quantidade: number;
  intervalo_unidade: "dias" | "semanas" | "meses";
  desconto_escopo?: "total" | "individual" | string;
  desconto_tipo?: string;
  desconto_valor?: string | number;
  procedimentos?: Array<{
    procedure: number;
    nome?: string;
    preco?: string | number;
    desconto_tipo?: string;
    desconto_valor?: string | number;
  }>;
}

export type SelecaoProtocolo =
  | { tipo: "normal" }
  | { tipo: "agendar"; protocolo: ProtocoloAgendaResumo }
  | { tipo: "erro"; mensagem: string };

export function classificarSelecaoProtocolo(
  procedures: { id: number; categoria?: string | null; category?: string | null }[],
  selectedIds: number[],
  protocolos: ProtocoloAgendaResumo[],
): SelecaoProtocolo {
  const selecionados = selectedIds
    .map((id) => procedures.find((item) => item.id === id))
    .filter((item): item is { id: number; categoria?: string | null; category?: string | null } => Boolean(item));
  const ligados = protocolos.filter((item) => selectedIds.includes(item.procedure));
  const daCategoria = selecionados.some(
    (item) => resolveProcedureCategoriaSlug(item.categoria || item.category) === "protocolo",
  );
  if (ligados.length > 0 || daCategoria) {
    return {
      tipo: "erro",
      mensagem: "Escolha o tipo de agenda Protocolo para agendar o protocolo.",
    };
  }
  return { tipo: "normal" };
}

export function procedimentosSemCategoriaProtocolo<T extends { categoria?: string | null; category?: string | null }>(
  procedures: T[],
): T[] {
  return procedures.filter(
    (item) => resolveProcedureCategoriaSlug(item.categoria || item.category) !== "protocolo",
  );
}

export function buildAppointmentDate(
  dateInput: string,
  time: string,
  selectedDate: Date | null,
): Date | null {
  const dateSource = dateInput ? new Date(`${dateInput}T12:00:00`) : selectedDate;
  if (!dateSource) return null;
  const [h, m] = time.split(":").map(Number);
  const date = new Date(dateSource);
  date.setHours(h, m, 0, 0);
  return date;
}

export interface CriarAgendamentoPayload {
  patient: number;
  nome_agenda: number;
  notes: string | null;
  date: string;
  professional: number;
  local_atendimento?: number;
  convenio?: number;
  procedure?: number;
  procedures_ids?: number[];
  retorno_procedure?: number;
  forma_cobranca?: ProtocoloFormaCobranca;
}

export function buildCriarAgendamentoPayload({
  patientId,
  agendaId,
  notes,
  date,
  professionalId,
  localId,
  convenioId,
  selectedProcedures,
  retornoProcedureId,
  formaCobranca,
}: {
  patientId: number | "";
  agendaId: number;
  notes: string;
  date: Date;
  professionalId: number | "";
  localId: number | "";
  convenioId: number | "";
  selectedProcedures: number[];
  retornoProcedureId: number | "";
  formaCobranca?: ProtocoloFormaCobranca;
}): CriarAgendamentoPayload {
  const basePayload: CriarAgendamentoPayload = {
    patient: Number(patientId),
    nome_agenda: Number(agendaId),
    notes: notes.trim() || null,
    date: date.toISOString(),
    professional: Number(professionalId),
  };
  if (localId) basePayload.local_atendimento = Number(localId);
  if (convenioId) basePayload.convenio = Number(convenioId);
  if (selectedProcedures.length === 1) {
    basePayload.procedure = selectedProcedures[0];
  } else if (selectedProcedures.length > 1) {
    basePayload.procedures_ids = selectedProcedures;
    basePayload.procedure = selectedProcedures[0];
  }
  if (retornoProcedureId && !formaCobranca) {
    basePayload.retorno_procedure = Number(retornoProcedureId);
  }
  if (formaCobranca) basePayload.forma_cobranca = formaCobranca;
  return basePayload;
}

function semAcentoTipo(nome: string): string {
  return (nome || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toUpperCase();
}

export function computeCriarAgendamentoPricing(
  localAtendimentoId: number | "",
  locaisAtendimento: LocalAtendimentoItem[],
  retornoInfo: RetornoVerificacaoResult | null,
  resumoValor: number,
  tipo?: { nome: string; cobra_taxa?: boolean | null; valor_taxa?: string | number | null; cobra_taxa_com_procedimento?: boolean | null },
  tipos?: { nome: string; cobra_taxa?: boolean | null; valor_taxa?: string | number | null; cobra_taxa_com_procedimento?: boolean | null }[],
  temProcedimento = false,
) {
  const localSel = localAtendimentoId
    ? locaisAtendimento.find((l) => l.id === localAtendimentoId)
    : undefined;
  const taxaLocal = localSel ? Number(localSel.valor_consulta) || 0 : 0;
  const chave = semAcentoTipo(tipo?.nome || "");
  let taxaConsultaBase = taxaLocal;
  if (chave === "PACOTE" || chave === "PROTOCOLO") {
    taxaConsultaBase = 0;
  } else if (chave === "RETORNO") {
    const consulta = (tipos || []).find((item) => semAcentoTipo(item.nome) === "CONSULTA");
    if (consulta?.cobra_taxa === false) taxaConsultaBase = 0;
    else if (consulta?.cobra_taxa === true) taxaConsultaBase = Number(consulta.valor_taxa) || 0;
  } else if (tipo?.cobra_taxa === false) {
    taxaConsultaBase = 0;
  } else if (tipo?.cobra_taxa === true) {
    taxaConsultaBase = Number(tipo.valor_taxa) || 0;
    if (temProcedimento && tipo.cobra_taxa_com_procedimento === false) taxaConsultaBase = 0;
  }
  const taxaConsulta = retornoInfo?.elegivel ? 0 : taxaConsultaBase;
  const totalEstimado = taxaConsulta + resumoValor;
  const regrasRetornoProc = retornoInfo?.regras_procedimento ?? [];
  const retornoProcAtivo = retornoInfo?.config?.retorno_procedimento_ativo ?? false;
  return { taxaConsultaBase, totalEstimado, regrasRetornoProc, retornoProcAtivo };
}

export function getCriarAgendamentoModalLabels(isConsulta: boolean, createLoading: boolean) {
  return {
    modalTitle: isConsulta ? "Novo atendimento" : "Novo agendamento",
    modalSubtitle: isConsulta
      ? "Abrir o atendimento na clínica — receba o pagamento em Atendimentos"
      : "Agendar atendimento na clínica",
    submitLabel: isConsulta
      ? createLoading
        ? "Abrindo..."
        : "Abrir atendimento"
      : createLoading
        ? "Agendando..."
        : "Agendar",
  };
}
