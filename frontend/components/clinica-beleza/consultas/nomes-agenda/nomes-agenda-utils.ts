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

function reais(valor: string | number | null | undefined): string {
  const n = Number(valor || 0);
  const sinal = n < 0 ? "-" : "";
  const [inteiro, centavos] = Math.abs(n).toFixed(2).split(".");
  const milhar = inteiro.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${sinal}R$ ${milhar},${centavos}`;
}

export function detalheCobrancaTipo(item: NomeAgendaItem): { regra: string; soma: string | null } {
  const modo = modoCobrancaTipo(item.nome);
  if (modo === "retorno") return { regra: "Conforme a regra de retorno gratuito", soma: null };
  if (modo === "contrato") return { regra: "Conforme o contrato", soma: null };
  if (item.cobra_taxa === false) return { regra: "Sem taxa", soma: null };
  if (item.cobra_taxa === true) {
    return {
      regra: reais(item.valor_taxa),
      soma: item.cobra_taxa_com_procedimento === false
        ? "Não soma com o procedimento"
        : "Soma com o procedimento",
    };
  }
  return { regra: "A definir", soma: null };
}

export function rotuloCobrancaTipo(item: NomeAgendaItem): string {
  const { regra } = detalheCobrancaTipo(item);
  if (item.cobra_taxa === true && item.cobra_taxa_com_procedimento === false) {
    return `${regra} · não soma com procedimento`;
  }
  return regra;
}
