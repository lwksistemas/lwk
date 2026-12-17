/** Código visível do cliente. Seis dígitos no mínimo, sem teto. */

export function formatCodigoNumerico(id?: number | null): string {
  if (id == null || !Number.isFinite(id) || id <= 0) return "";
  return String(Math.trunc(id)).padStart(6, "0");
}

export function formatCodigoCliente(id?: number | null): string {
  const numero = formatCodigoNumerico(id);
  return numero ? `Cliente ${numero}` : "";
}
