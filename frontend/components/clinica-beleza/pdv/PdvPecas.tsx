import type { ReactNode } from "react";
import { Trash2 } from "lucide-react";
import { rosa } from "./pdv-tipos";
import { formatCurrency } from "@/lib/financeiro-helpers";

export function Indicador({ icone, cor, titulo, valor, estiloIcone }: { icone: ReactNode; cor: string; titulo: string; valor: string; estiloIcone?: { color?: string; backgroundColor?: string } }) {
  return (
    <div className="flex min-w-[9.5rem] flex-1 items-center gap-2.5 rounded-2xl border border-[#f0e4e6] bg-white px-3 py-2 dark:border-gray-700 dark:bg-gray-800 lg:min-w-0">
      <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${cor}`} style={estiloIcone}>{icone}</span>
      <span className="min-w-0">
        <span className="block truncate text-[11px] text-gray-500 dark:text-gray-400">{titulo}</span>
        <span className="block truncate text-base font-semibold text-gray-900 dark:text-gray-100">{valor}</span>
      </span>
    </div>
  );
}

export function TituloPainel({ icone, children }: { icone: ReactNode; children: ReactNode }) {
  return (
    <div className="flex items-center gap-2">
      <span
        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg"
        style={{ color: rosa, backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 12%, transparent)" }}
      >
        {icone}
      </span>
      <h2 className="font-semibold text-gray-900 dark:text-gray-100">{children}</h2>
    </div>
  );
}

export function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div>
      <p className="mb-2 text-sm font-medium text-gray-700 dark:text-gray-200">{titulo}</p>
      <div className="space-y-2">{children}</div>
    </div>
  );
}

export function LinhaCarrinho({ tipo, nome, detalhe, valor, onRemove }: { tipo: string; nome: string; detalhe: string; valor: number; onRemove?: () => void }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-[#f0e4e6] bg-white px-3 py-2 dark:border-gray-600 dark:bg-gray-900/40">
      <span
        className="rounded-full px-2 py-0.5 text-[11px] font-medium"
        style={{ color: "var(--cb-primary, #8B3D52)", backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 12%, transparent)" }}
      >
        {tipo}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium text-gray-900 dark:text-gray-100">{nome}</span>
        {detalhe && <span className="block text-xs text-gray-500 dark:text-gray-400">{detalhe}</span>}
      </span>
      <span className="text-sm font-semibold text-gray-900 dark:text-gray-100">{formatCurrency(valor)}</span>
      {onRemove && <button type="button" onClick={onRemove} aria-label={`Remover ${nome}`}><Trash2 size={14} className="text-gray-400" /></button>}
    </div>
  );
}
