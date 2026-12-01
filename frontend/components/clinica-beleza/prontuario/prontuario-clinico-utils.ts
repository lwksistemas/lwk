import type {
  ProntuarioAnamneseItem,
  ProntuarioEvolucaoItem,
} from "@/lib/clinica-beleza-api";

export type ClinicoPeriodoFiltro = "" | "30" | "90" | "365";

export type EvolucaoFiltros = {
  periodo: ClinicoPeriodoFiltro;
  profissional: string;
  procedimento: string;
};

export const EVOLUCAO_FILTROS_VAZIOS: EvolucaoFiltros = {
  periodo: "",
  profissional: "",
  procedimento: "",
};

function evoMs(evo: ProntuarioEvolucaoItem): number {
  const t = Date.parse(evo.created_at || "");
  return Number.isNaN(t) ? 0 : t;
}

export function profissionaisDasEvolucoes(evolucoes: ProntuarioEvolucaoItem[]): string[] {
  const nomes = new Set<string>();
  for (const e of evolucoes) {
    const nome = (e.professional_name || "").trim();
    if (nome) nomes.add(nome);
  }
  return [...nomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
}

export function procedimentosDasEvolucoes(evolucoes: ProntuarioEvolucaoItem[]): string[] {
  const nomes = new Set<string>();
  for (const e of evolucoes) {
    const lista =
      e.procedimentos && e.procedimentos.length > 0
        ? e.procedimentos
        : e.procedimento_realizado
          ? [e.procedimento_realizado]
          : [];
    for (const nome of lista) {
      const t = (nome || "").trim();
      if (t) nomes.add(t);
    }
  }
  return [...nomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
}

export function filtrarEvolucoes(
  evolucoes: ProntuarioEvolucaoItem[],
  filtros: EvolucaoFiltros,
  agora: Date = new Date(),
): ProntuarioEvolucaoItem[] {
  const dias = filtros.periodo ? Number(filtros.periodo) : 0;
  const corteMs = dias > 0 ? agora.getTime() - dias * 24 * 60 * 60 * 1000 : 0;
  const prof = filtros.profissional.trim().toLowerCase();
  const proc = filtros.procedimento.trim().toLowerCase();

  return [...evolucoes]
    .filter((e) => {
      if (corteMs > 0) {
        const ms = evoMs(e);
        if (!ms || ms < corteMs) return false;
      }
      if (prof && (e.professional_name || "").trim().toLowerCase() !== prof) return false;
      if (proc) {
        const lista =
          e.procedimentos && e.procedimentos.length > 0
            ? e.procedimentos
            : e.procedimento_realizado
              ? [e.procedimento_realizado]
              : [];
        const hit = lista.some((p) => (p || "").trim().toLowerCase() === proc);
        if (!hit) return false;
      }
      return true;
    })
    .sort((a, b) => evoMs(b) - evoMs(a));
}

export function resumoEvolucao(texto: string, max = 160): string {
  const t = (texto || "").replace(/\s+/g, " ").trim();
  if (!t) return "";
  if (t.length <= max) return t;
  return `${t.slice(0, max).trim()}…`;
}

export function anamneseTemAlerta(anamnese: ProntuarioAnamneseItem | null | undefined): boolean {
  if (!anamnese) return false;
  return Boolean(String(anamnese.alergias || "").trim() || String(anamnese.condicoes_clinicas || "").trim());
}
