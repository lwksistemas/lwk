import type { PacienteFotoItem } from "@/lib/clinica-beleza-api";

export type FotosPeriodoFiltro = "" | "30" | "90" | "365";

export type ProntuarioFotosFiltros = {
  periodo: FotosPeriodoFiltro;
  consultaId: string;
  procedimento: string;
  regiao: string;
};

export const FOTOS_FILTROS_VAZIOS: ProntuarioFotosFiltros = {
  periodo: "",
  consultaId: "",
  procedimento: "",
  regiao: "",
};

export type FotoGrupoAtendimento = {
  key: string;
  consultaId: number | null;
  consultaNumero: string;
  consultaData: string;
  professionalName: string;
  procedureName: string;
  fotos: PacienteFotoItem[];
};

function fotoMs(f: PacienteFotoItem): number {
  const raw = f.created_at || "";
  const t = Date.parse(raw);
  return Number.isNaN(t) ? 0 : t;
}

export function procedimentosDasFotos(fotos: PacienteFotoItem[]): string[] {
  const nomes = new Set<string>();
  for (const f of fotos) {
    const nome = (f.procedure_name || "").trim();
    if (nome) nomes.add(nome);
  }
  return [...nomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
}

export function regioesDasFotos(fotos: PacienteFotoItem[]): string[] {
  const nomes = new Set<string>();
  for (const f of fotos) {
    const nome = (f.regiao_corporal || "").trim();
    if (nome) nomes.add(nome);
  }
  return [...nomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
}

export function atendimentosDasFotos(
  fotos: PacienteFotoItem[],
): Array<{ id: number; label: string }> {
  const map = new Map<number, string>();
  for (const f of fotos) {
    if (!f.consulta_id || map.has(f.consulta_id)) continue;
    const num = f.consulta_numero ? `#${f.consulta_numero}` : `#${f.consulta_id}`;
    const data = f.consulta_data || "";
    map.set(f.consulta_id, data ? `${num} · ${data}` : num);
  }
  return [...map.entries()]
    .map(([id, label]) => ({ id, label }))
    .sort((a, b) => b.id - a.id);
}

export function filtrarFotosProntuario(
  fotos: PacienteFotoItem[],
  filtros: ProntuarioFotosFiltros,
  agora: Date = new Date(),
): PacienteFotoItem[] {
  const dias = filtros.periodo ? Number(filtros.periodo) : 0;
  const corteMs = dias > 0 ? agora.getTime() - dias * 24 * 60 * 60 * 1000 : 0;
  const consultaId = filtros.consultaId ? Number(filtros.consultaId) : 0;
  const proc = filtros.procedimento.trim().toLowerCase();
  const regiao = filtros.regiao.trim().toLowerCase();

  return fotos.filter((f) => {
    if (corteMs > 0) {
      const ms = fotoMs(f);
      if (!ms || ms < corteMs) return false;
    }
    if (consultaId && f.consulta_id !== consultaId) return false;
    if (proc && (f.procedure_name || "").trim().toLowerCase() !== proc) return false;
    if (regiao && (f.regiao_corporal || "").trim().toLowerCase() !== regiao) return false;
    return true;
  });
}

export function agruparFotosPorAtendimento(fotos: PacienteFotoItem[]): FotoGrupoAtendimento[] {
  const grupos = new Map<string, FotoGrupoAtendimento>();
  for (const f of fotos) {
    const key = f.consulta_id ? `c-${f.consulta_id}` : `f-${f.id}`;
    let grupo = grupos.get(key);
    if (!grupo) {
      grupo = {
        key,
        consultaId: f.consulta_id || null,
        consultaNumero: f.consulta_numero || (f.consulta_id ? String(f.consulta_id) : ""),
        consultaData: f.consulta_data || "",
        professionalName: (f.professional_name || "").trim(),
        procedureName: (f.procedure_name || "").trim(),
        fotos: [],
      };
      grupos.set(key, grupo);
    }
    grupo.fotos.push(f);
  }
  return [...grupos.values()].sort((a, b) => {
    const ta = Math.max(...a.fotos.map(fotoMs), 0);
    const tb = Math.max(...b.fotos.map(fotoMs), 0);
    return tb - ta;
  });
}
