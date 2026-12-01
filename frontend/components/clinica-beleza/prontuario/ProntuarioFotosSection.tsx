"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Check, Columns2, Eraser, Expand, Filter } from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { PacienteFotoZoomModal } from "@/components/clinica-beleza/consultas/PacienteFotoZoomModal";
import { ConsultaFotosComparacaoModal } from "@/components/clinica-beleza/consultas/fotos-tab/ConsultaFotosComparacaoModal";
import { ClinicaBelezaAPI, type PacienteFotoItem } from "@/lib/clinica-beleza-api";
import { useToast } from "@/components/ui/Toast";
import {
  FOTOS_FILTROS_VAZIOS,
  agruparFotosPorAtendimento,
  atendimentosDasFotos,
  filtrarFotosProntuario,
  procedimentosDasFotos,
  regioesDasFotos,
  type FotosPeriodoFiltro,
  type ProntuarioFotosFiltros,
} from "./prontuario-fotos-utils";

const MIN_COMPARAR = 2;
const MAX_COMPARAR = 3;

const SELECT_CLASS =
  "w-full rounded-xl border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 outline-none dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-100";

interface ProntuarioFotosSectionProps {
  consultaId: number | null;
}

export function ProntuarioFotosSection({ consultaId }: ProntuarioFotosSectionProps) {
  const toast = useToast();
  const [fotos, setFotos] = useState<PacienteFotoItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [filtros, setFiltros] = useState<ProntuarioFotosFiltros>(FOTOS_FILTROS_VAZIOS);
  const [selecionadas, setSelecionadas] = useState<number[]>([]);
  const [comparar, setComparar] = useState(false);
  const [zoomFoto, setZoomFoto] = useState<PacienteFotoItem | null>(null);

  const carregar = useCallback(async () => {
    if (!consultaId) {
      setFotos([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await ClinicaBelezaAPI.consultas.fotos.list(consultaId);
      setFotos(res.fotos || []);
    } catch (e: unknown) {
      setFotos([]);
      toast.error(e instanceof Error ? e.message : "Erro ao carregar fotos.");
    } finally {
      setLoading(false);
    }
  }, [consultaId, toast]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const filtrosAtivos =
    Boolean(filtros.periodo) ||
    Boolean(filtros.consultaId) ||
    Boolean(filtros.procedimento) ||
    Boolean(filtros.regiao);

  const filtradas = useMemo(() => filtrarFotosProntuario(fotos, filtros), [fotos, filtros]);
  const grupos = useMemo(() => agruparFotosPorAtendimento(filtradas), [filtradas]);
  const procedimentos = useMemo(() => procedimentosDasFotos(fotos), [fotos]);
  const regioes = useMemo(() => regioesDasFotos(fotos), [fotos]);
  const atendimentos = useMemo(() => atendimentosDasFotos(fotos), [fotos]);
  // Comparação entre atendimentos diferentes: usa a seleção na ordem escolhida, no histórico completo.
  const fotosComparar = useMemo(() => {
    const byId = new Map(fotos.map((f) => [f.id, f]));
    return selecionadas
      .map((id) => byId.get(id))
      .filter((f): f is PacienteFotoItem => Boolean(f))
      .slice(0, MAX_COMPARAR);
  }, [fotos, selecionadas]);
  const podeComparar = fotosComparar.length >= MIN_COMPARAR && fotosComparar.length <= MAX_COMPARAR;

  const toggleSelecao = (id: number) => {
    setSelecionadas((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= MAX_COMPARAR) {
        toast.error(`Selecione no máximo ${MAX_COMPARAR} fotos.`);
        return prev;
      }
      return [...prev, id];
    });
  };

  if (!consultaId) {
    return (
      <ClinicaBelezaPanel className="p-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Nenhuma foto ainda. As fotos são enviadas somente dentro de uma consulta.
      </ClinicaBelezaPanel>
    );
  }

  return (
    <div className={`space-y-4 ${selecionadas.length > 0 ? "pb-24" : ""}`}>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        Galeria de acompanhamento (somente visualização). Para incluir ou remover fotos, abra o atendimento.
        Selecione fotos de qualquer atendimento para comparar.
      </p>

      <section className="rounded-2xl border border-gray-200/90 bg-white p-4 shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <p className="inline-flex items-center gap-1.5 text-sm font-semibold text-gray-800 dark:text-gray-100">
            <Filter className="h-4 w-4" aria-hidden />
            Filtros
          </p>
          {filtrosAtivos ? (
            <button
              type="button"
              onClick={() => setFiltros(FOTOS_FILTROS_VAZIOS)}
              className="rounded-lg bg-gray-100 px-3 py-1.5 text-xs font-semibold text-gray-800 hover:bg-gray-200 dark:bg-neutral-800 dark:text-gray-100"
            >
              Limpar filtros
            </button>
          ) : null}
        </div>
        <div className={`grid grid-cols-1 gap-3 sm:grid-cols-2 ${regioes.length ? "lg:grid-cols-4" : "lg:grid-cols-3"}`}>
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Período
            <select
              className={`${SELECT_CLASS} mt-1`}
              value={filtros.periodo}
              onChange={(e) =>
                setFiltros((f) => ({ ...f, periodo: e.target.value as FotosPeriodoFiltro }))
              }
            >
              <option value="">Todo o histórico</option>
              <option value="30">Últimos 30 dias</option>
              <option value="90">Últimos 90 dias</option>
              <option value="365">Último ano</option>
            </select>
          </label>
          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
            Atendimento
            <select
              className={`${SELECT_CLASS} mt-1`}
              value={filtros.consultaId}
              onChange={(e) => setFiltros((f) => ({ ...f, consultaId: e.target.value }))}
            >
              <option value="">Todos</option>
              {atendimentos.map((a) => (
                <option key={a.id} value={String(a.id)}>
                  {a.label}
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
          {regioes.length > 0 ? (
            <label className="block text-xs font-medium text-gray-500 dark:text-gray-400">
              Região corporal
              <select
                className={`${SELECT_CLASS} mt-1`}
                value={filtros.regiao}
                onChange={(e) => setFiltros((f) => ({ ...f, regiao: e.target.value }))}
              >
                <option value="">Todas</option>
                {regioes.map((nome) => (
                  <option key={nome} value={nome}>
                    {nome}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
      </section>

      {loading ? (
        <p className="py-12 text-center text-sm text-gray-500 dark:text-gray-400">Carregando fotos…</p>
      ) : filtradas.length === 0 ? (
        <ClinicaBelezaPanel className="p-10 text-center text-sm text-gray-500 dark:text-gray-400">
          {fotos.length === 0
            ? "Nenhuma foto registrada neste acompanhamento."
            : "Nenhuma foto com esses filtros."}
        </ClinicaBelezaPanel>
      ) : (
        <div className="space-y-5">
          {grupos.map((grupo) => (
            <section
              key={grupo.key}
              className="overflow-hidden rounded-2xl border border-gray-200/90 bg-white shadow-sm dark:border-neutral-800 dark:bg-neutral-900"
            >
              <header className="flex flex-wrap items-center justify-between gap-2 border-b border-gray-100 px-4 py-3 dark:border-neutral-800">
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-gray-900 dark:text-gray-50">
                    {grupo.consultaNumero ? `Atendimento #${grupo.consultaNumero}` : "Atendimento"}
                    {grupo.consultaData ? ` · ${grupo.consultaData}` : ""}
                  </p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    {[grupo.professionalName || null, grupo.procedureName || null]
                      .filter(Boolean)
                      .join(" · ") || "Sem profissional/procedimento informado"}
                    {" · "}
                    {grupo.fotos.length} foto{grupo.fotos.length === 1 ? "" : "s"}
                  </p>
                </div>
              </header>
              <div className="grid grid-cols-2 gap-3 p-3 sm:grid-cols-3 md:grid-cols-4">
                {grupo.fotos.map((f) => {
                  const sel = selecionadas.includes(f.id);
                  return (
                    <div
                      key={f.id}
                      className={`group relative overflow-hidden rounded-xl border-2 transition ${
                        sel
                          ? "border-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_85%,#000)] ring-2 ring-[color-mix(in_srgb,var(--cb-primary,#8B3D52)_35%,transparent)]"
                          : "border-gray-200 dark:border-neutral-700"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => setZoomFoto(f)}
                        className="flex aspect-square w-full cursor-zoom-in items-center justify-center bg-neutral-100 dark:bg-neutral-950"
                        title="Ampliar foto"
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={f.url}
                          alt={`Foto ${f.consulta_data || f.id}`}
                          className="max-h-full max-w-full object-contain"
                        />
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleSelecao(f.id)}
                        className={`absolute left-2 top-2 flex h-7 w-7 items-center justify-center rounded-full border-2 shadow transition ${
                          sel
                            ? "border-transparent text-white"
                            : "border-white/90 bg-black/25 text-transparent hover:bg-black/40"
                        }`}
                        style={sel ? { backgroundColor: "var(--cb-primary, #8B3D52)" } : undefined}
                        title={sel ? "Desmarcar" : "Selecionar para comparar"}
                        aria-pressed={sel}
                      >
                        {sel ? <Check size={14} strokeWidth={3} /> : null}
                      </button>
                      <button
                        type="button"
                        onClick={() => setZoomFoto(f)}
                        className="absolute right-2 top-2 rounded-full bg-black/50 p-1.5 text-white opacity-0 transition group-hover:opacity-100"
                        title="Tela cheia"
                      >
                        <Expand size={14} />
                      </button>
                      <div className="absolute inset-x-0 bottom-0 bg-black/65 px-2 py-1 text-[10px] text-white">
                        <p className="truncate">
                          {f.consulta_data || "—"}
                          {f.professional_name ? ` · ${f.professional_name}` : ""}
                        </p>
                        {f.procedure_name ? (
                          <p className="truncate opacity-90">{f.procedure_name}</p>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}

      {zoomFoto ? (
        <PacienteFotoZoomModal
          foto={zoomFoto}
          fotos={filtradas}
          onClose={() => setZoomFoto(null)}
          onChangeFoto={setZoomFoto}
        />
      ) : null}

      {comparar && fotosComparar.length >= MIN_COMPARAR ? (
        <ConsultaFotosComparacaoModal
          fotos={fotosComparar}
          onClose={() => setComparar(false)}
        />
      ) : null}

      {selecionadas.length > 0 ? (
        <div className="fixed inset-x-0 bottom-0 z-40 border-t border-gray-200 bg-white/95 px-4 py-3 shadow-[0_-8px_24px_rgba(0,0,0,0.08)] backdrop-blur dark:border-neutral-800 dark:bg-neutral-950/95">
          <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3">
            <p className="text-sm font-semibold text-gray-800 dark:text-gray-100">
              {selecionadas.length} fotografia{selecionadas.length === 1 ? "" : "s"} selecionada
              {selecionadas.length === 1 ? "" : "s"}
              <span className="ml-2 text-xs font-normal text-gray-500 dark:text-gray-400">
                (2 ou 3 para comparar)
              </span>
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setSelecionadas([])}
                className="inline-flex items-center gap-1 rounded-lg border border-gray-200 px-3 py-2 text-xs font-semibold text-gray-700 hover:bg-gray-50 dark:border-neutral-700 dark:text-gray-200 dark:hover:bg-neutral-800"
              >
                <Eraser size={14} />
                Limpar seleção
              </button>
              <button
                type="button"
                onClick={() => setComparar(true)}
                disabled={!podeComparar}
                className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold text-white disabled:opacity-45 sm:text-sm"
                style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
              >
                <Columns2 size={15} />
                Comparar
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
