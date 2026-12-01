import type { PacienteFotoItem } from "@/lib/clinica-beleza-api";

/** Parse de data BR "dd/MM/yyyy HH:mm" ou ISO → ms local. */
function parseDataHoraMs(raw: string): number {
  const s = (raw || "").trim();
  if (!s) return 0;
  if (/^\d{2}\/\d{2}\/\d{4}/.test(s)) {
    const [data, hora = "00:00"] = s.split(/\s+/);
    const [d, m, y] = data.split("/").map(Number);
    const [hh, mm] = hora.split(":").map((x) => Number(x) || 0);
    const dt = new Date(y, m - 1, d, hh, mm);
    return Number.isNaN(dt.getTime()) ? 0 : dt.getTime();
  }
  const t = Date.parse(s);
  return Number.isNaN(t) ? 0 : t;
}

/**
 * Referência temporal da comparação: data/hora do atendimento;
 * inclusão da foto (`created_at`) só como fallback.
 */
export function fotoComparacaoMs(f: PacienteFotoItem): number {
  const atendimento = parseDataHoraMs(f.consulta_data || "");
  if (atendimento) return atendimento;
  return parseDataHoraMs(f.created_at || "");
}

/** Mais antiga → mais recente (esquerda → direita); id desempata. */
export function ordenarFotosCronologicas(fotos: PacienteFotoItem[]): PacienteFotoItem[] {
  return [...fotos].sort((a, b) => {
    const da = fotoComparacaoMs(a) - fotoComparacaoMs(b);
    return da !== 0 ? da : a.id - b.id;
  });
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
  return "Intermediária";
}

function chaveMomento(f: PacienteFotoItem): string {
  if (f.consulta_id != null && Number(f.consulta_id) > 0) {
    return `consulta:${f.consulta_id}`;
  }
  const dia = dataCalendarioUtcMs(f);
  if (dia != null) return `dia:${dia}`;
  return `foto:${f.id}`;
}

/** True se cada foto é de um atendimento/momento diferente. */
export function momentosCronologicosDistintos(fotos: PacienteFotoItem[]): boolean {
  if (fotos.length <= 1) return true;
  return new Set(fotos.map(chaveMomento)).size === fotos.length;
}

export function rotuloIdentificacaoFoto(
  index: number,
  total: number,
  invertido: boolean,
  momentosDistintos: boolean,
): string {
  if (!momentosDistintos) return `Foto ${index + 1}`;
  return rotuloPosicaoCronologica(index, total, invertido);
}

/** Dia civil: prioriza data do atendimento (dd/MM/yyyy). */
function dataCalendarioUtcMs(f: PacienteFotoItem): number | null {
  const consulta = (f.consulta_data || "").trim();
  if (/^\d{2}\/\d{2}\/\d{4}/.test(consulta)) {
    const [data] = consulta.split(/\s+/);
    const [d, m, y] = data.split("/").map(Number);
    if (y && m && d) return Date.UTC(y, m - 1, d);
  }
  const iso = (f.created_at || "").trim();
  const mIso = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (mIso) {
    return Date.UTC(Number(mIso[1]), Number(mIso[2]) - 1, Number(mIso[3]));
  }
  const ta = fotoComparacaoMs(f);
  if (!ta) return null;
  const dt = new Date(ta);
  return Date.UTC(dt.getFullYear(), dt.getMonth(), dt.getDate());
}

/** Diferença em dias de calendário (ex.: 27/08 → 21/11 = 86). */
export function diasEntreFotos(a: PacienteFotoItem, b: PacienteFotoItem): number | null {
  const ua = dataCalendarioUtcMs(a);
  const ub = dataCalendarioUtcMs(b);
  if (ua == null || ub == null) return null;
  return Math.round(Math.abs(ub - ua) / (24 * 60 * 60 * 1000));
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
  momentosDistintos: boolean,
): string {
  const pos = rotuloIdentificacaoFoto(index, total, invertido, momentosDistintos);
  const partes = [
    pos,
    f.consulta_data || null,
    f.professional_name || null,
    f.procedure_name || null,
  ].filter(Boolean);
  return partes.join(" · ");
}
