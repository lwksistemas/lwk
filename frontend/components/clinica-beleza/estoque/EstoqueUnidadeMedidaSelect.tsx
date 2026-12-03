"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { ChevronsUpDown, Search } from "lucide-react";
import { ESTOQUE_INPUT_CLASS } from "@/components/clinica-beleza/estoque/estoque-types";
import {
  ESTOQUE_UNIDADE_OUTRA,
  ESTOQUE_UNIDADES_PADRAO,
  labelUnidadeOpcao,
  resolverSeletorUnidade,
  valorPersistirUnidade,
} from "@/lib/estoque-unidades";

interface Props {
  value: string;
  onChange: (unidade: string) => void;
  disabled?: boolean;
  required?: boolean;
  className?: string;
  /** Quando true e há saldo/movimentação, só permite aliases equivalentes. */
  bloqueado?: boolean;
  hintBloqueio?: string;
}

export function EstoqueUnidadeMedidaSelect({
  value,
  onChange,
  disabled = false,
  required = false,
  className = ESTOQUE_INPUT_CLASS,
  bloqueado = false,
  hintBloqueio,
}: Props) {
  const resolved = resolverSeletorUnidade(value);
  const [selectValue, setSelectValue] = useState(resolved.selectValue);
  const [custom, setCustom] = useState(resolved.custom);
  const [open, setOpen] = useState(false);
  const [busca, setBusca] = useState("");
  const rootRef = useRef<HTMLDivElement>(null);
  const listId = useId();

  useEffect(() => {
    const r = resolverSeletorUnidade(value);
    setSelectValue(r.selectValue);
    setCustom(r.custom);
  }, [value]);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  const filtradas = useMemo(() => {
    const q = busca.trim().toLowerCase();
    const base = ESTOQUE_UNIDADES_PADRAO;
    const matched = !q
      ? base
      : base.filter(
          (o) =>
            o.label.toLowerCase().includes(q) ||
            o.sigla.toLowerCase().includes(q) ||
            o.value.toLowerCase().includes(q),
        );
    return matched;
  }, [busca]);

  const labelAtual =
    selectValue === ESTOQUE_UNIDADE_OUTRA
      ? custom
        ? `Outra: ${custom}`
        : "Outra unidade"
      : labelUnidadeOpcao(
          ESTOQUE_UNIDADES_PADRAO.find((o) => o.value === selectValue) ||
            ESTOQUE_UNIDADES_PADRAO[0],
        );

  const aplicar = (nextSelect: string, nextCustom = custom) => {
    if (bloqueado && nextSelect !== ESTOQUE_UNIDADE_OUTRA) {
      const candidato = valorPersistirUnidade(nextSelect, nextCustom);
      // Frontend só avisa; API bloqueia troca incompatível.
      void candidato;
    }
    setSelectValue(nextSelect);
    if (nextSelect !== ESTOQUE_UNIDADE_OUTRA) {
      setCustom("");
      onChange(valorPersistirUnidade(nextSelect, ""));
      setOpen(false);
      setBusca("");
      return;
    }
    onChange(valorPersistirUnidade(ESTOQUE_UNIDADE_OUTRA, nextCustom));
  };

  return (
    <div ref={rootRef} className="relative space-y-2">
      <button
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => !disabled && setOpen((v) => !v)}
        className={`${className} flex items-center justify-between gap-2 text-left`}
      >
        <span className="truncate">{labelAtual || "Selecione a unidade"}</span>
        <ChevronsUpDown size={16} className="shrink-0 opacity-60" />
      </button>

      {open && !disabled && (
        <div
          id={listId}
          role="listbox"
          className="absolute z-30 mt-1 w-full rounded-lg border border-gray-200 dark:border-neutral-600 bg-white dark:bg-neutral-800 shadow-lg overflow-hidden"
        >
          <div className="flex items-center gap-2 px-2 py-1.5 border-b border-gray-100 dark:border-neutral-700">
            <Search size={14} className="text-gray-400 shrink-0" />
            <input
              autoFocus
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
              placeholder="Pesquisar unidade…"
              className="w-full bg-transparent text-sm outline-none text-gray-900 dark:text-gray-100"
            />
          </div>
          <ul className="max-h-56 overflow-y-auto py-1">
            {filtradas.map((o) => (
              <li key={o.value}>
                <button
                  type="button"
                  role="option"
                  aria-selected={selectValue === o.value}
                  className={`w-full text-left px-3 py-2 text-sm hover:bg-gray-50 dark:hover:bg-neutral-700 ${
                    selectValue === o.value
                      ? "bg-[var(--cb-primary,#8B3D52)]/10 text-[var(--cb-primary,#8B3D52)]"
                      : "text-gray-800 dark:text-gray-100"
                  }`}
                  onClick={() => aplicar(o.value)}
                >
                  {labelUnidadeOpcao(o)}
                </button>
              </li>
            ))}
            <li>
              <button
                type="button"
                role="option"
                aria-selected={selectValue === ESTOQUE_UNIDADE_OUTRA}
                className={`w-full text-left px-3 py-2 text-sm hover:bg-gray-50 dark:hover:bg-neutral-700 ${
                  selectValue === ESTOQUE_UNIDADE_OUTRA
                    ? "bg-[var(--cb-primary,#8B3D52)]/10 text-[var(--cb-primary,#8B3D52)]"
                    : "text-gray-800 dark:text-gray-100"
                }`}
                onClick={() => {
                  setSelectValue(ESTOQUE_UNIDADE_OUTRA);
                  setOpen(false);
                  setBusca("");
                  onChange(valorPersistirUnidade(ESTOQUE_UNIDADE_OUTRA, custom));
                }}
              >
                Outra unidade
              </button>
            </li>
            {filtradas.length === 0 && (
              <li className="px-3 py-2 text-xs text-gray-500">Nenhuma unidade encontrada.</li>
            )}
          </ul>
        </div>
      )}

      {selectValue === ESTOQUE_UNIDADE_OUTRA && (
        <input
          required={required}
          disabled={disabled}
          value={custom}
          maxLength={30}
          placeholder="Informe a unidade personalizada"
          className={className}
          onChange={(e) => {
            const next = e.target.value;
            setCustom(next);
            onChange(valorPersistirUnidade(ESTOQUE_UNIDADE_OUTRA, next));
          }}
        />
      )}

      {bloqueado && hintBloqueio ? (
        <p className="text-[11px] text-amber-700 dark:text-amber-300">{hintBloqueio}</p>
      ) : (
        <p className="text-[11px] text-gray-500">
          Unidade de controle do estoque (entradas, saídas e procedimentos). A unidade da NF-e
          pode ser outra — use o fator na importação XML.
        </p>
      )}
    </div>
  );
}
