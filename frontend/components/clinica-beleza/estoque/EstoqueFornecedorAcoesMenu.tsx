"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { FileUp, FileX, MoreVertical, Pencil, Trash2 } from "lucide-react";
import type { FornecedorItem } from "@/lib/clinica-beleza-api/client-ops";

export type FornecedorListAction = "catalogo" | "editar" | "excluir_catalogo" | "excluir";

interface Props {
  fornecedor: FornecedorItem;
  onAction: (action: FornecedorListAction, fornecedor: FornecedorItem) => void;
  disabled?: boolean;
}

const MENU_WIDTH = 220;
const MENU_ESTIMATED_HEIGHT = 200;

export function EstoqueFornecedorAcoesMenu({ fornecedor, onAction, disabled }: Props) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; flipUp: boolean } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const temCatalogo = (fornecedor.produtos_count ?? 0) > 0;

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

  const item = (action: FornecedorListAction, label: string, icon: ReactNode, danger = false, enabled = true) => (
    <button
      type="button"
      key={action}
      disabled={!enabled}
      className={`w-full flex items-center gap-2 px-3 py-2 text-left text-sm disabled:opacity-40 ${
        danger ? "text-red-600" : "text-gray-800 dark:text-gray-100"
      } hover:bg-gray-50 dark:hover:bg-neutral-800`}
      onClick={(e) => {
        e.stopPropagation();
        if (!enabled) return;
        setOpen(false);
        onAction(action, fornecedor);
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
            className="fixed z-[80] w-56 rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-xl py-1"
            style={{
              top: coords.top,
              left: coords.left,
              transform: coords.flipUp ? "translateY(-100%)" : undefined,
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {item("catalogo", "Visualizar catálogo", <FileUp size={14} />)}
            {item("editar", "Editar", <Pencil size={14} />)}
            {item(
              "excluir_catalogo",
              "Excluir catálogo",
              <FileX size={14} />,
              true,
              temCatalogo,
            )}
            {item("excluir", "Excluir fornecedor", <Trash2 size={14} />, true)}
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
        aria-label="Ações do fornecedor"
        aria-expanded={open}
        aria-haspopup="menu"
      >
        <MoreVertical size={16} />
      </button>
      {menu}
    </div>
  );
}
