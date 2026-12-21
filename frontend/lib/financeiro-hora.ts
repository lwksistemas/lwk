/** Horários do financeiro ficam em UTC e aparecem no fuso da loja. */
export const FUSO_PADRAO_FINANCEIRO = "America/Sao_Paulo";

export function hojeNoFuso(fuso = FUSO_PADRAO_FINANCEIRO, agora = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: fuso, year: "numeric", month: "2-digit", day: "2-digit" }).format(agora);
}

export function formatarDataHoraFinanceira(valor?: string, fuso = FUSO_PADRAO_FINANCEIRO): string {
  if (!valor) return "—";
  const data = new Date(valor);
  if (Number.isNaN(data.getTime())) return "—";
  return new Intl.DateTimeFormat("pt-BR", {
    timeZone: fuso,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(data);
}
