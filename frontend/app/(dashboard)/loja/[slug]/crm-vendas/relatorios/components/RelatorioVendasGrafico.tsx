'use client';

import { useMemo, useState } from 'react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart3, Download, Loader2 } from 'lucide-react';
import {
  CRM_GRAFICO_PERIODOS,
  type CrmRelatorioSerieDia,
  type CrmSerieAgrupamento,
} from '@/lib/crm-relatorios';
import { formatCrmBrl } from '@/lib/crm-utils';

interface Props {
  serie: CrmRelatorioSerieDia[];
  loading?: boolean;
  titulo?: string;
  periodo: string;
  dataInicio: string;
  dataFim: string;
  serieAgrupamento?: CrmSerieAgrupamento | string;
  onPeriodoChange: (periodo: string) => void;
  onDataInicioChange: (data: string) => void;
  onDataFimChange: (data: string) => void;
  onBaixarPdf: () => Promise<void> | void;
}

export function RelatorioVendasGrafico({
  serie,
  loading = false,
  titulo = 'Vendas e leads',
  periodo,
  dataInicio,
  dataFim,
  serieAgrupamento = 'dia',
  onPeriodoChange,
  onDataInicioChange,
  onDataFimChange,
  onBaixarPdf,
}: Props) {
  const [baixando, setBaixando] = useState(false);

  const data = useMemo(
    () =>
      (serie || []).map((row) => ({
        ...row,
        label: row.rotulo || row.data,
      })),
    [serie],
  );

  const temDados = data.some((d) => d.vendas > 0 || d.leads > 0);
  const unidade =
    serieAgrupamento === 'dia'
      ? 'dia'
      : serieAgrupamento === 'trimestre'
        ? 'trimestre'
        : serieAgrupamento === 'semestre'
          ? 'semestre'
          : serieAgrupamento === 'ano'
            ? 'ano'
            : 'mês';

  const baixar = async () => {
    setBaixando(true);
    try {
      await onBaixarPdf();
    } finally {
      setBaixando(false);
    }
  };

  return (
    <div className="bg-white dark:bg-[#16325c] rounded-lg border border-gray-200 dark:border-[#0d1f3c] p-5 shadow-sm">
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-2">
          <div className="rounded bg-[#e3f3ff] p-1.5 dark:bg-[#0176d3]/20">
            <BarChart3 size={18} className="text-[#0176d3]" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">{titulo}</h2>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Barras: valor das vendas ganhas · Linha: leads por {unidade}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void baixar()}
          disabled={baixando || loading}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#0176d3] px-3 py-2 text-sm font-medium text-white hover:bg-[#0159a8] disabled:opacity-60"
        >
          {baixando ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}
          Baixar PDF
        </button>
      </div>

      <div className="mb-4 flex flex-wrap gap-2">
        {CRM_GRAFICO_PERIODOS.map((opt) => {
          const ativo = periodo === opt.value;
          return (
            <button
              key={opt.value}
              type="button"
              onClick={() => onPeriodoChange(opt.value)}
              className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                ativo
                  ? 'border-[#0176d3] bg-[#0176d3] text-white'
                  : 'border-gray-200 bg-white text-gray-700 hover:border-[#0176d3]/40 dark:border-[#0d1f3c] dark:bg-[#0d1f3c] dark:text-gray-200'
              }`}
            >
              {opt.label}
            </button>
          );
        })}
      </div>

      {periodo === 'personalizado' ? (
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400">
              Data início
            </label>
            <input
              type="date"
              value={dataInicio}
              onChange={(e) => onDataInicioChange(e.target.value)}
              className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-700 dark:text-white"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400">
              Data fim
            </label>
            <input
              type="date"
              value={dataFim}
              onChange={(e) => onDataFimChange(e.target.value)}
              className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-700 dark:text-white"
            />
          </div>
        </div>
      ) : null}

      <div className="relative h-80 w-full">
        {loading ? (
          <div className="absolute inset-0 flex items-center justify-center">
            <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-[#0176d3]" />
          </div>
        ) : periodo === 'personalizado' && (!dataInicio || !dataFim) ? (
          <div className="flex h-full items-center justify-center text-sm text-gray-500 dark:text-gray-400">
            Informe a data de início e fim para o período personalizado.
          </div>
        ) : !temDados ? (
          <div className="flex h-full items-center justify-center text-sm text-gray-500 dark:text-gray-400">
            Sem vendas ou leads neste período.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.35} vertical={false} />
              <XAxis
                dataKey="label"
                tick={{ fontSize: 11, fill: '#64748b' }}
                axisLine={{ stroke: '#cbd5e1' }}
                tickLine={false}
                interval="preserveStartEnd"
                minTickGap={18}
              />
              <YAxis
                yAxisId="vendas"
                tick={{ fontSize: 11, fill: '#64748b' }}
                tickFormatter={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))}
                axisLine={false}
                tickLine={false}
                width={48}
              />
              <YAxis
                yAxisId="leads"
                orientation="right"
                allowDecimals={false}
                tick={{ fontSize: 11, fill: '#64748b' }}
                axisLine={false}
                tickLine={false}
                width={36}
              />
              <Tooltip
                formatter={(value, name) => {
                  const num = typeof value === 'number' ? value : Number(value);
                  if (name === 'Vendas (R$)') {
                    return [Number.isFinite(num) ? formatCrmBrl(num) : '—', 'Vendas'];
                  }
                  return [Number.isFinite(num) ? String(num) : '—', 'Leads'];
                }}
                labelFormatter={(label) => String(label)}
                contentStyle={{
                  backgroundColor: 'white',
                  border: '1px solid rgba(0,0,0,0.08)',
                  borderRadius: 12,
                  boxShadow: '0 10px 25px -5px rgba(0,0,0,0.1)',
                  padding: '10px 14px',
                }}
              />
              <Legend wrapperStyle={{ paddingTop: 8 }} />
              <Bar
                yAxisId="vendas"
                dataKey="vendas"
                name="Vendas (R$)"
                fill="#0176d3"
                radius={[6, 6, 0, 0]}
                maxBarSize={36}
              />
              <Line
                yAxisId="leads"
                type="monotone"
                dataKey="leads"
                name="Leads"
                stroke="#f59e0b"
                strokeWidth={2.5}
                dot={{ r: 3, fill: '#f59e0b' }}
                activeDot={{ r: 5 }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
