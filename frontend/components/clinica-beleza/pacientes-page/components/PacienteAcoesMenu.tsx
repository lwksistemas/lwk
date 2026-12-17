"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  Archive,
  BookOpen,
  CalendarDays,
  MessageCircle,
  MoreVertical,
  Pencil,
  RotateCcw,
  Wallet,
} from "lucide-react";
import type { Patient } from "../lib/paciente-form-utils";
import { entityActive, entityPhone } from "@/lib/clinica-beleza-entities";

export type PacienteListAction =
  | "edit"
  | "prontuario"
  | "agendamentos"
  | "financeiro"
  | "whatsapp"
  | "arquivar"
  | "reativar";

interface Props {
  patient: Patient;
  podeVerProntuario?: boolean;
  podeVerFinanceiro?: boolean;
  onAction: (action: PacienteListAction, patient: Patient) => void;
}

const MENU_WIDTH = 224;
const MENU_ESTIMATED_HEIGHT = 280;

export function PacienteAcoesMenu({
  patient,
  podeVerProntuario = false,
  podeVerFinanceiro = false,
  onAction,
}: Props) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; flipUp: boolean } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const ativo = entityActive(patient);
  const telefone = entityPhone(patient);
  const unificado = patient.situacao_cadastro === "unificado";
  const mostrarWhatsApp = unificado
    ? Boolean(patient.principal_id || patient.unificado_em)
    : Boolean(telefone);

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

  const item = (action: PacienteListAction, label: string, icon: ReactNode, danger = false) => (
    <button
      type="button"
      key={action}
      className={`w-full flex items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-neutral-800 ${
        danger ? "text-red-600" : "text-gray-800 dark:text-gray-100"
      }`}
      onClick={(e) => {
        e.stopPropagation();
        setOpen(false);
        onAction(action, patient);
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
            {item("edit", "Editar cliente", <Pencil size={14} />)}
            {podeVerProntuario
              ? item("prontuario", "Ver prontuário", <BookOpen size={14} />)
              : null}
            {item("agendamentos", "Ver agendamentos", <CalendarDays size={14} />)}
            {podeVerFinanceiro
              ? item("financeiro", "Ver financeiro", <Wallet size={14} />)
              : null}
            {mostrarWhatsApp
              ? item("whatsapp", "Abrir WhatsApp", <MessageCircle size={14} />)
              : null}
            {ativo
              ? item("arquivar", "Arquivar cliente", <Archive size={14} />, true)
              : item("reativar", "Reativar cliente", <RotateCcw size={14} />)}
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
        aria-label="Ações do cliente"
        aria-expanded={open}
        aria-haspopup="menu"
      >
        <MoreVertical size={16} />
      </button>
      {menu}
    </div>
  );
}
