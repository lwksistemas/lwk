"use client";

import { X } from "lucide-react";
import { EstoqueProdutoCompras } from "./EstoqueProdutoCompras";
import type { EstoqueProduto } from "./estoque-types";

export function EstoqueLotesComprasModal({
  produto,
  titulo,
  onClose,
}: {
  produto: EstoqueProduto;
  titulo: string;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-3 sm:p-4">
      <div className="bg-white dark:bg-neutral-800 rounded-xl shadow-xl w-full max-w-3xl max-h-[90vh] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-3 border-b border-gray-200 dark:border-neutral-700 shrink-0">
          <div>
            <h2 className="text-lg font-bold text-gray-900 dark:text-gray-100">{titulo}</h2>
            <p className="text-sm text-gray-500 dark:text-gray-400 truncate" title={produto.nome}>
              {produto.nome}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 hover:bg-gray-100 dark:hover:bg-neutral-700 rounded"
            aria-label="Fechar"
          >
            <X size={20} className="text-gray-500" />
          </button>
        </div>
        <div className="overflow-y-auto p-5 flex-1 min-h-0">
          <EstoqueProdutoCompras produtoId={produto.id} />
        </div>
      </div>
    </div>
  );
}
