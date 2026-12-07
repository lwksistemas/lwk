"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  BookOpen,
  Check,
  Eye,
  FileText,
  Mail,
  MessageCircle,
  MoreVertical,
  Pencil,
  Trash2,
  Ban,
} from "lucide-react";
import type { OrcamentoLista, OrcamentoListAction } from "./orcamentos-page-utils";

interface Props {
  orcamento: OrcamentoLista;
  acessoClinico?: boolean;
  ocultarProntuario?: boolean;
  onAction: (action: OrcamentoListAction, orcamento: OrcamentoLista) => void;
}

const MENU_WIDTH = 224;
const MENU_ESTIMATED_HEIGHT = 340;

export function OrcamentoAcoesMenu({ orcamento, acessoClinico = false, ocultarProntuario = false, onAction }: Props) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; flipUp: boolean } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const aceito = orcamento.status === "ACEITO";
  const recusado = orcamento.status === "RECUSADO";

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

  const item = (action: OrcamentoListAction, label: string, icon: ReactNode, danger = false) => (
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
        onAction(action, orcamento);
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
            {item("visualizar", "Visualizar", <Eye size={14} />)}
            {item("pdf", "Abrir PDF", <FileText size={14} />)}
            {item("email", "Enviar por e-mail", <Mail size={14} />)}
            {item("whatsapp", "Enviar por WhatsApp", <MessageCircle size={14} />)}
            {!aceito ? item("aceitar", "Aceitar", <Check size={14} />) : null}
            {!aceito && !recusado ? item("recusar", "Recusar", <Ban size={14} />) : null}
            {!aceito ? item("editar", "Editar", <Pencil size={14} />) : null}
            {acessoClinico && !ocultarProntuario ? item("prontuario", "Ver prontuário", <BookOpen size={14} />) : null}
            {!aceito ? item("excluir", "Excluir", <Trash2 size={14} />, true) : null}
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
        aria-label="Ações do orçamento"
        aria-expanded={open}
        aria-haspopup="menu"
      >
        <MoreVertical size={16} />
      </button>
      {menu}
    </div>
  );
}
