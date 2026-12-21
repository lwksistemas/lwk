export const PERIODOS_LANCAMENTO = [
  ["hoje", "Hoje"],
  ["mes_atual", "Mês atual"],
  ["mes_passado", "Mês passado"],
  ["trimestre", "Trimestre"],
  ["semestre", "Semestre"],
  ["anual", "Anual"],
  ["personalizado", "Personalizado"],
] as const;

export function fraseLancamentos(perfil: string): string {
  if (perfil === "empresarial") return "Registre as receitas, despesas e transferências da sua empresa.";
  if (perfil === "pessoal") return "Registre as receitas, despesas e transferências do seu dia a dia.";
  return "Registre as receitas, despesas e transferências da sua família.";
}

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
] as const;

export function formasDoTipo(tipo: string): [string, string][] {
  return FORMAS_LANCAMENTO.filter(([codigo]) => codigo !== "debito_automatico" || tipo === "despesa");
}

export function filtrosAdicionaisAtivos(filtros: {
  tipoData: string;
  tipo: string;
  contaId: string;
  categoriaId: string;
  subcategoriaId: string;
  situacao: string;
}): number {
  return [filtros.tipoData !== "movimento", Boolean(filtros.tipo), Boolean(filtros.contaId), Boolean(filtros.categoriaId), Boolean(filtros.subcategoriaId), Boolean(filtros.situacao)].filter(Boolean).length;
}

export function subcategoriasDa(categorias: { id: number; subcategorias: { id: number; nome: string }[] }[], categoriaId: string) {
  return categorias.find((item) => String(item.id) === categoriaId)?.subcategorias || [];
}
