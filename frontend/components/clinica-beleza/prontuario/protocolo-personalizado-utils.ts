export type DescontoTipo = "fixo" | "percentual";

export function aplicarDescontoProtocolo(
  bruto: number,
  tipo: DescontoTipo,
  valor: number,
): { desconto: number; liquido: number } {
  const total = Math.round(bruto * 100) / 100;
  const informado = Math.round((Number.isFinite(valor) ? valor : 0) * 100) / 100;
  let desconto = 0;
  if (tipo === "percentual") {
    const pct = Math.min(100, Math.max(0, informado));
    desconto = Math.round(total * pct) / 100;
  } else {
    desconto = Math.min(total, Math.max(0, informado));
  }
  desconto = Math.round(desconto * 100) / 100;
  return { desconto, liquido: Math.round((total - desconto) * 100) / 100 };
}

export type LinhaProtocoloComQuantidade = {
  preco: number;
  quantidade: number;
  desconto_tipo?: string;
  desconto_valor?: number;
};

/** Conta do pacote: Σ (unitário × quantidade), com desconto no total ou por linha. */
export function montarContaPacoteComQuantidades(
  linhas: LinhaProtocoloComQuantidade[],
  escopo: "total" | "individual",
  descontoTipo: DescontoTipo,
  descontoValor: number,
): { bruto: number; desconto: number; liquido: number } {
  const preparadas = linhas.map((linha) => {
    const qty = Math.max(1, Math.floor(Number(linha.quantidade) || 1));
    const unit = Math.round((Number(linha.preco) || 0) * 100) / 100;
    return {
      bruto: Math.round(unit * qty * 100) / 100,
      desconto_tipo: linha.desconto_tipo,
      desconto_valor: linha.desconto_valor,
    };
  });

  if (escopo === "individual") {
    let bruto = 0;
    let desconto = 0;
    let liquido = 0;
    for (const linha of preparadas) {
      const tipo = linha.desconto_tipo === "fixo" ? "fixo" : "percentual";
      const temDesconto =
        (linha.desconto_tipo === "percentual" || linha.desconto_tipo === "fixo") &&
        Number(linha.desconto_valor) > 0;
      const aplicado = temDesconto
        ? aplicarDescontoProtocolo(linha.bruto, tipo, Number(linha.desconto_valor) || 0)
        : { desconto: 0, liquido: linha.bruto };
      bruto += linha.bruto;
      desconto += aplicado.desconto;
      liquido += aplicado.liquido;
    }
    return {
      bruto: Math.round(bruto * 100) / 100,
      desconto: Math.round(desconto * 100) / 100,
      liquido: Math.round(liquido * 100) / 100,
    };
  }

  const bruto = Math.round(preparadas.reduce((acc, l) => acc + l.bruto, 0) * 100) / 100;
  if (!descontoTipo || !descontoValor) {
    return { bruto, desconto: 0, liquido: bruto };
  }
  return (() => {
    const { desconto, liquido } = aplicarDescontoProtocolo(bruto, descontoTipo, descontoValor);
    return { bruto, desconto, liquido };
  })();
}

export type ResumoFinanceiroProtocoloForm = {
  valorPorSessao: number;
  quantidadeSessoes: number;
  valorTotalSemDesconto: number;
  desconto: number;
  valorFinal: number;
  valorPorSessaoComDesconto: number;
};

/**
 * Quadro financeiro: totais do pacote (já com quantidades).
 * Valor/sessão e Final/sessão = média (pacote ÷ sessões).
 */
export function montarResumoFinanceiroProtocoloForm(
  conta: { bruto: number; desconto: number; liquido: number },
  sessoesRaw: string | number,
): ResumoFinanceiroProtocoloForm {
  const sessoes = Math.max(1, Math.floor(Number(sessoesRaw) || 1));
  const bruto = Math.round((Number(conta.bruto) || 0) * 100) / 100;
  const desconto = Math.round((Number(conta.desconto) || 0) * 100) / 100;
  const liquido = Math.round((Number(conta.liquido) || 0) * 100) / 100;
  return {
    valorPorSessao: Math.round((bruto / sessoes) * 100) / 100,
    quantidadeSessoes: sessoes,
    valorTotalSemDesconto: bruto,
    desconto,
    valorFinal: liquido,
    valorPorSessaoComDesconto: Math.round((liquido / sessoes) * 100) / 100,
  };
}

export type CelulaDistribuicao = { sessao: number; quantidade: number };

export function somaDistribuicao(distribuicao: CelulaDistribuicao[]): number {
  return distribuicao.reduce((acc, cell) => acc + Math.max(0, Math.floor(Number(cell.quantidade) || 0)), 0);
}

/** Parte o líquido na proporção dos brutos. O resto de centavos fica na última linha. */
export function ratearValor(total: number, pesos: number[]): number[] {
  const liquido = Math.round((Number(total) || 0) * 100) / 100;
  if (pesos.length === 0) return [];
  const soma = pesos.reduce((acc, peso) => acc + (Number(peso) || 0), 0);
  if (soma <= 0) {
    const base = Math.floor((liquido / pesos.length) * 100) / 100;
    const partes = pesos.map(() => base);
    partes[partes.length - 1] = Math.round((liquido - base * (pesos.length - 1)) * 100) / 100;
    return partes;
  }
  const partes: number[] = [];
  let acumulado = 0;
  pesos.forEach((peso, indice) => {
    if (indice === pesos.length - 1) {
      partes.push(Math.round((liquido - acumulado) * 100) / 100);
      return;
    }
    const parte = Math.floor(((liquido * (Number(peso) || 0)) / soma) * 100) / 100;
    partes.push(parte);
    acumulado += parte;
  });
  return partes;
}

