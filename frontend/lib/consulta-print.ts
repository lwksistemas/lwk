import { logger } from "@/lib/logger";

export interface ConsultaPrintMeta {
  patientName: string;
  professionalName: string;
  procedureName: string;
  consultaId: number;
  dataConsulta?: string;
}

export type ConsultaPrintSecao = "atendimento" | "produtos" | "anamnese" | "evolucao" | "evolucoes";

/** visualizar = abrir na aba; baixar = só download com nome do Content-Disposition;
 *  imprimir = abrir na aba (viewer nativo). Não usar iframe+print() (preview em branco). */
export type ConsultaPdfModo = "visualizar" | "imprimir" | "baixar";

/**
 * @deprecated Preferir abrir o PDF nativo (location.href). Mantido só para testes legados.
 * iframe + print() no Chrome deixa o preview em branco.
 */
export function escreverPaginaImpressaoPdf(win: Window, url: string): void {
  win.location.href = url;
}

/** Imprime HTML de cupom via iframe oculto na página atual (evita popup 320px com print quebrado). */
export function imprimirHtmlDocumento(html: string): void {
  const iframe = document.createElement("iframe");
  iframe.setAttribute("aria-hidden", "true");
  iframe.setAttribute("title", "Impressão");
  Object.assign(iframe.style, {
    position: "fixed",
    right: "0",
    bottom: "0",
    width: "0",
    height: "0",
    border: "0",
    opacity: "0",
    pointerEvents: "none",
  });
  document.body.appendChild(iframe);
  const doc = iframe.contentDocument;
  const win = iframe.contentWindow;
  if (!doc || !win) {
    iframe.remove();
    throw new Error("Não foi possível preparar a impressão.");
  }
  doc.open();
  doc.write(html);
  doc.close();

  let done = false;
  const cleanup = () => {
    if (done) return;
    done = true;
    setTimeout(() => {
      try {
        iframe.remove();
      } catch {
        /* silencioso */
      }
    }, 1500);
  };

  const go = () => {
    try {
      win.focus();
      win.print();
    } finally {
      cleanup();
    }
  };

  // load nem sempre dispara após document.write; agenda os dois caminhos
  iframe.addEventListener("load", () => setTimeout(go, 50));
  setTimeout(go, 300);
}

async function extrairErroApi(response: Response): Promise<string> {
  const fallback = `Erro ao gerar PDF (${response.status})`;
  try {
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      const data = (await response.json()) as { error?: string; detail?: string };
      return data.error || data.detail || fallback;
    }
    const text = await response.text();
    if (text.trim()) return text.slice(0, 200);
  } catch {
    // ignore
  }
  return fallback;
}

export function abrirPdfUrl(url: string, modo: ConsultaPdfModo = "visualizar"): void {
  void modo;
  const opened = window.open(url, "_blank");
  if (!opened) {
    throw new Error("Permita pop-ups para abrir o PDF.");
  }
}

/**
 * Abre uma aba em branco IMEDIATAMENTE (dentro do clique do usuário) para depois
 * receber a URL do PDF. Necessário quando a URL só fica disponível após um await
 * (ex.: buscar/gerar o PDF na API): abrir depois do await é bloqueado como pop-up.
 * Retorna null se o navegador bloqueou o pop-up já no clique.
 */
export function abrirJanelaPdf(): Window | null {
  return window.open("", "_blank");
}

/** Direciona uma aba pré-aberta (abrirJanelaPdf) para a URL do PDF já resolvida. */
export function direcionarJanelaPdf(
  win: Window | null,
  url: string,
  modo: ConsultaPdfModo = "visualizar",
): void {
  void modo;
  if (!win) {
    abrirPdfUrl(url, "visualizar");
    return;
  }
  win.location.href = url;
}

/** Fecha a aba pré-aberta quando a resolução do PDF falhou. */
export function fecharJanelaPdf(win: Window | null): void {
  try {
    win?.close();
  } catch {
    // silencioso
  }
}

function filenameFromContentDisposition(header: string | null | undefined): string | null {
  if (!header) return null;
  const star = header.match(/filename\*=(?:UTF-8''|utf-8'')([^;]+)/i);
  if (star?.[1]) {
    try {
      return decodeURIComponent(star[1].trim().replace(/^"+|"+$/g, ""));
    } catch {
      return star[1].trim().replace(/^"+|"+$/g, "");
    }
  }
  const plain = header.match(/filename="([^"]+)"/i) || header.match(/filename=([^;]+)/i);
  return plain?.[1]?.trim() || null;
}

