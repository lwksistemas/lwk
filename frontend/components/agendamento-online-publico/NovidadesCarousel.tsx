"use client";

import { useEffect, useState } from "react";
import { CalendarCheck, ChevronLeft, ChevronRight, Megaphone } from "lucide-react";
import type { Novidade } from "@/lib/clinica-beleza-api/novidades";
import { formatarPrecoBRL } from "@/lib/agendamento-online-format";
import { NOVIDADE_BANNER_ASPECT } from "./novidade-banner";

type Props = {
  itens: Novidade[];
  intervaloSegundos?: number;
  primary: string;
  onAgendar?: (item?: Novidade) => void;
  className?: string;
  /** Preenche a altura do container pai (desktop alinhado). */
  fillHeight?: boolean;
  /** Quando o pai já aplica borda/sombra/arredondamento. */
  framed?: boolean;
};

/**
 * Banner completo: arte sempre íntegra (contain) sobre fundo da própria imagem
 * ampliado/desfocado — preenche o quadro sem cortar textos/preços e sem faixas vazias.
 * Artes na proporção 1,28:1 (1280×1000) ocupam o quadro quase sem margem.
 */
function BannerCompletoSlide({
  item,
  onClick,
}: {
  item: Novidade;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="absolute inset-0 block overflow-hidden bg-[#1a1a1a] p-0"
      aria-label={item.titulo || "Ver propaganda e agendar"}
    >
      {item.imagem_url ? (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={item.imagem_url}
            alt=""
            aria-hidden
            draggable={false}
            className="pointer-events-none absolute inset-0 h-full w-full scale-110 object-cover"
            style={{ filter: "blur(28px) saturate(1.05)", opacity: 0.85 }}
          />
          <span className="pointer-events-none absolute inset-0 bg-black/15" aria-hidden />
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={item.imagem_url}
            alt={item.titulo || "Novidade"}
            draggable={false}
            className="relative z-[1] h-full w-full object-contain object-center"
            style={{
              opacity: 1,
              filter: "none",
              mixBlendMode: "normal",
              display: "block",
            }}
          />
        </>
      ) : (
        <span className="flex h-full items-center justify-center bg-[#f7f2f4] text-sm text-gray-400">
          Sem imagem
        </span>
      )}
    </button>
  );
}

