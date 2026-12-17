/**
 * Namespace lazy-loaded da API de prontuário (PDF).
 */
import type { ProntuarioData } from "./types-entities";
import { clinicaBelezaFetch } from "./fetch";
import { buildClinicaBelezaListUrl, parseClinicaBelezaResponseBody } from "./pagination";

async function apiGet<T>(path: string, params?: Record<string, string>): Promise<T> {
  const url = params ? buildClinicaBelezaListUrl(path, params) : path;
  const res = await clinicaBelezaFetch(url);
  const data = await parseClinicaBelezaResponseBody(res);
  if (!res.ok) throw data;
  return data as T;
}

/**
 * Normaliza um item de documento do prontuário. O backend serializa com
 * `tipo_fonte`/`profissional_nome`/`data`, mas o app usa `source`/
 * `professional_name`/`created_at`. Sem este mapeamento, `doc.source` fica
 * undefined e o botão "Visualizar" não sabe se é Memed (não abre o PDF).
 */
export function normalizarDocItem(raw: Record<string, unknown>): Record<string, unknown> {
  const tipoFonte = raw.tipo_fonte ?? raw.source;
  let source: "memed" | "resultado_exame" | "documento_clinico" = "documento_clinico";
  if (tipoFonte === "prescricao_memed" || tipoFonte === "memed") {
    source = "memed";
  } else if (tipoFonte === "resultado_exame") {
    source = "resultado_exame";
  }
  return {
    ...raw,
    source,
    professional_name: raw.professional_name ?? raw.profissional_nome ?? null,
    created_at: raw.created_at ?? raw.data ?? null,
    consulta_numero: raw.consulta_numero ?? null,
    origem: raw.origem ?? null,
  };
}

function normalizarEvolucaoItem(raw: Record<string, unknown>): Record<string, unknown> {
  const procedimentos = Array.isArray(raw.procedimentos)
    ? (raw.procedimentos as unknown[]).map((p) => String(p || "").trim()).filter(Boolean)
    : undefined;
  return {
    ...raw,
    professional_name: raw.professional_name ?? raw.profissional_nome ?? null,
    created_at: raw.created_at ?? raw.data ?? null,
    consulta_numero: raw.consulta_numero ?? null,
    procedimentos,
  };
}

function normalizarAnamneseItem(
  raw: Record<string, unknown> | null | undefined,
): Record<string, unknown> | null {
  if (!raw) return null;
  return {
    ...raw,
    professional_name: raw.professional_name ?? raw.profissional_nome ?? null,
    created_at: raw.created_at ?? raw.data ?? null,
    consulta_numero: raw.consulta_numero ?? null,
  };
}

function normalizarProntuario(data: ProntuarioData): ProntuarioData {
  const secoesDoc: Array<keyof ProntuarioData> = [
    "receituario",
    "pedido_exame",
    "atestado",
    "documento_personalizado",
  ];
  const out = { ...data } as Record<string, unknown>;
  for (const secao of secoesDoc) {
    const lista = data[secao];
    if (Array.isArray(lista)) {
      out[secao] = lista.map((item) =>
        normalizarDocItem(item as unknown as Record<string, unknown>),
      );
    }
  }
  if (Array.isArray(data.evolucao)) {
    out.evolucao = data.evolucao.map((item) =>
      normalizarEvolucaoItem(item as unknown as Record<string, unknown>),
    );
  }
  out.anamnese = normalizarAnamneseItem(
    data.anamnese as unknown as Record<string, unknown> | null | undefined,
  );
  if (Array.isArray(data.anamneses)) {
    out.anamneses = data.anamneses
      .map((item) => normalizarAnamneseItem(item as unknown as Record<string, unknown>))
      .filter((item): item is Record<string, unknown> => item !== null);
  }
  return out as unknown as ProntuarioData;
}

export const prontuarioApi = {
  get: async (patientId: number, secao?: string) => {
    const data = await apiGet<ProntuarioData>(
      `/patients/${patientId}/prontuario/`,
      secao ? { secao } : undefined,
    );
    return normalizarProntuario(data);
  },
};

export type ProntuarioApi = typeof prontuarioApi;
