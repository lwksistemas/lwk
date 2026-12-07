"use client";

import { useMemo, useState } from "react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import type { ProntuarioDocItem } from "@/lib/clinica-beleza-api";
import { ProntuarioDocumentoCard } from "./ProntuarioDocumentoCard";
import {
  PRONTUARIO_FILTRO_SELECT_CLASS,
  ProntuarioFiltrosPainel,
  contarFiltrosAtivos,
} from "./ProntuarioFiltrosPainel";
import { documentoCardKey } from "./prontuario-utils";
import {
  DOCS_FILTROS_VAZIOS,
  filtrarDocumentosProntuario,
  profissionaisDosDocumentos,
  tiposDosDocumentos,
  type DocsPeriodoFiltro,
  type ProntuarioDocsFiltros,
} from "./prontuario-documentos-utils";

interface ProntuarioDocumentosSectionProps {
  docs: ProntuarioDocItem[];
  emptyMessage?: string;
  semFiltros?: boolean;
  ocultarAtendimento?: boolean;
}

export function ProntuarioDocumentosSection({
  docs,
  emptyMessage = "Nenhum registro encontrado nesta seção.",
  semFiltros = false,
  ocultarAtendimento = false,
}: ProntuarioDocumentosSectionProps) {
  const [filtros, setFiltros] = useState<ProntuarioDocsFiltros>(DOCS_FILTROS_VAZIOS);

  const profissionais = useMemo(() => profissionaisDosDocumentos(docs), [docs]);
  const tipos = useMemo(() => tiposDosDocumentos(docs), [docs]);
  const lista = useMemo(() => filtrarDocumentosProntuario(docs, filtros), [docs, filtros]);
  const qtdFiltrosAtivos = contarFiltrosAtivos(filtros);
  const filtrosAtivos = qtdFiltrosAtivos > 0;

  if (docs.length === 0) {
    return (
      <ClinicaBelezaPanel className={`${semFiltros ? "p-6" : "p-12"} text-center text-sm text-gray-500 dark:text-gray-400`}>
        {emptyMessage}
      </ClinicaBelezaPanel>
    );
  }

  if (semFiltros) {
    return (
      <div className="space-y-3">
        {docs.map((doc) => (
          <ProntuarioDocumentoCard
            key={documentoCardKey(doc)}
            doc={doc}
            ocultarAtendimento={ocultarAtendimento}
          />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <ProntuarioFiltrosPainel
        ativos={qtdFiltrosAtivos}
        onLimpar={() => setFiltros(DOCS_FILTROS_VAZIOS)}
        resumo={
          <span className="font-medium">
            {filtrosAtivos
              ? `Exibindo ${lista.length} de ${docs.length} documento(s)`
              : `${docs.length} documento(s) no histórico`}
          </span>
        }
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Período
            <select
              className={`${PRONTUARIO_FILTRO_SELECT_CLASS} mt-1`}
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
              className={`${PRONTUARIO_FILTRO_SELECT_CLASS} mt-1`}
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
              className={`${PRONTUARIO_FILTRO_SELECT_CLASS} mt-1`}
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
      </ProntuarioFiltrosPainel>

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
