import type {
  ProntuarioAnamneseItem,
  ProntuarioData,
  ProntuarioDocItem,
  ProntuarioEvolucaoItem,
} from "@/lib/clinica-beleza-api";
import { ANAMNESE_DISPLAY_FIELDS } from "./prontuario-types";
import type { ProntuarioDocTabId, ProntuarioTabId } from "./prontuario-types";

export function isProntuarioLocalTab(tab: ProntuarioTabId): boolean {
  return tab === "resumo" || tab === "fotos";
}

export function isProntuarioDocTab(tab: ProntuarioTabId): tab is ProntuarioDocTabId {
  return tab !== "anamnese" && tab !== "evolucao" && !isProntuarioLocalTab(tab);
}

export function getProntuarioDocsForTab(
  data: ProntuarioData,
  tab: ProntuarioDocTabId,
): ProntuarioDocItem[] {
  return data[tab] || [];
}

export function formatProntuarioDate(dateStr: string): string {
  try {
    return new Date(dateStr).toLocaleDateString("pt-BR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return dateStr;
  }
}

export { documentoTipoLabel as prontuarioTipoLabel } from "../consultas/documentos/documentos-types";

export function resolvePatientDisplayName(patient: { name?: string; nome?: string }): string {
  return patient.name || patient.nome || "Paciente";
}

/** Idade em anos completos a partir de YYYY-MM-DD (ou ISO). */
export function calcularIdadeAnos(dataNascimento?: string | null): number | null {
  const raw = (dataNascimento || "").trim();
  if (!raw) return null;
  const d = new Date(raw.length <= 10 ? `${raw}T12:00:00` : raw);
  if (Number.isNaN(d.getTime())) return null;
  const hoje = new Date();
  let idade = hoje.getFullYear() - d.getFullYear();
  const m = hoje.getMonth() - d.getMonth();
  if (m < 0 || (m === 0 && hoje.getDate() < d.getDate())) idade -= 1;
  if (idade < 0 || idade > 130) return null;
  return idade;
}

export function formatarDataCurtaBr(valor?: string | null): string {
  const raw = (valor || "").trim();
  if (!raw) return "";
  try {
    const d = new Date(raw.length <= 10 ? `${raw}T12:00:00` : raw);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleDateString("pt-BR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  } catch {
    return "";
  }
}

/** Data e horário curtos (pt-BR) para próximo atendimento. */
export function formatarDataHoraBr(valor?: string | null): string {
  const raw = (valor || "").trim();
  if (!raw) return "";
  try {
    const d = new Date(raw.length <= 10 ? `${raw}T12:00:00` : raw);
    if (Number.isNaN(d.getTime())) return "";
    const data = d.toLocaleDateString("pt-BR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
    if (raw.length <= 10) return data;
    const hora = d.toLocaleTimeString("pt-BR", {
      hour: "2-digit",
      minute: "2-digit",
    });
    return `${data} ${hora}`;
  } catch {
    return "";
  }
}

/**
 * Alertas de alergia no cabeçalho.
 * Vazio = não exibe (não interpreta como “sem alergia”).
 * Texto de negação explícita = info suave; demais = alerta clínico.
 */
export function tipoAlertaAlergia(
  texto?: string | null,
): { tipo: "alerta" | "ok"; texto: string } | null {
  const t = (texto || "").trim();
  if (!t) return null;
  const lower = t.toLowerCase();
  if (
    /^(nega|não|nao)\b/.test(lower) ||
    /\b(sem alerg|nenhuma alerg|n[aã]o possui alerg|desconhece alerg|nega alerg)/.test(lower)
  ) {
    return { tipo: "ok", texto: t };
  }
  return { tipo: "alerta", texto: t };
}

export function extractAnamneseDisplayFields(anamnese: ProntuarioAnamneseItem | null | undefined) {
  if (!anamnese) return [];
  return ANAMNESE_DISPLAY_FIELDS.map(({ key, label }) => {
    const raw = anamnese[key as keyof ProntuarioAnamneseItem];
    const value = raw == null ? "" : String(raw).trim();
    return { label, value };
  }).filter((f) => f.value);
}

export function extractEvolucaoDisplayFields(evo: ProntuarioEvolucaoItem) {
  return [
    { label: "Descrição", value: evo.descricao },
    { label: "Procedimento Realizado", value: evo.procedimento_realizado },
    { label: "Produtos Utilizados", value: evo.produtos_utilizados },
    { label: "Orientações", value: evo.orientacoes },
  ].filter((f) => f.value);
}

export function documentoCardKey(doc: ProntuarioDocItem): string {
  return `${doc.source}-${doc.id}`;
}
