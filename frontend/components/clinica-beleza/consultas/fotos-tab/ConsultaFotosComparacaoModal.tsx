"use client";

import { useEffect, useState } from "react";
import { Printer, X, ZoomIn, ZoomOut } from "lucide-react";
import type { PacienteFotoItem } from "@/lib/clinica-beleza-api";

interface ConsultaFotosComparacaoModalProps {
  fotos: PacienteFotoItem[];
  onClose: () => void;
}

const MAX_COMPARAR = 3;
const MIN_COMPARAR = 2;
const ZOOM_MIN = 1;
const ZOOM_MAX = 3;
const ZOOM_STEP = 0.25;

function legendaFoto(f: PacienteFotoItem, indice: number): string {
  const partes = [
    `Foto ${indice + 1}`,
    f.consulta_data || null,
    f.professional_name || null,
    f.procedure_name || null,
  ].filter(Boolean);
  return partes.join(" · ");
}

function imprimirComparacao(fotos: PacienteFotoItem[]) {
  const win = window.open("", "_blank", "noopener,noreferrer,width=1100,height=800");
  if (!win) return;
  const cards = fotos
    .map((f, i) => {
      const caption = legendaFoto(f, i)
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
      const src = String(f.url || "").replace(/"/g, "&quot;");
      return `<figure style="margin:0;break-inside:avoid">
        <img src="${src}" alt="Comparação ${i + 1}" style="width:100%;height:auto;object-fit:contain;max-height:70vh;background:#111" />
        <figcaption style="font:12px/1.4 system-ui,sans-serif;padding:8px 4px;color:#222">${caption}</figcaption>
      </figure>`;
    })
    .join("");
  const cols = fotos.length >= 3 ? "1fr 1fr 1fr" : fotos.length === 2 ? "1fr 1fr" : "1fr";
  win.document.write(`<!doctype html><html><head><title>Comparação fotográfica</title>
    <style>
      @page { margin: 12mm; }
      body { margin: 0; font-family: system-ui, sans-serif; color: #111; }
      h1 { font-size: 16px; margin: 0 0 12px; }
      .grid { display: grid; grid-template-columns: ${cols}; gap: 12px; }
      @media print { button { display: none !important; } }
    </style></head><body>
    <h1>Comparação fotográfica — ${fotos.length} fotos</h1>
    <p style="font-size:12px;color:#555;margin:0 0 16px">Análise visual de apoio. Não altera as fotografias originais.</p>
    <div class="grid">${cards}</div>
    <script>window.onload=function(){window.focus();window.print();}</script>
    </body></html>`);
  win.document.close();
}

export function ConsultaFotosComparacaoModal({ fotos, onClose }: ConsultaFotosComparacaoModalProps) {
  const [zoom, setZoom] = useState(1);
  const colsComparacao =
    fotos.length >= MAX_COMPARAR
      ? "md:grid-cols-3"
      : fotos.length === MIN_COMPARAR
        ? "md:grid-cols-2"
        : "md:grid-cols-1";

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "+" || e.key === "=") {
        setZoom((z) => Math.min(ZOOM_MAX, +(z + ZOOM_STEP).toFixed(2)));
      }
      if (e.key === "-") {
        setZoom((z) => Math.max(ZOOM_MIN, +(z - ZOOM_STEP).toFixed(2)));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-[60] flex flex-col bg-black"
      role="dialog"
      aria-modal
      aria-label="Comparação de fotografias"
    >
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 bg-black/80 px-4 py-3 text-white">
        <span className="text-sm font-medium">
          Comparação de {fotos.length} foto{fotos.length !== 1 ? "s" : ""} — tela cheia
        </span>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(ZOOM_MIN, +(z - ZOOM_STEP).toFixed(2)))}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs hover:bg-white/10"
            title="Reduzir ampliação sincronizada"
          >
            <ZoomOut size={16} />
          </button>
          <span className="min-w-[3rem] text-center text-xs tabular-nums">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(ZOOM_MAX, +(z + ZOOM_STEP).toFixed(2)))}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs hover:bg-white/10"
            title="Aumentar ampliação sincronizada"
          >
            <ZoomIn size={16} />
          </button>
          <button
            type="button"
            onClick={() => imprimirComparacao(fotos)}
            className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium hover:bg-white/10"
            title="Gerar PDF / imprimir comparação"
          >
            <Printer size={16} />
            PDF
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 hover:bg-white/10"
            title="Fechar"
          >
            <X size={22} />
          </button>
        </div>
      </div>
      <div className={`min-h-0 flex-1 grid grid-cols-1 gap-0 ${colsComparacao}`}>
        {fotos.map((f, i) => (
          <div key={f.id} className="relative flex min-h-0 flex-col">
            <p className="shrink-0 bg-black/60 px-3 py-1 text-center text-xs text-white/80">
              {legendaFoto(f, i)}
            </p>
            <div className="min-h-0 flex-1 overflow-auto bg-neutral-900">
              <div className="flex h-full min-h-[40vh] items-center justify-center p-2">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={f.url}
                  alt={`Comparação ${i + 1}`}
                  className="max-h-full max-w-full object-contain"
                  style={{
                    transform: `scale(${zoom})`,
                    transformOrigin: "center center",
                  }}
                  draggable={false}
                />
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
