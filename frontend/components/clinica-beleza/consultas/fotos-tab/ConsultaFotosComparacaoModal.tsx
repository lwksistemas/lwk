"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowLeftRight, Loader2, Printer, RotateCcw, X, ZoomIn, ZoomOut } from "lucide-react";
import { useToast } from "@/components/ui/Toast";
import type { PacienteFotoItem } from "@/lib/clinica-beleza-api";
import {
  intervaloDiasResumo,
  legendaComparacaoFoto,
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

function montarHtmlComparacao(fotos: PacienteFotoItem[], invertido: boolean): string {
  const intervalo = intervaloDiasResumo(fotos);
  const cards = fotos
    .map((f, i) => {
      const caption = legendaComparacaoFoto(f, i, fotos.length, invertido)
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
      const src = String(f.url || "").replace(/"/g, "&quot;");
      return `<figure style="margin:0;break-inside:avoid">
        <img src="${src}" alt="${caption}" style="width:100%;height:auto;object-fit:contain;max-height:70vh;background:#111" />
        <figcaption style="font:12px/1.4 system-ui,sans-serif;padding:8px 4px;color:#222">${caption}</figcaption>
      </figure>`;
    })
    .join("");
  const cols = fotos.length >= 3 ? "1fr 1fr 1fr" : fotos.length === 2 ? "1fr 1fr" : "1fr";
  const ordem = invertido
    ? "Ordem invertida (mais recente à esquerda)"
    : "Ordem cronológica (mais antiga à esquerda)";
  return `<!doctype html><html><head><meta charset="utf-8"><title>Comparação fotográfica</title>
    <style>
      @page { margin: 12mm; }
      body { margin: 16px; font-family: system-ui, sans-serif; color: #111; }
      h1 { font-size: 16px; margin: 0 0 8px; }
      .meta { font-size:12px;color:#555;margin:0 0 16px; }
      .grid { display: grid; grid-template-columns: ${cols}; gap: 12px; }
      @media print { .no-print { display: none !important; } }
    </style></head><body>
    <p class="no-print meta">Preparando impressão…</p>
    <h1>Comparação fotográfica — ${fotos.length} fotos</h1>
    <p class="meta">${ordem}${intervalo ? ` · ${intervalo}` : ""}. Análise visual de apoio. Não altera as fotografias originais.</p>
    <div class="grid">${cards}</div>
    </body></html>`;
}

function aguardarImagens(doc: Document, timeoutMs = 10000): Promise<void> {
  const imgs = Array.from(doc.images || []);
  if (imgs.length === 0) return Promise.resolve();
  return new Promise((resolve) => {
    let pendentes = imgs.filter((img) => !img.complete).length;
    if (pendentes === 0) {
      resolve();
      return;
    }
    let finalizado = false;
    const finish = () => {
      if (finalizado) return;
      finalizado = true;
      window.clearTimeout(timer);
      resolve();
    };
    const timer = window.setTimeout(finish, timeoutMs);
    for (const img of imgs) {
      if (img.complete) continue;
      const one = () => {
        pendentes -= 1;
        if (pendentes <= 0) finish();
      };
      img.addEventListener("load", one, { once: true });
      img.addEventListener("error", one, { once: true });
    }
  });
}

/**
 * Abre a comparação para impressão/PDF.
 * Evita `noopener` (retorna null / janela sem escrita) e não deixa aba branca:
 * mostra "Preparando…", espera as imagens e só então dispara o print.
 */
async function imprimirComparacao(fotos: PacienteFotoItem[], invertido: boolean): Promise<void> {
  // Sem noopener: precisamos escrever no documento. Sem features que zeravam a ref no Chrome/PWA.
  const win = window.open("about:blank", "_blank");
  if (!win) {
    throw new Error("Permita pop-ups para gerar o PDF da comparação.");
  }
  try {
    win.document.open();
    win.document.write(
      `<!doctype html><html><head><meta charset="utf-8"><title>Comparação fotográfica</title></head>
       <body style="font-family:system-ui;padding:24px;color:#333">
         <p>Preparando comparação…</p>
       </body></html>`,
    );
    win.document.close();

    const html = montarHtmlComparacao(fotos, invertido);
    win.document.open();
    win.document.write(html);
    win.document.close();

    await aguardarImagens(win.document);
    win.focus();
    win.print();
  } catch (e) {
    try {
      win.close();
    } catch {
      /* silencioso */
    }
    throw e instanceof Error ? e : new Error("Não foi possível gerar o PDF da comparação.");
  }
}

export function ConsultaFotosComparacaoModal({ fotos, onClose }: ConsultaFotosComparacaoModalProps) {
  const toast = useToast();
  const [invertido, setInvertido] = useState(false);
  const [zoomSync, setZoomSync] = useState(true);
  const [zoomGlobal, setZoomGlobal] = useState(1);
  const [zoomPorFoto, setZoomPorFoto] = useState<Record<number, number>>({});
  const [gerandoPdf, setGerandoPdf] = useState(false);

  const ordenadas = useMemo(() => {
    const base = ordenarFotosCronologicas(fotos);
    return invertido ? [...base].reverse() : base;
  }, [fotos, invertido]);

  const intervalo = useMemo(() => intervaloDiasResumo(ordenarFotosCronologicas(fotos)), [fotos]);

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
              onClick={() => {
                if (gerandoPdf) return;
                setGerandoPdf(true);
                void imprimirComparacao(ordenadas, invertido)
                  .catch((e) => {
                    toast.error(
                      e instanceof Error ? e.message : "Não foi possível gerar o PDF da comparação.",
                    );
                  })
                  .finally(() => setGerandoPdf(false));
              }}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium hover:bg-white/10 disabled:opacity-60"
              title="Gerar PDF / imprimir comparação"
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
                <p className="font-semibold">{legendaComparacaoFoto(f, i, ordenadas.length, invertido)}</p>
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
                    alt={legendaComparacaoFoto(f, i, ordenadas.length, invertido)}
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
