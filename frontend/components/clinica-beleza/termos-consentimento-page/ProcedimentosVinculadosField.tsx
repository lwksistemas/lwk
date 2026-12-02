"use client";

import { useMemo, useState } from "react";
import { FORM_INPUT_CLASS, FORM_LABEL_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";
import type { ProcedimentoOpcaoTermo } from "./useTermoConsentimentoForm";

type Props = {
  procedimentos: ProcedimentoOpcaoTermo[];
  selecionados: number[];
  onChange: (ids: number[]) => void;
  accentColor: string;
};

export function ProcedimentosVinculadosField({
  procedimentos,
  selecionados,
  onChange,
  accentColor,
}: Props) {
  const [busca, setBusca] = useState("");
  const [categoria, setCategoria] = useState("");

  const categorias = useMemo(() => {
    const setNomes = new Set<string>();
    for (const p of procedimentos) {
      const nome = (p.categoria_nome || p.categoria || "").trim();
      if (nome) setNomes.add(nome);
    }
    return [...setNomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
  }, [procedimentos]);

  const filtrados = useMemo(() => {
    const q = busca.trim().toLowerCase();
    return procedimentos.filter((p) => {
      const cat = (p.categoria_nome || p.categoria || "").trim();
      if (categoria && cat !== categoria) return false;
      if (q && !p.nome.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [procedimentos, busca, categoria]);

  const set = new Set(selecionados);

  const toggle = (id: number) => {
    if (set.has(id)) onChange(selecionados.filter((x) => x !== id));
    else onChange([...selecionados, id]);
  };

  const selecionarCategoria = () => {
    if (!categoria) return;
    const idsCat = filtrados.map((p) => p.id);
    onChange([...new Set([...selecionados, ...idsCat])]);
  };

  const remover = (id: number) => onChange(selecionados.filter((x) => x !== id));

  const selecionadosDetalhe = procedimentos.filter((p) => set.has(p.id));

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <label className={FORM_LABEL_CLASS}>
          Procedimentos vinculados ({selecionados.length})
        </label>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        <input
          value={busca}
          onChange={(e) => setBusca(e.target.value)}
          className={`${FORM_INPUT_CLASS} sm:col-span-2`}
          placeholder="Pesquisar por nome…"
        />
        <select
          value={categoria}
          onChange={(e) => setCategoria(e.target.value)}
          className={FORM_INPUT_CLASS}
        >
          <option value="">Todas as categorias</option>
          {categorias.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </div>
      {categoria ? (
        <button
          type="button"
          onClick={selecionarCategoria}
          className="text-xs font-semibold"
          style={{ color: accentColor }}
        >
          Selecionar todos desta categoria (filtrados)
        </button>
      ) : null}
      <div className="max-h-56 overflow-y-auto rounded-lg border border-gray-200 dark:border-neutral-700 divide-y divide-gray-100 dark:divide-neutral-800">
        {filtrados.length === 0 ? (
          <p className="text-xs text-gray-500 p-3">Nenhum procedimento disponível.</p>
        ) : (
          filtrados.map((p) => (
            <label
              key={p.id}
              className="flex items-start gap-2 px-3 py-2 text-sm cursor-pointer hover:bg-gray-50 dark:hover:bg-neutral-800/60"
            >
              <input
                type="checkbox"
                checked={set.has(p.id)}
                onChange={() => toggle(p.id)}
                className="mt-1"
              />
              <span className="min-w-0">
                <span className="block text-gray-900 dark:text-gray-100">{p.nome}</span>
                {(p.categoria_nome || p.categoria) ? (
                  <span className="text-[11px] text-gray-500">{p.categoria_nome || p.categoria}</span>
                ) : null}
              </span>
            </label>
          ))
        )}
      </div>
      {selecionadosDetalhe.length > 0 ? (
        <ul className="flex flex-wrap gap-1.5">
          {selecionadosDetalhe.map((p) => (
            <li
              key={p.id}
              className="inline-flex items-center gap-1 rounded-full bg-gray-100 dark:bg-neutral-800 px-2.5 py-1 text-[11px] text-gray-800 dark:text-gray-200"
            >
              {p.nome}
              <button
                type="button"
                onClick={() => remover(p.id)}
                className="text-gray-500 hover:text-red-600"
                aria-label={`Remover ${p.nome}`}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
