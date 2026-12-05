"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Loader2, Pencil, Plus, Trash2 } from "lucide-react";
import { ClinicaBelezaPortraitModal } from "@/components/clinica-beleza/ClinicaBelezaPortraitModal";
import { ClinicaBelezaAPI, type ConvenioItem } from "@/lib/clinica-beleza-api";
import {
  CONVENIO_PARTICULAR_LABEL,
  conveniosAtivos,
  findConvenioParticular,
  isConvenioParticularNome,
  ordenarConveniosComParticularPrimeiro,
} from "@/lib/convenio-precos";
import { toUpperCase } from "@/lib/format-br";
import { formatApiErrorBody } from "@/lib/api-errors";

interface NovoConvenioModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess?: () => void;
}

function extractApiError(err: unknown, fallback: string): string {
  return formatApiErrorBody(err) || fallback;
}

export function NovoConvenioModal({ open, onClose, onSuccess }: NovoConvenioModalProps) {
  const [convenios, setConvenios] = useState<ConvenioItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [editando, setEditando] = useState<ConvenioItem | null>(null);
  const [nome, setNome] = useState("");
  const [erro, setErro] = useState("");

  const loadConvenios = useCallback(async () => {
    setLoading(true);
    try {
      const data = await ClinicaBelezaAPI.convenios.list({ all: 1 });
      setConvenios(conveniosAtivos(Array.isArray(data) ? data : []));
    } catch {
      setErro("Erro ao carregar convênios.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      loadConvenios();
      setIsCreating(false);
      setEditando(null);
      setNome("");
      setErro("");
    }
  }, [open, loadConvenios]);

  const listaExibida = useMemo(() => {
    const ordenados = ordenarConveniosComParticularPrimeiro(convenios);
    if (findConvenioParticular(convenios)) return ordenados;
    return [
      { id: 0, nome: CONVENIO_PARTICULAR_LABEL, codigo: "PARTICULAR", is_active: true },
      ...ordenados,
    ];
  }, [convenios]);

  const resetForm = () => {
    setNome("");
    setIsCreating(false);
    setEditando(null);
    setErro("");
  };

  const iniciarEdicao = (c: ConvenioItem) => {
    setIsCreating(false);
    setEditando(c);
    setNome(c.nome);
    setErro("");
  };

  const handleClose = () => {
    if (salvando) return;
    onClose();
  };

  const salvarConvenio = async () => {
    const nomeLimpo = nome.trim();
    if (!nomeLimpo) {
      setErro("Informe o nome do convênio.");
      return;
    }
    if (editando && isConvenioParticularNome(editando.nome) && !isConvenioParticularNome(nomeLimpo)) {
      setErro("O convênio padrão precisa continuar se chamando Particular.");
      return;
    }
    setSalvando(true);
    setErro("");
    try {
      if (editando) {
        await ClinicaBelezaAPI.convenios.update(editando.id, { nome: nomeLimpo });
      } else {
        await ClinicaBelezaAPI.convenios.create({ nome: nomeLimpo });
      }
      resetForm();
      await loadConvenios();
      onSuccess?.();
    } catch (e: unknown) {
      setErro(extractApiError(e, e instanceof Error ? e.message : "Erro ao salvar convênio."));
    } finally {
      setSalvando(false);
    }
  };

  const excluirConvenio = async (c: ConvenioItem) => {
    if (isConvenioParticularNome(c.nome)) {
      setErro("O convênio Particular é padrão do sistema e não pode ser excluído.");
      return;
    }
    if (!confirm(`Excluir o convênio "${c.nome}"? Os preços vinculados nos procedimentos serão removidos.`)) {
      return;
    }
    setSalvando(true);
    setErro("");
    try {
      await ClinicaBelezaAPI.convenios.delete(c.id);
      await loadConvenios();
      onSuccess?.();
    } catch (e: unknown) {
      setErro(extractApiError(e, e instanceof Error ? e.message : "Erro ao excluir convênio."));
    } finally {
      setSalvando(false);
    }
  };

  return (
    <ClinicaBelezaPortraitModal
      open={open}
      onClose={handleClose}
      closeDisabled={salvando}
      layout="landscape"
      title="Convênios"
      subtitle="Gerencie os convênios aceitos pela clínica"
      footer={
        <div className="flex justify-between gap-2">
          {!isCreating && !editando && (
            <button
              type="button"
              onClick={() => {
                setEditando(null);
                setIsCreating(true);
                setNome("");
                setErro("");
              }}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium text-white"
              style={{ backgroundColor: 'var(--cb-primary, #8B3D52)' }}
            >
              <Plus size={14} />
              Novo convênio
            </button>
          )}
          <button
            type="button"
            onClick={handleClose}
            disabled={salvando}
            className="px-3 py-1.5 rounded-lg text-sm font-medium text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-neutral-800 ml-auto"
          >
            Fechar
          </button>
        </div>
      }
    >
      {erro && (
        <div className="mb-3 p-3 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400 text-sm">
          {erro}
        </div>
      )}

      {(isCreating || editando) && (
        <div className="mb-4 p-3 rounded-lg border-2 border-purple-200 dark:border-purple-800 bg-purple-50/50 dark:bg-purple-900/10">
          <p className="text-sm font-medium text-gray-900 dark:text-gray-100 mb-3">
            {editando ? "Editar convênio" : "Novo convênio"}
          </p>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
            Nome do convênio *
          </label>
          <input
            type="text"
            value={nome}
            onChange={(e) => setNome(toUpperCase(e.target.value))}
            placeholder="Ex.: Unimed, Santa Casa..."
            autoFocus
            className="w-full px-3 py-2.5 text-sm border border-gray-300 dark:border-neutral-600 rounded-lg dark:bg-neutral-700 mb-3"
          />
          <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
            Os valores praticados por convênio são definidos na página de Procedimentos.
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={salvarConvenio}
              disabled={salvando || !nome.trim()}
              className="flex items-center gap-1.5 px-3 py-1.5 text-white rounded-lg text-sm font-medium disabled:opacity-50"
              style={{ backgroundColor: 'var(--cb-primary, #8B3D52)' }}
            >
              {salvando ? <Loader2 size={14} className="animate-spin" /> : null}
              {salvando ? "Salvando..." : editando ? "Salvar" : "Criar convênio"}
            </button>
            <button
              type="button"
              onClick={resetForm}
              disabled={salvando}
              className="px-3 py-1.5 text-sm text-gray-600 dark:text-gray-400"
            >
              Cancelar
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <div className="text-center py-8 text-gray-500">
          <Loader2 size={24} className="animate-spin mx-auto mb-2" />
          Carregando...
        </div>
      ) : (
        <ul className="space-y-2">
          {listaExibida.map((c) => {
            const padrao = isConvenioParticularNome(c.nome);
            const sintetico = c.id === 0;
            return (
              <li
                key={sintetico ? "particular-sistema" : c.id}
                className="flex items-center justify-between gap-2 p-3 rounded-lg bg-gray-50 dark:bg-neutral-800"
              >
                <div className="min-w-0">
                  <span className="font-medium text-sm text-gray-900 dark:text-gray-100 break-words">{c.nome}</span>
                  {padrao && (
                    <span className="ml-1.5 text-xs font-normal px-2 py-0.5 rounded-full bg-purple-100 text-purple-800 dark:bg-purple-900/40 dark:text-purple-200 whitespace-nowrap">
                      Padrão
                    </span>
                  )}
                </div>
                {!sintetico && (
                  <div className="flex items-center shrink-0">
                    <button
                      type="button"
                      onClick={() => iniciarEdicao(c)}
                      disabled={salvando}
                      className="p-1.5 rounded hover:bg-gray-100 dark:hover:bg-neutral-700 disabled:opacity-40"
                      title="Editar convênio"
                    >
                      <Pencil size={14} className="text-gray-500" />
                    </button>
                    {!padrao && (
                      <button
                        type="button"
                        onClick={() => excluirConvenio(c)}
                        disabled={salvando || isCreating || editando !== null}
                        className="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-900/20 disabled:opacity-40"
                        title="Excluir convênio"
                      >
                        <Trash2 size={14} className="text-red-500" />
                      </button>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </ClinicaBelezaPortraitModal>
  );
}
