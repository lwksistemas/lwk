"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  BookOpen,
  CalendarDays,
  MessageCircle,
  MoreVertical,
  Pencil,
  Trash2,
  Wallet,
} from "lucide-react";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import { prontuarioConsultaAtualAcoes } from "@/components/clinica-beleza/prontuario/prontuario-consultas-utils";

export type ConsultaListAction =
  | "editar"
  | "prontuario"
  | "financeiro"
  | "agendamento"
  | "whatsapp"
  | "cancelar";

interface Props {
  consulta: Consulta;
  todas: Consulta[];
  acessoClinico?: boolean;
  podeVerFinanceiro?: boolean;
  /** Quando true, omite “Ver prontuário” (já há botão principal na linha). */
  esconderProntuario?: boolean;
  onAction: (action: ConsultaListAction, consulta: Consulta) => void;
}

const MENU_WIDTH = 224;
const MENU_ESTIMATED_HEIGHT = 280;

export function ConsultaAcoesMenu({
  consulta,
  todas,
  acessoClinico = false,
  podeVerFinanceiro = false,
  esconderProntuario = false,
  onAction,
}: Props) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; flipUp: boolean } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const acoes = prontuarioConsultaAtualAcoes(consulta, todas);
  const telefone = (consulta.patient_phone || "").trim();
  const whatsappOk = Boolean(telefone) && consulta.patient_allow_whatsapp !== false;
  const temAgendamento = Boolean(consulta.appointment);
  const finalizadaOuCancelada =
    consulta.status === "COMPLETED" || consulta.status === "CANCELLED";
  /** Finalizados: abre o atendimento em modo de consulta; alterações clínicas ficam bloqueadas no detalhe. */
  const podeAbrirAtendimento = acessoClinico;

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

  const item = (action: ConsultaListAction, label: string, icon: ReactNode, danger = false) => (
    <button
      type="button"
      key={action}
      className={`w-full flex items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-neutral-800 ${
        danger ? "text-red-600" : "text-gray-800 dark:text-gray-100"
      }`}
      onClick={(e) => {
        e.stopPropagation();
        setOpen(false);
        onAction(action, consulta);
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
            {podeAbrirAtendimento && !finalizadaOuCancelada
              ? item("editar", "Editar atendimento", <Pencil size={14} />)
              : null}
            {acessoClinico && !esconderProntuario
              ? item("prontuario", "Ver prontuário", <BookOpen size={14} />)
              : null}
            {podeVerFinanceiro
              ? item("financeiro", "Ver financeiro", <Wallet size={14} />)
              : null}
            {temAgendamento
              ? item("agendamento", "Ver agendamento", <CalendarDays size={14} />)
              : null}
            {whatsappOk
              ? item("whatsapp", "Abrir WhatsApp", <MessageCircle size={14} />)
              : null}
            {acessoClinico && !finalizadaOuCancelada && (acoes.podeExcluir || consulta.status === "IN_PROGRESS")
              ? item("cancelar", "Cancelar atendimento", <Trash2 size={14} />, true)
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
        onClick={() => setOpen((v) => !v)}
        className="p-2 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-neutral-800"
        aria-label="Ações do atendimento"
        aria-expanded={open}
        aria-haspopup="menu"
      >
        <MoreVertical size={16} />
      </button>
      {menu}
    </div>
  );
}
