import type {
  ProntuarioAnamneseItem,
  ProntuarioData,
  ProntuarioDocItem,
  ProntuarioEvolucaoItem,
} from "@/lib/clinica-beleza-api";
import { ANAMNESE_DISPLAY_FIELDS } from "./prontuario-types";
import type { ProntuarioDocTabId, ProntuarioTabId } from "./prontuario-types";

export function isProntuarioLocalTab(tab: ProntuarioTabId): boolean {
  return (
    tab === "resumo" ||
    tab === "fotos" ||
    tab === "orcamentos" ||
    tab === "atendimento" ||
    tab === "financeiro"
  );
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

function formatNumeroBr(valor: string | number | null | undefined): string {
  if (valor == null || valor === "") return "";
  const n = Number(String(valor).replace(",", "."));
  if (Number.isNaN(n)) return String(valor).trim();
  return n.toLocaleString("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
}

function formatAnamneseFieldValue(
  key: (typeof ANAMNESE_DISPLAY_FIELDS)[number]["key"],
  raw: unknown,
  incluirVazios: boolean,
): string {
  if (key === "peso") {
    if (raw == null || raw === "") return incluirVazios ? "Não informado" : "";
    const n = formatNumeroBr(raw as string | number);
    return n ? `${n} kg` : incluirVazios ? "Não informado" : "";
  }
  if (key === "altura") {
    if (raw == null || raw === "") return incluirVazios ? "Não informado" : "";
    const n = formatNumeroBr(raw as string | number);
    return n ? `${n} m` : incluirVazios ? "Não informado" : "";
  }
  const value = raw == null ? "" : String(raw).trim();
  if (value) return value;
  return incluirVazios ? "Não informado" : "";
}

export function extractAnamneseDisplayFields(
  anamnese: ProntuarioAnamneseItem | null | undefined,
  options?: { incluirVazios?: boolean },
) {
  if (!anamnese) return [];
  const incluirVazios = Boolean(options?.incluirVazios);
  return ANAMNESE_DISPLAY_FIELDS.map(({ key, label }) => {
    const raw = anamnese[key as keyof ProntuarioAnamneseItem];
    const value = formatAnamneseFieldValue(key, raw, incluirVazios);
    return { label, value, vazio: value === "Não informado" };
  }).filter((f) => incluirVazios || (f.value && f.value !== "Não informado"));
}

export function extractEvolucaoDisplayFields(evo: ProntuarioEvolucaoItem) {
  const procedimentos =
    (evo.procedimentos && evo.procedimentos.length > 0
      ? evo.procedimentos
      : evo.procedimento_realizado
        ? [evo.procedimento_realizado]
        : []
    ).filter(Boolean);
  return [
    { label: "Descrição", value: evo.descricao },
    {
      label: procedimentos.length > 1 ? "Procedimentos" : "Procedimento Realizado",
      value: procedimentos.join(", "),
    },
    { label: "Produtos Utilizados", value: evo.produtos_utilizados },
    { label: "Orientações", value: evo.orientacoes },
  ].filter((f) => f.value);
}

export function evolucaoTemConteudoExtra(evo: ProntuarioEvolucaoItem, resumo: string): boolean {
  const campos = extractEvolucaoDisplayFields(evo);
  if (campos.length > 1) return true;
  const texto = (evo.descricao || evo.procedimento_realizado || "").trim();
  if (!texto) return false;
  return texto.length > (resumo || "").replace(/…$/, "").trim().length;
}

export function documentoCardKey(doc: ProntuarioDocItem): string {
  return `${doc.source}-${doc.id}`;
}
