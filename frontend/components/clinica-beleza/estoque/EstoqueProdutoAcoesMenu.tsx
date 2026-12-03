"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  ArrowDownToLine,
  ArrowUpFromLine,
  Ban,
  CheckCircle2,
  Eye,
  FolderInput,
  History,
  MoreVertical,
  Package,
  Pencil,
  ShoppingBag,
  Trash2,
} from "lucide-react";
import type { EstoqueProduto } from "./estoque-types";

export type EstoqueProdutoAction =
  | "visualizar"
  | "editar"
  | "entrada"
  | "saida"
  | "lotes"
  | "historico"
  | "compras"
  | "alterar_categoria"
  | "ativar"
  | "inativar"
  | "excluir";

interface Props {
  produto: EstoqueProduto;
  onAction: (action: EstoqueProdutoAction, produto: EstoqueProduto) => void;
  podeExcluir?: boolean;
}

const MENU_WIDTH = 240;
const MENU_ESTIMATED_HEIGHT = 420;

export function EstoqueProdutoAcoesMenu({ produto, onAction, podeExcluir = true }: Props) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; flipUp: boolean } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const ativo = produto.is_active !== false;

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

  const item = (action: EstoqueProdutoAction, label: string, icon: ReactNode, danger = false) => (
    <button
      type="button"
      key={action}
      role="menuitem"
      className={`w-full flex items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-neutral-800 ${
        danger ? "text-red-600" : "text-gray-800 dark:text-gray-100"
      }`}
      onClick={(e) => {
        e.stopPropagation();
        setOpen(false);
        onAction(action, produto);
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
            className="fixed z-[80] w-60 rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-xl py-1"
            style={{
              top: coords.top,
              left: coords.left,
              transform: coords.flipUp ? "translateY(-100%)" : undefined,
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {item("visualizar", "Visualizar produto", <Eye size={14} />)}
            {item("editar", "Editar", <Pencil size={14} />)}
            {item("entrada", "Entrada no estoque", <ArrowDownToLine size={14} />)}
            {item("saida", "Saída do estoque", <ArrowUpFromLine size={14} />)}
            {item("lotes", "Lotes e validades", <Package size={14} />)}
            {item("historico", "Histórico de movimentações", <History size={14} />)}
            {item("compras", "Histórico de compras", <ShoppingBag size={14} />)}
            {item("alterar_categoria", "Alterar categoria", <FolderInput size={14} />)}
            {ativo
              ? item("inativar", "Inativar", <Ban size={14} />)
              : item("ativar", "Ativar", <CheckCircle2 size={14} />)}
            {podeExcluir ? item("excluir", "Excluir", <Trash2 size={14} />, true) : null}
          </div>,
          document.body,
        )
      : null;

  return (
    <div className="relative" onClick={(e) => e.stopPropagation()}>
      <button
        ref={btnRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="p-2 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-neutral-800"
        aria-label="Ações do produto"
        aria-expanded={open}
        aria-haspopup="menu"
      >
        <MoreVertical size={16} />
      </button>
      {menu}
    </div>
  );
}
