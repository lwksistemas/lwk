import type { FinanceiroPayment } from "@/components/clinica-beleza/financeiro-page/types";
import type { PacienteFinanceiroContrato } from "@/lib/clinica-beleza-api/client-entities";
import { statusPagamentoReceita } from "@/components/clinica-beleza/financeiro-page/payment-status";

export function rotuloOrigemLancamento(p: FinanceiroPayment): string {
  if (p.origem === "procedimento_anterior") return "Antes do sistema";
  if (p.origem === "venda_balcao") return "Venda balcão";
  return "Atendimento";
}

export function podeBaixarLancamento(p: FinanceiroPayment): boolean {
  const status = statusPagamentoReceita(p);
  if (status === "PAID" || status === "CANCELLED") return false;
  return Number(p.saldo_devedor) > 0.009;
}

export function formaCobrancaContrato(forma: string): string {
  if (forma === "POR_CONSULTA") return "Por consulta";
  if (forma === "TOTAL") return "Valor total";
  return "A definir";
}

export function contratoTemSaldo(c: PacienteFinanceiroContrato): boolean {
  return Number(c.saldo) > 0.009;
}

export function formatarMoedaBr(valor: string | number | null | undefined): string {
  const numero = typeof valor === "number" ? valor : Number(valor);
  if (!Number.isFinite(numero)) return "R$ 0,00";
  return numero.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

export function formatarDataCurta(iso: string | null | undefined): string {
  if (!iso) return "—";
  const dia = String(iso).slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dia)) return "—";
  const [ano, mes, d] = dia.split("-");
  return `${d}/${mes}/${ano}`;
}
