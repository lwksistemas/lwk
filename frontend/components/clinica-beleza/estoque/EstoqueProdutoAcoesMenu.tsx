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
  | "saida_interno"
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
/** Evita o menu sob o cabeçalho fixo da clínica. */
const HEADER_SAFE_TOP = 72;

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
    const menuH = menuRef.current?.offsetHeight || MENU_ESTIMATED_HEIGHT;
    const spaceBelow = window.innerHeight - rect.bottom - 8;
    const spaceAbove = rect.top - HEADER_SAFE_TOP - 8;

    let flipUp = spaceBelow < menuH && spaceAbove > spaceBelow;
    let top = flipUp ? rect.top - 4 : rect.bottom + 4;

    if (!flipUp && top + menuH > window.innerHeight - 8) {
      if (spaceAbove >= Math.min(menuH, spaceBelow + 40)) {
        flipUp = true;
        top = rect.top - 4;
      } else {
        top = Math.max(HEADER_SAFE_TOP, window.innerHeight - menuH - 8);
        flipUp = false;
      }
    }

    if (flipUp) {
      const menuTop = top - menuH;
      if (menuTop < HEADER_SAFE_TOP) {
        // Pouco espaço acima do cabeçalho: abre para baixo e limita altura via CSS.
        flipUp = false;
        top = Math.max(HEADER_SAFE_TOP, rect.bottom + 4);
      }
    } else if (top < HEADER_SAFE_TOP) {
      top = HEADER_SAFE_TOP;
    }

    const left = Math.min(
      Math.max(8, rect.right - MENU_WIDTH),
      window.innerWidth - MENU_WIDTH - 8,
    );
    setCoords({ top, left, flipUp });
  };

  useLayoutEffect(() => {
    if (!open) return;
    updatePosition();
    // Recalcula após o portal pintar (altura real do menu).
    const id = requestAnimationFrame(() => updatePosition());
    return () => cancelAnimationFrame(id);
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
        danger
          ? "text-red-600 dark:text-red-400"
          : "text-gray-800 dark:text-gray-100"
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
            className="fixed z-[80] w-60 max-h-[min(26rem,calc(100vh-5.5rem))] overflow-y-auto rounded-lg border border-gray-200 dark:border-neutral-600 bg-white dark:bg-neutral-900 shadow-xl py-1"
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
            {produto.uso_interno
              ? item("saida_interno", "Saída uso interno", <ArrowUpFromLine size={14} />)
              : null}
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
    <div className="relative inline-flex shrink-0" onClick={(e) => e.stopPropagation()}>
      <button
        ref={btnRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-neutral-700"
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
