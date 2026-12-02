import { useCallback, useEffect, useRef, useState } from "react";
import { getPrimaryApiBaseUrl } from "@/lib/api-base";
import type { RespostaTcleInterativo, TermoConsentimentoData } from "./assinar-consentimento-types";
import type { ConfirmacaoAssinatura } from "@/components/assinatura/DocumentoJaAssinado";
import {
  acaoDasRespostas,
  buildAssinaturaConsentimentoUrls,
  decodeAssinaturaToken,
  ehTcleInterativoPaciente,
  manifestacaoPodeEnviar,
  podeAssinarTermo,
  textoManifestacaoDasRespostas,
  type AcaoPacienteTermo,
  respostasInterativoValidas,
} from "./assinar-consentimento-utils";

function slugNomeArquivo(texto: string): string {
  return (texto || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .toUpperCase()
    .slice(0, 50);
}

function nomePdfDoContentDisposition(header: string | null, fallback = "Termo.pdf"): string {
  if (!header) return fallback;
  const star = header.match(/filename\*=(?:UTF-8''|utf-8'')([^;]+)/i);
  if (star?.[1]) {
    try {
      const decoded = decodeURIComponent(star[1].trim().replace(/^"+|"+$/g, ""));
      if (decoded.toLowerCase().endsWith(".pdf")) return decoded;
    } catch {
      const raw = star[1].trim().replace(/^"+|"+$/g, "");
      if (raw.toLowerCase().endsWith(".pdf")) return raw;
    }
  }
  const plain = header.match(/filename="([^"]+)"/i) || header.match(/filename=([^;]+)/i);
  const nome = plain?.[1]?.trim() || "";
  return nome.toLowerCase().endsWith(".pdf") ? nome : fallback;
}

