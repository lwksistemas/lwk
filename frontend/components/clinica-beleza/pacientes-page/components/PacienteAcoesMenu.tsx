"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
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

export function PacienteAcoesMenu({
  patient,
  podeVerProntuario = false,
  podeVerFinanceiro = false,
  onAction,
}: Props) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const ativo = entityActive(patient);
  const telefone = entityPhone(patient);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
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

  return (
    <div className="relative" ref={ref} onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="p-2 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-neutral-800"
        aria-label="Ações do cliente"
        aria-expanded={open}
      >
        <MoreVertical size={16} />
      </button>
      {open ? (
        <div className="absolute right-0 z-30 mt-1 w-52 rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-lg py-1">
          {item("edit", "Editar cliente", <Pencil size={14} />)}
          {podeVerProntuario
            ? item("prontuario", "Ver prontuário", <BookOpen size={14} />)
            : null}
          {item("agendamentos", "Ver agendamentos", <CalendarDays size={14} />)}
          {podeVerFinanceiro
            ? item("financeiro", "Ver financeiro", <Wallet size={14} />)
            : null}
          {telefone
            ? item("whatsapp", "Abrir WhatsApp", <MessageCircle size={14} />)
            : null}
          {ativo
            ? item("arquivar", "Arquivar cliente", <Archive size={14} />, true)
            : item("reativar", "Reativar cliente", <RotateCcw size={14} />)}
        </div>
      ) : null}
    </div>
  );
}
