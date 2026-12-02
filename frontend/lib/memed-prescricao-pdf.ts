import type { PrescricaoMemedItem } from "@/lib/clinica-beleza-api";
import {
  abrirPdfBlobFromResponse,
  fecharJanelaPdf,
  type ConsultaPdfModo,
} from "@/lib/consulta-print";

function mensagemErroApi(erro: unknown): string {
  if (erro instanceof Error) return erro.message;
  if (erro && typeof erro === "object") {
    const api = erro as { error?: string; detail?: string };
    if (api.error) return api.error;
    if (typeof api.detail === "string") return api.detail;
  }
  return "PDF da prescrição não disponível.";
}

async function extrairErroResposta(response: Response): Promise<string> {
  try {
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      const data = (await response.json()) as { error?: string; detail?: string };
      return data.error || data.detail || `Erro ao obter PDF (${response.status})`;
    }
    const text = await response.text();
    if (text.trim()) return text.slice(0, 200);
  } catch {
    /* ignore */
  }
  return `Erro ao obter PDF (${response.status})`;
}

/**
 * Abre/baixa o PDF da prescrição Memed.
 *
 * O PDF vem pela API (proxy da mídia), evitando CORS/assinatura no browser.
 * O download local usa nome estável via blob + Content-Disposition.
 */
export async function abrirPdfPrescricaoMemed(
  prescricao: Pick<PrescricaoMemedItem, "id" | "pdf_url">,
  modo: ConsultaPdfModo = "visualizar",
  janela?: Window | null,
): Promise<string> {
  try {
    const { clinicaBelezaFetch } = await import("@/lib/clinica-beleza-api");
    const response = await clinicaBelezaFetch(`/prescricoes-memed/${prescricao.id}/pdf/`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    if (!response.ok) {
      throw new Error(await extrairErroResposta(response));
    }
    await abrirPdfBlobFromResponse(response, modo, janela);
    return `prescricao-memed-${prescricao.id}`;
  } catch (erro) {
    if (janela !== undefined) fecharJanelaPdf(janela);
    throw new Error(mensagemErroApi(erro));
  }
}
