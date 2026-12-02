export function decodeAssinaturaToken(tokenRaw: string): string {
  try {
    return decodeURIComponent(tokenRaw);
  } catch {
    return tokenRaw;
  }
}

export function buildAssinaturaConsentimentoUrls(tokenApiSegment: string) {
  const base = `/clinica-beleza/assinar-consentimento/${tokenApiSegment}`;
  return {
    termo: `${base}/`,
    pdf: `${base}/pdf/`,
  };
}

export function podeAssinarTermo(
  pdfPronto: boolean,
  pdfInteracaoFeita: boolean,
  declarouLeituraCompleta: boolean,
): boolean {
  return pdfPronto && pdfInteracaoFeita && declarouLeituraCompleta;
}

export function ehTcleInterativoPaciente(termo: {
  tipo_termo?: string;
  tipo_assinante?: string;
} | null): boolean {
  return termo?.tipo_termo === "interativo" && termo?.tipo_assinante === "paciente";
}

export type AcaoPacienteTermo = "consinto" | "duvidas" | "recusa";

/** Valores da seção "consinto": CONSINTO / TENHO DÚVIDAS / NÃO CONSINTO ("recuso" é legado). */
export function normalizarAcaoPaciente(valor?: string | null): AcaoPacienteTermo | null {
  const v = (valor || "").trim().toLowerCase();
  if (v === "consinto") return "consinto";
  if (v === "duvidas" || v === "dúvidas") return "duvidas";
  if (v === "nao_consinto" || v === "recusa" || v === "recuso") return "recusa";
  return null;
}

export function acaoDasRespostas(
  secoes: { id: string; tipo: string }[],
  respostas: Record<string, { consinto?: string }>,
): AcaoPacienteTermo | null {
  const secao = secoes.find((s) => s.tipo === "consinto");
  if (!secao) return null;
  return normalizarAcaoPaciente(respostas[secao.id]?.consinto);
}

/** Dúvida/motivo digitado na seção "consinto" (reaproveita o campo `duvidas`). */
export function textoManifestacaoDasRespostas(
  secoes: { id: string; tipo: string }[],
  respostas: Record<string, { duvidas?: string }>,
): string {
  const secao = secoes.find((s) => s.tipo === "consinto");
  if (!secao) return "";
  return (respostas[secao.id]?.duvidas || "").trim();
}

/** TENHO DÚVIDAS exige o texto; NÃO CONSINTO só registra; CONSINTO segue a regra completa. */
export function manifestacaoPodeEnviar(acao: AcaoPacienteTermo, texto: string): boolean | null {
  if (acao === "duvidas") return texto.trim().length > 0;
  if (acao === "recusa") return true;
  return null;
}

export function respostasInterativoValidas(
  secoes: { id: string; tipo: string }[],
  respostas: Record<string, { sim_nao?: string; consinto?: string }>,
): boolean {
  if (!secoes.length) return false;
  for (const secao of secoes) {
    const r = respostas[secao.id] || {};
    const simNao = (r.sim_nao || "").toLowerCase();
    if (secao.tipo === "sim_nao" && simNao !== "sim") return false;
    if (secao.tipo === "fotos" && simNao !== "sim" && simNao !== "nao" && simNao !== "não") {
      return false;
    }
    if (secao.tipo === "gravidez" && simNao !== "sim" && simNao !== "nao" && simNao !== "não") {
      return false;
    }
    if (secao.tipo === "consinto" && (r.consinto || "").toLowerCase() !== "consinto") {
      return false;
    }
  }
  return true;
}
