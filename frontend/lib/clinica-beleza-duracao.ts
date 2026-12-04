/**
 * Duração de agendamento: tempo do profissional (ou local legado) vs soma dos procedimentos.
 */

export function tempoConsultaBaseMinutos(
  professional?: { tempo_consulta_minutos?: number | null } | null,
  local?: { tempo_consulta_minutos?: number | null } | null,
): number {
  const profTempo = professional?.tempo_consulta_minutos;
  if (profTempo != null && profTempo > 0) return profTempo;
  const localTempo = local?.tempo_consulta_minutos;
  if (localTempo != null && localTempo > 0) return localTempo;
  return 30;
}

/** Soma o tempo dos procedimentos desta visita. Sem marcação, considera os que ainda estão disponíveis. */
export function duracaoProcedimentosSelecionados(
  itens: Array<{ id: number; quantidade?: number; tempo_estimado?: number | null }> | undefined,
  selecionados: number[],
): number {
  const lista = itens || [];
  const escolhidos = selecionados.length
    ? lista.filter((item) => selecionados.includes(item.id))
    : lista;
  return escolhidos.reduce((acc, item) => {
    const minutos = Number(item.tempo_estimado) || 0;
    const quantidade = Math.max(1, Math.floor(Number(item.quantidade) || 1));
    return acc + minutos * quantidade;
  }, 0);
}

export function calcularDuracaoAgendamento(
  duracaoProcedimentos: number,
  professional?: { tempo_consulta_minutos?: number | null } | null,
  local?: { tempo_consulta_minutos?: number | null } | null,
): number {
  const base = tempoConsultaBaseMinutos(professional, local);
  if (duracaoProcedimentos > 0) {
    return Math.max(duracaoProcedimentos, base);
  }
  return base;
}