/** Abre PDF com nome estável: baixar = só <a download>; visualizar = página com botão Baixar. */
export async function abrirPdfBlobNomeado(
  blob: Blob,
  nomeArquivo: string,
  modo: ConsultaPdfModo = "visualizar",
  janela?: Window | null,
): Promise<void> {
  const nome =
    nomeArquivo && nomeArquivo.toLowerCase().endsWith(".pdf")
      ? nomeArquivo.replace(/[/\\?%*:|"<>]/g, "_")
      : "documento.pdf";
  const { downloadBlobFile } = await import("@/lib/download-blob");

  if (modo === "baixar") {
    downloadBlobFile(blob, nome);
    fecharJanelaPdf(janela ?? null);
    return;
  }

  // Visualizar/imprimir: NÃO dispara download automático (evita arquivo duplicado).
  // Chrome/PWA: "Salvar" no viewer de blob: gera UUID — a página oferece um <a download> com o nome certo.
  const arquivo = new File([blob], nome, { type: "application/pdf" });
  const url = window.URL.createObjectURL(arquivo);
  const html = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${nome.replace(/</g, "")}</title>
<style>
  html,body{margin:0;height:100%;background:#1a1a1a;font-family:system-ui,sans-serif}
  .bar{display:flex;gap:12px;align-items:center;padding:10px 14px;background:#111;color:#eee;flex-wrap:wrap}
  .bar a{color:#fff;background:#8B3D52;padding:8px 14px;border-radius:8px;text-decoration:none;font-weight:600;font-size:14px}
  .bar span{font-size:13px;opacity:.85;word-break:break-all}
  iframe{border:0;width:100%;height:calc(100% - 52px);background:#333}
</style></head><body>
<div class="bar"><a id="dl" download="${nome.replace(/"/g, "")}" href="${url}">Baixar ${nome.replace(/</g, "")}</a>
<span>Use o botão Baixar para gravar com o nome correto (Chrome/PWA).</span></div>
<iframe title="${nome.replace(/"/g, "")}" src="${url}"></iframe>
</body></html>`;

  try {
    const alvo = janela && !janela.closed ? janela : window.open("", "_blank");
    if (!alvo) {
      downloadBlobFile(blob, nome);
      return;
    }
    alvo.document.open();
    alvo.document.write(html);
    alvo.document.close();
  } catch {
    downloadBlobFile(blob, nome);
    if (janela !== undefined) {
      try {
        direcionarJanelaPdf(janela, url, modo);
      } catch {
        fecharJanelaPdf(janela ?? null);
      }
    } else {
      abrirPdfUrl(url, modo);
    }
  }
  setTimeout(() => window.URL.revokeObjectURL(url), 120_000);
}

export async function abrirPdfBlobFromResponse(
  response: Response,
  modo: ConsultaPdfModo = "visualizar",
  janela?: Window | null,
): Promise<void> {
  const contentType = response.headers.get("content-type") || "";
  if (!contentType.includes("pdf") && !contentType.includes("octet-stream")) {
    const msg = await extrairErroApi(response);
    throw new Error(msg);
  }
  const blob = await response.blob();
  if (blob.size < 100) {
    throw new Error("PDF vazio ou inválido.");
  }
  const nomeHeader = filenameFromContentDisposition(response.headers.get("content-disposition"));
  const nome =
    nomeHeader && nomeHeader.toLowerCase().endsWith(".pdf")
      ? nomeHeader
      : "documento.pdf";
  await abrirPdfBlobNomeado(blob, nome, modo, janela);
}

/** Baixa PDF de URL externa/mídia com nome explícito (não altera o arquivo no servidor). */
export async function baixarPdfUrlComNome(
  url: string,
  nomeArquivo: string,
  modo: ConsultaPdfModo = "baixar",
  janela?: Window | null,
): Promise<void> {
  const response = await fetch(url, { credentials: "omit", mode: "cors" });
  if (!response.ok) {
    throw new Error("Não foi possível obter o PDF.");
  }
  const blob = await response.blob();
  if (blob.size < 100) {
    throw new Error("PDF vazio ou inválido.");
  }
  const nomeHeader = filenameFromContentDisposition(response.headers.get("content-disposition"));
  const nomePath = (() => {
    try {
      const path = new URL(url).pathname.split("/").pop() || "";
      return path.toLowerCase().endsWith(".pdf") ? decodeURIComponent(path) : "";
    } catch {
      return "";
    }
  })();
  // Preferência: nome clínico passado pelo app > Content-Disposition > nome do arquivo na mídia.
  const nome =
    (nomeArquivo && nomeArquivo.toLowerCase().endsWith(".pdf") && nomeArquivo) ||
    (nomeHeader && nomeHeader.toLowerCase().endsWith(".pdf") && nomeHeader) ||
    nomePath ||
    "documento.pdf";
  // Se a mídia ainda tem UUID no path, o nome clínico sobrescreve no download local.
  await abrirPdfBlobNomeado(blob, nome, modo, janela);
}

/** Gera PDF da seção da consulta (logo ou papel timbrado) e abre em nova aba. */
export async function imprimirConsultaPdf(
  consultaId: number,
  secao: ConsultaPrintSecao,
  modo: ConsultaPdfModo = "visualizar",
): Promise<void> {
  const secaoParam = secao === "evolucoes" ? "evolucao" : secao;
  const { clinicaBelezaFetch } = await import("@/lib/clinica-beleza-api");
  const response = await clinicaBelezaFetch(`/consultas/${consultaId}/pdf/?secao=${secaoParam}`);
  if (!response.ok) {
    const msg = await extrairErroApi(response);
    logger.warn("Erro ao gerar PDF da consulta:", response.status, msg);
    throw new Error(msg);
  }
  await abrirPdfBlobFromResponse(response, modo);
}

/** Gera PDF do documento clínico e abre/baixa com nome estável. */
export async function imprimirDocumentoPdf(
  doc: {
    id: number;
    pdf_url?: string | null;
  },
  modo: ConsultaPdfModo = "visualizar",
  janela?: Window | null,
): Promise<void> {
  if (doc.pdf_url) {
    await baixarPdfUrlComNome(
      doc.pdf_url,
      `Documento_Clinico_${doc.id}.pdf`,
      modo,
      janela,
    );
    return;
  }

  const { clinicaBelezaFetch } = await import("@/lib/clinica-beleza-api");
  const response = await clinicaBelezaFetch(`/documentos/${doc.id}/pdf/`);
  if (!response.ok) {
    const msg = await extrairErroApi(response);
    logger.warn("Erro ao gerar PDF do documento:", response.status, msg);
    throw new Error(msg);
  }
  await abrirPdfBlobFromResponse(response, modo, janela);
}
