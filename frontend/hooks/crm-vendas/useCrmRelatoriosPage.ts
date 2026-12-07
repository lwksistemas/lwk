'use client';

import { useCallback, useEffect, useState } from 'react';
import apiClient from '@/lib/api-client';
import { getCrmApiErrorDetail, normalizeListResponse } from '@/lib/crm-utils';
import { useToast } from '@/components/ui/Toast';
import { logger } from '@/lib/logger';
import {
  CRM_GRAFICO_PERIODOS,
  downloadBlobPdf,
  parseBlobErrorDetail,
  type CrmRelatorioEmpresaPrestadora,
  type CrmRelatorioVendedor,
  type CrmSerieAgrupamento,
} from '@/lib/crm-relatorios';

function agrupamentoDoPeriodo(periodo: string): CrmSerieAgrupamento | undefined {
  const opt = CRM_GRAFICO_PERIODOS.find((p) => p.value === periodo);
  if (!opt || !opt.agrupamento) return undefined;
  return opt.agrupamento;
}

export function useCrmRelatoriosPage() {
  const toast = useToast();
  const [periodo, setPeriodo] = useState('mes_atual');
  const [dataInicio, setDataInicio] = useState('');
  const [dataFim, setDataFim] = useState('');
  const [tipoRelatorio, setTipoRelatorio] = useState('vendas_total');
  const [vendedorSelecionado, setVendedorSelecionado] = useState('todos');
  const [empresaPrestadoraSelecionada, setEmpresaPrestadoraSelecionada] = useState('todas');
  const [gerando, setGerando] = useState(false);
  const [vendedores, setVendedores] = useState<CrmRelatorioVendedor[]>([]);
  const [empresasPrestadoras, setEmpresasPrestadoras] = useState<CrmRelatorioEmpresaPrestadora[]>([]);
  const [loading, setLoading] = useState(true);
  const [isVendedor, setIsVendedor] = useState(false);
  const [controleQualidade, setControleQualidade] = useState(false);
  const [meuVendedorId, setMeuVendedorId] = useState<number | null>(null);

  useEffect(() => {
    (async () => {
      try {
        setLoading(true);
        const resMe = await apiClient.get<{
          vendedor_id: number | null;
          is_vendedor: boolean;
          controle_qualidade?: boolean;
        }>('/crm-vendas/me/');
        const isVend = !!resMe.data?.is_vendedor;
        setIsVendedor(isVend);
        setControleQualidade(!!resMe.data?.controle_qualidade);
        setMeuVendedorId(resMe.data?.vendedor_id ?? null);
        try {
          const resV = await apiClient.get<CrmRelatorioVendedor[] | { results: CrmRelatorioVendedor[] }>(
            '/crm-vendas/vendedores/',
          );
          setVendedores(normalizeListResponse(resV.data));
        } catch {
          setVendedores([]);
        }
        try {
          const resEP = await apiClient.get<
            CrmRelatorioEmpresaPrestadora[] | { results: CrmRelatorioEmpresaPrestadora[] }
          >('/crm-vendas/contas/?tipo=prestadora');
          setEmpresasPrestadoras(normalizeListResponse(resEP.data));
        } catch {
          setEmpresasPrestadoras([]);
        }
      } catch (err) {
        logger.warn('Erro ao carregar dados:', err);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    if (isVendedor && !controleQualidade && tipoRelatorio === 'vendas_total') {
      setTipoRelatorio('vendas_vendedor');
    }
  }, [isVendedor, controleQualidade, tipoRelatorio]);

  const handleGerar = useCallback(
    async (acao: 'pdf' | 'email') => {
      setGerando(true);
      try {
        const vendedorIdPayload = isVendedor && !controleQualidade
          ? meuVendedorId
          : vendedorSelecionado !== 'todos'
            ? vendedorSelecionado
            : null;
        const empresaPrestadoraPayload =
          empresaPrestadoraSelecionada !== 'todas' ? parseInt(empresaPrestadoraSelecionada, 10) : null;
        const payload: Record<string, unknown> = {
          tipo: tipoRelatorio,
          periodo,
          vendedor_id: vendedorIdPayload,
          empresa_prestadora_id: empresaPrestadoraPayload,
          acao,
        };
        if (periodo === 'personalizado') {
          if (!dataInicio || !dataFim) {
            toast.warning('Informe a data de início e fim para o período personalizado.');
            return;
          }
          payload.data_inicio = dataInicio;
          payload.data_fim = dataFim;
        }

        if (acao === 'pdf') {
          const res = await apiClient.post('/crm-vendas/relatorios/gerar/', payload, { responseType: 'blob' });
          const contentDisposition = res.headers?.['content-disposition'] || '';
          const filenameMatch = contentDisposition.match(/filename="?([^";\n]+)"?/);
          const filename = filenameMatch?.[1] || `relatorio_${tipoRelatorio}_${periodo}.pdf`;
          downloadBlobPdf(new Blob([res.data]), filename);
          toast.success('PDF gerado com sucesso!');
        } else {
          const res = await apiClient.post<{ message?: string }>('/crm-vendas/relatorios/gerar/', payload);
          toast.success(res.data.message || 'Relatório enviado por email!');
        }
      } catch (error: unknown) {
        const err = error as { response?: { data?: unknown } };
        const msg = await parseBlobErrorDetail(
          err.response?.data,
          getCrmApiErrorDetail(error, 'Erro ao gerar relatório.'),
        );
        toast.error(msg);
      } finally {
        setGerando(false);
      }
    },
    [
      isVendedor,
      controleQualidade,
      meuVendedorId,
      vendedorSelecionado,
      empresaPrestadoraSelecionada,
      tipoRelatorio,
      periodo,
      dataInicio,
      dataFim,
      toast,
    ],
  );

  const handleBaixarPdfGrafico = useCallback(async () => {
    if (periodo === 'personalizado' && (!dataInicio || !dataFim)) {
      toast.warning('Informe a data de início e fim para o período personalizado.');
      return;
    }
    try {
      const payload: Record<string, unknown> = {
        tipo: 'vendas_leads',
        periodo,
        acao: 'pdf',
      };
      const agrup = agrupamentoDoPeriodo(periodo);
      if (agrup) payload.serie_agrupamento = agrup;
      if (periodo === 'personalizado') {
        payload.data_inicio = dataInicio;
        payload.data_fim = dataFim;
      }
      const res = await apiClient.post('/crm-vendas/relatorios/gerar/', payload, { responseType: 'blob' });
      const contentDisposition = res.headers?.['content-disposition'] || '';
      const filenameMatch = contentDisposition.match(/filename="?([^";\n]+)"?/);
      const filename = filenameMatch?.[1] || `relatorio_vendas_leads_${periodo}.pdf`;
      downloadBlobPdf(new Blob([res.data]), filename);
      toast.success('PDF do gráfico gerado.');
    } catch (error: unknown) {
      const err = error as { response?: { data?: unknown } };
      const msg = await parseBlobErrorDetail(
        err.response?.data,
        getCrmApiErrorDetail(error, 'Erro ao gerar PDF do gráfico.'),
      );
      toast.error(msg);
    }
  }, [periodo, dataInicio, dataFim, toast]);

  return {
    periodo,
    setPeriodo,
    dataInicio,
    setDataInicio,
    dataFim,
    setDataFim,
    tipoRelatorio,
    setTipoRelatorio,
    vendedorSelecionado,
    setVendedorSelecionado,
    empresaPrestadoraSelecionada,
    setEmpresaPrestadoraSelecionada,
    gerando,
    vendedores,
    empresasPrestadoras,
    dashboardData: null,
    loading,
    loadingDashboard: false,
    isVendedor,
    controleQualidade,
    handleGerar,
    handleBaixarPdfGrafico,
  };
}
