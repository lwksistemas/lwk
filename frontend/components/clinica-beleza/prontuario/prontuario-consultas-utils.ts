import {
  consultaEstaConcluida,
  type Consulta,
} from "@/components/clinica-beleza/consultas/consultas-types";

const STATUS_ATUAL = new Set(["IN_PROGRESS", "RECEBER", "SCHEDULED"]);
const STATUS_FINALIZADA = "COMPLETED";
const STATUS_PROXIMO = new Set(["SCHEDULED", "RECEBER"]);

const ORDEM_ATUAL: Record<string, number> = {
  IN_PROGRESS: 0,
  RECEBER: 1,
  SCHEDULED: 2,
};

export function isConsultaAtualParaIniciar(status: string): boolean {
  return STATUS_ATUAL.has(status);
}

export function isConsultaFinalizadaProntuario(status: string): boolean {
  return status === STATUS_FINALIZADA;
}

function consultaSortTime(c: Consulta): number {
  const raw = c.data_inicio || c.appointment_date || c.data_fim || "";
  const t = Date.parse(raw);
  return Number.isNaN(t) ? 0 : t;
}

function consultaDataRef(c: Pick<Consulta, "data_inicio" | "appointment_date" | "data_fim">): string | null {
  return c.data_fim || c.data_inicio || c.appointment_date || null;
}

function consultaAgendamentoRef(
  c: Pick<Consulta, "appointment_date" | "data_inicio">,
): string | null {
  return c.appointment_date || c.data_inicio || null;
}

/** Atendimento efetivamente realizado (finalizado), incluindo retornos concluídos. */
export function consultaFoiRealizada(
  c: Pick<Consulta, "status" | "data_fim" | "appointment_status">,
): boolean {
  return consultaEstaConcluida(c) && c.status !== "CANCELLED";
}

/** Texto do cancelamento. Com recebimento, o estorno entra porque o atendimento não foi finalizado. */
export function mensagemCancelarConsulta(
  c: Pick<Consulta, "valor_pago" | "payment_status" | "payment_method" | "payment_id">,
): string {
  if (consultaTemMovimentacaoFinanceira(c)) {
    return (
      "Cancelar este atendimento em andamento? O pagamento recebido será estornado, " +
      "porque o atendimento ainda não foi finalizado, e o agendamento será cancelado."
    );
  }
  return "Cancelar este atendimento? O agendamento vinculado será cancelado.";
}

/** Há recebimento, parcial/quitado ou lançamento a prazo — não pode excluir. */
export function consultaTemMovimentacaoFinanceira(
  c: Pick<Consulta, "valor_pago" | "payment_status" | "payment_method" | "payment_id">,
): boolean {
  if (Number(c.valor_pago ?? 0) > 0.009) return true;
  if (c.payment_status === "PAID" || c.payment_status === "PARTIAL") return true;
  if (c.payment_method === "PRAZO" && c.payment_id) return true;
  return false;
}

/** Último atendimento realizado (mais recente entre os concluídos). */
export function pickUltimoAtendimentoRealizado(consultas: Consulta[]): Consulta | null {
  const realizados = consultas
    .filter(consultaFoiRealizada)
    .sort((a, b) => consultaSortTime(b) - consultaSortTime(a));
  return realizados[0] ?? null;
}

/**
 * Próximo agendamento válido (futuro), com data/hora.
 * Ignora cancelados, concluídos e os que já iniciaram atendimento.
 */
export function pickProximoAtendimento(
  consultas: Consulta[],
  agora: Date = new Date(),
): Consulta | null {
  const agoraMs = agora.getTime();
  const candidatos = consultas
    .filter((c) => {
      if (c.status === "CANCELLED" || consultaEstaConcluida(c)) return false;
      if (!STATUS_PROXIMO.has(c.status)) return false;
      if (c.data_inicio) return false;
      const ref = consultaAgendamentoRef(c);
      if (!ref) return false;
      const t = Date.parse(ref);
      return !Number.isNaN(t) && t >= agoraMs;
    })
    .sort((a, b) => {
      const ta = Date.parse(consultaAgendamentoRef(a) || "") || 0;
      const tb = Date.parse(consultaAgendamentoRef(b) || "") || 0;
      return ta - tb;
    });
  return candidatos[0] ?? null;
}

