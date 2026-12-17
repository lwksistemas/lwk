/** Código visível do cliente. Seis dígitos no mínimo, sem teto. */

export function formatCodigoCliente(id?: number | null): string {
  if (id == null || !Number.isFinite(id) || id <= 0) return "";
  return `Cliente ${String(Math.trunc(id)).padStart(6, "0")}`;
}
