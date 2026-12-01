import type { PacienteFotoItem } from "@/lib/clinica-beleza-api";

export function fotoComparacaoMs(f: PacienteFotoItem): number {
  const raw = f.created_at || f.consulta_data || "";
  // consulta_data pode vir como "dd/MM/yyyy HH:mm"
  if (/^\d{2}\/\d{2}\/\d{4}/.test(raw)) {
    const [data, hora = "00:00"] = raw.split(/\s+/);
    const [d, m, y] = data.split("/").map(Number);
    const [hh, mm] = hora.split(":").map((x) => Number(x) || 0);
    const dt = new Date(y, m - 1, d, hh, mm);
    return Number.isNaN(dt.getTime()) ? 0 : dt.getTime();
  }
  const t = Date.parse(raw);
  return Number.isNaN(t) ? 0 : t;
}

/** Mais antiga → mais recente (esquerda → direita). */
export function ordenarFotosCronologicas(fotos: PacienteFotoItem[]): PacienteFotoItem[] {
  return [...fotos].sort((a, b) => fotoComparacaoMs(a) - fotoComparacaoMs(b));
}

export function rotuloPosicaoCronologica(
  index: number,
  total: number,
  invertido: boolean,
): string {
  if (total <= 1) return "Registro";
  const primeiro = invertido ? "Posterior" : "Anterior";
  const ultimo = invertido ? "Anterior" : "Posterior";
  if (index === 0) return primeiro;
  if (index === total - 1) return ultimo;
  return "Intermediário";
}

export function diasEntreFotos(a: PacienteFotoItem, b: PacienteFotoItem): number | null {
  const ta = fotoComparacaoMs(a);
  const tb = fotoComparacaoMs(b);
  if (!ta || !tb) return null;
  const diff = Math.abs(tb - ta);
  return Math.round(diff / (24 * 60 * 60 * 1000));
}

export function intervaloDiasResumo(fotos: PacienteFotoItem[]): string | null {
  if (fotos.length < 2) return null;
  const dias = diasEntreFotos(fotos[0], fotos[fotos.length - 1]);
  if (dias == null) return null;
  if (dias === 0) return "Mesmo dia";
  if (dias === 1) return "1 dia entre a mais antiga e a mais recente";
  return `${dias} dias entre a mais antiga e a mais recente`;
}

export function legendaComparacaoFoto(
  f: PacienteFotoItem,
  index: number,
  total: number,
  invertido: boolean,
): string {
  const pos = rotuloPosicaoCronologica(index, total, invertido);
  const partes = [
    pos,
    f.consulta_data || null,
    f.professional_name || null,
    f.procedure_name || null,
  ].filter(Boolean);
  return partes.join(" · ");
}
