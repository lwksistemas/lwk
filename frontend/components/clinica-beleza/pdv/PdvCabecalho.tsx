import { DollarSign, Lock, ShoppingCart } from "lucide-react";
import { rosa } from "./pdv-tipos";

export function PdvCabecalho({
  caixaAberto,
  caixaResponsavel,
  onAbrirCaixa,
  onFecharCaixa,
}: {
  caixaAberto: boolean;
  caixaResponsavel: string;
  onAbrirCaixa: () => void;
  onFecharCaixa: () => void;
}) {
  return (
    <div className="flex shrink-0 flex-wrap items-center justify-between gap-3">
      <div className="flex min-w-0 items-center gap-3">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl text-white" style={{ backgroundColor: rosa }}>
          <ShoppingCart size={20} />
        </span>
        <div className="min-w-0">
          <h1 className="text-xl font-semibold text-gray-900 dark:text-gray-100 sm:text-2xl">PDV / Caixa</h1>
          <div className="mt-0.5 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
            <span
              className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${
                caixaAberto
                  ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300"
                  : "bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300"
              }`}
            >
              {caixaAberto ? "Caixa aberto" : "Caixa fechado"}
            </span>
            {caixaAberto && caixaResponsavel ? (
              <span className="truncate text-sm text-gray-600 dark:text-gray-300">{caixaResponsavel}</span>
            ) : null}
          </div>
        </div>
      </div>
      {caixaAberto ? (
        <button
          type="button"
          onClick={onFecharCaixa}
          className="inline-flex items-center gap-1.5 rounded-full border border-gray-200 bg-white px-3 py-2 text-sm font-medium text-gray-800 hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100 dark:hover:bg-gray-700"
        >
          <Lock size={15} /> Fechar caixa
        </button>
      ) : (
        <button
          type="button"
          onClick={onAbrirCaixa}
          className="inline-flex items-center gap-1.5 rounded-full px-3 py-2 text-sm font-medium text-white"
          style={{ backgroundColor: rosa }}
        >
          <DollarSign size={15} /> Abrir caixa
        </button>
      )}
    </div>
  );
}
