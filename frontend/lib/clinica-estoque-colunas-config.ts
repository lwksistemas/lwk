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
 * Layout aprovado:
 * Produto | Fornecedor | Qtd. total | Utilizável | Mínimo | Custo unit. | Lote | Nota | Validade | Status | Ações
 */
export const DEFAULT_COLUNAS_ESTOQUE = [
  'nome',
  'marca',
  'quantidade_atual',
  'quantidade_utilizavel',
  'quantidade_minima',
  'preco_custo',
  'lote',
  'numero_nota',
  'validade',
  'status',
];

const LEGACY_DEFAULT_COLUNAS = COLUNAS_ESTOQUE_DISPONIVEIS.map((c) => c.key);

function sameKeys(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  return a.every((k, i) => k === b[i]);
}

/** Garante Utilizável ao lado do total e Nota Fiscal no layout. */
function ensureColunasCriticas(keys: string[]): string[] {
  const out = [...keys];
  const insertAfter = (anchor: string, key: string) => {
    if (out.includes(key)) return;
    const idx = out.indexOf(anchor);
    if (idx >= 0) out.splice(idx + 1, 0, key);
    else out.push(key);
  };
  if (out.includes('quantidade_atual')) {
    insertAfter('quantidade_atual', 'quantidade_utilizavel');
  } else if (!out.includes('quantidade_utilizavel')) {
    out.push('quantidade_utilizavel');
  }
  if (out.includes('lote')) {
    insertAfter('lote', 'numero_nota');
  } else if (out.includes('validade')) {
    const idx = out.indexOf('validade');
    if (!out.includes('numero_nota')) out.splice(idx, 0, 'numero_nota');
  } else if (!out.includes('numero_nota')) {
    out.push('numero_nota');
  }
  return out;
}

export function resolveColunasEstoque(
  keys: string[] | undefined | null,
): EstoqueColunaDef[] {
  // Pacote legado completo ou configs antigas sem Utilizável/Nota → layout aprovado.
  let effective =
    keys && keys.length > 0 && sameKeys(keys, LEGACY_DEFAULT_COLUNAS)
      ? DEFAULT_COLUNAS_ESTOQUE
      : keys && keys.length > 0
        ? ensureColunasCriticas(keys)
        : DEFAULT_COLUNAS_ESTOQUE;
  return colunasVisiveisFromConfig(
    effective,
    COLUNAS_ESTOQUE_DISPONIVEIS,
    DEFAULT_COLUNAS_ESTOQUE,
  );
}
