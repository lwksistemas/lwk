export function classeSaldo(valor: string | number | null | undefined): string {
  const numero = Number(valor || 0);
  if (numero > 0) return "text-emerald-700";
  if (numero < 0) return "text-rose-700";
  return "text-slate-500";
}
