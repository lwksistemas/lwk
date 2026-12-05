import { Pencil, Plus, Trash2 } from "lucide-react";
import type { NomeAgendaItem } from "@/lib/clinica-beleza-api";
import { isTipoAgendaSistema, sortTiposAgenda } from "@/lib/clinica-beleza-tipo-agenda";
import { iconeTipoAgenda } from "@/components/clinica-beleza/criar-agendamento/TipoAgendaButtons";
import { detalheCobrancaTipo } from "./nomes-agenda-utils";

const COR = "var(--cb-primary, #8B3D52)";

export function NomeAgendaListItem({
  item,
  isEditing,
  formBusy,
  onSetPadrao,
  onStartEdit,
  onDelete,
}: {
  item: NomeAgendaItem;
  isEditing: boolean;
  formBusy: boolean;
  onSetPadrao: (id: number) => void;
  onStartEdit: (item: NomeAgendaItem) => void;
  onDelete: (id: number) => void;
}) {
  const sistema = isTipoAgendaSistema(item.nome);
  const { regra, soma } = detalheCobrancaTipo(item);
  const Icon = iconeTipoAgenda(item.nome);

  return (
    <li
      className={`h-full min-w-0 rounded-xl border p-3 flex flex-col gap-2 ${
        isEditing
          ? "bg-white dark:bg-neutral-800"
          : "bg-white dark:bg-neutral-800/80 border-gray-200 dark:border-neutral-700"
      }`}
      style={isEditing ? { borderColor: COR, boxShadow: `0 0 0 1px ${COR}` } : undefined}
    >
      <div className="flex items-start gap-2.5">
        <span
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg"
          style={{ backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 12%, transparent)" }}
        >
          <Icon size={18} style={{ color: COR }} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-start gap-1">
            <p className="min-w-0 flex-1 text-sm font-semibold text-gray-900 dark:text-gray-100 leading-tight break-words">
              {item.nome}
            </p>
            <div className="flex shrink-0">
              <button
                type="button"
                onClick={() => onStartEdit(item)}
                disabled={formBusy}
                className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-700 disabled:opacity-40"
                title="Editar"
                aria-label={`Editar ${item.nome}`}
              >
                <Pencil size={14} className="text-gray-500 dark:text-gray-400" />
              </button>
              {!sistema && (
                <button
                  type="button"
                  onClick={() => onDelete(item.id)}
                  disabled={formBusy}
                  className="p-1.5 rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 disabled:opacity-40"
                  title="Excluir"
                  aria-label={`Excluir ${item.nome}`}
                >
                  <Trash2 size={14} className="text-red-500" />
                </button>
              )}
            </div>
          </div>
          <div className="mt-1 flex flex-wrap gap-1">
            <span className="text-[11px] leading-4 px-1.5 py-0.5 rounded-full bg-gray-100 text-gray-600 dark:bg-neutral-700 dark:text-gray-300">
              {sistema ? "Sistema" : "Personalizado"}
            </span>
            {item.is_padrao ? (
              <span
                className="text-[11px] leading-4 px-1.5 py-0.5 rounded-full"
                style={{
                  color: COR,
                  backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 14%, transparent)",
                }}
              >
                Padrão
              </span>
            ) : null}
          </div>
        </div>
      </div>
      <p className="text-sm font-medium text-gray-900 dark:text-gray-100">{regra}</p>
      {soma ? <p className="text-xs text-gray-500 dark:text-gray-400 -mt-1">{soma}</p> : null}
      {!item.is_padrao ? (
        <button
          type="button"
          onClick={() => onSetPadrao(item.id)}
          disabled={formBusy}
          className="mt-auto self-start text-xs font-medium underline-offset-2 hover:underline disabled:opacity-40"
          style={{ color: COR }}
          title="Definir como padrão"
        >
          Definir como padrão
        </button>
      ) : null}
    </li>
  );
}

export function NomeAgendaNovoCard({
  disabled,
  onClick,
}: {
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <li className="min-w-0 h-full">
      <button
        type="button"
        onClick={onClick}
        disabled={disabled}
        className="h-full min-h-[148px] w-full rounded-xl border border-dashed border-gray-300 dark:border-neutral-600 bg-transparent hover:bg-gray-50 dark:hover:bg-neutral-800/70 flex flex-col items-center justify-center gap-2 px-3 py-4 text-sm font-medium disabled:opacity-40"
        style={{ color: COR }}
      >
        <span
          className="flex h-10 w-10 items-center justify-center rounded-full border border-dashed"
          style={{ borderColor: COR }}
        >
          <Plus size={18} />
        </span>
        Novo tipo de agenda
      </button>
    </li>
  );
}

export function NomeAgendaGrade({
  nomes,
  editingId,
  formBusy,
  mostrarNovo,
  onSetPadrao,
  onStartEdit,
  onDelete,
  onNovo,
}: {
  nomes: NomeAgendaItem[];
  editingId: number | null;
  formBusy: boolean;
  mostrarNovo: boolean;
  onSetPadrao: (id: number) => void;
  onStartEdit: (item: NomeAgendaItem) => void;
  onDelete: (id: number) => void;
  onNovo: () => void;
}) {
  const lista = sortTiposAgenda(nomes);
  if (lista.length === 0 && !mostrarNovo) {
    return <p className="text-center text-gray-500 text-sm py-8">Nenhum nome cadastrado.</p>;
  }
  return (
    <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 items-stretch">
      {lista.map((item) => (
        <NomeAgendaListItem
          key={item.id}
          item={item}
          isEditing={editingId === item.id}
          formBusy={formBusy}
          onSetPadrao={onSetPadrao}
          onStartEdit={onStartEdit}
          onDelete={onDelete}
        />
      ))}
      {mostrarNovo ? <NomeAgendaNovoCard disabled={formBusy} onClick={onNovo} /> : null}
    </ul>
  );
}
