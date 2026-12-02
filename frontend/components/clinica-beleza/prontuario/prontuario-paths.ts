/** Rotas da ficha de prontuário — Clínica da Beleza. */

export function buildProntuarioPacientePath(slug: string, patientId: number): string {
  return `/loja/${slug}/clinica-beleza/pacientes/${patientId}/prontuario`;
}

/** Agenda filtrada pelo cliente (rota real: /loja/{slug}/agenda). */
export function buildAgendaPacientePath(slug: string, patientId: number): string {
  return `/loja/${slug}/agenda?paciente=${patientId}`;
}

export function buildProntuarioFinanceiroPath(slug: string, patientId: number): string {
  return `${buildProntuarioPacientePath(slug, patientId)}?tab=financeiro`;
}

/** Link da ficha a partir do id do paciente no evento da agenda; null se não der para abrir. */
export function buildProntuarioAgendamentoPath(
  slug: string | undefined | null,
  patientId: unknown,
): string | null {
  const id = Number(patientId);
  if (!slug || !Number.isFinite(id) || id <= 0) return null;
  return buildProntuarioPacientePath(slug, id);
}

export function isProntuarioPacientePath(pathname: string, slug: string): boolean {
  return new RegExp(`^/loja/${slug}/clinica-beleza/pacientes/\\d+/prontuario$`).test(
    pathname.replace(/\/$/, ""),
  );
}