export function distribuicaoTodasSessoes(sessoes: number): CelulaDistribuicao[] {
  const n = Math.max(1, Math.floor(Number(sessoes) || 1));
  return Array.from({ length: n }, (_, i) => ({ sessao: i + 1, quantidade: 1 }));
}

export function podarDistribuicao(
  distribuicao: CelulaDistribuicao[],
  sessoes: number,
): CelulaDistribuicao[] {
  const n = Math.max(1, Math.floor(Number(sessoes) || 1));
  return distribuicao
    .filter((cell) => cell.sessao >= 1 && cell.sessao <= n && cell.quantidade > 0)
    .map((cell) => ({ sessao: cell.sessao, quantidade: Math.floor(cell.quantidade) }));
}

/** Líquido de cada sessão pela grade. O desconto geral segue o bruto da sessão; o individual fica na linha. */
export function valoresDasSessoes(
  itens: Array<LinhaProtocoloComQuantidade & { distribuicao: CelulaDistribuicao[] }>,
  sessoes: number,
  escopo: "total" | "individual",
  descontoTipo: DescontoTipo,
  descontoValor: number,
  liquidoTotal: number,
): number[] {
  const n = Math.max(1, Math.floor(Number(sessoes) || 1));
  const brutos = Array.from({ length: n }, () => 0);
  for (const item of itens) {
    const unit = Math.round((Number(item.preco) || 0) * 100) / 100;
    for (const cell of item.distribuicao) {
      const sessao = Math.floor(Number(cell.sessao) || 0);
      const qty = Math.max(0, Math.floor(Number(cell.quantidade) || 0));
      if (sessao < 1 || sessao > n || qty < 1) continue;
      brutos[sessao - 1] = Math.round((brutos[sessao - 1] + unit * qty) * 100) / 100;
    }
  }
  if (escopo === "individual") {
    const liquidos = Array.from({ length: n }, () => 0);
    for (const item of itens) {
      const unit = Math.round((Number(item.preco) || 0) * 100) / 100;
      const qty = Math.max(1, Math.floor(Number(item.quantidade) || 1));
      const brutoLinha = Math.round(unit * qty * 100) / 100;
      const tipo = item.desconto_tipo === "fixo" ? "fixo" : "percentual";
      const temDesconto =
        (item.desconto_tipo === "percentual" || item.desconto_tipo === "fixo") &&
        Number(item.desconto_valor) > 0;
      const liquidoLinha = temDesconto
        ? aplicarDescontoProtocolo(brutoLinha, tipo, Number(item.desconto_valor) || 0).liquido
        : brutoLinha;
      const cells = item.distribuicao.filter((cell) => {
        const sessao = Math.floor(Number(cell.sessao) || 0);
        const quantidade = Math.max(0, Math.floor(Number(cell.quantidade) || 0));
        return sessao >= 1 && sessao <= n && quantidade > 0;
      });
      const partes = ratearValor(
        liquidoLinha,
        cells.map((cell) => unit * Math.floor(Number(cell.quantidade) || 0)),
      );
      cells.forEach((cell, indice) => {
        const sessao = Math.floor(Number(cell.sessao) || 0) - 1;
        liquidos[sessao] = Math.round((liquidos[sessao] + (partes[indice] || 0)) * 100) / 100;
      });
    }
    return liquidos;
  }
  return ratearLiquidoPorSessao(liquidoTotal, brutos);
}

export function ratearLiquidoPorSessao(
  valorTotal: number,
  brutosPorSessao: number[],
): number[] {
  const liquido = Math.round((Number(valorTotal) || 0) * 100) / 100;
  const brutos = brutosPorSessao.map((b) => Math.round((Number(b) || 0) * 100) / 100);
  const soma = brutos.reduce((a, b) => a + b, 0);
  if (soma <= 0) return brutos.map(() => 0);
  const positivos = brutos.map((b, i) => (b > 0 ? i : -1)).filter((i) => i >= 0);
  const ultimo = positivos[positivos.length - 1];
  const partes = brutos.map(() => 0);
  let acumulado = 0;
  for (let i = 0; i < brutos.length; i += 1) {
    if (brutos[i] <= 0) continue;
    if (i === ultimo) {
      partes[i] = Math.round((liquido - acumulado) * 100) / 100;
    } else {
      const parte = Math.floor((liquido * brutos[i] * 100) / soma) / 100;
      partes[i] = parte;
      acumulado = Math.round((acumulado + parte) * 100) / 100;
    }
  }
  return partes;
}

export type SituacaoProtocoloContrato =
  | "aguardando_inicio"
  | "em_andamento"
  | "concluido"
  | "cancelado";

export function rotuloSituacaoProtocolo(situacao: SituacaoProtocoloContrato | string): string {
  switch (situacao) {
    case "em_andamento":
      return "Em andamento";
    case "concluido":
      return "Concluído";
    case "cancelado":
      return "Cancelado";
    case "aguardando_inicio":
    default:
      return "Aguardando início";
  }
}
