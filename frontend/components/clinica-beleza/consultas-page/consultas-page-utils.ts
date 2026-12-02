import { formatClinicaDataCurta, formatClinicaHora } from "@/lib/clinica-beleza-datetime";
import { formatApiErrorBody } from "@/lib/api-errors";
import type { Consulta } from "../consultas/consultas-types";

export function buildConsultasBasePath(slug: string): string {
  return `/loja/${slug}/clinica-beleza/consultas`;
}

export function buildConsultaDetailHref(slug: string, consultaId: number): string {
  return `${buildConsultasBasePath(slug)}?id=${consultaId}`;
}

/** DD/MM/AAAA HH:mm — sem segundos. */
export function formatConsultaListDate(date?: string | null): string {
  if (!date) return "—";
  const d = new Date(date);
  if (Number.isNaN(d.getTime())) return "—";
  return `${formatClinicaDataCurta(d)} ${formatClinicaHora(d)}`;
}

export function findConsultaInList(consultas: Consulta[], idParam: string): Consulta | undefined {
  return consultas.find((c) => String(c.id) === idParam);
}

export function extractConsultaDeepLinkError(e: unknown): string {
  return formatApiErrorBody(e) || "Consulta não encontrada ou sem permissão para visualizá-la.";
}

export function isNovaConsultaQuery(searchParams: URLSearchParams): boolean {
  return searchParams.get("novo") === "1";
}

export type ConsultasListaVista = "finalizadas" | "iniciar" | null;
export type ConsultasPeriodo = "hoje" | "mes_atual" | "mes_passado" | "periodo" | "historico";
export type ConsultasIndicador = "iniciar" | "finalizadas" | null;

function isoDataLocal(d: Date): string {
  const mes = String(d.getMonth() + 1).padStart(2, "0");
  const dia = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mes}-${dia}`;
}

/** Intervalo do filtro da lista. Histórico = sem datas. Por período usa as datas informadas. */
export function intervaloPeriodoConsultas(
  periodo: ConsultasPeriodo,
  custom: { inicio: string; fim: string } = { inicio: "", fim: "" },
  hoje: Date = new Date(),
): { data_inicio: string; data_fim: string } {
  if (periodo === "historico") {
    return { data_inicio: "", data_fim: "" };
  }
  if (periodo === "periodo") {
    return { data_inicio: custom.inicio, data_fim: custom.fim };
  }
  if (periodo === "hoje") {
    const dia = isoDataLocal(hoje);
    return { data_inicio: dia, data_fim: dia };
  }
  const ano = hoje.getFullYear();
  const mes = hoje.getMonth();
  if (periodo === "mes_passado") {
    return {
      data_inicio: isoDataLocal(new Date(ano, mes - 1, 1)),
      data_fim: isoDataLocal(new Date(ano, mes, 0)),
    };
  }
  return {
    data_inicio: isoDataLocal(new Date(ano, mes, 1)),
    data_fim: isoDataLocal(new Date(ano, mes + 1, 0)),
  };
}

/** Query da lista. Vista null = sem filtro de fila/status. */
export function buildConsultasListQueryParams(opts: {
  patientId?: number | null;
  professionalId?: number | null;
  vista?: ConsultasListaVista;
  dataInicio?: string | null;
  dataFim?: string | null;
  search?: string | null;
}): Record<string, string | number> {
  // undefined → fila iniciar (padrão da tela); null → sem filtro de vista.
  const vista = opts.vista === undefined ? "iniciar" : opts.vista;
  const params: Record<string, string | number> = {};
  if (opts.patientId) {
    params.patient = opts.patientId;
  }
  if (opts.search?.trim()) {
    params.search = opts.search.trim();
  }
  if (vista === "finalizadas") {
    params.status = "COMPLETED";
  } else if (vista === "iniciar" && !opts.patientId) {
    // Com paciente selecionado, mostra o histórico completo (sem fila).
    params.fila = "iniciar";
  }
  if (opts.professionalId) {
    params.professional = opts.professionalId;
  }
  if (opts.dataInicio) params.data_inicio = opts.dataInicio;
  if (opts.dataFim) params.data_fim = opts.dataFim;
  return params;
}

export function emptyMessageConsultas(opts: {
  vista: ConsultasListaVista;
  search?: string;
  profissionalId?: number | null;
}): string {
  if (opts.search?.trim()) {
    return "Nenhum atendimento encontrado para a pesquisa.";
  }
  if (opts.profissionalId && opts.vista === "iniciar") {
    return "Nenhum atendimento para iniciar deste profissional.";
  }
  if (opts.vista === "finalizadas") {
    return "Nenhum atendimento finalizado no período.";
  }
  if (opts.vista === "iniciar") {
    return "Nenhum atendimento para iniciar. Na Agenda, marque o cliente como presente.";
  }
  return "Nenhum atendimento no período selecionado.";
}
