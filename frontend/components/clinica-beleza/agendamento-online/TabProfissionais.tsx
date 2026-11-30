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

  const atualizar = (id: number, patch: Partial<AgendamentoOnlineProfissional>) => {
    setItens((lista) => lista.map((p) => (p.professional_id === id ? { ...p, ...patch } : p)));
  };

  const idsSelecionados = (p: AgendamentoOnlineProfissional): number[] => {
    if (p.procedimentos_ids == null) return todosProcedureIds;
    return p.procedimentos_ids;
  };

  const marcarProcedimento = (professionalId: number, procedureId: number, checked: boolean) => {
    setItens((lista) =>
      lista.map((p) => {
        if (p.professional_id !== professionalId) return p;
        const atuais = new Set(idsSelecionados(p));
        if (checked) atuais.add(procedureId);
        else atuais.delete(procedureId);
        const next = [...atuais];
        if (todosProcedureIds.length > 0 && next.length === todosProcedureIds.length) {
          return { ...p, procedimentos_ids: null };
        }
        return { ...p, procedimentos_ids: next };
      }),
    );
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
        description="Libere quem aparece na página pública e escolha quais procedimentos cada um realiza. Sem horários exclusivos, vale o horário de trabalho cadastrado."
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
              return (
                <li key={p.professional_id} className="rounded-2xl border border-[#f0e4e6] dark:border-gray-700">
                  <div className="flex flex-wrap items-center gap-3 px-3 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-gray-900 dark:text-gray-100">{p.nome}</p>
                      <p className="truncate text-xs text-[#8a6e74]">
                        {p.especialidade || "Sem especialidade"} · {qtdProcs}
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
                      <div className="space-y-2">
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
                          Desmarque o que este profissional não realiza. Ex.: se não faz depilação, o nome não aparece
                          quando o cliente escolher esse procedimento.
                        </p>
                        {procedimentos.length === 0 ? (
                          <p className="text-xs text-[#8a6e74]">
                            Nenhum procedimento liberado no online. Vincule na aba Procedimentos.
                          </p>
                        ) : (
                          <ul className="grid gap-1 sm:grid-cols-2">
                            {procedimentos.map((proc) => {
                              const checked = selecionados.includes(proc.procedure_id);
                              return (
                                <li key={proc.id}>
                                  <label className="flex cursor-pointer items-start gap-2 rounded-xl px-2 py-1.5 text-sm hover:bg-white dark:hover:bg-gray-800">
                                    <input
                                      type="checkbox"
                                      className="mt-0.5"
                                      checked={checked}
                                      onChange={(e) =>
                                        marcarProcedimento(p.professional_id, proc.procedure_id, e.target.checked)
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
                        ) : null}
                        {p.horarios.map((h, idx) => (
                          <div key={h.id ?? `n-${idx}`} className="flex flex-wrap items-center gap-2">
                            <select
                              aria-label="Dia da semana"
                              value={h.dia_semana}
                              onChange={(e) =>
                                atualizarHorario(p.professional_id, idx, { dia_semana: Number(e.target.value) })
                              }
                              className="rounded-xl border border-[#e8d9dc] bg-white px-2 py-1.5 text-sm dark:border-gray-600 dark:bg-gray-900"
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
                              className="rounded-lg p-1.5 text-red-600 hover:bg-red-50"
                              aria-label="Remover período"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        ))}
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
