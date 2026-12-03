/** Definições de colunas configuráveis na listagem de Estoque (clínica). */

import {
  colunasVisiveisFromConfig,
  type ColunaDef,
} from '@/lib/shared/colunas-config';

export type EstoqueColunaDef = ColunaDef;

export const COLUNAS_ESTOQUE_DISPONIVEIS: EstoqueColunaDef[] = [
  { key: 'nome', label: 'Produto' },
  { key: 'marca', label: 'Fornecedor' },
  { key: 'categoria', label: 'Categoria' },
  { key: 'quantidade_atual', label: 'Qtd. total' },
  { key: 'quantidade_utilizavel', label: 'Utilizável' },
  { key: 'quantidade_minima', label: 'Mínimo' },
  { key: 'preco_custo', label: 'Custo unit.' },
  { key: 'lote', label: 'Lote' },
  { key: 'numero_nota', label: 'Nota' },
  { key: 'validade', label: 'Validade' },
  { key: 'status', label: 'Status' },
];

/**
 * Layout padrão da listagem (1366×768): sem categoria/nota para caber
 * Produto | Fornecedor | Qtd. total | Utilizável | Mínimo | Custo unit. | Lote | Validade | Status | Ações
 */
export const DEFAULT_COLUNAS_ESTOQUE = [
  'nome',
  'marca',
  'quantidade_atual',
  'quantidade_utilizavel',
  'quantidade_minima',
  'preco_custo',
  'lote',
  'validade',
  'status',
];

const LEGACY_DEFAULT_COLUNAS = COLUNAS_ESTOQUE_DISPONIVEIS.map((c) => c.key);

function sameKeys(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  return a.every((k, i) => k === b[i]);
}

export function resolveColunasEstoque(
  keys: string[] | undefined | null,
): EstoqueColunaDef[] {
  // Lojas que ainda têm o pacote legado completo passam ao layout aprovado.
  const effective =
    keys && keys.length > 0 && sameKeys(keys, LEGACY_DEFAULT_COLUNAS)
      ? DEFAULT_COLUNAS_ESTOQUE
      : keys;
  return colunasVisiveisFromConfig(
    effective,
    COLUNAS_ESTOQUE_DISPONIVEIS,
    DEFAULT_COLUNAS_ESTOQUE,
  );
}
