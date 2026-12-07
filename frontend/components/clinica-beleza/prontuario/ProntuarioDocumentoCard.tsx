"use client";

import { useState } from "react";
import { Download, Eye } from "lucide-react";
import { useToast } from "@/components/ui/Toast";
import type { ProntuarioDocItem } from "@/lib/clinica-beleza-api";
import { abrirJanelaPdf } from "@/lib/consulta-print";
import { printProntuarioDocument } from "./prontuario-document-print";
import { formatProntuarioDate, prontuarioTipoLabel } from "./prontuario-utils";
import {
  deveExibirBadgeTipo,
  origemDocumento,
  resumoDocumento,
} from "./prontuario-documentos-utils";

interface ProntuarioDocumentoCardProps {
  doc: ProntuarioDocItem;
  ocultarAtendimento?: boolean;
}

export function ProntuarioDocumentoCard({ doc, ocultarAtendimento = false }: ProntuarioDocumentoCardProps) {
  const toast = useToast();
  const [opening, setOpening] = useState(false);
  const [expandido, setExpandido] = useState(false);

  const tipoLabel = prontuarioTipoLabel(doc.tipo);
  const tituloBruto = (doc.titulo || "").trim();
  // Evita "Prescrição Memed | Receituário | Memed" — alinha ao padrão Exames/Atestados.
  const titulo =
    !tituloBruto ||
    (tituloBruto.toLowerCase() === "prescrição memed" && doc.tipo === "receituario")
      ? tipoLabel
      : tituloBruto;
  const resumo = resumoDocumento(doc.conteudo);
  const conteudoLongo = (doc.conteudo || "").trim().length > (resumo.length || 0);
  const origem = origemDocumento(doc);
  const temPdf = Boolean(doc.pdf_url);
  const mostrarTipo = deveExibirBadgeTipo(titulo, tipoLabel);
  const ehAnaliseIa = doc.source === "resultado_exame";

  const handleVisualizar = async () => {
    if (opening) return;
    setOpening(true);
    const janela =
      doc.source === "memed" || doc.source === "resultado_exame" ? abrirJanelaPdf() : undefined;
    if (janela) {
      try {
        janela.document.write(
          `<!doctype html><html><head><meta charset="utf-8"><title>Documento</title></head>
           <body style="font-family:system-ui;padding:24px;color:#333"><p>Gerando PDF…</p></body></html>`,
        );
        janela.document.close();
      } catch {
        /* PWA/sandbox pode bloquear write — direcionar depois */
      }
    }
    try {
      await printProntuarioDocument(doc, janela);
    } catch (e) {
      const { fecharJanelaPdf } = await import("@/lib/consulta-print");
      fecharJanelaPdf(janela ?? null);
      toast.error(e instanceof Error ? e.message : "Não foi possível visualizar o documento.");
    } finally {
      setOpening(false);
    }
  };

  /** Memed: resolve o original via API e baixa com nome estável (não renomeia mídia). */
  const handleBaixarMemed = async () => {
    if (opening) return;
    setOpening(true);
    try {
      const { abrirPdfPrescricaoMemed } = await import("@/lib/memed-prescricao-pdf");
      await abrirPdfPrescricaoMemed({ id: doc.id, pdf_url: doc.pdf_url }, "baixar");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Não foi possível baixar o PDF da Memed.");
    } finally {
      setOpening(false);
    }
  };

  const handleBaixarClinico = async () => {
    if (opening || !doc.pdf_url) return;
    setOpening(true);
    try {
      const { baixarPdfUrlComNome } = await import("@/lib/consulta-print");
      await baixarPdfUrlComNome(doc.pdf_url, `Documento_Clinico_${doc.id}.pdf`, "baixar");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Não foi possível baixar o PDF.");
    } finally {
      setOpening(false);
    }
  };

  return (
    <article className="rounded-2xl border border-gray-200/90 bg-white p-4 shadow-sm dark:border-neutral-800 dark:bg-neutral-900 sm:p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100">{titulo}</h3>
            {mostrarTipo ? (
              <span className="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] font-semibold text-gray-700 dark:bg-neutral-800 dark:text-gray-200">
                {tipoLabel}
              </span>
            ) : null}
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                ehAnaliseIa
                  ? "bg-violet-100 text-violet-800 dark:bg-violet-900/40 dark:text-violet-200"
                  : ""
              }`}
              style={
                ehAnaliseIa
                  ? undefined
                  : {
                      backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 12%, transparent)",
                      color: "var(--cb-primary, #8B3D52)",
                    }
              }
            >
              {origem}
            </span>
          </div>
          {ehAnaliseIa ? (
            <p className="mt-1 text-[11px] text-violet-700 dark:text-violet-300">
              Análise automatizada de apoio — não substitui o laudo ou o resultado original do laboratório.
            </p>
          ) : null}
          <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
            {doc.created_at ? formatProntuarioDate(doc.created_at) : "—"}
            {doc.professional_name ? ` · ${doc.professional_name}` : ""}
            {!ocultarAtendimento && doc.consulta_numero
              ? ` · Atendimento #${doc.consulta_numero}`
              : !ocultarAtendimento && doc.consulta_id
                ? ` · Atendimento #${doc.consulta_id}`
                : ""}
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleVisualizar()}
            disabled={opening}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
            title="Visualizar documento"
          >
            <Eye size={14} />
            {opening ? "Abrindo…" : "Visualizar"}
          </button>
          {temPdf || doc.source === "memed" ? (
            doc.source === "memed" ? (
              <button
                type="button"
                onClick={() => void handleBaixarMemed()}
                disabled={opening}
                className="inline-flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-1.5 text-xs font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50 dark:border-neutral-700 dark:text-gray-200 dark:hover:bg-neutral-800"
                title="Baixar PDF original da Memed"
              >
                <Download size={14} />
                Baixar PDF
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void handleBaixarClinico()}
                disabled={opening}
                className="inline-flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-1.5 text-xs font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50 dark:border-neutral-700 dark:text-gray-200 dark:hover:bg-neutral-800"
                title="Baixar PDF com nome estável"
              >
                <Download size={14} />
                Baixar PDF
              </button>
            )
          ) : null}
        </div>
      </div>

      {resumo ? (
        <div className="mt-3">
          <p className="text-sm leading-relaxed text-gray-700 dark:text-gray-300 whitespace-pre-wrap">
            {expandido ? doc.conteudo : resumo}
          </p>
          {(conteudoLongo || expandido) && doc.conteudo.trim().length > 180 ? (
            <button
              type="button"
              onClick={() => setExpandido((v) => !v)}
              className="mt-1 text-xs font-semibold"
              style={{ color: "var(--cb-primary, #8B3D52)" }}
            >
              {expandido ? "Recolher" : "Ver completo"}
            </button>
          ) : null}
        </div>
      ) : (
        <p className="mt-3 text-xs text-gray-500 dark:text-gray-400">
          Conteúdo disponível na visualização do documento.
        </p>
      )}
    </article>
  );
}
