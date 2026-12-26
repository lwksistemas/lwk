"use client";

import { useEffect, type ReactNode } from "react";
import { X } from "lucide-react";

export function useTravarFundo() {
  useEffect(() => {
    const rolagem = window.scrollY;
    const estilo = document.body.style;
    const anterior = {
      overflow: estilo.overflow,
      position: estilo.position,
      top: estilo.top,
      width: estilo.width,
    };
    estilo.overflow = "hidden";
    estilo.position = "fixed";
    estilo.top = `-${rolagem}px`;
    estilo.width = "100%";
    return () => {
      estilo.overflow = anterior.overflow;
      estilo.position = anterior.position;
      estilo.top = anterior.top;
      estilo.width = anterior.width;
      window.scrollTo(0, rolagem);
    };
  }, []);
}

export function JanelaFinanceira({
  titulo,
  onFechar,
  children,
  rodape,
  estreita = false,
  larga = false,
  ampla = false,
}: {
  titulo: string;
  onFechar: () => void;
  children: ReactNode;
  rodape?: ReactNode;
  estreita?: boolean;
  larga?: boolean;
  ampla?: boolean;
}) {
  useTravarFundo();
  const largura = ampla ? "sm:max-w-5xl" : larga || !estreita ? "sm:max-w-3xl" : "sm:max-w-xl";
  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center overflow-hidden overscroll-none bg-slate-900/50 sm:items-center sm:p-4">
      <div role="dialog" aria-modal="true" aria-label={titulo} className={`flex max-h-[100dvh] w-full flex-col overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:max-h-[min(92dvh,860px)] sm:rounded-3xl ${estreita ? "sm:max-w-xl" : largura}`}>
        <div className="flex shrink-0 items-center justify-between gap-3 border-b border-slate-100 px-4 py-3 sm:px-5">
          <h2 className="min-w-0 truncate text-lg font-bold">{titulo}</h2>
          <button type="button" aria-label="Fechar" className="shrink-0 rounded-full p-2 hover:bg-slate-100" onClick={onFechar}><X className="h-5 w-5" /></button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-3 sm:px-5">{children}</div>
        {rodape ? <div className="shrink-0 border-t border-slate-200 bg-white px-4 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-5">{rodape}</div> : null}
      </div>
    </div>
  );
}
