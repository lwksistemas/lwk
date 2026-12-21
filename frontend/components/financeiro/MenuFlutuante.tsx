"use client";

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { MoreVertical } from "lucide-react";

export function MenuFlutuante({
  aberto,
  onAbrir,
  onFechar,
  rotulo,
  children,
}: {
  aberto: boolean;
  onAbrir: () => void;
  onFechar: () => void;
  rotulo: string;
  children: ReactNode;
}) {
  const botao = useRef<HTMLButtonElement>(null);
  const painel = useRef<HTMLDivElement>(null);
  const fechar = useRef(onFechar);
  const [caixa, setCaixa] = useState<{ topo: number; esquerda: number } | null>(null);
  const [ativo, setAtivo] = useState(false);
  fechar.current = onFechar;

  useLayoutEffect(() => {
    if (!aberto) {
      setAtivo(false);
      return;
    }
    const ancora = botao.current;
    setAtivo(Boolean(ancora && ancora.getClientRects().length));
  }, [aberto]);

  useLayoutEffect(() => {
    if (!ativo) {
      setCaixa(null);
      return;
    }
    function posicionar() {
      const ancora = botao.current?.getBoundingClientRect();
      const menu = painel.current;
      if (!ancora || !menu) return;
      const margem = 8;
      const largura = menu.offsetWidth;
      const altura = menu.offsetHeight;
      const esquerda = Math.min(Math.max(margem, ancora.right - largura), window.innerWidth - largura - margem);
      const abaixo = ancora.bottom + 4;
      const acima = ancora.top - altura - 4;
      const topo = abaixo + altura <= window.innerHeight - margem ? abaixo : Math.max(margem, acima);
      setCaixa({ topo, esquerda });
    }
    posicionar();
    function tecla(evento: KeyboardEvent) {
      if (evento.key === "Escape") fechar.current();
    }
    function fora(evento: MouseEvent) {
      const alvo = evento.target;
      if (!(alvo instanceof Node)) return;
      if (botao.current?.contains(alvo) || painel.current?.contains(alvo)) return;
      fechar.current();
    }
    document.addEventListener("keydown", tecla);
    document.addEventListener("mousedown", fora);
    window.addEventListener("resize", posicionar);
    window.addEventListener("scroll", posicionar, true);
    return () => {
      document.removeEventListener("keydown", tecla);
      document.removeEventListener("mousedown", fora);
      window.removeEventListener("resize", posicionar);
      window.removeEventListener("scroll", posicionar, true);
    };
  }, [ativo]);

  return (
    <div className="inline-flex" onClick={(evento) => evento.stopPropagation()}>
      <button ref={botao} type="button" aria-label={rotulo} aria-expanded={aberto} aria-haspopup="menu" className="rounded-lg p-1 hover:bg-slate-100" onClick={onAbrir}>
        <MoreVertical className="h-4 w-4" />
      </button>
      {ativo && createPortal(
        <div
          ref={painel}
          role="menu"
          data-menu-flutuante
          className="fixed z-[80] w-72 rounded-xl border border-slate-200 bg-white py-1 text-sm shadow-xl"
          style={{ top: caixa?.topo ?? -9999, left: caixa?.esquerda ?? 8, visibility: caixa ? "visible" : "hidden" }}
        >
          {children}
        </div>,
        document.body,
      )}
    </div>
  );
}

export function ItemMenu({
  children,
  onClick,
  perigo = false,
  tom = "",
  icone,
  disabled = false,
  title,
}: {
  children: ReactNode;
  onClick: () => void;
  perigo?: boolean;
  tom?: "" | "confirmar" | "cancelar" | "estorno";
  icone?: ReactNode;
  disabled?: boolean;
  title?: string;
}) {
  const cor = tom === "confirmar"
    ? "text-emerald-700 hover:bg-emerald-50"
    : tom === "cancelar" || perigo
      ? "text-rose-700 hover:bg-rose-50"
      : tom === "estorno"
        ? "text-amber-800 hover:bg-amber-50"
        : "text-slate-800";
  return (
    <button type="button" role="menuitem" disabled={disabled} title={title} className={`flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-slate-50 disabled:cursor-not-allowed disabled:text-slate-400 ${cor}`} onClick={onClick}>
      {icone ? <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center">{icone}</span> : null}
      <span>{children}</span>
    </button>
  );
}
