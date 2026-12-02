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
  const [somenteSelecionados, setSomenteSelecionados] = useState(false);

  const categorias = useMemo(() => {
    const setNomes = new Set<string>();
    for (const p of procedimentos) {
      const nome = (p.categoria_nome || p.categoria || "").trim();
      if (nome) setNomes.add(nome);
    }
    return [...setNomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
  }, [procedimentos]);

  const set = useMemo(() => new Set(selecionados), [selecionados]);

  const filtrados = useMemo(() => {
    const q = busca.trim().toLowerCase();
    return procedimentos.filter((p) => {
      if (somenteSelecionados && !set.has(p.id)) return false;
      const cat = (p.categoria_nome || p.categoria || "").trim();
      if (categoria && cat !== categoria) return false;
      if (q && !p.nome.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [procedimentos, busca, categoria, somenteSelecionados, set]);

  const toggle = (id: number) => {
    if (set.has(id)) onChange(selecionados.filter((x) => x !== id));
    else onChange([...selecionados, id]);
  };

  const selecionarCategoria = () => {
    if (!categoria) return;
    const idsCat = filtrados.map((p) => p.id);
    onChange([...new Set([...selecionados, ...idsCat])]);
  };

  const selecionarFiltrados = () => {
    onChange([...new Set([...selecionados, ...filtrados.map((p) => p.id)])]);
  };

  const remover = (id: number) => onChange(selecionados.filter((x) => x !== id));
  const limparSelecao = () => onChange([]);

  const selecionadosDetalhe = useMemo(
    () =>
      procedimentos
        .filter((p) => set.has(p.id))
        .sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR")),
    [procedimentos, set],
  );

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <label className={FORM_LABEL_CLASS}>
            Procedimentos vinculados ({selecionados.length})
          </label>
          <p className="text-xs text-gray-500 mt-0.5">
            Um procedimento pode ter no máximo um termo. Os já vinculados a outro modelo não aparecem aqui.
          </p>
        </div>
        <label className="inline-flex items-center gap-2 text-xs text-gray-700 dark:text-gray-300">
          <input
            type="checkbox"
            checked={somenteSelecionados}
            onChange={(e) => setSomenteSelecionados(e.target.checked)}
          />
          Exibir somente selecionados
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

      <div className="flex flex-wrap gap-3 text-xs font-semibold">
        {categoria ? (
          <button type="button" onClick={selecionarCategoria} style={{ color: accentColor }}>
            Selecionar todos da categoria (resultados)
          </button>
        ) : null}
        {filtrados.length > 0 ? (
          <button type="button" onClick={selecionarFiltrados} style={{ color: accentColor }}>
            Selecionar todos os resultados
          </button>
        ) : null}
        {selecionados.length > 0 ? (
          <button type="button" onClick={limparSelecao} className="text-gray-500 hover:text-red-600">
            Limpar seleção
          </button>
        ) : null}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-3">
        <div className="lg:col-span-3 max-h-72 overflow-y-auto rounded-lg border border-gray-200 dark:border-neutral-700 divide-y divide-gray-100 dark:divide-neutral-800">
          {filtrados.length === 0 ? (
            <p className="text-xs text-gray-500 p-3">Nenhum procedimento neste filtro.</p>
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

        <div className="lg:col-span-2 rounded-lg border border-gray-200 dark:border-neutral-700 bg-gray-50/80 dark:bg-neutral-900/40 flex flex-col min-h-[12rem] max-h-72">
          <div className="px-3 py-2 border-b border-gray-200 dark:border-neutral-700 text-xs font-semibold text-gray-700 dark:text-gray-200">
            Selecionados ({selecionadosDetalhe.length})
          </div>
          <ul className="flex-1 overflow-y-auto divide-y divide-gray-100 dark:divide-neutral-800">
            {selecionadosDetalhe.length === 0 ? (
              <li className="p-3 text-xs text-gray-500">Nenhum procedimento vinculado ainda.</li>
            ) : (
              selecionadosDetalhe.map((p) => (
                <li key={p.id} className="flex items-start justify-between gap-2 px-3 py-2 text-sm">
                  <span className="min-w-0 text-gray-900 dark:text-gray-100">{p.nome}</span>
                  <button
                    type="button"
                    onClick={() => remover(p.id)}
                    className="shrink-0 text-gray-400 hover:text-red-600 text-xs"
                    aria-label={`Remover ${p.nome}`}
                  >
                    Remover
                  </button>
                </li>
              ))
            )}
          </ul>
        </div>
      </div>
    </div>
  );
}
