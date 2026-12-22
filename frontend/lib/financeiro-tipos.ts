export type PeriodoFinanceiro =
  | "mes_atual"
  | "mes_anterior"
  | "trimestre"
  | "semestre"
  | "ano_atual"
  | "ano_anterior"
  | "personalizado";

export const PERIODOS: { id: PeriodoFinanceiro; rotulo: string }[] = [
  { id: "mes_atual", rotulo: "Mês atual" },
  { id: "mes_anterior", rotulo: "Mês anterior" },
  { id: "trimestre", rotulo: "Trimestre" },
  { id: "semestre", rotulo: "Semestre" },
  { id: "ano_atual", rotulo: "Ano atual" },
  { id: "ano_anterior", rotulo: "Ano anterior" },
  { id: "personalizado", rotulo: "Personalizado" },
];

export interface PontoEvolucao {
  mes: string;
  receitas: string;
  despesas: string;
  resultado: string;
}

export interface FatiaDespesa {
  categoria: string;
  categoria_id?: number | null;
  valor: string;
  percentual: string;
}

export interface SaldoConta {
  id: number;
  nome: string;
  instituicao: string;
  instituicao_codigo?: string;
  tipo: string;
  saldo: string;
  responsavel?: string;
  compartilhada?: boolean;
}

export interface Vencimento {
  id?: number;
  fatura_id?: number;
  descricao: string;
  categoria: string;
  categoria_id?: number | null;
  subcategoria?: string;
  subcategoria_id?: number | null;
  vencimento: string;
  valor: string;
  tipo: string;
  vencido: boolean;
  dias?: number;
  situacao?: string;
  instituicao?: string;
  cartao?: string;
  competencia?: string;
}

export interface ItemFluxo {
  id?: number | null;
  fatura_id?: number | null;
  tipo: string;
  descricao: string;
  valor: string;
}

export type PeriodoFluxo = "7" | "15" | "30" | "60" | "90" | "180" | "personalizado";

export interface PainelFinanceiro {
  periodo: string;
  inicio: string;
  fim: string;
  referencia: string;
  demonstracao: boolean;
  receitas: string;
  receitas_variacao: string | null;
  despesas: string;
  despesas_variacao: string | null;
  saldo: string;
  contas: number;
  resultado: string;
  margem: string | null;
  saldos: SaldoConta[];
  evolucao: PontoEvolucao[];
  composicao: FatiaDespesa[];
  aberto: { pagar: string; receber: string; cartao: string; vencido: string; faturas_vencidas?: string; base?: string };
  vencimentos: Vencimento[];
  vencimentos_horizonte?: string;
  visao?: { modo?: string; rotulo?: string };
  fluxo: {
    periodo?: string;
    dias?: number;
    inicio?: string;
    fim?: string;
    saldo_atual: string;
    recebimentos: string;
    pagamentos: string;
    faturas_vencidas?: string;
    saldo_projetado: string;
    menor_saldo?: string | null;
    menor_saldo_data?: string | null;
    pontos: { data: string; saldo: string; itens?: ItemFluxo[] }[];
  };
}

export function dinheiro(valor: string | number | null | undefined): string {
  const n = Number(valor || 0);
  return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(Number.isFinite(n) ? n : 0);
}

export function variacaoTexto(valor: string | null): string {
  if (valor == null || valor === "") return "Sem dados do período anterior";
  const n = Number(valor);
  const sinal = n > 0 ? "+" : "";
  return `${sinal}${n.toFixed(1).replace(".", ",")}% vs. período anterior`;
}

export function rotuloVencimento(dias: number | undefined, vencido: boolean, vencimento: string, referencia: string): string {
  const delta = typeof dias === "number" ? dias : Math.round((Date.parse(`${vencimento}T00:00:00`) - Date.parse(`${referencia}T00:00:00`)) / 86400000);
  if (delta < 0) {
    const atraso = Math.abs(delta);
    return atraso === 1 ? "Vencido há 1 dia" : `Vencido há ${atraso} dias`;
  }
  if (delta === 0) return "Vence hoje";
  if (delta === 1) return "Vence amanhã";
  return `Em ${delta} dias`;
}

export function dataBr(iso: string): string {
  const [ano, mes, dia] = (iso || "").slice(0, 10).split("-");
  if (!dia) return iso;
  return `${dia}/${mes}/${ano}`;
}

export function dataCurta(iso: string): string {
  const [ano, mes, dia] = (iso || "").slice(0, 10).split("-");
  if (!dia) return iso;
  return `${dia}/${mes}`;
}

export function mesCurto(iso: string): string {
  const nomes = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];
  const mes = Number((iso || "").slice(5, 7));
  return nomes[mes - 1] || iso;
}

export function saudacao(agora = new Date()): string {
  const hora = agora.getHours();
  if (hora < 12) return "Bom dia!";
  if (hora < 18) return "Boa tarde!";
  return "Boa noite!";
}

export function painelVazio(referencia: string): PainelFinanceiro {
  const meses = ["07", "08", "09", "10", "11", "12"];
  const ano = referencia.slice(0, 4) || "2026";
  return {
    periodo: "mes_atual",
    inicio: referencia,
    fim: referencia,
    referencia,
    demonstracao: false,
    receitas: "0.00",
    receitas_variacao: null,
    despesas: "0.00",
    despesas_variacao: null,
    saldo: "0.00",
    contas: 0,
    resultado: "0.00",
    margem: null,
    saldos: [],
    evolucao: meses.map((mes) => ({ mes: `${ano}-${mes}`, receitas: "0.00", despesas: "0.00", resultado: "0.00" })),
    composicao: [],
    aberto: { pagar: "0.00", receber: "0.00", cartao: "0.00", vencido: "0.00" },
    vencimentos: [],
    fluxo: {
      periodo: "30",
      dias: 30,
      saldo_atual: "0.00",
      recebimentos: "0.00",
      pagamentos: "0.00",
      saldo_projetado: "0.00",
      menor_saldo: "0.00",
      menor_saldo_data: referencia,
      pontos: [],
    },
  };
}
