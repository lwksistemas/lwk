import type { ProntuarioDocItem } from "@/lib/clinica-beleza-api";
import { prontuarioTipoLabel } from "./prontuario-utils";

export type DocsPeriodoFiltro = "" | "30" | "90" | "365";

export type ProntuarioDocsFiltros = {
  periodo: DocsPeriodoFiltro;
  profissional: string;
  tipo: string;
};

export const DOCS_FILTROS_VAZIOS: ProntuarioDocsFiltros = {
  periodo: "",
  profissional: "",
  tipo: "",
};

function docMs(doc: ProntuarioDocItem): number {
  const t = Date.parse(doc.created_at || "");
  return Number.isNaN(t) ? 0 : t;
}

export function profissionaisDosDocumentos(docs: ProntuarioDocItem[]): string[] {
  const nomes = new Set<string>();
  for (const d of docs) {
    const nome = (d.professional_name || "").trim();
    if (nome) nomes.add(nome);
  }
  return [...nomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
}

export function tiposDosDocumentos(docs: ProntuarioDocItem[]): Array<{ value: string; label: string }> {
  const map = new Map<string, string>();
  for (const d of docs) {
    const value = (d.tipo || "").trim();
    if (!value || map.has(value)) continue;
    map.set(value, prontuarioTipoLabel(value));
  }
  return [...map.entries()]
    .map(([value, label]) => ({ value, label }))
    .sort((a, b) => a.label.localeCompare(b.label, "pt-BR"));
}

export function filtrarDocumentosProntuario(
  docs: ProntuarioDocItem[],
  filtros: ProntuarioDocsFiltros,
  agora: Date = new Date(),
): ProntuarioDocItem[] {
  const dias = filtros.periodo ? Number(filtros.periodo) : 0;
  const corteMs = dias > 0 ? agora.getTime() - dias * 24 * 60 * 60 * 1000 : 0;
  const prof = filtros.profissional.trim().toLowerCase();
  const tipo = filtros.tipo.trim().toLowerCase();

  return [...docs]
    .filter((d) => {
      if (corteMs > 0) {
        const ms = docMs(d);
        if (!ms || ms < corteMs) return false;
      }
      if (prof && (d.professional_name || "").trim().toLowerCase() !== prof) return false;
      if (tipo && (d.tipo || "").trim().toLowerCase() !== tipo) return false;
      return true;
    })
    .sort((a, b) => docMs(b) - docMs(a));
}

export function resumoDocumento(conteudo: string, max = 180): string {
  const texto = (conteudo || "").replace(/\s+/g, " ").trim();
  if (!texto) return "";
  if (texto.length <= max) return texto;
  return `${texto.slice(0, max).trim()}…`;
}

export function origemDocumento(doc: ProntuarioDocItem): string {
  if (doc.source === "resultado_exame") return "Análise automatizada";
  if (doc.origem) return doc.origem;
  if (doc.source === "memed") return "Memed";
  return "Documento clínico";
}

/** Evita badge de tipo quando o título já contém o mesmo rótulo. */
export function deveExibirBadgeTipo(titulo: string, tipoLabel: string): boolean {
  const t = (titulo || "").trim().toLowerCase();
  const label = (tipoLabel || "").trim().toLowerCase();
  if (!t || !label) return Boolean(label);
  if (t === label) return false;
  // "Atestado / Declaração" vs título "Atestado"
  const partes = label.split("/").map((p) => p.trim()).filter(Boolean);
  if (partes.some((p) => t === p || t.includes(p))) return false;
  return true;
}
