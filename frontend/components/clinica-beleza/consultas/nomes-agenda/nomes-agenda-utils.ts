import { formatApiErrorBody } from "@/lib/api-errors";
import type { NomeAgendaItem } from "@/lib/clinica-beleza-api";

export function extractNomesAgendaError(err: unknown, fallback: string): string {
  return formatApiErrorBody(err) || fallback;
}

export type ModoCobrancaTipo = "taxa" | "retorno" | "contrato";

function semAcento(nome: string): string {
  return (nome || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toUpperCase();
}

export function modoCobrancaTipo(nome: string): ModoCobrancaTipo {
  const chave = semAcento(nome);
  if (chave === "RETORNO") return "retorno";
  if (chave === "PACOTE" || chave === "PROTOCOLO") return "contrato";
  return "taxa";
}

export function rotuloCobrancaTipo(item: NomeAgendaItem): string {
  const modo = modoCobrancaTipo(item.nome);
  if (modo === "retorno") return "Conforme a regra de retorno gratuito";
  if (modo === "contrato") return "Conforme o contrato";
  if (item.cobra_taxa === false) return "Sem taxa";
  if (item.cobra_taxa === true) {
    const valor = Number(item.valor_taxa || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
    if (item.cobra_taxa_com_procedimento === false) return `${valor} · não soma com procedimento`;
    return valor;
  }
  return "A definir";
}