export function contarAtendimentosRealizados(consultas: Consulta[]): number {
  return consultas.filter(consultaFoiRealizada).length;
}

export function dataRefUltimoAtendimento(consultas: Consulta[]): string | null {
  const ultimo = pickUltimoAtendimentoRealizado(consultas);
  return ultimo ? consultaDataRef(ultimo) : null;
}

export function dataRefProximoAtendimento(
  consultas: Consulta[],
  agora?: Date,
): string | null {
  const proximo = pickProximoAtendimento(consultas, agora);
  return proximo ? consultaAgendamentoRef(proximo) : null;
}

/** Histórico do resumo: mais recente → mais antigo, independente do status. */
export function ordenarConsultasPorDataDesc(consultas: Consulta[]): Consulta[] {
  return [...consultas].sort((a, b) => consultaSortTime(b) - consultaSortTime(a));
}

/** Aba Atendimento: realizados, mais recente → mais antigo. */
export function listarAtendimentosProntuario(consultas: Consulta[]): Consulta[] {
  return ordenarConsultasPorDataDesc(consultas.filter(consultaFoiRealizada));
}

export function procedimentosConsultaLabel(c: Consulta): string {
  const lista = (c.procedures_list || [])
    .map((p) => (p.nome || "").trim())
    .filter(Boolean);
  if (lista.length > 0) return lista.join(", ");
  return (c.procedure_name || "").trim() || "—";
}

export function numeroAtendimentoLabel(c: Consulta): string {
  const n = (c.numero || "").trim();
  if (n) return n;
  return String(c.id);
}

/** Consultas em andamento / aguardando início, mais relevantes primeiro. */
export function pickConsultasAtuais(consultas: Consulta[]): Consulta[] {
  return consultas
    .filter((c) => isConsultaAtualParaIniciar(c.status))
    .sort((a, b) => {
      const ordem = (ORDEM_ATUAL[a.status] ?? 9) - (ORDEM_ATUAL[b.status] ?? 9);
      if (ordem !== 0) return ordem;
      return consultaSortTime(b) - consultaSortTime(a);
    });
}

/** Consultas finalizadas, mais recentes primeiro. */
export function pickConsultasFinalizadas(consultas: Consulta[]): Consulta[] {
  return consultas
    .filter((c) => isConsultaFinalizadaProntuario(c.status))
    .sort((a, b) => consultaSortTime(b) - consultaSortTime(a));
}

/** Todas as consultas do paciente, atuais primeiro, depois as demais (mais recentes). */
export function ordenarConsultasProntuarioLista(consultas: Consulta[]): Consulta[] {
  const rank = (status: string): number => {
    if (status === "IN_PROGRESS") return 0;
    if (status === "RECEBER") return 1;
    if (status === "SCHEDULED") return 2;
    if (status === "COMPLETED") return 3;
    return 4;
  };
  return [...consultas].sort((a, b) => {
    const ordem = rank(a.status) - rank(b.status);
    if (ordem !== 0) return ordem;
    return consultaSortTime(b) - consultaSortTime(a);
  });
}

export interface ProntuarioConsultasResumo {
  atuais: Consulta[];
  finalizadas: Consulta[];
  total: number;
  consultaParaFotosId: number | null;
}

export function buildProntuarioConsultasResumo(consultas: Consulta[]): ProntuarioConsultasResumo {
  const atuais = pickConsultasAtuais(consultas);
  const finalizadas = pickConsultasFinalizadas(consultas);
  const consultaParaFotosId = atuais[0]?.id ?? finalizadas[0]?.id ?? consultas[0]?.id ?? null;
  return {
    atuais,
    finalizadas,
    total: consultas.length,
    consultaParaFotosId,
  };
}

