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

/** Lê 150,00, 1.500,00 ou o 150.00 que vem da API. */
export function numeroDaTaxa(valor: string | number | null | undefined): number | null {
  if (valor === null || valor === undefined) return null;
  if (typeof valor === "number") return Number.isFinite(valor) ? valor : null;
  const texto = valor.trim();
  if (!texto) return null;
  const normalizado = texto.includes(",")
    ? texto.replace(/\./g, "").replace(",", ".")
    : /^\d{1,3}(\.\d{3})+$/.test(texto)
      ? texto.replace(/\./g, "")
      : texto;
  const numero = Number(normalizado);
  return Number.isFinite(numero) ? numero : null;
}

/** Campo do formulário, sem o R$. 150.00 da API vira 150,00. */
export function taxaParaCampo(valor: string | number | null | undefined): string {
  const numero = numeroDaTaxa(valor);
  if (numero === null) return "";
  const sinal = numero < 0 ? "-" : "";
  const [inteiro, centavos] = Math.abs(numero).toFixed(2).split(".");
  const milhar = inteiro.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${sinal}${milhar},${centavos}`;
}

function reais(valor: string | number | null | undefined): string {
  const campo = taxaParaCampo(valor ?? 0);
  if (!campo) return "R$ 0,00";
  if (campo.startsWith("-")) return `-R$ ${campo.slice(1)}`;
  return `R$ ${campo}`;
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
