'use client';

import { useEffect, useMemo, useState } from 'react';
import { useParams } from 'next/navigation';
import {
  BarChart3,
  Building2,
  Calendar,
  ChevronDown,
  Info,
  FileCheck,
  FileSpreadsheet,
  FileText,
  Home,
  Mail,
  Receipt,
  ShoppingCart,
  Trophy,
  User,
} from 'lucide-react';
import apiClient from '@/lib/api-client';
import { useToast } from '@/components/ui/Toast';
import { downloadBlobPdf, parseBlobErrorDetail } from '@/lib/crm-relatorios';
import { getCrmApiErrorDetail, normalizeListResponse } from '@/lib/crm-utils';
import { useCrmRelatoriosPage } from '@/hooks/crm-vendas/useCrmRelatoriosPage';
import {
  useCrmRelatoriosPainel,
  type AbaRelatorio,
} from '@/hooks/crm-vendas/useCrmRelatoriosPainel';
import { RelatoriosComissao } from './components/RelatoriosComissao';
import { RelatoriosPainel } from './components/RelatoriosPainel';

const COR_PADRAO = '#0176d3';

const PERIODOS = [
  { value: 'mes_atual', label: 'Este mês' },
  { value: 'mes_passado', label: 'Mês anterior' },
  { value: 'trimestre_atual', label: 'Trimestre' },
  { value: 'semestre_atual', label: 'Semestre' },
  { value: 'ano_atual', label: 'Este ano' },
  { value: 'ano_anterior', label: 'Ano anterior' },
  { value: 'ultimos_12_meses', label: 'Últimos 12 meses' },
  { value: 'personalizado', label: 'Personalizado' },
];

const ABAS: Array<{ id: AbaRelatorio; label: string; icone: typeof Home; admin?: boolean }> = [
  { id: 'visao_geral', label: 'Visão Geral', icone: Home },
  { id: 'graficos', label: 'Gráficos', icone: BarChart3 },
  { id: 'vendas', label: 'Vendas', icone: ShoppingCart },
  { id: 'comissoes', label: 'Comissões', icone: Receipt },
  { id: 'vendedores', label: 'Vendedores', icone: User },
  { id: 'prestadoras', label: 'Prestadoras', icone: Building2 },
  { id: 'notas_fiscais', label: 'Notas Fiscais', icone: FileText, admin: true },
  { id: 'qualidade', label: 'Controle de Qualidade', icone: Trophy },
];

const SITUACOES = [
  { value: '', label: 'Vendas ganhas' },
  { value: 'perdidas', label: 'Perdidas' },
  { value: 'abertas', label: 'Abertas' },
  { value: 'proposta', label: 'Proposta' },
  { value: 'negociacao', label: 'Negociação' },
];

function corDaLoja(slug: string): string {
  try {
    const bruto = sessionStorage.getItem(`crm_loja_info:${slug}`);
    const cor = bruto ? (JSON.parse(bruto)?.data?.cor_primaria as string) : '';
    return /^#[0-9a-fA-F]{6}$/.test(cor || '') ? cor : COR_PADRAO;
  } catch {
    return COR_PADRAO;
  }
}

function tipoPdf(aba: AbaRelatorio, restrito: boolean): string {
  if (aba === 'graficos' || aba === 'visao_geral') return 'vendas_leads';
  if (aba === 'comissoes') return 'comissoes';
  if (aba === 'notas_fiscais') return 'nfse_emitidas';
  if (aba === 'qualidade') return 'negociacao_ganhos';
  if (aba === 'prestadoras') return 'prestadoras';
  return restrito ? 'vendas_vendedor' : 'vendas_total';
}

