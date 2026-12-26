export const PERIODOS_LANCAMENTO = [
  ["hoje", "Hoje"],
  ["mes_atual", "Mês atual"],
  ["mes_passado", "Mês passado"],
  ["trimestre", "Trimestre"],
  ["semestre", "Semestre"],
  ["anual", "Anual"],
  ["todos", "Todos os períodos"],
  ["personalizado", "Personalizado"],
] as const;

export const PERIODOS_OBRIGACAO = [
  ["mes_atual", "Mês atual"],
  ["proximo_mes", "Próximo mês"],
  ["mes_anterior", "Mês anterior"],
  ["proximos_7", "Próximos 7 dias"],
  ["proximos_15", "Próximos 15 dias"],
  ["proximos_30", "Próximos 30 dias"],
  ["proximos_60", "Próximos 60 dias"],
  ["proximos_90", "Próximos 90 dias"],
  ["trimestre", "Trimestre atual"],
  ["semestre", "Semestre atual"],
  ["ano_atual", "Ano atual"],
  ["todos", "Todos os vencimentos"],
  ["personalizado", "Personalizado"],
  ["mes", "Mês selecionado"],
] as const;

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];

export function mesReferencia(periodo: string, inicio: string, hoje: string): { ano: number; mes: number } {
  if ((periodo === "mes" || periodo === "personalizado") && inicio) {
    const [ano, mes] = inicio.split("-").map(Number);
    if (ano && mes) return { ano, mes };
  }
  const [ano, mes] = hoje.split("-").map(Number);
  if (periodo === "proximo_mes") {
    return mes === 12 ? { ano: ano + 1, mes: 1 } : { ano, mes: mes + 1 };
  }
  if (periodo === "mes_anterior" || periodo === "mes_passado") {
    return mes === 1 ? { ano: ano - 1, mes: 12 } : { ano, mes: mes - 1 };
  }
  return { ano, mes };
}

export function rotuloMesAno(ano: number, mes: number): string {
  const nome = MESES[mes - 1] || "";
  return `${nome.charAt(0).toUpperCase()}${nome.slice(1)} ${ano}`;
}

export function rotuloNavegacaoPeriodo(periodo: string, ano: number, mes: number): string {
  if (periodo === "todos") return "Todos os vencimentos";
  if (periodo === "proximos_7") return "Próximos 7 dias";
  if (periodo === "proximos_15") return "Próximos 15 dias";
  if (periodo === "proximos_30") return "Próximos 30 dias";
  if (periodo === "proximos_60") return "Próximos 60 dias";
  if (periodo === "proximos_90") return "Próximos 90 dias";
  if (periodo === "trimestre") return "Trimestre atual";
  if (periodo === "semestre") return "Semestre atual";
  if (periodo === "ano_atual" || periodo === "anual") return `Ano ${ano}`;
  if (periodo === "personalizado") return "Personalizado";
  return rotuloMesAno(ano, mes);
}

export function mesDoCalendario(referencia: string, agora = new Date()): { ano: number; mes: number } {
  const texto = (referencia || "").trim();
  const ano = Number(texto.slice(0, 4));
  const mes = Number(texto.slice(5, 7));
  if (Number.isInteger(ano) && ano >= 1 && Number.isInteger(mes) && mes >= 1 && mes <= 12) {
    return { ano, mes };
  }
  return { ano: agora.getFullYear(), mes: agora.getMonth() + 1 };
}

export function limitesDoMes(ano: number, mes: number): { inicio: string; fim: string } {
  const ultimo = new Date(Date.UTC(ano, mes, 0)).getUTCDate();
  const mm = String(mes).padStart(2, "0");
  return { inicio: `${ano}-${mm}-01`, fim: `${ano}-${mm}-${String(ultimo).padStart(2, "0")}` };
}

export function deslocarMes(ano: number, mes: number, passo: number): { ano: number; mes: number } {
  const data = new Date(Date.UTC(ano, mes - 1 + passo, 1));
  return { ano: data.getUTCFullYear(), mes: data.getUTCMonth() + 1 };
}

export function fraseLancamentos(perfil: string): string {
  if (perfil === "empresarial") return "Consulte as receitas, despesas e transferências da sua empresa em uma única tela.";
  if (perfil === "pessoal") return "Consulte as receitas, despesas e transferências do seu dia a dia em uma única tela.";
  return "Consulte as receitas, despesas e transferências da sua família em uma única tela.";
}

export const PERIODOS_TRANSFERENCIA = [
  ["mes_atual", "Mês atual"],
  ["mes_passado", "Mês anterior"],
  ["trimestre", "Trimestre"],
  ["semestre", "Semestre"],
  ["anual", "Ano atual"],
  ["personalizado", "Período personalizado"],
] as const;

