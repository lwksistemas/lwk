export interface CrmRelatorioVendedor {
  id: number;
  nome: string;
  email: string;
}

export interface CrmRelatorioEmpresaPrestadora {
  id: number;
  nome: string;
  cnpj?: string;
}

export interface CrmRelatorioSerieDia {
  data: string;
  rotulo?: string;
  vendas: number;
  qtd_vendas: number;
  leads: number;
}

export type CrmSerieAgrupamento = 'dia' | 'mes' | 'trimestre' | 'semestre' | 'ano';

const PALETA_PRESTADORA = ['#0f766e', '#7c3aed', '#ea580c', '#0891b2', '#be185d', '#65a30d', '#4f46e5', '#b45309'];

/** A mesma prestadora recebe a mesma cor em todas as abas. A cor da loja entra na paleta. */
export function corDaPrestadora(nome: string, corLoja: string): string {
  let hash = 0;
  const texto = nome || '';
  for (let indice = 0; indice < texto.length; indice += 1) {
    hash = (Math.imul(hash, 31) + texto.charCodeAt(indice)) >>> 0;
  }
  const paleta = [corLoja, ...PALETA_PRESTADORA.filter((item) => item.toLowerCase() !== corLoja.toLowerCase())];
  return paleta[hash % paleta.length];
}

/** Cores da situação da oportunidade. Não seguem a marca da loja. */
export function corDaEtapa(nome: string, corLoja: string): string {
  const texto = nome.toLowerCase();
  if (texto.includes('ganh')) return '#16a34a';
  if (texto.includes('perdid')) return '#dc2626';
  if (texto.includes('negoc')) return '#d97706';
  if (texto.includes('propost')) return '#2563eb';
  if (texto.includes('criad')) return corLoja;
  return '#94a3b8';
}

export interface CrmRelatorioDashboardData {
  receita: number;
  comissao_total_mes: number;
  leads?: number;
  qtd_vendas_ganhas?: number;
  serie_mes?: CrmRelatorioSerieDia[];
  serie_agrupamento?: CrmSerieAgrupamento;
  serie_periodo?: { inicio: string; fim: string } | null;
  performance_vendedores: Array<{ id: number; nome: string; receita_mes: number; comissao_mes: number }>;
}

/** Filtros do gráfico de vendas/leads na página de relatórios. */
export const CRM_GRAFICO_PERIODOS = [
  { value: 'mes_atual', label: 'Mensal', agrupamento: 'dia' as CrmSerieAgrupamento },
  { value: 'trimestre_atual', label: 'Trimestral', agrupamento: 'mes' as CrmSerieAgrupamento },
  { value: 'semestre_atual', label: 'Semestral', agrupamento: 'mes' as CrmSerieAgrupamento },
  { value: 'ano_atual', label: 'Anual', agrupamento: 'mes' as CrmSerieAgrupamento },
  { value: 'personalizado', label: 'Personalizado', agrupamento: '' as CrmSerieAgrupamento | '' },
] as const;

export interface CrmRelatorioComissao {
  id: number;
  numero: string;
  titulo: string;
  status: string;
  status_display: string;
  empresa_prestadora_nome: string;
  vendedor_nome: string;
  periodo_descricao: string;
  valor_total_vendas: string;
  valor_total_comissao: string;
  quantidade_vendas: number;
  boleto_url: string;
  nfse_numero: string;
  created_at: string | null;
}

export const CRM_RELATORIO_COMISSAO_STATUS_COLORS: Record<string, string> = {
  pendente_aprovacao: 'bg-yellow-100 text-yellow-800',
  reprovado: 'bg-red-100 text-red-800',
  aprovado: 'bg-blue-100 text-blue-800',
  aguardando_pagamento: 'bg-orange-100 text-orange-800',
  pago: 'bg-green-100 text-green-800',
  nfse_emitida: 'bg-emerald-100 text-emerald-800',
  concluido: 'bg-gray-100 text-gray-800',
  cancelado: 'bg-gray-100 text-gray-500',
};

export function downloadBlobPdf(blob: Blob, filename: string) {
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export async function parseBlobErrorDetail(data: unknown, fallback: string): Promise<string> {
  if (data instanceof Blob) {
    try {
      const parsed = JSON.parse(await data.text()) as { detail?: string };
      return parsed.detail || fallback;
    } catch {
      return fallback;
    }
  }
  return fallback;
}
