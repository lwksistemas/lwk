'use client';

import type { ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import {
  BarChart3,
  CircleDollarSign,
  Coins,
  DollarSign,
  ShoppingCart,
  Tag,
  User,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { formatCrmBrl } from '@/lib/crm-utils';
import type { IndicadorRelatorio, PainelRelatorio } from '@/hooks/crm-vendas/useCrmRelatoriosPainel';

const FATIAS = ['#16a34a', '#7c3aed', '#f59e0b', '#0891b2', '#64748b', '#dc2626'];

const CARDS: Array<{
  chave: string;
  titulo: string;
  icone: LucideIcon;
  fundo: string;
  tinta: string;
}> = [
  { chave: 'total_vendas', titulo: 'Total de vendas', icone: DollarSign, fundo: '#dcfce7', tinta: '#15803d' },
  { chave: 'total_comissoes', titulo: 'Comissões', icone: Coins, fundo: '#f3e8ff', tinta: '#7c3aed' },
  { chave: 'media_mensal_vendas', titulo: 'Média de vendas (mensal)', icone: BarChart3, fundo: '#dbeafe', tinta: '#0176d3' },
  { chave: 'media_mensal_comissoes', titulo: 'Média de comissão (mensal)', icone: CircleDollarSign, fundo: '#ffedd5', tinta: '#c2410c' },
  { chave: 'ticket_medio', titulo: 'Ticket médio', icone: Tag, fundo: '#f3e8ff', tinta: '#7c3aed' },
  { chave: 'quantidade_vendas', titulo: 'Vendas ganhas', icone: ShoppingCart, fundo: '#dcfce7', tinta: '#15803d' },
  { chave: 'leads', titulo: 'Leads', icone: Users, fundo: '#ffedd5', tinta: '#c2410c' },
  { chave: 'vendedores_ativos', titulo: 'Vendedores ativos', icone: User, fundo: '#dbeafe', tinta: '#0176d3' },
];

function textoIndicador(item: IndicadorRelatorio | undefined): string {
  if (!item || !item.disponivel || item.valor == null) return item?.rotulo || 'Não disponível';
  if (item.tipo === 'dinheiro') return formatCrmBrl(item.valor);
  if (item.tipo === 'percentual') return `${item.valor.toLocaleString('pt-BR')}%`;
  if (item.tipo === 'numero') return item.valor.toLocaleString('pt-BR', { maximumFractionDigits: 1 });
  return item.valor.toLocaleString('pt-BR');
}

function eixoReais(valor: unknown): string {
  const numero = typeof valor === 'number' ? valor : Number(valor);
  if (!Number.isFinite(numero)) return '';
  return numero.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
}

function textoCrescimento(item: IndicadorRelatorio | undefined): string | null {
  if (!item || !item.disponivel || item.valor == null) return item?.rotulo || null;
  const sinal = item.valor > 0 ? '+' : '';
  return `${sinal}${item.valor.toLocaleString('pt-BR')}% vs período anterior`;
}

export function RelatoriosVisaoGeral({ dados, cor }: { dados: PainelRelatorio; cor: string }) {
  const indicadores = dados.indicadores || {};
  const crescimento = textoCrescimento(indicadores.crescimento_vendas);
  const crescimentoPositivo = (indicadores.crescimento_vendas?.valor ?? 0) >= 0;
  const prestadoras = (dados.por_prestadora || []).filter((item) => Number(item.valor) > 0);
  const totalPrestadoras = prestadoras.reduce((soma, item) => soma + Number(item.valor || 0), 0);
  const fatias = [cor, ...FATIAS.filter((item) => item.toLowerCase() !== cor.toLowerCase())];

  return (
    <div className="space-y-4">
      {dados.periodo?.incompleto ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Período incompleto: a média reparte o total pelos meses do intervalo, inclusive os que não tiveram movimento.
        </p>
      ) : null}

      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        {CARDS.map((card) => {
          const Icone = card.icone;
          const item = indicadores[card.chave];
          return (
            <article key={card.chave} className="flex min-w-0 items-start gap-3 rounded-xl border border-gray-200 bg-white p-4 dark:border-[#0d1f3c] dark:bg-[#16325c]">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg" style={{ backgroundColor: card.fundo, color: card.tinta }}>
                <Icone size={18} />
              </span>
              <div className="min-w-0">
                <p className="text-xs text-gray-500 dark:text-gray-400">{card.titulo}</p>
                <p className="mt-0.5 text-xl font-bold leading-tight text-gray-900 dark:text-white">{textoIndicador(item)}</p>
                {card.chave === 'total_vendas' && crescimento ? (
                  <p className={`mt-1 text-xs font-medium ${crescimentoPositivo ? 'text-green-600' : 'text-red-600'}`}>{crescimento}</p>
                ) : null}
                {card.chave === 'quantidade_vendas' ? (
                  <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                    Média mensal {textoIndicador(indicadores.media_mensal_quantidade)}
                  </p>
                ) : null}
                {card.chave === 'leads' ? (
                  <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                    Conversão {textoIndicador(indicadores.taxa_conversao)}
                  </p>
                ) : null}
              </div>
            </article>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Grafico titulo="Evolução de vendas" cor={cor}>
          {dados.serie && dados.serie.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={dados.serie}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="rotulo" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={eixoReais} width={84} />
                <Tooltip formatter={(valor) => formatCrmBrl(Number(valor))} />
                <Bar dataKey="vendas" name="Vendas (R$)" fill={cor} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <Vazio />
          )}
        </Grafico>

        <Grafico titulo="Evolução de comissões" cor={cor}>
          {dados.serie_comissao && dados.serie_comissao.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={dados.serie_comissao}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="rotulo" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={eixoReais} width={84} />
                <Tooltip formatter={(valor) => formatCrmBrl(Number(valor))} />
                <Line type="monotone" dataKey="comissao" name="Comissões (R$)" stroke="#7c3aed" strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-16 text-center text-sm text-gray-500">
              {indicadores.total_comissoes && !indicadores.total_comissoes.disponivel ? 'Não disponível' : 'Sem dados'}
            </p>
          )}
        </Grafico>
      </div>

      <Grafico titulo="Vendas por prestadora" cor={cor}>
        {prestadoras.length > 0 ? (
          <div className="grid items-center gap-4 md:grid-cols-[280px_1fr]">
            <div className="relative h-[240px]">
              <ResponsiveContainer width="100%" height={240}>
                <PieChart>
                  <Pie data={prestadoras} dataKey="valor" nameKey="nome" innerRadius={62} outerRadius={88} paddingAngle={2}>
                    {prestadoras.map((item, indice) => (
                      <Cell key={String(item.nome)} fill={fatias[indice % fatias.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(valor) => formatCrmBrl(Number(valor))} />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                <span className="text-sm font-bold text-gray-900 dark:text-white">{formatCrmBrl(totalPrestadoras)}</span>
                <span className="text-xs text-gray-500">Total</span>
              </div>
            </div>
            <ul className="space-y-2">
              {prestadoras.map((item, indice) => {
                const valor = Number(item.valor || 0);
                const parte = totalPrestadoras > 0 ? Math.round((valor / totalPrestadoras) * 1000) / 10 : 0;
                return (
                  <li key={String(item.nome)} className="flex items-center justify-between gap-3 text-sm">
                    <span className="flex min-w-0 items-center gap-2 text-gray-700 dark:text-gray-200">
                      <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: fatias[indice % fatias.length] }} />
                      <span className="truncate">{String(item.nome)}</span>
                    </span>
                    <span className="shrink-0 font-medium text-gray-900 dark:text-white">
                      {formatCrmBrl(valor)} ({parte.toLocaleString('pt-BR')}%)
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        ) : (
          <Vazio />
        )}
      </Grafico>
    </div>
  );
}

function Grafico({ titulo, cor, children }: { titulo: string; cor: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-[#0d1f3c] dark:bg-[#16325c]">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-gray-800 dark:text-gray-100">
        <BarChart3 size={16} style={{ color: cor }} /> {titulo}
      </h3>
      {children}
    </section>
  );
}

function Vazio() {
  return <p className="py-16 text-center text-sm text-gray-500">Sem dados</p>;
}
