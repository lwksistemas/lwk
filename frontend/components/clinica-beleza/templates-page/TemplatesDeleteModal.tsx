"use client";

import type { DocumentTemplateItem } from "@/lib/clinica-beleza-api";

interface Props {
  target: DocumentTemplateItem;
  deleting: boolean;
  onClose: () => void;
  onConfirm: () => void;
}

export function TemplatesDeleteModal({ target, deleting, onClose, onConfirm }: Props) {
  const emUso = Boolean(target.em_uso);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="bg-white dark:bg-neutral-800 rounded-2xl shadow-xl w-full max-w-md p-5 space-y-4">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
          {emUso ? "Inativar modelo?" : "Excluir modelo?"}
        </h3>
        <p className="text-sm text-gray-600 dark:text-gray-300">
          {emUso ? (
            <>
              O modelo <strong>{target.nome}</strong> já foi usado em documentos clínicos. Ele será
              inativado para preservar o histórico.
            </>
          ) : (
            <>
              Excluir permanentemente o modelo <strong>{target.nome}</strong>? Esta ação não pode ser
              desfeita.
            </>
          )}
        </p>
        <div className="flex justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            disabled={deleting}
            className="px-4 py-2 rounded-lg border border-gray-300 dark:border-neutral-600 text-sm text-gray-700 dark:text-gray-200"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={deleting}
            className="px-4 py-2 rounded-lg text-sm text-white bg-red-600 hover:bg-red-700 disabled:opacity-60"
          >
            {deleting ? "Aguarde…" : emUso ? "Inativar" : "Excluir"}
          </button>
        </div>
      </div>
    </div>
  );
}