/** Propaganda personalizada: foto + campos do cadastro. */
function PropagandaPersonalizadaSlide({
  item,
  primary,
  onClick,
}: {
  item: Novidade;
  primary: string;
  onClick: () => void;
}) {
  return (
    <div className="absolute inset-0">
      {item.imagem_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={item.imagem_url}
          alt=""
          aria-hidden
          className="absolute inset-0 h-full w-full object-cover object-[72%_center]"
          style={{ opacity: 1, filter: "none", mixBlendMode: "normal" }}
        />
      ) : (
        <div
          className="absolute inset-0"
          style={{
            background: `linear-gradient(135deg, ${primary} 0%, color-mix(in srgb, ${primary} 55%, #3b0764) 100%)`,
          }}
        />
      )}
      <div
        className="absolute inset-0"
        style={{
          background: `linear-gradient(105deg, ${primary} 0%, ${primary} 34%, color-mix(in srgb, ${primary} 78%, transparent) 52%, transparent 68%)`,
        }}
      />
      <div className="absolute inset-0 flex flex-col justify-between p-5 text-white sm:p-6 lg:p-7 lg:pr-[42%]">
        <div className="max-w-md">
          {item.selo ? (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-white/35 bg-white/15 px-3 py-1 text-xs font-semibold uppercase tracking-wide backdrop-blur-sm">
              <Megaphone className="h-3.5 w-3.5" />
              {item.selo}
            </span>
          ) : null}
          {item.titulo ? (
            <h3 className="mt-4 text-2xl font-extrabold leading-tight drop-shadow-sm sm:text-3xl lg:text-[2rem]">
              {item.titulo}
            </h3>
          ) : null}
          {item.descricao ? (
            <p className="mt-2 text-sm leading-relaxed text-white/95 sm:text-[15px]">{item.descricao}</p>
          ) : null}
          {item.beneficios?.length ? (
            <ul className="mt-3 space-y-1.5 text-sm text-white/95">
              {item.beneficios.slice(0, 4).map((b) => (
                <li key={b} className="flex items-center gap-2">
                  <span className="h-1.5 w-1.5 rounded-full bg-amber-300" />
                  {b}
                </li>
              ))}
            </ul>
          ) : null}
          {(item.condicao_especial || item.preco_por || item.preco_de) ? (
            <div className="mt-5 inline-block rounded-2xl border-2 border-amber-300/90 bg-black/25 px-4 py-3 backdrop-blur-[2px]">
              {item.condicao_especial ? (
                <p className="text-xs font-semibold uppercase tracking-wide text-amber-100">
                  {item.condicao_especial}
                </p>
              ) : (
                <p className="text-xs font-semibold uppercase tracking-wide text-amber-100">
                  Condição especial
                </p>
              )}
              {(item.preco_de || item.preco_por) ? (
                <p className="mt-1 text-lg font-bold text-amber-50">
                  {item.preco_de ? (
                    <span className="mr-2 text-sm font-medium text-white/55 line-through">
                      {formatarPrecoBRL(item.preco_de)}
                    </span>
                  ) : null}
                  {item.preco_por ? formatarPrecoBRL(item.preco_por) : null}
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
        <div className="mt-4">
          <button
            type="button"
            onClick={onClick}
            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-full bg-white px-6 text-[15px] font-semibold shadow-md transition hover:opacity-95"
            style={{ color: primary }}
          >
            <CalendarCheck className="h-5 w-5" />
            {item.botao_texto || "Agende agora"}
            <ChevronRight className="h-5 w-5" />
          </button>
        </div>
      </div>
    </div>
  );
}

export function NovidadesCarousel({
  itens,
  intervaloSegundos = 5,
  primary,
  onAgendar,
  className = "",
  fillHeight = false,
  framed = false,
}: Props) {
  const [idx, setIdx] = useState(0);

  useEffect(() => {
    if (idx >= itens.length) setIdx(0);
  }, [itens.length, idx]);

  useEffect(() => {
    if (itens.length <= 1) return;
    const ms = Math.max(3, Math.min(30, intervaloSegundos)) * 1000;
    const t = window.setInterval(() => {
      setIdx((i) => (i + 1) % itens.length);
    }, ms);
    return () => window.clearInterval(t);
  }, [itens.length, intervaloSegundos]);

  if (!itens.length) return null;

  const item = itens[Math.min(idx, itens.length - 1)] || itens[0];
  const modoBanner = (item.modo_exibicao || "banner") === "banner";
  const ir = (delta: number) => {
    setIdx((i) => (i + delta + itens.length) % itens.length);
  };

  const handleCta = () => {
    if (item.botao_url) {
      window.open(item.botao_url, "_blank", "noopener,noreferrer");
      return;
    }
    onAgendar?.(item);
  };

  return (
    <div className={`flex w-full flex-col ${fillHeight ? "h-full min-h-0" : ""} ${className}`}>
      <div
        id="ao-novidades"
        className={`relative w-full overflow-hidden bg-black ${
          framed
            ? "h-full rounded-none shadow-none ring-0"
            : "rounded-[1.5rem] shadow-[0_16px_44px_-20px_rgba(0,0,0,0.35)] ring-1 ring-black/5"
        } ${fillHeight ? "h-full min-h-0 flex-1" : ""}`}
        style={fillHeight ? { height: "100%" } : { aspectRatio: `${NOVIDADE_BANNER_ASPECT} / 1` }}
      >
        {modoBanner ? (
          <BannerCompletoSlide item={item} onClick={handleCta} />
        ) : (
          <PropagandaPersonalizadaSlide item={item} primary={primary} onClick={handleCta} />
        )}

        {itens.length > 1 ? (
          <>
            <button
              type="button"
              aria-label="Anterior"
              onClick={() => ir(-1)}
              className="absolute left-3 top-1/2 z-[3] flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded-full bg-white/92 text-gray-800 shadow-md backdrop-blur hover:bg-white"
            >
              <ChevronLeft className="h-5 w-5" />
            </button>
            <button
              type="button"
              aria-label="Próximo"
              onClick={() => ir(1)}
              className="absolute right-3 top-1/2 z-[3] flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded-full bg-white/92 text-gray-800 shadow-md backdrop-blur hover:bg-white"
            >
              <ChevronRight className="h-5 w-5" />
            </button>
            <div
              className="absolute bottom-3 left-0 right-0 z-[3] flex justify-center gap-1.5"
              aria-label="Indicadores do carrossel"
            >
              {itens.map((n, i) => (
                <button
                  key={n.id}
                  type="button"
                  aria-label={`Slide ${i + 1}`}
                  onClick={() => setIdx(i)}
                  className={`h-2.5 rounded-full transition-all ${
                    i === idx ? "w-7 bg-white" : "w-2.5 bg-white/50"
                  }`}
                  style={i === idx ? { backgroundColor: primary } : undefined}
                />
              ))}
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
}
