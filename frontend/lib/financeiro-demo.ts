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

export function painelDemonstracao(periodo: PeriodoFinanceiro = "mes_atual", cenario = ""): PainelFinanceiro {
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
  const painel: PainelFinanceiro = {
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
      { id: 1, nome: "Itaú", instituicao: "Itaú", instituicao_codigo: "itau", tipo: "banco", saldo: "16200.00" },
      { id: 2, nome: "Bradesco", instituicao: "Bradesco", instituicao_codigo: "bradesco", tipo: "banco", saldo: "7500.00" },
      { id: 3, nome: "Caixa", instituicao: "Caixa Econômica Federal", instituicao_codigo: "caixa", tipo: "banco", saldo: "4750.00" },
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
      { id: 11, descricao: "Honorários", categoria: "Serviços", subcategoria: "Consultoria", vencimento: "2026-12-17", valor: "980.00", tipo: "receita", vencido: true, dias: -3 },
      { id: 12, descricao: "Aluguel", categoria: "Moradia", subcategoria: "Casa", vencimento: "2026-12-21", valor: "2500.00", tipo: "despesa", vencido: false, dias: 1 },
      { id: 13, descricao: "Fornecedor", categoria: "Materiais", subcategoria: "Escritório", vencimento: "2026-12-22", valor: "1850.00", tipo: "despesa", vencido: false, dias: 2 },
      { fatura_id: 21, descricao: "Nubank · Final 1234", categoria: "Principal · competência 12/2026", vencimento: "2026-12-29", valor: "4280.00", tipo: "fatura", vencido: false, dias: 9 },
    ],
    fluxo: {
      periodo: "30",
      dias: 30,
      inicio: "2026-12-20",
      fim: "2027-01-19",
      saldo_atual: "28450.00",
      recebimentos: "12600.00",
      pagamentos: "8930.00",
      saldo_projetado: "32120.00",
      menor_saldo: "26000.00",
      menor_saldo_data: "2026-12-24",
      pontos: [
        { data: "2026-12-20", saldo: "28450.00", itens: [] },
        { data: "2026-12-24", saldo: "26000.00", itens: [{ tipo: "despesa", descricao: "Fornecedor", valor: "2450.00" }] },
        { data: "2026-12-28", saldo: "30000.00", itens: [{ tipo: "receita", descricao: "Cliente", valor: "4000.00" }] },
        { data: "2026-12-31", saldo: "32120.00", itens: [] },
        { data: "2027-01-19", saldo: "32120.00", itens: [] },
      ],
    },
  };
  if (cenario === "poucas-contas") {
    painel.saldos = painel.saldos.slice(0, 2);
    painel.contas = 2;
    painel.saldo = "23700.00";
  }
  if (cenario === "muitas-contas") {
    painel.saldos = [
      ...painel.saldos,
      { id: 5, nome: "Reserva", instituicao: "Inter", instituicao_codigo: "inter", tipo: "banco", saldo: "3200.00" },
      { id: 6, nome: "Poupança", instituicao: "Caixa Econômica Federal", instituicao_codigo: "caixa", tipo: "banco", saldo: "1800.00" },
      { id: 7, nome: "Operacional", instituicao: "Santander", instituicao_codigo: "santander", tipo: "banco", saldo: "-150.00" },
      { id: 8, nome: "Recebimentos", instituicao: "Nubank", instituicao_codigo: "nubank", tipo: "banco", saldo: "640.00" },
      { id: 9, nome: "Filial", instituicao: "Sicredi", instituicao_codigo: "sicredi", tipo: "banco", saldo: "910.00" },
    ];
    painel.contas = painel.saldos.length;
    painel.saldo = "34850.00";
  }
  if (cenario === "muitos-vencimentos") {
    painel.vencimentos = [
      { id: 31, descricao: "Condomínio", categoria: "Moradia", subcategoria: "Casa", vencimento: "2026-12-16", valor: "740.00", tipo: "despesa", vencido: true, dias: -4 },
      { id: 32, descricao: "Escola", categoria: "Educação", subcategoria: "Mensalidade", vencimento: "2026-12-18", valor: "1250.00", tipo: "despesa", vencido: true, dias: -2 },
      { id: 33, descricao: "Cliente Atlas", categoria: "Serviços", subcategoria: "Contrato", vencimento: "2026-12-20", valor: "3100.00", tipo: "receita", vencido: false, dias: 0 },
      { id: 34, descricao: "Internet", categoria: "Moradia", subcategoria: "Utilidades", vencimento: "2026-12-21", valor: "129.90", tipo: "despesa", vencido: false, dias: 1 },
      { id: 35, descricao: "Energia", categoria: "Moradia", subcategoria: "Utilidades", vencimento: "2026-12-23", valor: "286.40", tipo: "despesa", vencido: false, dias: 3 },
      { fatura_id: 22, descricao: "Itaú · Final 4411", categoria: "Principal · competência 12/2026", vencimento: "2026-12-27", valor: "1980.00", tipo: "fatura", vencido: false, dias: 7 },
      { id: 36, descricao: "Plano de saúde", categoria: "Saúde", subcategoria: "Plano", vencimento: "2026-12-29", valor: "1430.00", tipo: "despesa", vencido: false, dias: 9 },
      { id: 37, descricao: "Fornecedor Lima", categoria: "Materiais", subcategoria: "Estoque", vencimento: "2027-01-03", valor: "870.00", tipo: "despesa", vencido: false, dias: 14 },
    ];
  }
  if (cenario === "fluxo-negativo") {
    painel.fluxo = {
      ...painel.fluxo,
      saldo_atual: "1200.00",
      recebimentos: "400.00",
      pagamentos: "2100.00",
      saldo_projetado: "-500.00",
      menor_saldo: "-900.00",
      menor_saldo_data: "2026-12-28",
      pontos: [
        { data: "2026-12-20", saldo: "1200.00", itens: [] },
        { data: "2026-12-24", saldo: "200.00", itens: [{ id: 41, tipo: "despesa", descricao: "Aluguel fictício", valor: "1000.00" }] },
        { data: "2026-12-28", saldo: "-900.00", itens: [{ id: 42, tipo: "despesa", descricao: "Fornecedor fictício", valor: "1100.00" }] },
        { data: "2027-01-05", saldo: "-500.00", itens: [{ id: 43, tipo: "receita", descricao: "Cliente fictício", valor: "400.00" }] },
        { data: "2027-01-19", saldo: "-500.00", itens: [] },
      ],
    };
    painel.saldo = "1200.00";
  }
  return painel;
}
