"use client";

import { useMemo, useState } from "react";
import { ExternalLink, Filter } from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import type { ProntuarioEvolucaoItem } from "@/lib/clinica-beleza-api";
import {
  evolucaoTemConteudoExtra,
  extractEvolucaoDisplayFields,
  formatProntuarioDate,
} from "./prontuario-utils";
import {
  EVOLUCAO_FILTROS_VAZIOS,
  filtrarEvolucoes,
  procedimentosDasEvolucoes,
  profissionaisDasEvolucoes,
  resumoEvolucao,
  type ClinicoPeriodoFiltro,
  type EvolucaoFiltros,
} from "./prontuario-clinico-utils";

const SELECT_CLASS =
  "w-full rounded-xl border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 outline-none dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-100";

interface ProntuarioEvolucaoSectionProps {
  evolucoes: ProntuarioEvolucaoItem[] | null | undefined;
  onAbrirConsulta?: (consultaId: number) => void;
}

function procedimentosEvolucao(evo: ProntuarioEvolucaoItem): string[] {
  if (evo.procedimentos && evo.procedimentos.length > 0) {
    return evo.procedimentos.filter((p) => Boolean((p || "").trim()));
  }
  const unico = (evo.procedimento_realizado || "").trim();
  return unico ? [unico] : [];
}

export function ProntuarioEvolucaoSection({
  evolucoes,
  onAbrirConsulta,
}: ProntuarioEvolucaoSectionProps) {
  const [filtros, setFiltros] = useState<EvolucaoFiltros>(EVOLUCAO_FILTROS_VAZIOS);
  const [abertos, setAbertos] = useState<Record<number, boolean>>({});

  const listaBase = evolucoes || [];
  const profissionais = useMemo(() => profissionaisDasEvolucoes(listaBase), [listaBase]);
  const procedimentos = useMemo(() => procedimentosDasEvolucoes(listaBase), [listaBase]);
  const lista = useMemo(() => filtrarEvolucoes(listaBase, filtros), [listaBase, filtros]);
  const filtrosAtivos =
    Boolean(filtros.periodo) || Boolean(filtros.profissional) || Boolean(filtros.procedimento);

  if (listaBase.length === 0) {
    return (
      <ClinicaBelezaPanel className="p-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Nenhuma evolução registrada para este paciente.
      </ClinicaBelezaPanel>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Linha do tempo clínica (consulta do histórico). Lançamentos novos seguem o fluxo do atendimento.
        </p>
        {filtrosAtivos ? (
          <button
            type="button"
            onClick={() => setFiltros(EVOLUCAO_FILTROS_VAZIOS)}
            className="rounded-full border border-gray-200 px-3 py-1 text-xs font-semibold dark:border-neutral-700"
            style={{ color: "var(--cb-primary, #8B3D52)" }}
          >
            Limpar filtros
          </button>
        ) : null}
      </div>

      <section className="rounded-2xl border border-gray-200/90 bg-white p-4 shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
        <p className="mb-3 inline-flex items-center gap-1.5 text-sm font-semibold text-gray-800 dark:text-gray-100">
          <Filter className="h-4 w-4" aria-hidden />
          Filtros
        </p>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Período
            <select
              className={`${SELECT_CLASS} mt-1`}
              value={filtros.periodo}
              onChange={(e) =>
                setFiltros((f) => ({ ...f, periodo: e.target.value as ClinicoPeriodoFiltro }))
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
            Procedimento
            <select
              className={`${SELECT_CLASS} mt-1`}
              value={filtros.procedimento}
              onChange={(e) => setFiltros((f) => ({ ...f, procedimento: e.target.value }))}
            >
              <option value="">Todos</option>
              {procedimentos.map((nome) => (
                <option key={nome} value={nome}>
                  {nome}
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>

      <p className="text-sm font-medium text-gray-700 dark:text-gray-200">
        {lista.length} registro{lista.length === 1 ? "" : "s"} encontrado
        {lista.length === 1 ? "" : "s"}
        {filtrosAtivos ? " com os filtros atuais" : ""}
      </p>

      {lista.length === 0 ? (
        <ClinicaBelezaPanel className="p-10 text-center text-sm text-gray-500 dark:text-gray-400">
          Nenhuma evolução com esses filtros.
        </ClinicaBelezaPanel>
      ) : (
        <ol className="relative space-y-4 border-l-2 border-gray-200 pl-4 dark:border-neutral-700 sm:pl-5">
          {lista.map((evo) => {
            const aberto = Boolean(abertos[evo.id]);
            const procs = procedimentosEvolucao(evo);
            const resumo = resumoEvolucao(evo.descricao || procs.join(", ") || "");
            const campos = extractEvolucaoDisplayFields(evo);
            const temExtra = evolucaoTemConteudoExtra(evo, resumo);
            const numero = evo.consulta_numero || (evo.consulta_id ? String(evo.consulta_id) : "");
            return (
              <li key={evo.id} className="relative">
                <span
                  className="absolute -left-[1.40rem] top-4 h-3 w-3 rounded-full border-2 border-white dark:border-neutral-900 sm:-left-[1.55rem]"
                  style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
                  aria-hidden
                />
                <article className="rounded-2xl border border-gray-200/90 bg-white p-4 shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-gray-900 dark:text-gray-50">
                        {evo.created_at ? formatProntuarioDate(evo.created_at) : "—"}
                      </p>
                      <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
                        {evo.professional_name || "Profissional não informado"}
                        {procs.length > 0 ? ` · ${procs.join(", ")}` : ""}
                        {numero ? ` · Atendimento #${numero}` : ""}
                      </p>
                    </div>
                    {evo.consulta_id && onAbrirConsulta ? (
                      <button
                        type="button"
                        onClick={() => onAbrirConsulta(evo.consulta_id!)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-1.5 text-xs font-semibold text-gray-700 hover:bg-gray-50 dark:border-neutral-700 dark:text-gray-200 dark:hover:bg-neutral-800"
                      >
                        <ExternalLink size={14} />
                        Ver atendimento
                      </button>
                    ) : null}
                  </div>

                  {!aberto && resumo ? (
                    <p className="mt-3 text-sm leading-relaxed text-gray-700 dark:text-gray-300">
                      {resumo}
                    </p>
                  ) : null}

                  {aberto ? (
                    <div className="mt-3 space-y-3">
                      {campos.map(({ label, value }) => (
                        <div key={label}>
                          <p className="mb-0.5 text-xs font-medium text-gray-500 dark:text-gray-400">
                            {label}
                          </p>
                          <p className="text-sm whitespace-pre-wrap text-gray-700 dark:text-gray-300">
                            {value}
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : null}

                  {temExtra ? (
                    <button
                      type="button"
                      onClick={() => setAbertos((m) => ({ ...m, [evo.id]: !aberto }))}
                      className="mt-2 text-xs font-semibold"
                      style={{ color: "var(--cb-primary, #8B3D52)" }}
                    >
                      {aberto ? "Recolher" : "Visualizar completo"}
                    </button>
                  ) : null}
                </article>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
