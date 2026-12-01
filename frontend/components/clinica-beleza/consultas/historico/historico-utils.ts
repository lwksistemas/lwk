import type { DocumentoClinicoItem } from "@/lib/clinica-beleza-api";
import type { PrescricaoMemedItem } from "@/lib/clinica-beleza-api";
import { DOCUMENTO_TIPO_LABEL } from "../documentos/documentos-types";

export const TIPO_LABELS: Record<string, string> = DOCUMENTO_TIPO_LABEL;

export function parseListaDocumentos(data: unknown): DocumentoClinicoItem[] {
  if (Array.isArray(data)) return data;
  if (data && typeof data === "object" && Array.isArray((data as { results?: unknown }).results)) {
    return (data as { results: DocumentoClinicoItem[] }).results;
  }
  return [];
}

export type MemedSecaoProntuario = "receituario" | "pedido_exame" | "atestado";

/** Espelha `classificar_secao_prescricao_memed` do backend (sinais do payload). */
export function classificarSecaoPrescricaoMemed(
  p: Pick<PrescricaoMemedItem, "itens" | "resumo">,
): MemedSecaoProntuario {
  const itens = Array.isArray(p.itens) ? p.itens : [];
  const resumo = String(p.resumo || "").toLowerCase();
  let temExame = false;
  let temAtestado = false;

  for (const item of itens) {
    const tipo = String(item?.tipo || "").trim().toLowerCase();
    const receituario = String(item?.receituario || "").trim().toLowerCase();
    const bruto = item as Record<string, unknown>;
    if (tipo === "exame" || receituario === "exame" || bruto.tuss || bruto.TUSS) {
      temExame = true;
    }
    if (
      tipo === "atestado" ||
      tipo === "declaracao" ||
      tipo === "declaração" ||
      ["atestado", "declara", "comparecimento"].some((k) => `${tipo} ${receituario}`.includes(k))
    ) {
      temAtestado = true;
    }
  }

  if (resumo.includes("pedido de exame") || resumo.includes("tuss")) temExame = true;
  if (
    ["atestado", "declaração de comparecimento", "declaracao de comparecimento", "comparecimento"].some(
      (k) => resumo.includes(k),
    )
  ) {
    temAtestado = true;
  }

  if (temExame && !temAtestado) return "pedido_exame";
  if (temAtestado) return "atestado";
  return "receituario";
}

export function tituloPrescricaoMemed(
  p: Pick<PrescricaoMemedItem, "itens" | "resumo">,
): string {
  const secao = classificarSecaoPrescricaoMemed(p);
  if (secao === "pedido_exame") return "Pedido de Exame";
  if (secao === "atestado") return "Atestado / Declaração";
  return "Receituário";
}

export function labelPrescricaoMemed(p: PrescricaoMemedItem): string {
  const secao = classificarSecaoPrescricaoMemed(p);
  if (secao === "pedido_exame") return "Exames (Memed)";
  if (secao === "atestado") return "Atestado (Memed)";
  return "Receituário (Memed)";
}

export function agruparPrescricoesPorConsulta(
  prescricoes: PrescricaoMemedItem[],
): Record<number, PrescricaoMemedItem[]> {
  return prescricoes.reduce<Record<number, PrescricaoMemedItem[]>>((acc, p) => {
    if (p.consulta == null) return acc;
    if (!acc[p.consulta]) acc[p.consulta] = [];
    acc[p.consulta].push(p);
    return acc;
  }, {});
}
