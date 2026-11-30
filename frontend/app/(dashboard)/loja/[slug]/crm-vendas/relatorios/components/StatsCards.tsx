'use client';

import { DollarSign, Users, TrendingUp, UserPlus } from 'lucide-react';
import { formatCrmBrl } from '@/lib/crm-utils';

interface Props {
  totalVendas: number;
  vendedoresAtivos: number;
  totalComissoes: number;
  leadsMes: number;
  qtdVendasGanhas: number;
  loading: boolean;
}

export function StatsCards({
  totalVendas,
  vendedoresAtivos,
  totalComissoes,
  leadsMes,
  qtdVendasGanhas,
  loading,
}: Props) {
  const cards = [
    {
      icon: DollarSign,
      label: 'Total de Vendas (Mês)',
      value: formatCrmBrl(totalVendas),
      hint: qtdVendasGanhas
        ? `${qtdVendasGanhas} ${qtdVendasGanhas === 1 ? 'venda ganha' : 'vendas ganhas'}`
        : undefined,
      color: 'green',
    },
    {
      icon: UserPlus,
      label: 'Leads do mês',
      value: String(leadsMes),
      color: 'orange',
    },
    {
      icon: Users,
      label: 'Vendedores Ativos',
      value: String(vendedoresAtivos),
      color: 'blue',
    },
    {
      icon: TrendingUp,
      label: 'Comissões (Mês)',
      value: formatCrmBrl(totalComissoes),
      color: 'purple',
    },
  ];

  const colorMap: Record<string, string> = {
    green: 'bg-green-100 dark:bg-green-900/30 text-green-600 dark:text-green-400',
    blue: 'bg-blue-100 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400',
    purple: 'bg-purple-100 dark:bg-purple-900/30 text-purple-600 dark:text-purple-400',
    orange: 'bg-orange-100 dark:bg-orange-900/30 text-orange-600 dark:text-orange-400',
  };

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
      {cards.map((c) => {
        const Icon = c.icon;
        return (
          <div
            key={c.label}
            className="bg-white dark:bg-[#16325c] rounded-lg border border-gray-200 dark:border-[#0d1f3c] p-4"
          >
            <div className="flex items-center gap-3">
              <div className={`p-2 rounded-lg ${colorMap[c.color]}`}>
                <Icon size={20} />
              </div>
              <div className="min-w-0">
                <p className="text-xs text-gray-500 dark:text-gray-400">{c.label}</p>
                {loading ? (
                  <div className="h-6 w-24 bg-gray-200 dark:bg-gray-700 animate-pulse rounded" />
                ) : (
                  <>
                    <p className="text-lg font-bold text-gray-900 dark:text-white truncate">{c.value}</p>
                    {c.hint ? (
                      <p className="text-[11px] text-gray-500 dark:text-gray-400">{c.hint}</p>
                    ) : null}
                  </>
                )}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