export function useAssinarConsentimento(tokenRaw: string) {
  const token = decodeAssinaturaToken(tokenRaw);
  const tokenApiSegment = encodeURIComponent(token);
  const urls = buildAssinaturaConsentimentoUrls(tokenApiSegment);

  const [loading, setLoading] = useState(true);
  const [termo, setTermo] = useState<TermoConsentimentoData | null>(null);
  const [erro, setErro] = useState("");
  const [jaAssinado, setJaAssinado] = useState<ConfirmacaoAssinatura | null>(null);
  const [assinando, setAssinando] = useState(false);
  const [sucesso, setSucesso] = useState(false);
  const [proximoStatus, setProximoStatus] = useState("");
  const [baixandoPdf, setBaixandoPdf] = useState(false);
  const [pdfBlobUrl, setPdfBlobUrl] = useState<string | null>(null);
  const [pdfFilename, setPdfFilename] = useState("Termo.pdf");
  const [pdfInlineLoading, setPdfInlineLoading] = useState(false);
  const [pdfInlineError, setPdfInlineError] = useState(false);
  const [pdfInteracaoFeita, setPdfInteracaoFeita] = useState(false);
  const [declarouLeituraCompleta, setDeclarouLeituraCompleta] = useState(false);
  const [pdfReloadKey, setPdfReloadKey] = useState(0);
  const [respostasInterativo, setRespostasInterativo] = useState<Record<string, RespostaTcleInterativo>>({});
  const [acaoSimples, setAcaoSimples] = useState<AcaoPacienteTermo>("consinto");
  const [textoSimples, setTextoSimples] = useState("");
  const [acaoRegistrada, setAcaoRegistrada] = useState<AcaoPacienteTermo>("consinto");
  const pdfBlobUrlRef = useRef<string | null>(null);

  const interativoPaciente = ehTcleInterativoPaciente(termo);
  const pdfPronto = Boolean(pdfBlobUrl) && !pdfInlineLoading && !pdfInlineError;
  const ehPaciente = termo?.tipo_assinante === "paciente";
  // CONSINTO / TENHO DÚVIDAS / NÃO CONSINTO: só CONSINTO exige a leitura/respostas completas.
  const acaoPaciente: AcaoPacienteTermo = !ehPaciente
    ? "consinto"
    : interativoPaciente
      ? acaoDasRespostas(termo?.secoes || [], respostasInterativo) ?? "consinto"
      : acaoSimples;
  const textoManifestacao = interativoPaciente
    ? textoManifestacaoDasRespostas(termo?.secoes || [], respostasInterativo)
    : textoSimples.trim();
  const podeAssinar =
    manifestacaoPodeEnviar(acaoPaciente, textoManifestacao) ??
    (interativoPaciente
      ? respostasInterativoValidas(termo?.secoes || [], respostasInterativo)
      : podeAssinarTermo(pdfPronto, pdfInteracaoFeita, declarouLeituraCompleta));

  useEffect(() => {
    pdfBlobUrlRef.current = pdfBlobUrl;
  }, [pdfBlobUrl]);

  useEffect(() => {
    return () => {
      if (pdfBlobUrlRef.current) {
        URL.revokeObjectURL(pdfBlobUrlRef.current);
        pdfBlobUrlRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const url = getPrimaryApiBaseUrl();
        const res = await fetch(`${url}${urls.termo}`);
        const data = await res.json();
        if (data.ja_assinado) {
          setJaAssinado(data);
          return;
        }
        if (!res.ok) {
          setErro(data.error || "Erro ao carregar termo");
          return;
        }
        setTermo(data);
      } catch {
        setErro("Erro ao carregar. Verifique sua conexão.");
      } finally {
        setLoading(false);
      }
    })();
  }, [urls.termo]);

  useEffect(() => {
    if (!termo) return;
    if (ehTcleInterativoPaciente(termo)) {
      setPdfInlineLoading(false);
      setPdfInlineError(false);
      return;
    }
    let cancelled = false;
    (async () => {
      setPdfBlobUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return null;
      });
      setPdfInlineLoading(true);
      setPdfInlineError(false);
      setPdfInteracaoFeita(false);
      setDeclarouLeituraCompleta(false);
      try {
        const url = getPrimaryApiBaseUrl();
        const res = await fetch(`${url}${urls.pdf}`);
        if (!res.ok) {
          if (!cancelled) setPdfInlineError(true);
          return;
        }
        const blob = await res.blob();
        if (cancelled) return;
        const fallback = (() => {
          const proc = slugNomeArquivo(termo.procedimentos_nomes || termo.titulo || "procedimento") || "PROCEDIMENTO";
          const pac = slugNomeArquivo(termo.paciente_nome || "paciente") || "PACIENTE";
          return `Termo_${proc}_${pac}.pdf`;
        })();
        setPdfFilename(nomePdfDoContentDisposition(res.headers.get("content-disposition"), fallback));
        const blobUrl = URL.createObjectURL(blob);
        if (cancelled) {
          URL.revokeObjectURL(blobUrl);
          return;
        }
        setPdfBlobUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return blobUrl;
        });
      } catch {
        if (!cancelled) setPdfInlineError(true);
      } finally {
        if (!cancelled) setPdfInlineLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [termo, urls.pdf, pdfReloadKey]);

  useEffect(() => {
    if (sucesso) {
      const t = setTimeout(() => window.close(), 3000);
      return () => clearTimeout(t);
    }
  }, [sucesso]);

  const assinar = useCallback(async () => {
    if (!podeAssinar) return;
    setAssinando(true);
    setErro("");
    try {
      const url = getPrimaryApiBaseUrl();
      const payload = ehPaciente
        ? {
            acao: acaoPaciente,
            texto: textoManifestacao,
            ...(interativoPaciente ? { respostas_interativo: respostasInterativo } : {}),
          }
        : {};
      const res = await fetch(`${url}${urls.termo}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        setErro(data.error || "Erro ao assinar");
        return;
      }
      setAcaoRegistrada(ehPaciente ? acaoPaciente : "consinto");
      setSucesso(true);
      setProximoStatus(data.proximo_status_display || data.proximo_status);
    } catch {
      setErro("Erro ao assinar. Tente novamente.");
    } finally {
      setAssinando(false);
    }
  }, [podeAssinar, ehPaciente, acaoPaciente, textoManifestacao, interativoPaciente, respostasInterativo, urls.termo]);

  const fetchPdf = useCallback(async (): Promise<{ blob: Blob; filename: string } | null> => {
    const url = getPrimaryApiBaseUrl();
    const res = await fetch(`${url}${urls.pdf}`);
    if (!res.ok) return null;
    const blob = await res.blob();
    const filename = nomePdfDoContentDisposition(res.headers.get("content-disposition"));
    setPdfFilename(filename);
    return { blob, filename };
  }, [urls.pdf]);

  const visualizarPdf = useCallback(async () => {
    if (pdfBlobUrl) {
      window.open(pdfBlobUrl, "_blank", "noopener,noreferrer");
      setPdfInteracaoFeita(true);
      return;
    }
    setBaixandoPdf(true);
    try {
      const got = await fetchPdf();
      if (!got) {
        setErro("Erro ao carregar PDF.");
        return;
      }
      const blobUrl = window.URL.createObjectURL(got.blob);
      window.open(blobUrl, "_blank", "noopener,noreferrer");
      setPdfInteracaoFeita(true);
      setTimeout(() => window.URL.revokeObjectURL(blobUrl), 60_000);
    } catch {
      setErro("Erro ao carregar PDF.");
    } finally {
      setBaixandoPdf(false);
    }
  }, [fetchPdf, pdfBlobUrl]);

  const baixarPdf = useCallback(async () => {
    setBaixandoPdf(true);
    setErro("");
    try {
      const { downloadBlobFile } = await import("@/lib/download-blob");
      if (pdfBlobUrl) {
        const res = await fetch(pdfBlobUrl);
        const blob = await res.blob();
        downloadBlobFile(blob, pdfFilename);
        setPdfInteracaoFeita(true);
        return;
      }
      const got = await fetchPdf();
      if (!got) {
        setErro("Erro ao baixar PDF.");
        return;
      }
      downloadBlobFile(got.blob, got.filename);
      setPdfInteracaoFeita(true);
    } catch {
      setErro("Erro ao baixar PDF.");
    } finally {
      setBaixandoPdf(false);
    }
  }, [fetchPdf, pdfBlobUrl, pdfFilename]);

  return {
    loading,
    termo,
    erro,
    jaAssinado,
    assinando,
    sucesso,
    proximoStatus,
    baixandoPdf,
    pdfBlobUrl,
    pdfInlineLoading,
    pdfInlineError,
    pdfInteracaoFeita,
    declarouLeituraCompleta,
    setDeclarouLeituraCompleta,
    pdfReloadKey,
    setPdfReloadKey,
    pdfPronto,
    podeAssinar,
    interativoPaciente,
    ehPaciente,
    acaoPaciente,
    acaoRegistrada,
    setAcaoSimples,
    textoSimples,
    setTextoSimples,
    respostasInterativo,
    patchRespostaInterativo: (id: string, data: Partial<RespostaTcleInterativo>) => {
      setRespostasInterativo((prev) => ({ ...prev, [id]: { ...prev[id], ...data } }));
    },
    assinar,
    visualizarPdf,
    baixarPdf,
  };
}
