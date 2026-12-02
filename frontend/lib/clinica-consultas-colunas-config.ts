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

export function resolveColunasConsultas(
  keys: string[] | undefined | null,
): ConsultasColunaDef[] {
  return colunasVisiveisFromConfig(
    keys,
    COLUNAS_CONSULTAS_DISPONIVEIS,
    DEFAULT_COLUNAS_CONSULTAS,
  );
}
