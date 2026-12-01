"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowLeftRight, Loader2, Printer, RotateCcw, X, ZoomIn, ZoomOut } from "lucide-react";
import { useToast } from "@/components/ui/Toast";
import type { PacienteFotoItem } from "@/lib/clinica-beleza-api";
import { clinicaBelezaFetch } from "@/lib/clinica-beleza-api";
import {
  abrirJanelaPdf,
  abrirPdfBlobFromResponse,
  fecharJanelaPdf,
} from "@/lib/consulta-print";
import {
  intervaloDiasResumo,
  legendaComparacaoFoto,
  momentosCronologicosDistintos,
  ordenarFotosCronologicas,
} from "./consulta-fotos-comparacao-utils";

interface ConsultaFotosComparacaoModalProps {
  fotos: PacienteFotoItem[];
  onClose: () => void;
}

const MAX_COMPARAR = 3;
const MIN_COMPARAR = 2;
const ZOOM_MIN = 1;
const ZOOM_MAX = 4;
const ZOOM_STEP = 0.25;

async function gerarPdfComparacao(
  fotos: PacienteFotoItem[],
  invertido: boolean,
  janela: Window | null,
): Promise<void> {
  const response = await clinicaBelezaFetch("/fotos/comparacao/pdf/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      foto_ids: fotos.map((f) => f.id),
      invertido,
    }),
  });
  if (!response.ok) {
    fecharJanelaPdf(janela);
    let detail = `Erro ao gerar PDF (${response.status})`;
    try {
      const data = (await response.json()) as { error?: string; detail?: string };
      detail = data.error || data.detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  await abrirPdfBlobFromResponse(response, "visualizar", janela);
}

export function ConsultaFotosComparacaoModal({ fotos, onClose }: ConsultaFotosComparacaoModalProps) {
  const toast = useToast();
  const [invertido, setInvertido] = useState(false);
  const [zoomSync, setZoomSync] = useState(true);
  const [zoomGlobal, setZoomGlobal] = useState(1);
  const [zoomPorFoto, setZoomPorFoto] = useState<Record<number, number>>({});
  const [gerandoPdf, setGerandoPdf] = useState(false);

  const baseCronologica = useMemo(() => ordenarFotosCronologicas(fotos), [fotos]);

  const ordenadas = useMemo(
    () => (invertido ? [...baseCronologica].reverse() : baseCronologica),
    [baseCronologica, invertido],
  );

  const momentosDistintos = useMemo(
    () => momentosCronologicosDistintos(baseCronologica),
    [baseCronologica],
  );

  const intervalo = useMemo(() => intervaloDiasResumo(baseCronologica), [baseCronologica]);

  const colsComparacao =
    ordenadas.length >= MAX_COMPARAR
      ? "md:grid-cols-3"
      : ordenadas.length === MIN_COMPARAR
        ? "md:grid-cols-2"
        : "md:grid-cols-1";

  const zoomDe = (id: number) => (zoomSync ? zoomGlobal : zoomPorFoto[id] ?? 1);

  const ajustarZoom = (delta: number, id?: number) => {
    const nextOf = (atual: number) =>
      Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, +(atual + delta).toFixed(2)));
    if (zoomSync || id == null) {
      setZoomGlobal((z) => nextOf(z));
      return;
    }
    setZoomPorFoto((prev) => ({ ...prev, [id]: nextOf(prev[id] ?? 1) }));
  };

  const restaurarZoom = () => {
    setZoomGlobal(1);
    setZoomPorFoto({});
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "+" || e.key === "=") ajustarZoom(ZOOM_STEP);
      if (e.key === "-") ajustarZoom(-ZOOM_STEP);
      if (e.key === "0") restaurarZoom();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onClose, zoomSync, zoomGlobal, zoomPorFoto]);

  const handlePdf = () => {
    if (gerandoPdf) return;
    setGerandoPdf(true);
    toast.info("Gerando PDF com papel timbrado…");
    // Abre a aba no clique (anti bloqueio de pop-up); o conteúdo final é o PDF da API.
    const janela = abrirJanelaPdf();
    if (janela) {
      try {
        janela.document.write(
          `<!doctype html><html><head><meta charset="utf-8"><title>Relatório de comparação fotográfica</title></head>
           <body style="font-family:system-ui;padding:24px;color:#333;background:#fff">
             <p><strong>Relatório de comparação fotográfica</strong></p>
             <p>Gerando arquivo PDF com o papel timbrado da clínica…</p>
             <p style="font-size:12px;color:#666">Se esta mensagem permanecer, atualize a página (Ctrl+Shift+R) e tente de novo.</p>
           </body></html>`,
        );
        janela.document.close();
      } catch {
        /* PWA pode restringir write */
      }
    }
    // Ordem cronológica no backend; invertido só altera a disposição visual.
    void gerarPdfComparacao(baseCronologica, invertido, janela)
      .catch((e) => {
        fecharJanelaPdf(janela);
        toast.error(
          e instanceof Error ? e.message : "Não foi possível gerar o PDF da comparação.",
        );
      })
      .finally(() => setGerandoPdf(false));
  };

  return (
    <div
      className="fixed inset-0 z-[60] flex flex-col bg-black"
      role="dialog"
      aria-modal
      aria-label="Comparação de fotografias"
    >
      <div className="flex shrink-0 flex-col gap-2 bg-black/80 px-4 py-3 text-white">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-sm font-medium">
              Comparação de {ordenadas.length} foto{ordenadas.length !== 1 ? "s" : ""} — tela cheia
            </p>
            <p className="text-xs text-white/70">
              {invertido ? "Ordem invertida (recente → antiga)" : "Ordem cronológica (antiga → recente)"}
              {intervalo ? ` · ${intervalo}` : ""}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => setInvertido((v) => !v)}
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs hover:bg-white/10"
              title="Inverter posição das fotografias"
            >
              <ArrowLeftRight size={16} />
              Inverter
            </button>
            <button
              type="button"
              onClick={() => setZoomSync((v) => !v)}
              className={`rounded-lg px-2 py-1.5 text-xs hover:bg-white/10 ${zoomSync ? "bg-white/15" : ""}`}
              title="Alternar zoom sincronizado / individual"
            >
              Zoom {zoomSync ? "sincronizado" : "individual"}
            </button>
            <button
              type="button"
              onClick={() => ajustarZoom(-ZOOM_STEP)}
              className="rounded-lg p-1.5 hover:bg-white/10"
              title="Reduzir ampliação"
            >
              <ZoomOut size={16} />
            </button>
            <span className="min-w-[3rem] text-center text-xs tabular-nums">
              {Math.round((zoomSync ? zoomGlobal : 1) * 100)}%
            </span>
            <button
              type="button"
              onClick={() => ajustarZoom(ZOOM_STEP)}
              className="rounded-lg p-1.5 hover:bg-white/10"
              title="Aumentar ampliação"
            >
              <ZoomIn size={16} />
            </button>
            <button
              type="button"
              onClick={restaurarZoom}
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs hover:bg-white/10"
              title="Restaurar ampliação original"
            >
              <RotateCcw size={14} />
              100%
            </button>
            <button
              type="button"
              disabled={gerandoPdf}
              onClick={handlePdf}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium hover:bg-white/10 disabled:opacity-60"
              title="Gerar PDF com papel timbrado da clínica"
            >
              {gerandoPdf ? <Loader2 size={16} className="animate-spin" /> : <Printer size={16} />}
              {gerandoPdf ? "Gerando…" : "PDF"}
            </button>
            <button type="button" onClick={onClose} className="rounded-lg p-2 hover:bg-white/10" title="Fechar">
              <X size={22} />
            </button>
          </div>
        </div>
      </div>

      <div className={`min-h-0 flex-1 grid grid-cols-1 gap-0 ${colsComparacao}`}>
        {ordenadas.map((f, i) => {
          const zoom = zoomDe(f.id);
          return (
            <div key={f.id} className="relative flex min-h-0 flex-col border-r border-white/10 last:border-r-0">
              <div className="shrink-0 bg-black/60 px-3 py-1.5 text-center text-xs text-white/85">
                <p className="font-semibold">
                  {legendaComparacaoFoto(f, i, ordenadas.length, invertido, momentosDistintos)}
                </p>
                {!zoomSync ? (
                  <div className="mt-1 flex items-center justify-center gap-1">
                    <button
                      type="button"
                      className="rounded p-1 hover:bg-white/10"
                      onClick={() => ajustarZoom(-ZOOM_STEP, f.id)}
                      title="Zoom individual −"
                    >
                      <ZoomOut size={12} />
                    </button>
                    <span className="tabular-nums">{Math.round(zoom * 100)}%</span>
                    <button
                      type="button"
                      className="rounded p-1 hover:bg-white/10"
                      onClick={() => ajustarZoom(ZOOM_STEP, f.id)}
                      title="Zoom individual +"
                    >
                      <ZoomIn size={12} />
                    </button>
                  </div>
                ) : null}
              </div>
              <div className="min-h-0 flex-1 overflow-auto bg-neutral-900">
                <div className="flex h-full min-h-[40vh] items-center justify-center p-2">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={f.url}
                    alt={legendaComparacaoFoto(f, i, ordenadas.length, invertido, momentosDistintos)}
                    className="max-h-full max-w-full object-contain"
                    style={{ transform: `scale(${zoom})`, transformOrigin: "center center" }}
                    draggable={false}
                  />
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
