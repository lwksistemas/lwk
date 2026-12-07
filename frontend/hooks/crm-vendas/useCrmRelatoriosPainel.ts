'use client';

import { useCallback, useEffect, useState } from 'react';
import apiClient from '@/lib/api-client';
import { getCrmApiErrorDetail } from '@/lib/crm-utils';

export type AbaRelatorio =
  | 'visao_geral'
  | 'graficos'
  | 'vendas'
  | 'comissoes'
  | 'vendedores'
  | 'prestadoras'
  | 'notas_fiscais'
  | 'qualidade';

export interface IndicadorRelatorio {
  valor: number | null;
  tipo: string;
  disponivel: boolean;
  rotulo?: string | null;
}

export interface TabelaRelatorio {
  colunas: Array<{ chave: string; titulo: string }>;
  linhas: Array<Record<string, string | number | null>>;
  total: number;
  pagina: number;
  paginas: number;
}

export interface PainelRelatorio {
  aba: AbaRelatorio;
  periodo: {
    chave: string;
    inicio: string;
    fim: string;
    meses: number;
    incompleto: boolean;
    anterior_inicio?: string;
    anterior_fim?: string;
    comparacao?: string;
  };
  agrupamento?: 'dia' | 'mes';
  indicadores: Record<string, IndicadorRelatorio>;
  serie?: Array<Record<string, string | number | null>>;
  serie_comissao?: Array<Record<string, string | number | null>>;
  por_vendedor?: Array<Record<string, string | number | null>>;
  por_prestadora?: Array<Record<string, string | number | null>>;
  funil?: Array<{ nome: string; quantidade: number; percentual: number | null; criterio?: string }>;
  movimentacao?: Array<{ nome: string; quantidade: number; criterio: string }>;
  serie_conversao?: Array<{ rotulo: string; conversao: number | null }>;
  tickets?: Array<Record<string, string | number | null>>;
  distribuicao?: Array<{ nome: string; valor: number }>;
  comparacao?: {
    vendas_atual: number;
    vendas_anterior: number;
    comissao_atual: number | null;
    comissao_anterior: number | null;
  };
  ranking?: Array<Record<string, string | number | null>>;
  tabela?: TabelaRelatorio;
}

export interface FiltroPainel {
  aba: AbaRelatorio;
  periodo: string;
  dataInicio: string;
  dataFim: string;
  vendedorId: string;
  prestadoraId: string;
  produtoId: string;
  situacao: string;
  pagina: number;
  recorte: string;
}

export function useCrmRelatoriosPainel(filtro: FiltroPainel) {
  const [dados, setDados] = useState<PainelRelatorio | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState('');

  const carregar = useCallback(async () => {
    if (filtro.periodo === 'personalizado' && (!filtro.dataInicio || !filtro.dataFim)) {
      setDados(null);
      setErro('');
      setCarregando(false);
      return;
    }
    setCarregando(true);
    setErro('');
    try {
      const { data } = await apiClient.get<PainelRelatorio>('/crm-vendas/relatorios/painel/', {
        params: {
          aba: filtro.aba,
          periodo: filtro.periodo,
          data_inicio: filtro.dataInicio || undefined,
          data_fim: filtro.dataFim || undefined,
          vendedor_id: filtro.vendedorId || undefined,
          empresa_prestadora_id: filtro.prestadoraId || undefined,
          produto_id: filtro.produtoId || undefined,
          situacao: filtro.situacao || undefined,
          recorte: filtro.recorte || undefined,
          pagina: filtro.pagina,
        },
      });
      setDados(data);
    } catch (error: unknown) {
      setDados(null);
      setErro(getCrmApiErrorDetail(error, 'Não foi possível consultar o relatório.'));
    } finally {
      setCarregando(false);
    }
  }, [filtro]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  return { dados, carregando, erro, recarregar: carregar };
}
