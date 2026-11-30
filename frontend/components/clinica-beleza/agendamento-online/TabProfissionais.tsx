"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronUp, Loader2, Plus, Trash2 } from "lucide-react";
import { useToast } from "@/components/ui/Toast";
import {
  agendamentoOnlineAdminApi,
  mensagemErroAgendamentoOnline,
  type AgendamentoOnlineHorario,
  type AgendamentoOnlineProcedimento,
  type AgendamentoOnlineProfissional,
} from "@/lib/clinica-beleza-api/agendamento-online";
import { DIAS_SEMANA } from "@/lib/agendamento-online-format";
import { PrimaryButton, SectionCard, Switch } from "./ui";

export function TabProfissionais({ primary }: { primary: string }) {
  const toast = useToast();
  const [itens, setItens] = useState<AgendamentoOnlineProfissional[]>([]);
  const [procedimentos, setProcedimentos] = useState<AgendamentoOnlineProcedimento[]>([]);
  const [original, setOriginal] = useState<string>("[]");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [aberto, setAberto] = useState<number | null>(null);
  const [modoEscolha, setModoEscolha] = useState<"categoria" | "procedimento">("categoria");
  const [buscaProc, setBuscaProc] = useState("");

  const carregar = useCallback(async () => {
    setLoading(true);
    try {
      const [data, procs] = await Promise.all([
        agendamentoOnlineAdminApi.listProfissionais(),
        agendamentoOnlineAdminApi.listProcedimentos().catch(() => [] as AgendamentoOnlineProcedimento[]),
      ]);
      setItens(data);
      setProcedimentos(procs.filter((p) => p.liberado));
      setOriginal(JSON.stringify(data));
    } catch (err) {
      toast.error(mensagemErroAgendamentoOnline(err, "Não foi possível carregar os profissionais."));
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const dirty = useMemo(() => JSON.stringify(itens) !== original, [itens, original]);
  const todosProcedureIds = useMemo(
    () => procedimentos.map((p) => p.procedure_id),
    [procedimentos],
  );

  const porCategoria = useMemo(() => {
    const map = new Map<string, AgendamentoOnlineProcedimento[]>();
    for (const proc of procedimentos) {
      const cat = (proc.categoria || "").trim() || "Sem categoria";
      const lista = map.get(cat) || [];
      lista.push(proc);
      map.set(cat, lista);
    }
    return [...map.entries()].sort(([a], [b]) => a.localeCompare(b, "pt-BR"));
  }, [procedimentos]);

  const procedimentosFiltrados = useMemo(() => {
    const q = buscaProc.trim().toLowerCase();
    if (!q) return procedimentos;
    return procedimentos.filter(
      (p) =>
        p.nome.toLowerCase().includes(q) ||
        (p.categoria || "").toLowerCase().includes(q),
    );
  }, [buscaProc, procedimentos]);

  const atualizar = (id: number, patch: Partial<AgendamentoOnlineProfissional>) => {
    setItens((lista) => lista.map((p) => (p.professional_id === id ? { ...p, ...patch } : p)));
  };

  const idsSelecionados = (p: AgendamentoOnlineProfissional): number[] => {
    if (p.procedimentos_ids == null) return todosProcedureIds;
    return p.procedimentos_ids;
  };

  const aplicarSelecao = (professionalId: number, nextIds: number[]) => {
    const unicos = [...new Set(nextIds)];
    if (todosProcedureIds.length > 0 && unicos.length === todosProcedureIds.length) {
      atualizar(professionalId, { procedimentos_ids: null });
      return;
    }
    atualizar(professionalId, { procedimentos_ids: unicos });
  };

  const marcarProcedimento = (professionalId: number, procedureId: number, checked: boolean) => {
    const profissional = itens.find((p) => p.professional_id === professionalId);
    if (!profissional) return;
    const atuais = new Set(idsSelecionados(profissional));
    if (checked) atuais.add(procedureId);
    else atuais.delete(procedureId);
    aplicarSelecao(professionalId, [...atuais]);
  };

  const marcarCategoria = (professionalId: number, procedureIds: number[], checked: boolean) => {
    const profissional = itens.find((p) => p.professional_id === professionalId);
    if (!profissional) return;
    const atuais = new Set(idsSelecionados(profissional));
    for (const id of procedureIds) {
      if (checked) atuais.add(id);
      else atuais.delete(id);
    }
    aplicarSelecao(professionalId, [...atuais]);
  };

  const marcarTodosProcedimentos = (professionalId: number, todos: boolean) => {
    atualizar(professionalId, {
      procedimentos_ids: todos ? null : [],
    });
  };

  const atualizarHorario = (id: number, idx: number, patch: Partial<AgendamentoOnlineHorario>) => {
    setItens((lista) =>
      lista.map((p) =>
        p.professional_id === id
          ? { ...p, horarios: p.horarios.map((h, i) => (i === idx ? { ...h, ...patch } : h)) }
          : p,
      ),
    );
  };

  const adicionarHorario = (id: number) => {
    setItens((lista) =>
      lista.map((p) =>
        p.professional_id === id
          ? {
              ...p,
              usar_horarios_exclusivos: true,
              horarios: [...p.horarios, { dia_semana: 0, hora_inicio: "09:00", hora_fim: "12:00", ativo: true }],
            }
          : p,
      ),
    );
  };

  const removerHorario = (id: number, idx: number) => {
    setItens((lista) =>
      lista.map((p) =>
        p.professional_id === id ? { ...p, horarios: p.horarios.filter((_, i) => i !== idx) } : p,
      ),
    );
  };

  const salvar = async () => {
    for (const p of itens) {
      for (const h of p.horarios) {
        if (h.hora_fim <= h.hora_inicio) {
          toast.error(`${p.nome}: o horário final deve ser depois do inicial.`);
          setAberto(p.professional_id);
          return;
        }
      }
    }
    setSaving(true);
    try {
      const salvo = await agendamentoOnlineAdminApi.saveProfissionais(itens);
      setItens(salvo);
      setOriginal(JSON.stringify(salvo));
      toast.success("Profissionais salvos.");
    } catch (err) {
      toast.error(mensagemErroAgendamentoOnline(err, "Não foi possível salvar."));
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-10 text-sm text-[#8a6e74]">
        <Loader2 className="h-4 w-4 animate-spin" /> Carregando profissionais…
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <SectionCard
        title="Profissionais no agendamento online"
        description="Libere quem aparece na página pública, quem faz Avaliação (sem procedimento) e quais procedimentos cada um realiza. Sem horários exclusivos, vale o horário de trabalho cadastrado."
      >
        {itens.length === 0 ? (
          <p className="text-sm text-[#8a6e74]">Nenhum profissional ativo. Cadastre em Configurações → Cadastrar profissionais.</p>
        ) : (
          <ul className="space-y-3">
            {itens.map((p) => {
              const expandido = aberto === p.professional_id;
              const selecionados = idsSelecionados(p);
              const qtdProcs =
                p.procedimentos_ids == null
                  ? "Todos os procedimentos"
                  : `${selecionados.length} procedimento${selecionados.length === 1 ? "" : "s"}`;
              const resumoAvaliacao = p.permitir_avaliacao ? " · Avaliação" : "";
              return (
                <li key={p.professional_id} className="rounded-2xl border border-[#f0e4e6] dark:border-gray-700">
                  <div className="flex flex-wrap items-center gap-3 px-3 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-gray-900 dark:text-gray-100">{p.nome}</p>
                      <p className="truncate text-xs text-[#8a6e74]">
                        {p.especialidade || "Sem especialidade"} · {qtdProcs}
                        {resumoAvaliacao}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-gray-700 dark:text-gray-300">
                      <span className="flex items-center gap-2">
                        Liberado
                        <Switch
                          label={`Liberar ${p.nome}`}
                          checked={p.liberado}
                          onChange={(v) => atualizar(p.professional_id, { liberado: v })}
                          primary={primary}
                        />
                      </span>
                      <span className="flex items-center gap-2">
                        Avaliação
                        <Switch
                          label={`Liberar avaliação sem procedimento para ${p.nome}`}
                          checked={Boolean(p.permitir_avaliacao)}
                          onChange={(v) => atualizar(p.professional_id, { permitir_avaliacao: v })}
                          primary={primary}
                          disabled={!p.liberado}
                        />
                      </span>
                      <span className="flex items-center gap-2">
                        Bloqueado
                        <Switch
                          label={`Bloquear ${p.nome} temporariamente`}
                          checked={p.bloqueado_temporariamente}
                          onChange={(v) => atualizar(p.professional_id, { bloqueado_temporariamente: v })}
                          primary="#dc2626"
                        />
                      </span>
                      <span className="flex items-center gap-2">
                        Horários exclusivos
                        <Switch
                          label={`Usar horários exclusivos de ${p.nome}`}
                          checked={p.usar_horarios_exclusivos}
                          onChange={(v) => atualizar(p.professional_id, { usar_horarios_exclusivos: v })}
                          primary={primary}
                        />
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setAberto(expandido ? null : p.professional_id)}
                      className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium hover:bg-[#fbf6f4]"
                      style={{ color: primary }}
                      aria-expanded={expandido}
                    >
                      Procedimentos e períodos
                      {expandido ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                    </button>
                  </div>

                  {expandido ? (
                    <div className="space-y-4 border-t border-[#f0e4e6] bg-[#fdfafa] px-3 py-3 dark:border-gray-700 dark:bg-gray-900/40">
                      <div className="space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
                            Procedimentos liberados
                          </p>
                          <div className="flex gap-2 text-xs">
                            <button
                              type="button"
                              onClick={() => marcarTodosProcedimentos(p.professional_id, true)}
                              className="font-semibold hover:underline"
                              style={{ color: primary }}
                            >
                              Marcar todos
                            </button>
                            <button
                              type="button"
                              onClick={() => marcarTodosProcedimentos(p.professional_id, false)}
                              className="font-semibold text-[#8a6e74] hover:underline"
                            >
                              Limpar
                            </button>
                          </div>
                        </div>
                        <p className="text-xs text-[#8a6e74]">
                          Escolha por categoria (marca a categoria inteira) ou procedimento a procedimento. O que
                          estiver desmarcado não aparece para o cliente neste profissional.
                        </p>
                        <div
                          className="inline-flex rounded-xl border border-[#e8d9dc] bg-white p-0.5 text-xs dark:border-gray-600 dark:bg-gray-900"
                          role="group"
                          aria-label="Modo de escolha dos procedimentos"
                        >
                          <button
                            type="button"
                            onClick={() => setModoEscolha("categoria")}
                            className={`rounded-lg px-3 py-1.5 font-semibold transition ${
                              modoEscolha === "categoria" ? "text-white shadow-sm" : "text-[#6b5459]"
                            }`}
                            style={modoEscolha === "categoria" ? { backgroundColor: primary } : undefined}
                          >
                            Por categoria
                          </button>
                          <button
                            type="button"
                            onClick={() => setModoEscolha("procedimento")}
                            className={`rounded-lg px-3 py-1.5 font-semibold transition ${
                              modoEscolha === "procedimento" ? "text-white shadow-sm" : "text-[#6b5459]"
                            }`}
                            style={modoEscolha === "procedimento" ? { backgroundColor: primary } : undefined}
                          >
                            Por procedimento
                          </button>
                        </div>

                        {procedimentos.length === 0 ? (
                          <p className="text-xs text-[#8a6e74]">
                            Nenhum procedimento liberado no online. Vincule na aba Procedimentos.
                          </p>
                        ) : modoEscolha === "categoria" ? (
                          <ul className="space-y-2">
                            {porCategoria.map(([categoria, procs]) => {
                              const idsCat = procs.map((x) => x.procedure_id);
                              const qtdMarcados = idsCat.filter((id) => selecionados.includes(id)).length;
                              const todosMarcados = qtdMarcados === idsCat.length && idsCat.length > 0;
                              const parcial = qtdMarcados > 0 && !todosMarcados;
                              return (
                                <li
                                  key={categoria}
                                  className="rounded-2xl border border-[#f0e4e6] bg-white dark:border-gray-700 dark:bg-gray-900/40"
                                >
                                  <label className="flex cursor-pointer items-center gap-2 border-b border-[#f0e4e6] px-3 py-2 dark:border-gray-700">
                                    <input
                                      type="checkbox"
                                      checked={todosMarcados}
                                      ref={(el) => {
                                        if (el) el.indeterminate = parcial;
                                      }}
                                      onChange={(e) =>
                                        marcarCategoria(p.professional_id, idsCat, e.target.checked)
                                      }
                                    />
                                    <span className="min-w-0 flex-1 text-sm font-semibold text-gray-900 dark:text-gray-100">
                                      {categoria}
                                    </span>
                                    <span className="text-xs text-[#8a6e74]">
                                      {qtdMarcados}/{idsCat.length}
                                    </span>
                                  </label>
                                  <ul className="grid gap-0.5 px-2 py-1.5 sm:grid-cols-2">
                                    {procs.map((proc) => {
                                      const checked = selecionados.includes(proc.procedure_id);
                                      return (
                                        <li key={proc.id}>
                                          <label className="flex cursor-pointer items-start gap-2 rounded-xl px-2 py-1.5 text-sm hover:bg-[#fbf6f4] dark:hover:bg-gray-800">
                                            <input
                                              type="checkbox"
                                              className="mt-0.5"
                                              checked={checked}
                                              onChange={(e) =>
                                                marcarProcedimento(
                                                  p.professional_id,
                                                  proc.procedure_id,
                                                  e.target.checked,
                                                )
                                              }
                                            />
                                            <span className="font-medium text-gray-900 dark:text-gray-100">
                                              {proc.nome}
                                            </span>
                                          </label>
                                        </li>
                                      );
                                    })}
                                  </ul>
                                </li>
                              );
                            })}
                          </ul>
                        ) : (
                          <div className="space-y-2">
                            <input
                              value={buscaProc}
                              onChange={(e) => setBuscaProc(e.target.value)}
                              placeholder="Buscar procedimento ou categoria…"
                              className="w-full rounded-xl border border-[#e8d9dc] bg-white px-3 py-2 text-sm dark:border-gray-600 dark:bg-gray-900"
                            />
                            {procedimentosFiltrados.length === 0 ? (
                              <p className="text-xs text-[#8a6e74]">Nenhum procedimento encontrado.</p>
                            ) : (
                              <ul className="grid max-h-[22rem] gap-1 overflow-y-auto sm:grid-cols-2">
                                {procedimentosFiltrados.map((proc) => {
                                  const checked = selecionados.includes(proc.procedure_id);
                                  return (
                                    <li key={proc.id}>
                                      <label className="flex cursor-pointer items-start gap-2 rounded-xl px-2 py-1.5 text-sm hover:bg-white dark:hover:bg-gray-800">
                                        <input
                                          type="checkbox"
                                          className="mt-0.5"
                                          checked={checked}
                                          onChange={(e) =>
                                            marcarProcedimento(
                                              p.professional_id,
                                              proc.procedure_id,
                                              e.target.checked,
                                            )
                                          }
                                        />
                                        <span className="min-w-0">
                                          <span className="block font-medium text-gray-900 dark:text-gray-100">
                                            {proc.nome}
                                          </span>
                                          {proc.categoria ? (
                                            <span className="block text-xs text-[#8a6e74]">{proc.categoria}</span>
                                          ) : null}
                                        </span>
                                      </label>
                                    </li>
                                  );
                                })}
                              </ul>
                            )}
                          </div>
                        )}
                      </div>

                      <div className="space-y-2 border-t border-[#f0e4e6] pt-3 dark:border-gray-700">
                        <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
                          Períodos exclusivos ({p.horarios.length})
                        </p>
                        {!p.usar_horarios_exclusivos ? (
                          <p className="text-xs text-[#8a6e74]">
                            Os períodos abaixo só valem com “Horários exclusivos” ligado. Hoje vale o horário de trabalho.
                          </p>
                        ) : null}
                        {p.horarios.length === 0 ? (
                          <p className="text-xs text-[#8a6e74]">Nenhum período cadastrado.</p>
                        ) : (
                          <div className="grid gap-2 md:grid-cols-2">
                            {p.horarios.map((h, idx) => (
                              <div
                                key={h.id ?? `n-${idx}`}
                                className="flex flex-wrap items-center gap-2 rounded-xl border border-[#f0e4e6] bg-white px-2.5 py-2 dark:border-gray-700 dark:bg-gray-900/50"
                              >
                                <select
                                  aria-label="Dia da semana"
                                  value={h.dia_semana}
                                  onChange={(e) =>
                                    atualizarHorario(p.professional_id, idx, { dia_semana: Number(e.target.value) })
                                  }
                                  className="min-w-0 flex-1 rounded-xl border border-[#e8d9dc] bg-white px-2 py-1.5 text-sm dark:border-gray-600 dark:bg-gray-900"
                                >
                                  {DIAS_SEMANA.map((d, i) => (
                                    <option key={d} value={i}>
                                      {d}
                                    </option>
                                  ))}
                                </select>
                                <input
                                  type="time"
                                  aria-label="Hora inicial"
                                  value={h.hora_inicio}
                                  onChange={(e) =>
                                    atualizarHorario(p.professional_id, idx, { hora_inicio: e.target.value })
                                  }
                                  className="rounded-xl border border-[#e8d9dc] bg-white px-2 py-1.5 text-sm dark:border-gray-600 dark:bg-gray-900"
                                />
                                <span className="text-xs text-[#8a6e74]">até</span>
                                <input
                                  type="time"
                                  aria-label="Hora final"
                                  value={h.hora_fim}
                                  onChange={(e) =>
                                    atualizarHorario(p.professional_id, idx, { hora_fim: e.target.value })
                                  }
                                  className="rounded-xl border border-[#e8d9dc] bg-white px-2 py-1.5 text-sm dark:border-gray-600 dark:bg-gray-900"
                                />
                                <label className="flex items-center gap-1.5 text-xs text-gray-700 dark:text-gray-300">
                                  <input
                                    type="checkbox"
                                    checked={h.ativo}
                                    onChange={(e) =>
                                      atualizarHorario(p.professional_id, idx, { ativo: e.target.checked })
                                    }
                                  />
                                  Ativo
                                </label>
                                <button
                                  type="button"
                                  onClick={() => removerHorario(p.professional_id, idx)}
                                  className="ml-auto rounded-lg p-1.5 text-red-600 hover:bg-red-50"
                                  aria-label="Remover período"
                                >
                                  <Trash2 className="h-4 w-4" />
                                </button>
                              </div>
                            ))}
                          </div>
                        )}
                        <button
                          type="button"
                          onClick={() => adicionarHorario(p.professional_id)}
                          className="inline-flex items-center gap-1 text-xs font-semibold"
                          style={{ color: primary }}
                        >
                          <Plus className="h-4 w-4" /> Adicionar período
                        </button>
                      </div>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </SectionCard>

      <div className="flex items-center justify-end gap-3">
        {dirty ? <span className="text-xs text-[#8a6e74]">Alterações não salvas</span> : null}
        <PrimaryButton primary={primary} onClick={salvar} disabled={!dirty} loading={saving}>
          Salvar profissionais
        </PrimaryButton>
      </div>
    </div>
  );
}
