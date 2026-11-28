"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, Move, ZoomIn, ZoomOut } from "lucide-react";
import apiClient from "@/lib/api-client";
import {
  NOVIDADE_BANNER_ASPECT,
  NOVIDADE_BANNER_HEIGHT,
  NOVIDADE_BANNER_LABEL,
  NOVIDADE_BANNER_WIDTH,
} from "@/components/agendamento-online-publico/novidade-banner";

type Props = {
  imagemUrl: string;
  primary: string;
  onAplicado: (novaUrl: string) => void;
};

/**
 * Prévia + ajuste de enquadramento na proporção do carrossel público.
 * Ao aplicar, gera um JPEG 1280×1000 e envia ao servidor de mídia.
 */
export function BannerEnquadramento({ imagemUrl, primary, onAplicado }: Props) {
  const frameRef = useRef<HTMLDivElement>(null);
  const [natural, setNatural] = useState<{ w: number; h: number } | null>(null);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [arrastando, setArrastando] = useState(false);
  const dragStart = useRef({ x: 0, y: 0, ox: 0, oy: 0 });
  const [aplicando, setAplicando] = useState(false);
  const [erro, setErro] = useState("");

  useEffect(() => {
    setZoom(1);
    setOffset({ x: 0, y: 0 });
    setNatural(null);
    setErro("");
    const img = new Image();
    img.onload = () => setNatural({ w: img.naturalWidth, h: img.naturalHeight });
    img.crossOrigin = "anonymous";
    img.src = imagemUrl;
  }, [imagemUrl]);

  const baseScale = (() => {
    if (!natural || !frameRef.current) return 1;
    const fw = frameRef.current.clientWidth || 480;
    const fh = fw / NOVIDADE_BANNER_ASPECT;
    return Math.max(fw / natural.w, fh / natural.h);
  })();

  const scale = baseScale * zoom;

  const clampOffset = useCallback(
    (x: number, y: number, z = zoom) => {
      if (!natural || !frameRef.current) return { x, y };
      const fw = frameRef.current.clientWidth || 480;
      const fh = fw / NOVIDADE_BANNER_ASPECT;
      const s = Math.max(fw / natural.w, fh / natural.h) * z;
      const maxX = Math.max(0, (natural.w * s - fw) / 2);
      const maxY = Math.max(0, (natural.h * s - fh) / 2);
      return {
        x: Math.min(maxX, Math.max(-maxX, x)),
        y: Math.min(maxY, Math.max(-maxY, y)),
      };
    },
    [natural, zoom],
  );

  const onPointerDown = (e: React.PointerEvent) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    setArrastando(true);
    dragStart.current = { x: e.clientX, y: e.clientY, ox: offset.x, oy: offset.y };
  };

  const onPointerMove = (e: React.PointerEvent) => {
    if (!arrastando) return;
    const dx = e.clientX - dragStart.current.x;
    const dy = e.clientY - dragStart.current.y;
    setOffset(clampOffset(dragStart.current.ox + dx, dragStart.current.oy + dy));
  };

  const onPointerUp = () => setArrastando(false);

  const aplicar = async () => {
    if (!natural) return;
    setAplicando(true);
    setErro("");
    try {
      const img = await loadImage(imagemUrl);
      const canvas = document.createElement("canvas");
      canvas.width = NOVIDADE_BANNER_WIDTH;
      canvas.height = NOVIDADE_BANNER_HEIGHT;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("Canvas indisponível");

      const fw = frameRef.current?.clientWidth || 480;
      const fh = fw / NOVIDADE_BANNER_ASPECT;
      const s = Math.max(fw / natural.w, fh / natural.h) * zoom;
      // Posição da imagem no frame de prévia
      const imgLeft = (fw - natural.w * s) / 2 + offset.x;
      const imgTop = (fh - natural.h * s) / 2 + offset.y;
      // Mapear janela do frame para coordenadas da imagem fonte
      const srcX = (0 - imgLeft) / s;
      const srcY = (0 - imgTop) / s;
      const srcW = fw / s;
      const srcH = fh / s;

      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, srcX, srcY, srcW, srcH, 0, 0, canvas.width, canvas.height);

      const blob: Blob = await new Promise((resolve, reject) => {
        canvas.toBlob(
          (b) => (b ? resolve(b) : reject(new Error("Falha ao gerar imagem"))),
          "image/jpeg",
          0.92,
        );
      });

      const formData = new FormData();
      formData.append("file", blob, "banner-novidade.jpg");
      formData.append("folder", "fotos");
      const response = await apiClient.post<{ url?: string; error?: string }>("/media/upload/", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      if (!response.data?.url) throw new Error(response.data?.error || "Upload sem URL");
      onAplicado(response.data.url);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Não foi possível aplicar o enquadramento.";
      // CORS em imagens externas: orientar reenvio do arquivo
      setErro(
        msg.includes("Failed to fetch") || msg.includes("CORS") || msg.toLowerCase().includes("tainted")
          ? "Não foi possível recortar esta imagem (bloqueio do navegador). Reenvie o arquivo e ajuste o enquadramento em seguida."
          : msg,
      );
    } finally {
      setAplicando(false);
    }
  };

  if (!imagemUrl) return null;

  return (
    <div className="rounded-2xl border border-[#e8d9dc] bg-[#faf7f8] p-3 sm:p-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-gray-900">Enquadramento do banner</p>
          <p className="text-xs text-[#8a6e74]">
            Proporção do quadro público: {NOVIDADE_BANNER_LABEL}. Arraste para posicionar e use o zoom.
          </p>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            aria-label="Diminuir zoom"
            onClick={() => {
              const z = Math.max(1, Math.round((zoom - 0.1) * 10) / 10);
              setZoom(z);
              setOffset((o) => clampOffset(o.x, o.y, z));
            }}
            className="rounded-lg p-2 text-gray-600 hover:bg-white"
          >
            <ZoomOut className="h-4 w-4" />
          </button>
          <button
            type="button"
            aria-label="Aumentar zoom"
            onClick={() => {
              const z = Math.min(3, Math.round((zoom + 0.1) * 10) / 10);
              setZoom(z);
              setOffset((o) => clampOffset(o.x, o.y, z));
            }}
            className="rounded-lg p-2 text-gray-600 hover:bg-white"
          >
            <ZoomIn className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div
        ref={frameRef}
        className="relative w-full cursor-grab overflow-hidden rounded-xl bg-white active:cursor-grabbing ring-1 ring-black/5"
        style={{ aspectRatio: `${NOVIDADE_BANNER_ASPECT} / 1` }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        {natural ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={imagemUrl}
            alt=""
            draggable={false}
            className="pointer-events-none absolute left-1/2 top-1/2 max-w-none select-none"
            style={{
              width: natural.w * scale,
              height: natural.h * scale,
              transform: `translate(calc(-50% + ${offset.x}px), calc(-50% + ${offset.y}px))`,
            }}
          />
        ) : (
          <div className="flex h-full items-center justify-center text-xs text-gray-400">Carregando imagem…</div>
        )}
        <div className="pointer-events-none absolute inset-0 rounded-xl ring-2 ring-inset ring-white/80" />
        <span className="pointer-events-none absolute bottom-2 left-2 inline-flex items-center gap-1 rounded-full bg-black/55 px-2 py-1 text-[10px] font-medium text-white">
          <Move className="h-3 w-3" /> Arraste para enquadrar
        </span>
      </div>

      {erro ? <p className="mt-2 text-xs text-red-600">{erro}</p> : null}

      <button
        type="button"
        disabled={aplicando || !natural}
        onClick={() => void aplicar()}
        className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-full px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
        style={{ backgroundColor: primary }}
      >
        {aplicando ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
        Aplicar enquadramento ({NOVIDADE_BANNER_WIDTH}×{NOVIDADE_BANNER_HEIGHT})
      </button>
    </div>
  );
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Falha ao carregar a imagem para recorte."));
    img.src = src;
  });
}
