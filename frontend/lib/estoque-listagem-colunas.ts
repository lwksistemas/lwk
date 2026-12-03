/**
 * Grade da listagem de estoque.
 *
 * A coluna de ações é a última trilha e tem largura fixa. Ela não participa
 * do encolhimento. Só produto, fornecedor, marca e categoria usam o espaço
 * que sobra e podem ficar com reticências. Quantidade, custo, lote, nota,
 * validade e status usam a largura do próprio conteúdo, para um ajuste de
 * coluna não esconder o menu nem cortar outra.
 */

export const ESTOQUE_ACOES_WIDTH = "3.25rem";

/** 1366px menos o menu lateral e o recuo da página (2rem de cada lado). */
export const LARGURA_LISTAGEM_1366_MENU_ABERTO = 1366 - 256 - 64;
export const LARGURA_LISTAGEM_1366_MENU_RECOLHIDO = 1366 - 64 - 64;

const PESO_FLEX: Record<string, number> = {
  nome: 2.4,
  ultimo_fornecedor: 1.6,
  marca: 1,
  categoria: 1,
};

const COLUNA_CONTEUDO = new Set([
  "quantidade_atual",
  "quantidade_utilizavel",
  "quantidade_minima",
  "preco_custo",
  "lote",
  "numero_nota",
  "validade",
  "status",
]);

export function colunaEstoqueEncolhe(key: string): boolean {
  return !COLUNA_CONTEUDO.has(key);
}

/** Trilhas da grade, com a coluna de ações sempre no fim. */
export function trilhasListagemEstoque(keys: string[]): string[] {
  const trilhas = keys.map((key) => {
    if (COLUNA_CONTEUDO.has(key)) return "max-content";
    const peso = PESO_FLEX[key] ?? 1;
    return `minmax(0, ${peso}fr)`;
  });
  trilhas.push(ESTOQUE_ACOES_WIDTH);
  return trilhas;
}