export function mascaraReais(entrada: string): string {
  const digitos = entrada.replace(/\D/g, "").slice(0, 12);
  if (!digitos) return "";
  return (Number(digitos) / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

export function reaisParaApi(texto: string): string {
  const limpo = texto.replace(/[^\d,.-]/g, "");
  if (!limpo) return "";
  if (limpo.includes(",")) return limpo.replace(/\./g, "").replace(",", ".");
  return limpo;
}

export function alteraSaldo(realizado: boolean, dataEfetiva: string, dataReferencia: string): boolean {
  if (!realizado || !dataEfetiva) return false;
  if (!dataReferencia) return true;
  return dataEfetiva >= dataReferencia;
}

export function mensagemSaldo(tipo: string, realizado: boolean, altera: boolean, negativo: boolean): string {
  if (!realizado) {
    return tipo === "transferencia"
      ? "A transferência programada não altera os saldos até a confirmação da realização."
      : "Este lançamento não altera o saldo enquanto estiver previsto.";
  }
  if (!altera) return "A data é anterior à referência do saldo inicial. O histórico guarda o lançamento e o saldo da conta não muda.";
  if (negativo) return "A conta de origem ficaria negativa. A gravação precisa da confirmação explícita.";
  if (tipo === "receita") return "Este recebimento altera o saldo da conta.";
  if (tipo === "despesa") return "Este pagamento altera o saldo da conta.";
  return "Esta transferência altera o saldo das duas contas.";
}

export function saldoDepois(atual: number, tipo: string, valor: number, altera: boolean, destino = false): number {
  if (!altera) return atual;
  if (destino || tipo === "receita") return atual + valor;
  return atual - valor;
}

export const FORMAS_LANCAMENTO = [
  ["a_definir", "A definir"],
  ["pix", "Pix"],
  ["dinheiro", "Dinheiro"],
  ["debito", "Cartão de débito"],
  ["boleto", "Boleto bancário"],
  ["transferencia", "Transferência bancária"],
  ["deposito", "Depósito bancário"],
  ["debito_automatico", "Débito automático"],
  ["cheque", "Cheque"],
  ["outro", "Outro"],
  ["cartao_credito", "Cartão de crédito"],
] as const;

export function formasDoTipo(tipo: string): [string, string][] {
  return FORMAS_LANCAMENTO.filter(([codigo]) => {
    if (codigo === "debito_automatico" && tipo !== "despesa") return false;
    if (codigo === "cartao_credito" && tipo !== "despesa") return false;
    return true;
  });
}

export function filtrosAdicionaisAtivos(filtros: {
  tipoData: string;
  tipo: string;
  contaId: string;
  categoriaId: string;
  subcategoriaId: string;
  situacao: string;
  exibirCancelados?: boolean;
  origem?: string;
  responsavel?: string;
  contaOrigemId?: string;
  contaDestinoId?: string;
}): number {
  return [
    filtros.tipoData !== "movimento",
    Boolean(filtros.tipo),
    Boolean(filtros.contaId),
    Boolean(filtros.categoriaId),
    Boolean(filtros.subcategoriaId),
    Boolean(filtros.situacao),
    Boolean(filtros.exibirCancelados),
    Boolean(filtros.origem && filtros.origem !== "todos"),
    Boolean(filtros.responsavel),
    Boolean(filtros.contaOrigemId),
    Boolean(filtros.contaDestinoId),
  ].filter(Boolean).length;
}

export function classeSituacao(situacao: string): string {
  const nome = situacao.toLocaleLowerCase("pt-BR");
  if (nome === "cancelado" || nome === "cancelada") return "bg-slate-200 text-slate-600";
  if (nome === "parcial") return "bg-amber-100 text-amber-900";
  if (nome === "vencido" || nome === "vencida") return "bg-rose-100 text-rose-800";
  if (nome === "estornado" || nome === "estornada" || nome === "estorno") return "bg-amber-100 text-amber-900";
  if (["recebido", "pago", "transferido", "realizada", "realizado"].includes(nome)) return "bg-emerald-100 text-emerald-800";
  return "bg-blue-100 text-blue-800";
}

export function classeValor(status: string, tipo: string): string {
  if (status === "cancelado") return "text-slate-400 line-through";
  if (tipo === "receita") return "text-emerald-700";
  if (tipo === "despesa") return "text-rose-700";
  return "text-blue-700";
}

export function rotuloSituacao(item: { status: string; tipo: string; data?: string; data_vencimento?: string; valor?: string; valor_pago?: string }, hoje: string): string {
  if (item.status === "cancelado") return "Cancelado";
  if (item.status === "realizado") {
    if (item.tipo === "transferencia") return "Transferido";
    return item.tipo === "receita" ? "Recebido" : "Pago";
  }
  const previsto = Number(item.valor || 0);
  const pago = Number(item.valor_pago || 0);
  if (pago > 0 && pago < previsto) return "Parcial";
  const vencimento = (item.data_vencimento || item.data || "").slice(0, 10);
  if (vencimento && vencimento < hoje) return "Vencido";
  return item.tipo === "transferencia" ? "Programada" : "Previsto";
}

export function subcategoriasDa(categorias: { id: number; subcategorias: { id: number; nome: string }[] }[], categoriaId: string) {
  return categorias.find((item) => String(item.id) === categoriaId)?.subcategorias || [];
}
