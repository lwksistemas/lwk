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
 * A prévia não depende de CORS. O recorte tenta baixar a imagem e, se falhar,
 * orienta o usuário — sem impedir o salvamento da novidade.
 */
export function BannerEnquadramento({ imagemUrl, primary, onAplicado }: Props) {
  const frameRef = useRef<HTMLDivElement>(null);
  const [pronto, setPronto] = useState(false);
  const [falhaLoad, setFalhaLoad] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 50, y: 50 }); // object-position %
  const [arrastando, setArrastando] = useState(false);
  const dragStart = useRef({ x: 0, y: 0, ox: 50, oy: 50 });
  const [aplicando, setAplicando] = useState(false);
  const [erro, setErro] = useState("");
  const [okMsg, setOkMsg] = useState("");

  useEffect(() => {
    setZoom(1);
    setOffset({ x: 50, y: 50 });
    setPronto(false);
    setFalhaLoad(false);
    setErro("");
    setOkMsg("");
  }, [imagemUrl]);

  const onPointerDown = (e: React.PointerEvent) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    setArrastando(true);
    dragStart.current = { x: e.clientX, y: e.clientY, ox: offset.x, oy: offset.y };
  };

  const onPointerMove = (e: React.PointerEvent) => {
    if (!arrastando || !frameRef.current) return;
    const rect = frameRef.current.getBoundingClientRect();
    const dx = ((e.clientX - dragStart.current.x) / Math.max(rect.width, 1)) * 100;
    const dy = ((e.clientY - dragStart.current.y) / Math.max(rect.height, 1)) * 100;
    // Arrastar a imagem: direção inversa
    setOffset({
      x: Math.min(100, Math.max(0, dragStart.current.ox - dx)),
      y: Math.min(100, Math.max(0, dragStart.current.oy - dy)),
    });
  };

  const onPointerUp = () => setArrastando(false);

  const loadImageBitmap = useCallback(async (src: string): Promise<HTMLImageElement> => {
    // 1) tenta blob (melhor para canvas sem CORS se o servidor permitir)
    try {
      const res = await fetch(src, { mode: "cors", credentials: "omit" });
      if (res.ok) {
        const blob = await res.blob();
        const objUrl = URL.createObjectURL(blob);
        try {
          return await loadHtmlImage(objUrl, false);
        } finally {
          URL.revokeObjectURL(objUrl);
        }
      }
    } catch {
      /* segue para fallback */
    }
    // 2) fallback direto (pode falhar no canvas se CORS bloquear)
    return loadHtmlImage(src, true);
  }, []);

  const aplicar = async () => {
    setAplicando(true);
    setErro("");
    setOkMsg("");
    try {
      const img = await loadImageBitmap(imagemUrl);
      const canvas = document.createElement("canvas");
      canvas.width = NOVIDADE_BANNER_WIDTH;
      canvas.height = NOVIDADE_BANNER_HEIGHT;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("Canvas indisponível");

      const iw = img.naturalWidth || img.width;
      const ih = img.naturalHeight || img.height;
      if (!iw || !ih) throw new Error("Dimensões da imagem inválidas.");

      // Equivalente a object-fit: cover com object-position
      const scale = Math.max(canvas.width / iw, canvas.height / ih) * zoom;
      const dw = iw * scale;
      const dh = ih * scale;
      const dx = (canvas.width - dw) * (offset.x / 100);
      const dy = (canvas.height - dh) * (offset.y / 100);

      ctx.fillStyle = "#111111";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, dx, dy, dw, dh);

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
      setOkMsg("Enquadramento aplicado. Agora clique em Salvar na novidade.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Não foi possível aplicar o enquadramento.";
      const lower = msg.toLowerCase();
      setErro(
        lower.includes("tainted") || lower.includes("cors") || lower.includes("security")
          ? "O navegador bloqueou o recorte desta imagem. Você ainda pode salvar a novidade com a imagem atual; para enquadrar, reenvie o arquivo pelo campo acima."
          : `${msg} Você ainda pode salvar a novidade com a imagem atual.`,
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
            Recomendado antes de salvar — a página pública exibe a arte em tela cheia no quadro
            (sem faixas e sem fundo desfocado).
          </p>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            aria-label="Diminuir zoom"
            onClick={() => setZoom((z) => Math.max(1, Math.round((z - 0.1) * 10) / 10))}
            className="rounded-lg p-2 text-gray-600 hover:bg-white"
          >
            <ZoomOut className="h-4 w-4" />
          </button>
          <button
            type="button"
            aria-label="Aumentar zoom"
            onClick={() => setZoom((z) => Math.min(3, Math.round((z + 0.1) * 10) / 10))}
            className="rounded-lg p-2 text-gray-600 hover:bg-white"
          >
            <ZoomIn className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div
        ref={frameRef}
        className="relative w-full cursor-grab overflow-hidden rounded-xl bg-[#222] active:cursor-grabbing ring-1 ring-black/5"
        style={{ aspectRatio: `${NOVIDADE_BANNER_ASPECT} / 1` }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={imagemUrl}
          alt=""
          draggable={false}
          onLoad={() => {
            setPronto(true);
            setFalhaLoad(false);
          }}
          onError={() => {
            setPronto(false);
            setFalhaLoad(true);
          }}
          className="pointer-events-none absolute inset-0 h-full w-full select-none"
          style={{
            objectFit: "cover",
            objectPosition: `${offset.x}% ${offset.y}%`,
            transform: `scale(${zoom})`,
            transformOrigin: `${offset.x}% ${offset.y}%`,
          }}
        />
        {!pronto && !falhaLoad ? (
          <div className="absolute inset-0 flex items-center justify-center bg-[#222] text-xs text-white/70">
            Carregando imagem…
          </div>
        ) : null}
        {falhaLoad ? (
          <div className="absolute inset-0 flex items-center justify-center bg-[#222] px-4 text-center text-xs text-white/80">
            Não foi possível exibir a prévia. A imagem continua vinculada — tente reenviar o arquivo.
          </div>
        ) : null}
        <span className="pointer-events-none absolute bottom-2 left-2 z-[1] inline-flex items-center gap-1 rounded-full bg-black/55 px-2 py-1 text-[10px] font-medium text-white">
          <Move className="h-3 w-3" /> Arraste para enquadrar
        </span>
      </div>

      {erro ? <p className="mt-2 text-xs text-red-600">{erro}</p> : null}
      {okMsg ? <p className="mt-2 text-xs text-emerald-700">{okMsg}</p> : null}

      <button
        type="button"
        disabled={aplicando || falhaLoad}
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

function loadHtmlImage(src: string, withCors: boolean): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    if (withCors) img.crossOrigin = "anonymous";
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Falha ao carregar a imagem para recorte."));
    img.src = src;
  });
}