function localEfetivoConsulta(c: Pick<Consulta, "local_atendimento">): number | null {
  return c.local_atendimento ?? null;
}

export function profissionalOcupadoNoMesmoLocal(
  consulta: Pick<Consulta, "id" | "professional" | "local_atendimento">,
  outras: Array<Pick<Consulta, "id" | "status" | "professional" | "local_atendimento">>,
): boolean {
  const profissionalId = consulta.professional ?? null;
  if (!profissionalId) return false;
  const localId = localEfetivoConsulta(consulta);
  return outras.some(
    (c) =>
      c.id !== consulta.id &&
      c.status === "IN_PROGRESS" &&
      (c.professional ?? null) === profissionalId &&
      localEfetivoConsulta(c) === localId,
  );
}

/** Ainda não entrou em atendimento — o botão Iniciar dispara a API e abre a ficha. */
export function consultaPodeIniciarAtendimento(c: Pick<Consulta, "status" | "data_inicio">): boolean {
  return (c.status === "SCHEDULED" || c.status === "RECEBER") && !c.data_inicio;
}

/** Consulta em andamento que impede iniciar esta: o mesmo paciente, ou o profissional no mesmo local. */
export function consultaQueBloqueiaInicio<T extends Pick<Consulta, "id" | "status" | "patient" | "professional" | "local_atendimento">>(
  consulta: Pick<Consulta, "id" | "patient" | "professional" | "local_atendimento">,
  outras: T[],
): T | undefined {
  const mesmoPaciente = outras.find(
    (c) =>
      c.id !== consulta.id &&
      c.status === "IN_PROGRESS" &&
      c.patient === consulta.patient,
  );
  if (mesmoPaciente) return mesmoPaciente;
  if (!profissionalOcupadoNoMesmoLocal(consulta, outras)) return undefined;
  const profissionalId = consulta.professional ?? null;
  const localId = localEfetivoConsulta(consulta);
  return outras.find(
    (c) =>
      c.id !== consulta.id &&
      c.status === "IN_PROGRESS" &&
      (c.professional ?? null) === profissionalId &&
      localEfetivoConsulta(c) === localId,
  );
}

export function consultaPodeExcluirNoProntuario(
  c: Pick<
    Consulta,
    | "status"
    | "data_fim"
    | "appointment_status"
    | "valor_pago"
    | "payment_status"
    | "payment_method"
    | "payment_id"
  >,
): boolean {
  if (consultaEstaConcluida(c) || c.status === "CANCELLED") return false;
  if (consultaTemMovimentacaoFinanceira(c)) return false;
  return true;
}

export interface ProntuarioConsultaAtualAcoes {
  podeExcluir: boolean;
  podeIniciar: boolean;
  mostrarContinuar: boolean;
  bloqueadaPorOutraEmAndamento: boolean;
}

/** Ações do card da consulta atual no resumo do prontuário. */
export function prontuarioConsultaAtualAcoes(
  consulta: Consulta,
  todas: Consulta[],
): ProntuarioConsultaAtualAcoes {
  const podeIniciarBase = consultaPodeIniciarAtendimento(consulta);
  const bloqueadaPorOutraEmAndamento =
    podeIniciarBase && Boolean(consultaQueBloqueiaInicio(consulta, todas));
  const mostrarContinuar =
    consulta.status === "IN_PROGRESS" ||
    (!!consulta.data_inicio && consulta.status !== "COMPLETED" && consulta.status !== "CANCELLED");
  return {
    podeExcluir: consultaPodeExcluirNoProntuario(consulta),
    podeIniciar: podeIniciarBase && !bloqueadaPorOutraEmAndamento,
    mostrarContinuar,
    bloqueadaPorOutraEmAndamento,
  };
}

export { consultaProcedimentoLabelLista as consultaProcedimentoLabel } from "../consultas/consultas-types";
