"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Eye, FileText, MoreVertical, Pencil, Trash2 } from "lucide-react";
import type { PedidoCompraItem } from "@/lib/clinica-beleza-api/client-ops";

export type PedidoListAction = "abrir" | "editar" | "pdf" | "excluir";

interface Props {
  pedido: PedidoCompraItem;
  onAction: (action: PedidoListAction, pedido: PedidoCompraItem) => void;
  disabled?: boolean;
}

const MENU_WIDTH = 200;
const MENU_ESTIMATED_HEIGHT = 180;

function podeExcluirPedido(p: PedidoCompraItem): boolean {
  const s = (p.status || "").toLowerCase();
  return s === "rascunho" || s === "cancelado";
}

function podeEditarPedido(p: PedidoCompraItem): boolean {
  return (p.status || "").toLowerCase() === "rascunho";
}

export function EstoquePedidoAcoesMenu({ pedido, onAction, disabled }: Props) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; flipUp: boolean } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const updatePosition = () => {
    const btn = btnRef.current;
    if (!btn) return;
    const rect = btn.getBoundingClientRect();
    const spaceBelow = window.innerHeight - rect.bottom;
    const flipUp = spaceBelow < MENU_ESTIMATED_HEIGHT && rect.top > spaceBelow;
    const left = Math.min(
      Math.max(8, rect.right - MENU_WIDTH),
      window.innerWidth - MENU_WIDTH - 8,
    );
    setCoords({
      top: flipUp ? rect.top - 4 : rect.bottom + 4,
      left,
      flipUp,
    });
  };

  useLayoutEffect(() => {
    if (!open) return;
    updatePosition();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      const t = e.target as Node;
      if (btnRef.current?.contains(t) || menuRef.current?.contains(t)) return;
      setOpen(false);
    };
    const onScrollOrResize = () => updatePosition();
    document.addEventListener("mousedown", onDoc);
    window.addEventListener("resize", onScrollOrResize);
    window.addEventListener("scroll", onScrollOrResize, true);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      window.removeEventListener("resize", onScrollOrResize);
      window.removeEventListener("scroll", onScrollOrResize, true);
    };
  }, [open]);

  const item = (action: PedidoListAction, label: string, icon: ReactNode, danger = false) => (
    <button
      type="button"
      key={action}
      className={`w-full flex items-center gap-2 px-3 py-2 text-left text-sm ${
        danger ? "text-red-600" : "text-gray-800 dark:text-gray-100"
      } hover:bg-gray-50 dark:hover:bg-neutral-800`}
      onClick={(e) => {
        e.stopPropagation();
        setOpen(false);
        onAction(action, pedido);
      }}
    >
      {icon}
      {label}
    </button>
  );

  const menu =
    open && coords && typeof document !== "undefined"
      ? createPortal(
          <div
            ref={menuRef}
            role="menu"
            className="fixed z-[80] w-52 rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-xl py-1"
            style={{
              top: coords.top,
              left: coords.left,
              transform: coords.flipUp ? "translateY(-100%)" : undefined,
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {item("abrir", "Visualizar", <Eye size={14} />)}
            {podeEditarPedido(pedido) ? item("editar", "Editar rascunho", <Pencil size={14} />) : null}
            {pedido.pode_enviar_pdf || pedido.status === "assinado" || pedido.status === "enviado"
              ? item("pdf", "Visualizar / imprimir PDF", <FileText size={14} />)
              : null}
            {podeExcluirPedido(pedido)
              ? item("excluir", "Excluir", <Trash2 size={14} />, true)
              : null}
          </div>,
          document.body,
        )
      : null;

  return (
    <div className="relative" onClick={(e) => e.stopPropagation()}>
      <button
        ref={btnRef}
        type="button"
        disabled={disabled}
        onClick={() => setOpen((v) => !v)}
        className="p-1.5 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-neutral-800 disabled:opacity-50"
        aria-label="Ações do pedido"
        aria-expanded={open}
        aria-haspopup="menu"
      >
        <MoreVertical size={16} />
      </button>
      {menu}
    </div>
  );
}

export { podeExcluirPedido };
