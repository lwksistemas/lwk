'use client';

import { useMemo } from 'react';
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
import { BarChart3 } from 'lucide-react';
import type { CrmRelatorioSerieDia } from '@/lib/crm-relatorios';
import { formatCrmBrl } from '@/lib/crm-utils';

interface Props {
  serie: CrmRelatorioSerieDia[];
  loading?: boolean;
  titulo?: string;
}

function rotuloDia(ymd: string) {
  const [, m, d] = ymd.split('-');
  if (!d || !m) return ymd;
  return `${d}/${m}`;
}

export function RelatorioVendasGrafico({
  serie,
  loading = false,
  titulo = 'Vendas e leads do período',
}: Props) {
  const data = useMemo(
    () =>
      (serie || []).map((row) => ({
        ...row,
        label: rotuloDia(row.data),
      })),
    [serie],
  );

  const temDados = data.some((d) => d.vendas > 0 || d.leads > 0);

  return (
    <div className="bg-white dark:bg-[#16325c] rounded-lg border border-gray-200 dark:border-[#0d1f3c] p-5 shadow-sm">
      <div className="mb-4 flex items-center gap-2">
        <div className="rounded bg-[#e3f3ff] p-1.5 dark:bg-[#0176d3]/20">
          <BarChart3 size={18} className="text-[#0176d3]" />
        </div>
        <div>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">{titulo}</h2>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            Barras: valor das vendas ganhas · Linha: leads criados no dia
          </p>
        </div>
      </div>

      <div className="relative h-80 w-full">
        {loading ? (
          <div className="absolute inset-0 flex items-center justify-center">
            <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-[#0176d3]" />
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
                labelFormatter={(label, payload) => {
                  const raw = payload?.[0]?.payload?.data;
                  return raw ? `Dia ${rotuloDia(String(raw))}` : String(label);
                }}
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
                maxBarSize={28}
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
