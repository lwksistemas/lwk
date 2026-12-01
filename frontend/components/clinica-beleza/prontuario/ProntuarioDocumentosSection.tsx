"use client";

import { useMemo, useState } from "react";
import { Filter } from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import type { ProntuarioDocItem } from "@/lib/clinica-beleza-api";
import { ProntuarioDocumentoCard } from "./ProntuarioDocumentoCard";
import { documentoCardKey } from "./prontuario-utils";
import {
  DOCS_FILTROS_VAZIOS,
  filtrarDocumentosProntuario,
  profissionaisDosDocumentos,
  tiposDosDocumentos,
  type DocsPeriodoFiltro,
  type ProntuarioDocsFiltros,
} from "./prontuario-documentos-utils";

const SELECT_CLASS =
  "w-full rounded-xl border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 outline-none dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-100";

interface ProntuarioDocumentosSectionProps {
  docs: ProntuarioDocItem[];
  emptyMessage?: string;
}

export function ProntuarioDocumentosSection({
  docs,
  emptyMessage = "Nenhum registro encontrado nesta seção.",
}: ProntuarioDocumentosSectionProps) {
  const [filtros, setFiltros] = useState<ProntuarioDocsFiltros>(DOCS_FILTROS_VAZIOS);

  const profissionais = useMemo(() => profissionaisDosDocumentos(docs), [docs]);
  const tipos = useMemo(() => tiposDosDocumentos(docs), [docs]);
  const lista = useMemo(() => filtrarDocumentosProntuario(docs, filtros), [docs, filtros]);
  const filtrosAtivos =
    Boolean(filtros.periodo) || Boolean(filtros.profissional) || Boolean(filtros.tipo);

  if (docs.length === 0) {
    return (
      <ClinicaBelezaPanel className="p-12 text-center text-sm text-gray-500 dark:text-gray-400">
        {emptyMessage}
      </ClinicaBelezaPanel>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-medium text-gray-500 dark:text-gray-400">
          {filtrosAtivos
            ? `Exibindo ${lista.length} de ${docs.length} documento(s)`
            : `${docs.length} documento(s) no histórico`}
        </p>
        {filtrosAtivos ? (
          <button
            type="button"
            onClick={() => setFiltros(DOCS_FILTROS_VAZIOS)}
            className="rounded-full border border-gray-200 px-3 py-1 text-xs font-semibold dark:border-neutral-700"
            style={{ color: "var(--cb-primary, #8B3D52)" }}
          >
            Limpar filtros
          </button>
        ) : null}
      </div>

      <section className="rounded-2xl border border-gray-200/90 bg-white p-4 shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <p className="inline-flex items-center gap-1.5 text-sm font-semibold text-gray-800 dark:text-gray-100">
            <Filter className="h-4 w-4" aria-hidden />
            Filtros
          </p>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Período
            <select
              className={`${SELECT_CLASS} mt-1`}
              value={filtros.periodo}
              onChange={(e) =>
                setFiltros((f) => ({ ...f, periodo: e.target.value as DocsPeriodoFiltro }))
              }
            >
              <option value="">Todo o histórico</option>
              <option value="30">Últimos 30 dias</option>
              <option value="90">Últimos 90 dias</option>
              <option value="365">Último ano</option>
            </select>
          </label>
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Profissional
            <select
              className={`${SELECT_CLASS} mt-1`}
              value={filtros.profissional}
              onChange={(e) => setFiltros((f) => ({ ...f, profissional: e.target.value }))}
            >
              <option value="">Todos</option>
              {profissionais.map((nome) => (
                <option key={nome} value={nome}>
                  {nome}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Tipo de documento
            <select
              className={`${SELECT_CLASS} mt-1`}
              value={filtros.tipo}
              onChange={(e) => setFiltros((f) => ({ ...f, tipo: e.target.value }))}
            >
              <option value="">Todos</option>
              {tipos.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>

      {lista.length === 0 ? (
        <ClinicaBelezaPanel className="p-10 text-center text-sm text-gray-500 dark:text-gray-400">
          Nenhum documento com esses filtros.
        </ClinicaBelezaPanel>
      ) : (
        <div className="space-y-3">
          {lista.map((doc) => (
            <ProntuarioDocumentoCard key={documentoCardKey(doc)} doc={doc} />
          ))}
        </div>
      )}
    </div>
  );
}
