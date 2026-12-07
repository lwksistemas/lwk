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
  if (!item || !item.disponivel || item.valor == null) return 'Não disponível';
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
  if (!item || !item.disponivel || item.valor == null) return null;
  const sinal = item.valor > 0 ? '+' : '';
  return `${sinal}${item.valor.toLocaleString('pt-BR')}% vs período anterior`;
}

export function RelatoriosVisaoGeral({ dados, cor }: { dados: PainelRelatorio; cor: string }) {
  const indicadores = dados.indicadores || {};
  const crescimentoItem = indicadores.crescimento_vendas;
  const crescimentoDisponivel = Boolean(crescimentoItem?.disponivel && crescimentoItem.valor != null);
  const crescimento = textoCrescimento(crescimentoItem);
  const crescimentoPositivo = (crescimentoItem?.valor ?? 0) > 0;
  const prestadoras = (dados.por_prestadora || []).filter((item) => Number(item.valor) > 0);
  const totalPrestadoras = prestadoras.reduce((soma, item) => soma + Number(item.valor || 0), 0);
  const fatias = [cor, ...FATIAS.filter((item) => item.toLowerCase() !== cor.toLowerCase())];

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="grid shrink-0 grid-cols-2 gap-2 xl:grid-cols-4">
        {CARDS.map((card) => {
          const Icone = card.icone;
          const item = indicadores[card.chave];
          return (
            <article key={card.chave} className="flex h-16 min-w-0 items-center gap-2.5 rounded-xl border border-gray-200 bg-white px-3 dark:border-[#0d1f3c] dark:bg-[#16325c]">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg" style={{ backgroundColor: card.fundo, color: card.tinta }}>
                <Icone size={18} />
              </span>
              <div className="min-w-0">
                <p className="truncate text-xs leading-tight text-gray-500 dark:text-gray-400">{card.titulo}</p>
                <p className="truncate text-lg font-bold leading-tight text-gray-900 dark:text-white">{textoIndicador(item)}</p>
                <p
                  className={`h-4 truncate text-[11px] font-medium leading-4 ${card.chave === 'total_vendas' && crescimentoDisponivel && (crescimentoItem?.valor ?? 0) !== 0 ? (crescimentoPositivo ? 'text-green-600' : 'text-red-600') : 'text-gray-400'}`}
                  aria-hidden={card.chave !== 'total_vendas'}
                >
                  {card.chave === 'total_vendas' ? (crescimentoDisponivel ? crescimento : 'Não disponível') : ''}
                </p>
              </div>
            </article>
          );
        })}
      </div>
      {dados.periodo?.comparacao ? (
        <p className="shrink-0 text-[11px] leading-4 text-gray-500 dark:text-gray-400" title={dados.periodo.comparacao}>
          Crescimento: {dados.periodo.comparacao}
        </p>
      ) : null}

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
        <Grafico titulo="Evolução de vendas" cor={cor}>
          {dados.serie && dados.serie.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={dados.serie} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="rotulo" tick={{ fontSize: 12 }} interval="preserveStartEnd" />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} tickFormatter={eixoReais} width={84} />
                <Tooltip formatter={(valor) => formatCrmBrl(Number(valor))} />
                <Bar dataKey="vendas" name="Vendas (R$)" fill={cor} radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <Vazio />
          )}
        </Grafico>

        <Grafico titulo="Evolução de comissões" cor={cor}>
          {dados.serie_comissao && dados.serie_comissao.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={dados.serie_comissao} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="rotulo" tick={{ fontSize: 12 }} interval="preserveStartEnd" />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} tickFormatter={eixoReais} width={84} />
                <Tooltip formatter={(valor) => formatCrmBrl(Number(valor))} />
                <Line type="monotone" dataKey="comissao" name="Comissões (R$)" stroke="#7c3aed" strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <Vazio texto={indicadores.total_comissoes && !indicadores.total_comissoes.disponivel ? 'Não disponível' : 'Sem dados'} />
          )}
        </Grafico>

        <Grafico titulo="Vendas por prestadora" cor={cor}>
          {prestadoras.length > 0 ? (
            <div className="flex h-full min-h-0 items-center gap-3">
              <div className="relative aspect-square h-full max-h-full min-h-[140px] max-w-[58%]">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={prestadoras} dataKey="valor" nameKey="nome" innerRadius="58%" outerRadius="88%" paddingAngle={2}>
                      {prestadoras.map((item, indice) => (
                        <Cell key={String(item.nome)} fill={fatias[indice % fatias.length]} />
                      ))}
                    </Pie>
                    <Tooltip formatter={(valor) => formatCrmBrl(Number(valor))} />
                  </PieChart>
                </ResponsiveContainer>
                <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center px-8 text-center">
                  <span className="text-xs font-bold leading-tight text-gray-900 dark:text-white">{formatCrmBrl(totalPrestadoras)}</span>
                  <span className="text-[11px] text-gray-500">Total</span>
                </div>
              </div>
              <ul className="min-w-0 flex-1 space-y-1.5">
                {prestadoras.map((item, indice) => {
                  const valor = Number(item.valor || 0);
                  const parte = totalPrestadoras > 0 ? Math.round((valor / totalPrestadoras) * 1000) / 10 : 0;
                  return (
                    <li key={String(item.nome)} className="min-w-0 text-xs leading-tight">
                      <span className="flex items-center gap-1.5 text-gray-700 dark:text-gray-200">
                        <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: fatias[indice % fatias.length] }} />
                        <span className="truncate">{String(item.nome)}</span>
                      </span>
                      <span className="block truncate pl-4 font-medium text-gray-900 dark:text-white">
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
    </div>
  );
}

function Grafico({ titulo, cor, children }: { titulo: string; cor: string; children: ReactNode }) {
  return (
    <section className="flex h-full min-h-[220px] min-w-0 flex-col rounded-xl border border-gray-200 bg-white p-3 dark:border-[#0d1f3c] dark:bg-[#16325c]">
      <h3 className="mb-2 flex shrink-0 items-center gap-1.5 text-sm font-semibold text-gray-800 dark:text-gray-100">
        <BarChart3 size={15} style={{ color: cor }} /> {titulo}
      </h3>
      <div className="min-h-0 flex-1">{children}</div>
    </section>
  );
}

function Vazio({ texto = 'Sem dados' }: { texto?: string }) {
  return <p className="flex h-full items-center justify-center text-sm text-gray-500">{texto}</p>;
}
