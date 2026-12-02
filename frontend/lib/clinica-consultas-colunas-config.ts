/** Definições de colunas configuráveis na listagem de Consultas (clínica). */

import {
  colunasVisiveisFromConfig,
  type ColunaDef,
} from '@/lib/shared/colunas-config';

export type ConsultasColunaDef = ColunaDef;

export const COLUNAS_CONSULTAS_DISPONIVEIS: ConsultasColunaDef[] = [
  { key: 'numero', label: 'Nº' },
  { key: 'patient', label: 'Cliente' },
  { key: 'agenda', label: 'Agenda' },
  { key: 'procedure', label: 'Procedimento' },
  { key: 'date', label: 'Data' },
  { key: 'professional', label: 'Profissional' },
  { key: 'pagamento', label: 'Pagamento' },
  { key: 'status', label: 'Status' },
];

/** Padrão alinhado ao layout modernizado de Atendimentos. */
export const DEFAULT_COLUNAS_CONSULTAS = [
  'patient',
  'procedure',
  'professional',
  'pagamento',
  'status',
  'date',
];

/** Garante a coluna Profissional na listagem modernizada, sem remover as demais. */
export function ensureColunaProfissional(keys: string[]): string[] {
  if (keys.includes('professional')) return keys;
  const next = [...keys];
  const afterProcedure = next.indexOf('procedure');
  const insertAt = afterProcedure >= 0 ? afterProcedure + 1 : Math.min(2, next.length);
  next.splice(insertAt, 0, 'professional');
  return next;
}

export function resolveColunasConsultas(
  keys: string[] | undefined | null,
): ConsultasColunaDef[] {
  const resolved = colunasVisiveisFromConfig(
    keys,
    COLUNAS_CONSULTAS_DISPONIVEIS,
    DEFAULT_COLUNAS_CONSULTAS,
  );
  return ensureColunaProfissional(resolved.map((c) => c.key)).map((key) => ({
    key,
    label: COLUNAS_CONSULTAS_DISPONIVEIS.find((c) => c.key === key)?.label || key,
  }));
}
