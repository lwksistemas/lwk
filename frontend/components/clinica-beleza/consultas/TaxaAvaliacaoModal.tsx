"use client";

import { Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";

interface TaxaAvaliacaoModalProps {
  open: boolean;
  onClose: () => void;
}

export function TaxaAvaliacaoModal({ open, onClose }: TaxaAvaliacaoModalProps) {
  const [valor, setValor] = useState("");
  const [loading, setLoading] = useState(true);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");

  useEffect(() => {
    if (!open) return;
    let ativo = true;
    setLoading(true);
    setErro("");
    ClinicaBelezaAPI.retorno
      .getConfig()
      .then((cfg) => {
        if (!ativo) return;
        const atual = cfg.taxa_avaliacao;
        setValor(atual === null || atual === undefined || atual === "" ? "" : String(atual));
      })
      .catch(() => {
        if (ativo) setErro("Não foi possível carregar a taxa de avaliação.");
      })
      .finally(() => {
        if (ativo) setLoading(false);
      });
    return () => {
      ativo = false;
    };
  }, [open]);

  if (!open) return null;

  const salvar = async () => {
    const texto = valor.trim().replace(",", ".");
    if (texto && (Number.isNaN(Number(texto)) || Number(texto) < 0)) {
      setErro("Informe um valor maior ou igual a zero, ou deixe em branco.");
      return;
    }
    setSalvando(true);
    setErro("");
    try {
      await ClinicaBelezaAPI.retorno.updateConfig({
        taxa_avaliacao: texto ? texto : null,
      });
      onClose();
    } catch {
      setErro("Não foi possível salvar a taxa de avaliação.");
    } finally {
      setSalvando(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/50 p-0 sm:p-4">
      <div className="bg-white dark:bg-neutral-900 rounded-t-xl sm:rounded-xl shadow-xl w-full max-w-md flex flex-col">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-neutral-700">
          <div>
            <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">Taxa de avaliação</h2>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
              Vale para atendimentos novos do tipo Avaliação. Consultas já cobradas não mudam.
            </p>
          </div>
          <button type="button" onClick={onClose} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-800" aria-label="Fechar">
            <X size={18} />
          </button>
        </div>
        <div className="px-6 py-5">
          {loading ? (
            <div className="flex justify-center py-6">
              <Loader2 className="animate-spin" size={20} />
            </div>
          ) : (
            <label className="block text-sm text-gray-700 dark:text-gray-300">
              Valor (R$)
              <input
                type="text"
                inputMode="decimal"
                value={valor}
                onChange={(e) => setValor(e.target.value)}
                placeholder="Em branco usa o valor do local"
                className="mt-1 w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-800 text-sm"
              />
            </label>
          )}
          {erro ? <p className="mt-3 text-sm text-red-600">{erro}</p> : null}
        </div>
        <div className="flex justify-end gap-2 px-6 py-4 border-t border-gray-200 dark:border-neutral-700">
          <button type="button" onClick={onClose} className="px-4 py-2 text-sm rounded-lg border border-gray-200 dark:border-neutral-700">
            Cancelar
          </button>
          <button
            type="button"
            onClick={salvar}
            disabled={loading || salvando}
            className="px-4 py-2 text-sm rounded-lg text-white disabled:opacity-50"
            style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
          >
            {salvando ? "Salvando..." : "Salvar"}
          </button>
        </div>
      </div>
    </div>
  );
}
