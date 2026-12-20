import type { PainelFinanceiro, PeriodoFinanceiro } from "@/lib/financeiro-tipos";

/** Números da referência visual. Só aparecem no preview de desenvolvimento, com a faixa de demonstração. */
const MESES = [
  { mes: "2026-07", receitas: 42000, despesas: 21000 },
  { mes: "2026-08", receitas: 38000, despesas: 28000 },
  { mes: "2026-09", receitas: 51000, despesas: 24000 },
  { mes: "2026-10", receitas: 76000, despesas: 32000 },
  { mes: "2026-11", receitas: 40711.11, despesas: 16555.34 },
  { mes: "2026-12", receitas: 45800, despesas: 17350 },
];

function num(valor: number): string {
  return valor.toFixed(2);
}

function variacao(atual: number, anterior: number): string | null {
  if (!anterior) return null;
  return (((atual - anterior) / Math.abs(anterior)) * 100).toFixed(1);
}

function faixa(periodo: PeriodoFinanceiro): { atual: typeof MESES; anterior: typeof MESES; rotulo: string } {
  if (periodo === "mes_anterior") return { atual: MESES.slice(4, 5), anterior: MESES.slice(3, 4), rotulo: "mes_anterior" };
  if (periodo === "trimestre") return { atual: MESES.slice(3), anterior: MESES.slice(0, 3), rotulo: "trimestre" };
  if (periodo === "semestre" || periodo === "ano_atual" || periodo === "personalizado") {
    return { atual: MESES, anterior: [], rotulo: periodo };
  }
  if (periodo === "ano_anterior") return { atual: [], anterior: [], rotulo: "ano_anterior" };
  return { atual: MESES.slice(5), anterior: MESES.slice(4, 5), rotulo: "mes_atual" };
}

export function painelDemonstracao(periodo: PeriodoFinanceiro = "mes_atual"): PainelFinanceiro {
  const { atual, anterior } = faixa(periodo);
  const receitas = atual.reduce((s, m) => s + m.receitas, 0);
  const despesas = atual.reduce((s, m) => s + m.despesas, 0);
  const receitasAnt = anterior.reduce((s, m) => s + m.receitas, 0);
  const despesasAnt = anterior.reduce((s, m) => s + m.despesas, 0);
  const resultado = receitas - despesas;
  const fatias = [
    ["Aluguel", 0.288],
    ["Fornecedores", 0.245],
    ["Pessoal", 0.202],
    ["Serviços", 0.14],
    ["Outros", 0.125],
  ] as const;
  return {
    periodo,
    inicio: "2026-12-01",
    fim: "2026-12-20",
    referencia: "2026-12-20",
    demonstracao: true,
    receitas: num(receitas),
    receitas_variacao: variacao(receitas, receitasAnt),
    despesas: num(despesas),
    despesas_variacao: variacao(despesas, despesasAnt),
    saldo: "28450.00",
    contas: 4,
    resultado: num(resultado),
    margem: receitas ? ((resultado / receitas) * 100).toFixed(1) : null,
    saldos: [
      { id: 1, nome: "Itaú", instituicao: "Conta corrente", tipo: "banco", saldo: "16200.00" },
      { id: 2, nome: "Bradesco", instituicao: "Conta corrente", tipo: "banco", saldo: "7500.00" },
      { id: 3, nome: "Caixa", instituicao: "Conta corrente", tipo: "banco", saldo: "4750.00" },
      { id: 4, nome: "Caixa (Dinheiro)", instituicao: "", tipo: "caixa", saldo: "0.00" },
    ],
    evolucao: MESES.map((m) => ({
      mes: m.mes,
      receitas: num(m.receitas),
      despesas: num(m.despesas),
      resultado: num(m.receitas - m.despesas),
    })),
    composicao: despesas
      ? fatias.map(([categoria, parte]) => ({
          categoria,
          valor: num(despesas * parte),
          percentual: (parte * 100).toFixed(1),
        }))
      : [],
    aberto: { pagar: "8930.00", receber: "12600.00", cartao: "4280.00", vencido: "2500.00" },
    vencimentos: [
      { descricao: "Aluguel", categoria: "Contas fixas", vencimento: "2026-12-21", valor: "2500.00", tipo: "despesa", vencido: false },
      { descricao: "Fornecedor", categoria: "Materiais", vencimento: "2026-12-22", valor: "1850.00", tipo: "despesa", vencido: false },
      { descricao: "Energia elétrica", categoria: "Utilidades", vencimento: "2026-12-23", valor: "480.00", tipo: "despesa", vencido: false },
      { descricao: "Internet", categoria: "Serviços", vencimento: "2026-12-25", valor: "199.00", tipo: "despesa", vencido: false },
    ],
    fluxo: {
      saldo_atual: "28450.00",
      recebimentos: "12600.00",
      pagamentos: "8930.00",
      saldo_projetado: "32120.00",
      pontos: [
        { data: "2026-12-16", saldo: "25000.00" },
        { data: "2026-12-20", saldo: "28450.00" },
        { data: "2026-12-24", saldo: "26000.00" },
        { data: "2026-12-28", saldo: "30000.00" },
        { data: "2026-12-31", saldo: "32120.00" },
      ],
    },
  };
}