export default function RelatoriosPage() {
  const params = useParams();
  const slug = params.slug as string;
  const toast = useToast();
  const {
    vendedores,
    empresasPrestadoras,
    isVendedor,
    controleQualidade,
    loading,
  } = useCrmRelatoriosPage();

  const [aba, setAba] = useState<AbaRelatorio>('visao_geral');
  const [periodo, setPeriodo] = useState('mes_atual');
  const [dataInicio, setDataInicio] = useState('');
  const [dataFim, setDataFim] = useState('');
  const [vendedorId, setVendedorId] = useState('');
  const [prestadoraId, setPrestadoraId] = useState('');
  const [produtoId, setProdutoId] = useState('');
  const [situacao, setSituacao] = useState('');
  const [pagina, setPagina] = useState(1);
  const [recorte, setRecorte] = useState('');
  const [aprovacaoAberta, setAprovacaoAberta] = useState(false);
  const [menuExportar, setMenuExportar] = useState(false);
  const [exportando, setExportando] = useState(false);
  const [cor, setCor] = useState(COR_PADRAO);
  const [produtos, setProdutos] = useState<Array<{ id: number; nome: string }>>([]);

  const restrito = isVendedor && !controleQualidade;
  const abasVisiveis = ABAS.filter((item) => !item.admin || !isVendedor);
  const esperaDatas = periodo === 'personalizado' && (!dataInicio || !dataFim);

  const filtro = useMemo(() => ({
    aba,
    periodo,
    dataInicio,
    dataFim,
    vendedorId: restrito ? '' : vendedorId,
    prestadoraId,
    produtoId: aba === 'vendas' ? produtoId : '',
    situacao: aba === 'vendas' ? situacao : '',
    recorte: aba === 'qualidade' ? recorte : '',
    pagina,
  }), [aba, periodo, dataInicio, dataFim, restrito, vendedorId, prestadoraId, produtoId, situacao, recorte, pagina]);

  const { dados, carregando, erro } = useCrmRelatoriosPainel(filtro);

  useEffect(() => {
    if (isVendedor && aba === 'notas_fiscais') setAba('visao_geral');
  }, [isVendedor, aba]);

  useEffect(() => {
    const ler = () => setCor(corDaLoja(slug));
    ler();
    const timer = window.setTimeout(ler, 800);
    return () => window.clearTimeout(timer);
  }, [slug]);

  useEffect(() => {
    if (aba !== 'vendas' || produtos.length > 0) return;
    void apiClient.get('/crm-vendas/produtos-servicos/', { params: { page_size: 500 } })
      .then((res) => setProdutos(normalizeListResponse(res.data)))
      .catch(() => setProdutos([]));
  }, [aba, produtos.length]);

  function trocarAba(proxima: AbaRelatorio) {
    setAba(proxima);
    setPagina(1);
    setRecorte('');
    setAprovacaoAberta(false);
  }

  async function exportar(acao: 'pdf' | 'email' | 'xlsx') {
    if (esperaDatas) {
      toast.warning('Informe a data de início e fim para o período personalizado.');
      return;
    }
    setMenuExportar(false);
    setExportando(true);
    const tipo = tipoPdf(aba, restrito);
    try {
      if (acao === 'xlsx') {
        const res = await apiClient.get('/crm-vendas/relatorios/painel/', {
          params: {
            aba,
            periodo,
            data_inicio: dataInicio || undefined,
            data_fim: dataFim || undefined,
            vendedor_id: filtro.vendedorId || undefined,
            empresa_prestadora_id: prestadoraId || undefined,
            produto_id: filtro.produtoId || undefined,
            situacao: filtro.situacao || undefined,
            recorte: filtro.recorte || undefined,
            formato: 'xlsx',
          },
          responseType: 'blob',
        });
        downloadBlobPdf(new Blob([res.data]), `relatorio_${aba}.xlsx`);
        toast.success('Planilha gerada.');
        return;
      }
      const payload: Record<string, unknown> = {
        tipo,
        periodo,
        acao,
        vendedor_id: filtro.vendedorId || null,
        empresa_prestadora_id: prestadoraId ? Number(prestadoraId) : null,
      };
      if (periodo === 'personalizado') {
        payload.data_inicio = dataInicio;
        payload.data_fim = dataFim;
      }
      if (acao === 'pdf') {
        const res = await apiClient.post('/crm-vendas/relatorios/gerar/', payload, { responseType: 'blob' });
        const disposition = String(res.headers?.['content-disposition'] || '');
        const nome = disposition.match(/filename="?([^";\n]+)"?/)?.[1] || `relatorio_${tipo}.pdf`;
        downloadBlobPdf(new Blob([res.data]), nome);
        toast.success('PDF gerado.');
      } else {
        const res = await apiClient.post<{ message?: string }>('/crm-vendas/relatorios/gerar/', payload);
        toast.success(res.data.message || 'Relatório enviado por e-mail.');
      }
    } catch (error: unknown) {
      const err = error as { response?: { data?: unknown } };
      const msg = await parseBlobErrorDetail(
        err.response?.data,
        getCrmApiErrorDetail(error, 'Não foi possível exportar o relatório.'),
      );
      toast.error(msg);
    } finally {
      setExportando(false);
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="flex flex-col gap-2 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg text-white" style={{ backgroundColor: cor }}>
            <BarChart3 size={18} />
          </span>
          <div>
            <h1 className="text-xl font-bold leading-tight text-gray-900 dark:text-white">Relatórios</h1>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Análises de vendas, comissões e desempenho comercial
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {!isVendedor ? (
            <button
              type="button"
              onClick={() => setAprovacaoAberta(true)}
              className="inline-flex items-center gap-2 rounded-lg border bg-white px-3 py-1.5 text-sm font-medium dark:bg-[#16325c]"
              style={{ borderColor: cor, color: cor }}
            >
              <FileCheck size={16} /> Gerar Aprovação/Prestador
            </button>
          ) : null}
          <div className="relative">
            <button
              type="button"
              onClick={() => setMenuExportar((aberto) => !aberto)}
              disabled={exportando}
              className="inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium text-white disabled:opacity-60"
              style={{ backgroundColor: cor }}
            >
              Exportar <ChevronDown size={16} />
            </button>
            {menuExportar ? (
              <div className="absolute right-0 z-20 mt-1 w-44 rounded-lg border border-gray-200 bg-white py-1 shadow-lg dark:border-[#0d1f3c] dark:bg-[#16325c]">
                <button type="button" onClick={() => void exportar('pdf')} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-[#0d1f3c]">
                  <FileText size={15} /> PDF
                </button>
                <button type="button" onClick={() => void exportar('xlsx')} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-[#0d1f3c]">
                  <FileSpreadsheet size={15} /> Excel
                </button>
                <button type="button" onClick={() => void exportar('email')} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-[#0d1f3c]">
                  <Mail size={15} /> E-mail
                </button>
              </div>
            ) : null}
          </div>
        </div>
      </div>

      <div className="flex w-full gap-1.5 overflow-x-auto">
        {abasVisiveis.map((item) => {
          const Icone = item.icone;
          const ativa = aba === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => trocarAba(item.id)}
              className={`inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg border px-2.5 py-1.5 text-[13px] font-medium ${ativa ? 'text-white' : 'border-gray-200 bg-white text-gray-600 dark:border-[#0d1f3c] dark:bg-[#16325c] dark:text-gray-300'}`}
              style={ativa ? { backgroundColor: cor, borderColor: cor } : undefined}
            >
              <Icone size={15} className="shrink-0" />
              {item.label}
            </button>
          );
        })}
      </div>

      <div className="rounded-xl border border-gray-200 bg-white px-3 py-2 dark:border-[#0d1f3c] dark:bg-[#16325c]">
        <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
          <label className="block text-[11px] font-medium leading-none text-gray-500 dark:text-gray-400">
            <span className="mb-1 flex items-center gap-1">
              <Calendar size={13} /> Período
              {aba === 'visao_geral' && dados?.periodo?.incompleto ? (
                <span className="group relative inline-flex">
                  <button type="button" className="text-gray-400 hover:text-gray-600" aria-label="Período incompleto">
                    <Info size={13} />
                  </button>
                  <span className="pointer-events-none absolute left-0 top-full z-30 mt-1 hidden w-64 rounded-md bg-gray-900 px-2 py-1.5 text-[11px] font-normal leading-snug text-white group-hover:block group-focus-within:block">
                    Período incompleto: a média reparte o total pelos meses do intervalo, inclusive os que não tiveram movimento.
                  </span>
                </span>
              ) : null}
            </span>
            <select
              value={periodo}
              onChange={(e) => { setPeriodo(e.target.value); setPagina(1); }}
              className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-[13px] text-gray-900 dark:border-gray-600 dark:bg-gray-700 dark:text-white"
            >
              {PERIODOS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
          </label>
          <label className="block text-[11px] font-medium leading-none text-gray-500 dark:text-gray-400">
            Prestadora
            <select
              value={prestadoraId}
              onChange={(e) => { setPrestadoraId(e.target.value); setPagina(1); }}
              className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-[13px] text-gray-900 dark:border-gray-600 dark:bg-gray-700 dark:text-white"
            >
              <option value="">Todas as prestadoras</option>
              {empresasPrestadoras.map((item) => <option key={item.id} value={String(item.id)}>{item.nome}</option>)}
            </select>
          </label>
          {!restrito ? (
            <label className={`block text-[11px] font-medium leading-none text-gray-500 dark:text-gray-400 ${aba === 'notas_fiscais' ? 'opacity-50' : ''}`}>
              Vendedor
              <select
                value={vendedorId}
                disabled={aba === 'notas_fiscais'}
                onChange={(e) => { setVendedorId(e.target.value); setPagina(1); }}
                className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-[13px] text-gray-900 disabled:cursor-not-allowed dark:border-gray-600 dark:bg-gray-700 dark:text-white"
              >
                <option value="">Todos os vendedores</option>
                {vendedores.map((item) => <option key={item.id} value={String(item.id)}>{item.nome}</option>)}
              </select>
            </label>
          ) : null}
          {periodo === 'personalizado' ? (
            <>
              <label className="block text-[11px] font-medium leading-none text-gray-500 dark:text-gray-400">
                Início
                <input type="date" value={dataInicio} onChange={(e) => { setDataInicio(e.target.value); setPagina(1); }} className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-[13px] text-gray-900 dark:border-gray-600 dark:bg-gray-700 dark:text-white" />
              </label>
              <label className="block text-[11px] font-medium leading-none text-gray-500 dark:text-gray-400">
                Fim
                <input type="date" value={dataFim} onChange={(e) => { setDataFim(e.target.value); setPagina(1); }} className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-[13px] text-gray-900 dark:border-gray-600 dark:bg-gray-700 dark:text-white" />
              </label>
            </>
          ) : null}
          {aba === 'vendas' ? (
            <>
              <label className="block text-[11px] font-medium leading-none text-gray-500 dark:text-gray-400">
                Situação
                <select
                  value={situacao}
                  onChange={(e) => { setSituacao(e.target.value); setPagina(1); }}
                  className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-[13px] text-gray-900 dark:border-gray-600 dark:bg-gray-700 dark:text-white"
                >
                  {SITUACOES.map((item) => <option key={item.value || 'ganhas'} value={item.value}>{item.label}</option>)}
                </select>
              </label>
              <label className="block text-[11px] font-medium leading-none text-gray-500 dark:text-gray-400">
                Produto ou serviço
                <select
                  value={produtoId}
                  onChange={(e) => { setProdutoId(e.target.value); setPagina(1); }}
                  className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-[13px] text-gray-900 dark:border-gray-600 dark:bg-gray-700 dark:text-white"
                >
                  <option value="">Todos os produtos e serviços</option>
                  {produtos.map((item) => <option key={item.id} value={String(item.id)}>{item.nome}</option>)}
                </select>
              </label>
            </>
          ) : null}
        </div>
      </div>

      {aba === 'vendas' && situacao ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Os indicadores continuam nas vendas ganhas. A tabela segue a situação escolhida.
        </p>
      ) : null}

      {aprovacaoAberta ? (
        <RelatoriosComissao
          empresasPrestadoras={empresasPrestadoras}
          vendedores={vendedores}
          isVendedor={isVendedor}
          painel
          onVoltar={() => setAprovacaoAberta(false)}
        />
      ) : esperaDatas ? (
        <p className="py-10 text-center text-sm text-gray-500">Informe o início e o fim do período.</p>
      ) : (
        <div className={`${aba === 'visao_geral' ? 'flex min-h-0 flex-1 flex-col' : ''} ${carregando ? 'opacity-60' : ''}`}>
          <RelatoriosPainel
            dados={dados}
            carregando={carregando || loading}
            erro={erro}
            cor={cor}
            slug={slug}
            onPagina={setPagina}
            recorte={recorte}
            onRecorte={(chave) => { setRecorte((atual) => atual === chave ? '' : chave); setPagina(1); }}
          />
        </div>
      )}

      {isVendedor && aba === 'comissoes' && !aprovacaoAberta ? (
        <RelatoriosComissao
          empresasPrestadoras={empresasPrestadoras}
          vendedores={vendedores}
          isVendedor={isVendedor}
        />
      ) : null}
    </div>
  );
}
