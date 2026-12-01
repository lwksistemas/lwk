import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import { consultaPagamentoUi } from "@/hooks/clinica-beleza/consulta-detail-actions/consulta-detail-actions-utils";
import {
  consultaFoiRealizada,
  dataRefUltimoAtendimento,
  ordenarConsultasPorDataDesc,
} from "./prontuario-consultas-utils";

export type ResumoPeriodoFiltro = "" | "30" | "90" | "365";

export type ProntuarioResumoKpis = {
  total: number;
  finalizados: number;
  retornos: number;
  cancelados: number;
  ultimoEm: string | null;
  totalRecebido: number;
  aReceber: number;
};

export type ProntuarioResumoFiltros = {
  periodo: ResumoPeriodoFiltro;
  profissional: string;
  procedimento: string;
  status: string;
};

export const RESUMO_FILTROS_VAZIOS: ProntuarioResumoFiltros = {
  periodo: "",
  profissional: "",
  procedimento: "",
  status: "",
};

function consultaMs(c: Consulta): number {
  const raw = c.data_inicio || c.appointment_date || c.data_fim || "";
  const t = Date.parse(raw);
  return Number.isNaN(t) ? 0 : t;
}

export function isConsultaRetornoRealizado(c: Consulta): boolean {
  if (!consultaFoiRealizada(c)) return false;
  return Boolean(c.retorno_gratuito) || consultaPagamentoUi(c).mostrarIsento;
}

export function buildProntuarioResumoKpis(consultas: Consulta[]): ProntuarioResumoKpis {
  let finalizados = 0;
  let retornos = 0;
  let cancelados = 0;
  let totalRecebido = 0;
  let aReceber = 0;

  for (const c of consultas) {
    if (c.status === "CANCELLED") {
      cancelados += 1;
      continue;
    }
    if (consultaFoiRealizada(c)) {
      finalizados += 1;
      if (isConsultaRetornoRealizado(c)) retornos += 1;
    }
    totalRecebido += Math.max(0, Number(c.valor_pago ?? 0) || 0);
    if (c.status !== "CANCELLED") {
      aReceber += Math.max(0, Number(c.valor_restante ?? 0) || 0);
    }
  }

  return {
    total: consultas.length,
    finalizados,
    retornos,
    cancelados,
    ultimoEm: dataRefUltimoAtendimento(consultas),
    totalRecebido,
    aReceber,
  };
}

export function profissionaisDoHistorico(consultas: Consulta[]): string[] {
  const nomes = new Set<string>();
  for (const c of consultas) {
    const nome = (c.professional_name || "").trim();
    if (nome) nomes.add(nome);
  }
  return [...nomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
}

export function procedimentosDoHistorico(consultas: Consulta[]): string[] {
  const nomes = new Set<string>();
  for (const c of consultas) {
    for (const p of c.procedures_list || []) {
      const nome = (p.nome || "").trim();
      if (nome) nomes.add(nome);
    }
    const unico = (c.procedure_name || "").trim();
    if (unico) nomes.add(unico);
  }
  return [...nomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
}

export function filtrarConsultasResumo(
  consultas: Consulta[],
  filtros: ProntuarioResumoFiltros,
  agora: Date = new Date(),
): Consulta[] {
  const dias = filtros.periodo ? Number(filtros.periodo) : 0;
  const corteMs = dias > 0 ? agora.getTime() - dias * 24 * 60 * 60 * 1000 : 0;
  const procFiltro = filtros.procedimento.trim().toLowerCase();
  const profFiltro = filtros.profissional.trim().toLowerCase();
  const statusFiltro = filtros.status.trim();

  const filtradas = consultas.filter((c) => {
    if (corteMs > 0) {
      const ms = consultaMs(c);
      if (!ms || ms < corteMs) return false;
    }
    if (profFiltro && (c.professional_name || "").trim().toLowerCase() !== profFiltro) {
      return false;
    }
    if (statusFiltro) {
      if (statusFiltro === "RETORNO") {
        if (!isConsultaRetornoRealizado(c) && !consultaPagamentoUi(c).mostrarIsento) return false;
      } else if (c.status !== statusFiltro) {
        return false;
      }
    }
    if (procFiltro) {
      const nomes = [
        ...(c.procedures_list || []).map((p) => (p.nome || "").toLowerCase()),
        (c.procedure_name || "").toLowerCase(),
      ];
      if (!nomes.some((n) => n === procFiltro || n.includes(procFiltro))) return false;
    }
    return true;
  });

  return ordenarConsultasPorDataDesc(filtradas);
}
