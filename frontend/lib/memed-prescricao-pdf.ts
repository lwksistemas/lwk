import { ClinicaBelezaAPI, type PrescricaoMemedItem } from "@/lib/clinica-beleza-api";
import {
  baixarPdfUrlComNome,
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

/**
 * Abre/baixa o PDF da prescrição Memed.
 *
 * O arquivo original na mídia não é renomeado (assinatura/vínculo preservados).
 * O download local usa nome estável via blob + <a download>.
 */
function linkTemporarioMemed(url: string): boolean {
  try {
    const host = new URL(url).hostname.toLowerCase();
    return host === "memed.com.br" || host.endsWith(".memed.com.br");
  } catch {
    return false;
  }
}

function arquivoDaClinica(url: string): boolean {
  return url.includes("media.lwksistemas.com.br/files/") && !linkTemporarioMemed(url);
}

function nomeLocalPrescricao(prescricao: Pick<PrescricaoMemedItem, "id" | "pdf_url">): string {
  const url = (prescricao.pdf_url || "").trim();
  try {
    const base = new URL(url).pathname.split("/").pop() || "";
    if (base.toLowerCase().endsWith(".pdf") && !/^[0-9a-f-]{36}\.pdf$/i.test(base)) {
      return decodeURIComponent(base);
    }
  } catch {
    /* ignore */
  }
  return `Prescricao_Memed_${prescricao.id}.pdf`;
}

export async function abrirPdfPrescricaoMemed(
  prescricao: Pick<PrescricaoMemedItem, "id" | "pdf_url">,
  modo: ConsultaPdfModo = "visualizar",
  janela?: Window | null,
): Promise<string> {
  const salvo = (prescricao.pdf_url || "").trim();
  const salvoNaClinica = arquivoDaClinica(salvo);
  const nome = nomeLocalPrescricao(prescricao);

  try {
    const res = await ClinicaBelezaAPI.memed.obterPdf(prescricao.id);
    const url = arquivoDaClinica((res.pdf_url || "").trim()) ? res.pdf_url.trim() : "";
    if (url) {
      await baixarPdfUrlComNome(url, nome, modo, janela);
      return url;
    }
    if (salvoNaClinica) {
      await baixarPdfUrlComNome(salvo, nome, modo, janela);
      return salvo;
    }
    throw new Error("PDF da prescrição não disponível.");
  } catch (erro) {
    if (salvoNaClinica) {
      try {
        await baixarPdfUrlComNome(salvo, nome, modo, janela);
        return salvo;
      } catch {
        /* cai no throw abaixo */
      }
    }
    if (janela !== undefined) fecharJanelaPdf(janela);
    throw new Error(mensagemErroApi(erro));
  }
}
