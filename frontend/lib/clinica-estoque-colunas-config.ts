/** Definições de colunas configuráveis na listagem de Estoque (clínica). */

import {
  colunasVisiveisFromConfig,
  type ColunaDef,
} from '@/lib/shared/colunas-config';

export type EstoqueColunaDef = ColunaDef;

export const COLUNAS_ESTOQUE_DISPONIVEIS: EstoqueColunaDef[] = [
  { key: 'nome', label: 'Produto' },
  { key: 'ultimo_fornecedor', label: 'Último fornecedor' },
  { key: 'marca', label: 'Marca/fabricante' },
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
 * Produto | Último fornecedor | Qtd. total | Utilizável | Mínimo | Custo unit. | Lote | Nota | Validade | Status | Ações
 */
export const DEFAULT_COLUNAS_ESTOQUE = [
  'nome',
  'ultimo_fornecedor',
  'quantidade_atual',
  'quantidade_utilizavel',
  'quantidade_minima',
  'preco_custo',
  'lote',
  'numero_nota',
  'validade',
  'status',
];

const LEGACY_DEFAULT_COLUNAS = [
  'nome',
  'marca',
  'categoria',
  'quantidade_atual',
  'quantidade_utilizavel',
  'quantidade_minima',
  'preco_custo',
  'lote',
  'numero_nota',
  'validade',
  'status',
];

const LEGACY_FULL_PACKAGE = COLUNAS_ESTOQUE_DISPONIVEIS.map((c) => c.key);

function sameKeys(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  return a.every((k, i) => k === b[i]);
}

/** Config antiga usava `marca` como coluna “Fornecedor”. */
function migrarChavesLegadas(keys: string[]): string[] {
  const out: string[] = [];
  for (const k of keys) {
    const nk = k === 'marca' ? 'ultimo_fornecedor' : k;
    if (!out.includes(nk)) out.push(nk);
  }
  return out;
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
  if (!out.includes('ultimo_fornecedor') && out.includes('nome')) {
    insertAfter('nome', 'ultimo_fornecedor');
  }
  return out;
}

export function resolveColunasEstoque(
  keys: string[] | undefined | null,
): EstoqueColunaDef[] {
  let effective: string[];
  if (keys && keys.length > 0 && (sameKeys(keys, LEGACY_DEFAULT_COLUNAS) || sameKeys(keys, LEGACY_FULL_PACKAGE))) {
    effective = DEFAULT_COLUNAS_ESTOQUE;
  } else if (keys && keys.length > 0) {
    effective = ensureColunasCriticas(migrarChavesLegadas(keys));
  } else {
    effective = DEFAULT_COLUNAS_ESTOQUE;
  }
  return colunasVisiveisFromConfig(
    effective,
    COLUNAS_ESTOQUE_DISPONIVEIS,
    DEFAULT_COLUNAS_ESTOQUE,
  );
}
