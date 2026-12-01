/** Nome curto para PWA/títulos a partir do nome legal da loja (ex.: "HARMONIS - CLINICA…" → "Harmonis"). */
export function nomeCurtoLoja(nome: string | null | undefined, fallback = "Clínica"): string {
  const bruto = (nome || "").trim();
  if (!bruto) return fallback;
  const parte = bruto.split(/\s+[-–—]\s+/)[0].trim() || bruto;
  const curto = parte.length > 28 ? `${parte.slice(0, 25).trim()}…` : parte;
  return curto
    .toLocaleLowerCase("pt-BR")
    .replace(/(^|[\s/])(\S)/g, (_, sep: string, ch: string) => `${sep}${ch.toLocaleUpperCase("pt-BR")}`);
}
