"use client";

import { useRef, useState } from "react";
import { FileUp } from "lucide-react";
import {
  ESTOQUE_IMPORT_CATEGORIAS,
  formatXmlFileSizeKb,
} from "./estoque-importar-xml-utils";
import type { EstoqueCategoria } from "./estoque-types";

interface EstoqueImportarXmlFormProps {
  arquivo: File | null;
  categoria: string;
  onCategoriaChange: (value: string) => void;
  onFileChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  categorias?: EstoqueCategoria[];
}

export function EstoqueImportarXmlForm({
  arquivo,
  categoria,
  onCategoriaChange,
  onFileChange,
  categorias,
}: EstoqueImportarXmlFormProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [arrastando, setArrastando] = useState(false);
  const options =
    categorias && categorias.length > 0
      ? categorias.map((c) => ({ value: c.slug, label: c.nome }))
      : ESTOQUE_IMPORT_CATEGORIAS.map((c) => ({ value: c.value, label: c.label }));

  const aplicarArquivo = (file: File | null) => {
    if (!file || !inputRef.current) return;
    const dt = new DataTransfer();
    dt.items.add(file);
    inputRef.current.files = dt.files;
    onFileChange({ target: inputRef.current } as React.ChangeEvent<HTMLInputElement>);
  };

  return (
    <div className="space-y-4">
      <div>
        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
          Arquivo XML da NF-e *
        </label>
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragEnter={(e) => {
            e.preventDefault();
            setArrastando(true);
          }}
          onDragOver={(e) => {
            e.preventDefault();
            setArrastando(true);
          }}
          onDragLeave={() => setArrastando(false)}
          onDrop={(e) => {
            e.preventDefault();
            setArrastando(false);
            const file = e.dataTransfer.files?.[0] || null;
            if (file && file.name.toLowerCase().endsWith(".xml")) aplicarArquivo(file);
          }}
          className={`w-full rounded-xl border-2 border-dashed px-4 py-8 text-center transition-colors ${
            arrastando
              ? "border-[var(--cb-primary,#8B3D52)] bg-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_8%,transparent)]"
              : "border-gray-300 dark:border-neutral-600 hover:border-gray-400 dark:hover:border-neutral-500 bg-gray-50/80 dark:bg-neutral-800/50"
          }`}
        >
          <FileUp
            size={28}
            className="mx-auto mb-2 text-[var(--cb-primary,#8B3D52)]"
          />
          <p className="text-sm font-medium text-gray-800 dark:text-gray-100">
            Arraste o XML aqui ou clique para selecionar
          </p>
          <p className="text-xs text-gray-500 mt-1">Somente arquivos .xml da NF-e</p>
          {arquivo ? (
            <p className="mt-3 text-xs text-gray-600 dark:text-gray-300">
              {arquivo.name} ({formatXmlFileSizeKb(arquivo.size)})
            </p>
          ) : null}
        </button>
        <input
          ref={inputRef}
          type="file"
          accept=".xml"
          onChange={onFileChange}
          className="hidden"
        />
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
          Categoria padrão (fallback da inferência)
        </label>
        <select
          value={categoria}
          onChange={(e) => onCategoriaChange(e.target.value)}
          className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-700 text-gray-900 dark:text-gray-100"
        >
          {options.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
        <p className="mt-1 text-xs text-gray-500">
          Cada item será classificado por NCM/descrição; você pode ajustar no preview.
        </p>
      </div>
    </div>
  );
}
