/** Larguras da listagem de estoque. A coluna de ações entra na conta dos 100%. */

export const ESTOQUE_ACOES_WIDTH = "2.75rem";

/**
 * Colunas que mostram o valor inteiro: quantidade, custo, lote, nota, validade e status.
 * A largura já inclui o recuo da célula.
 */
export const ESTOQUE_COLUNA_RIGIDA: Record<string, string> = {
  quantidade_atual: "4.5rem",
  quantidade_utilizavel: "4.75rem",
  quantidade_minima: "4rem",
  preco_custo: "9.5rem",
  lote: "12rem",
  numero_nota: "6.5rem",
  validade: "6.5rem",
  status: "6.75rem",
};

const FLEX_PESO: Record<string, number> = {
  nome: 2.4,
  ultimo_fornecedor: 1.6,
  marca: 1,
  categoria: 1,
};

/** 1366px, menu lateral aberto (16rem) e recuo da página (2rem de cada lado). */
export const LARGURA_LISTAGEM_1366_MENU_ABERTO = 1366 - 256 - 64;

export function largurasColunasEstoque(keys: string[]): Record<string, string> {
  const rigid = keys.filter((key) => ESTOQUE_COLUNA_RIGIDA[key]);
  const flex = keys.filter((key) => !ESTOQUE_COLUNA_RIGIDA[key]);
  const desconto = [ESTOQUE_ACOES_WIDTH, ...rigid.map((key) => ESTOQUE_COLUNA_RIGIDA[key])].join(" - ");
  const pesoTotal = flex.reduce((soma, key) => soma + (FLEX_PESO[key] ?? 1), 0) || 1;
  const out: Record<string, string> = {};
  for (const key of rigid) out[key] = ESTOQUE_COLUNA_RIGIDA[key];
  for (const key of flex) {
    const peso = FLEX_PESO[key] ?? 1;
    out[key] = `calc((100% - ${desconto}) * ${peso} / ${pesoTotal})`;
  }
  return out;
}

export function pxDaLarguraRem(valor: string, rem = 16): number {
  return Number.parseFloat(valor) * rem;
}

/** Soma das colunas rígidas mais a coluna de ações, em px. */
export function larguraFixaListagem(keys: string[], rem = 16): number {
  const widths = largurasColunasEstoque(keys);
  let total = pxDaLarguraRem(ESTOQUE_ACOES_WIDTH, rem);
  for (const key of keys) {
    const width = widths[key];
    if (width?.endsWith("rem")) total += pxDaLarguraRem(width, rem);
  }
  return total;
}
