'use client';

import type { ReactNode } from 'react';
import Link from 'next/link';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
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
import type { IndicadorRelatorio, PainelRelatorio, TabelaRelatorio } from '@/hooks/crm-vendas/useCrmRelatoriosPainel';
import { RelatoriosVisaoGeral } from './RelatoriosVisaoGeral';

const CORES = ['#0176d3', '#16a34a', '#f59e0b', '#7c3aed', '#0891b2', '#dc2626'];

const ROTULOS: Record<string, string> = {
  total_vendas: 'Total de vendas',
  quantidade_vendas: 'Vendas realizadas',
  total_comissoes: 'Total de comissões',
  media_mensal_vendas: 'Média mensal de vendas',
  media_mensal_quantidade: 'Média mensal da quantidade',
  media_mensal_comissoes: 'Média mensal de comissões',
  ticket_medio: 'Ticket médio',
  leads: 'Leads',
  vendedores_ativos: 'Vendedores ativos',
  taxa_conversao: 'Taxa de conversão',
  crescimento_vendas: 'Crescimento',
  total_vendido: 'Total vendido',
  melhor_mes: 'Melhor mês',
  crescimento: 'Crescimento',
  total: 'Total de comissões',
  media_mensal: 'Média mensal',
  previstas: 'Comissões previstas',
  aprovadas: 'Comissões aprovadas',
  recebidas: 'Comissões recebidas',
  pendentes: 'Pendentes de recebimento',
  percentual: 'Percentual médio',
  quantidade: 'Quantidade',
  valor_total: 'Valor das notas',
  canceladas: 'Notas canceladas',
  pendencias: 'Pendências de emissão',
  carteira: 'Clientes na carteira',
  negociacao: 'Em negociação',
  propostas: 'Propostas enviadas',
  contratados: 'Serviços contratados',
  acompanhamento: 'Em acompanhamento',
  sem_retorno: 'Sem retorno',
  satisfacao: 'Satisfação',
  tempo_resposta: 'Tempo de resposta',
  cumprimento_acoes: 'Cumprimento das ações',
  prestadoras: 'Prestadoras',
  meta: 'Meta',
};

function textoIndicador(item: IndicadorRelatorio | undefined): string {
  if (!item || !item.disponivel || item.valor == null) return item?.rotulo || 'Não disponível';
  if (item.tipo === 'dinheiro') return formatCrmBrl(item.valor);
  if (item.tipo === 'percentual') return `${item.valor.toLocaleString('pt-BR')}%`;
  if (item.tipo === 'numero') return item.valor.toLocaleString('pt-BR');
  return item.valor.toLocaleString('pt-BR');
}

function moedaTooltip(valor: unknown): string {
  const numero = typeof valor === 'number' ? valor : Number(valor);
  if (Number.isNaN(numero)) return '';
  return formatCrmBrl(numero);
}

export function RelatoriosPainel({
  dados,
  carregando,
  erro,
  cor,
  slug,
  onPagina,
}: {
  dados: PainelRelatorio | null;
  carregando: boolean;
  erro: string;
  cor: string;
  slug: string;
  onPagina: (pagina: number) => void;
}) {
  if (carregando && !dados) {
    return <p className="py-16 text-center text-sm text-gray-500">Carregando relatório…</p>;
  }
  if (erro) {
    return <p className="py-10 text-center text-sm text-red-600">{erro}</p>;
  }
  if (!dados) {
    return <p className="py-10 text-center text-sm text-gray-500">Sem dados</p>;
  }

  if (dados.aba === 'visao_geral') {
    return <RelatoriosVisaoGeral dados={dados} cor={cor} />;
  }

  const indicadores = Object.entries(dados.indicadores || {});

  return (
    <div className="space-y-4">
      {dados.aba === 'notas_fiscais' ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          NFS-e das comissões no período. Não são notas das vendas.
        </p>
      ) : null}

      {dados.periodo?.incompleto ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Período incompleto: a média reparte o total pelos meses do intervalo, inclusive os que não tiveram movimento.
        </p>
      ) : null}

      {indicadores.length > 0 ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
          {indicadores.map(([chave, item]) => (
            <article key={chave} className="rounded-xl border border-gray-200 bg-white p-3 dark:border-[#0d1f3c] dark:bg-[#16325c]">
              <p className="text-xs text-gray-500 dark:text-gray-400">{ROTULOS[chave] || chave}</p>
              <p className="mt-1 text-lg font-semibold text-gray-900 dark:text-white">{textoIndicador(item)}</p>
              {item.disponivel && item.rotulo ? (
                <p className="mt-1 text-[11px] text-gray-500 dark:text-gray-400">{item.rotulo}</p>
              ) : null}
            </article>
          ))}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        {dados.serie && dados.serie.length > 0 ? (
          <Grafico titulo="Evolução de vendas">
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={dados.serie}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="rotulo" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(valor) => moedaTooltip(valor)} />
                <Bar dataKey="vendas" name="Vendas" fill={cor} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Grafico>
        ) : null}

        {dados.serie_comissao && dados.serie_comissao.length > 0 ? (
          <Grafico titulo="Evolução de comissões">
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={dados.serie_comissao}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="rotulo" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(valor) => moedaTooltip(valor)} />
                <Line type="monotone" dataKey="comissao" name="Comissões" stroke="#7c3aed" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </Grafico>
        ) : null}

        {dados.comparacao ? (
          <Grafico titulo="Comparação com o período anterior">
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={[
                { nome: 'Vendas', atual: dados.comparacao.vendas_atual, anterior: dados.comparacao.vendas_anterior },
                { nome: 'Comissões', atual: dados.comparacao.comissao_atual, anterior: dados.comparacao.comissao_anterior },
              ]}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="nome" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(valor) => moedaTooltip(valor)} />
                <Legend />
                <Bar dataKey="anterior" name="Período anterior" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="atual" name="Período atual" fill={cor} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Grafico>
        ) : null}

        {dados.por_prestadora && dados.por_prestadora.length > 0 ? (
          <Grafico titulo="Vendas por prestadora">
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie data={dados.por_prestadora} dataKey="valor" nameKey="nome" innerRadius={48} outerRadius={80}>
                  {dados.por_prestadora.map((item, indice) => (
                    <Cell key={String(item.nome)} fill={CORES[indice % CORES.length]} />
                  ))}
                </Pie>
                <Tooltip formatter={(valor) => moedaTooltip(valor)} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </Grafico>
        ) : null}

        {(dados.por_vendedor || dados.ranking) && (dados.por_vendedor || dados.ranking || []).length > 0 ? (
          <Grafico titulo="Vendas por vendedor">
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={dados.por_vendedor || dados.ranking} layout="vertical" margin={{ left: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="nome" width={110} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(valor) => moedaTooltip(valor)} />
                <Bar dataKey="valor" name="Vendas" fill={cor} radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Grafico>
        ) : null}

        {dados.tickets && dados.tickets.length > 0 ? (
          <Grafico titulo="Ticket médio">
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={dados.tickets}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="rotulo" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(valor) => moedaTooltip(valor)} />
                <Line type="monotone" dataKey="ticket" name="Ticket médio" stroke={cor} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </Grafico>
        ) : null}

        {dados.serie_conversao ? (
          <Grafico titulo="Evolução da conversão">
            {dados.serie_conversao.some((ponto) => ponto.conversao != null) ? (
              <ResponsiveContainer width="100%" height={240}>
                <LineChart data={dados.serie_conversao}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="rotulo" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} unit="%" />
                  <Tooltip formatter={(valor) => (valor == null || valor === '' ? 'Sem dados' : `${valor}%`)} />
                  <Line type="monotone" dataKey="conversao" name="Conversão" stroke={cor} strokeWidth={2} dot={false} connectNulls={false} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <p className="py-8 text-center text-sm text-gray-500">Sem dados</p>
            )}
          </Grafico>
        ) : null}

        {dados.funil && dados.funil.length > 0 ? (
          <Grafico titulo="Funil">
            <ul className="space-y-2">
              {dados.funil.map((faixa) => (
                <li key={faixa.nome}>
                  <div className="mb-1 flex justify-between text-xs text-gray-600 dark:text-gray-300">
                    <span>{faixa.nome}</span>
                    <span>{faixa.quantidade}{faixa.percentual != null ? ` (${faixa.percentual.toLocaleString('pt-BR')}%)` : ''}</span>
                  </div>
                  <div className="h-3 overflow-hidden rounded-full bg-gray-100 dark:bg-[#0d1f3c]">
                    <div className="h-full rounded-full" style={{ width: `${Math.min(faixa.percentual || 0, 100)}%`, backgroundColor: cor }} />
                  </div>
                </li>
              ))}
            </ul>
          </Grafico>
        ) : null}
      </div>

      {dados.tabela ? <TabelaRelatorio tabela={dados.tabela} slug={slug} onPagina={onPagina} /> : null}
    </div>
  );
}

function Grafico({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-[#0d1f3c] dark:bg-[#16325c]">
      <h3 className="mb-3 text-sm font-semibold text-gray-800 dark:text-gray-100">{titulo}</h3>
      {children}
    </section>
  );
}

function TabelaRelatorio({ tabela, slug, onPagina }: { tabela: TabelaRelatorio; slug: string; onPagina: (pagina: number) => void }) {
  if (!tabela.colunas.length) return null;
  return (
    <section className="overflow-hidden rounded-xl border border-gray-200 bg-white dark:border-[#0d1f3c] dark:bg-[#16325c]">
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-gray-50 text-xs uppercase text-gray-500 dark:bg-[#0d1f3c] dark:text-gray-400">
            <tr>
              {tabela.colunas.map((coluna) => (
                <th key={coluna.chave} className="px-3 py-2 font-medium">{coluna.titulo}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tabela.linhas.length === 0 ? (
              <tr>
                <td colSpan={tabela.colunas.length} className="px-3 py-8 text-center text-gray-500">Sem dados</td>
              </tr>
            ) : tabela.linhas.map((linha, indice) => (
              <tr key={String(linha.id ?? indice)} className="border-t border-gray-100 dark:border-[#0d1f3c]">
                {tabela.colunas.map((coluna) => {
                  const texto = formatarCelula(coluna.titulo, linha[coluna.chave]);
                  const origem = coluna.chave === 'cliente' && linha.id
                    ? `/loja/${slug}/crm-vendas/pipeline`
                    : '';
                  return (
                    <td key={coluna.chave} className="px-3 py-2 text-gray-800 dark:text-gray-100">
                      {origem ? (
                        <Link href={origem} className="text-[#0176d3] hover:underline">{texto}</Link>
                      ) : texto}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {tabela.paginas > 1 ? (
        <div className="flex items-center justify-between border-t border-gray-100 px-3 py-2 text-xs dark:border-[#0d1f3c]">
          <span className="text-gray-500">{tabela.total} registros</span>
          <div className="flex gap-2">
            <button type="button" disabled={tabela.pagina <= 1} onClick={() => onPagina(tabela.pagina - 1)} className="rounded border px-2 py-1 disabled:opacity-40">Anterior</button>
            <span className="py-1">{tabela.pagina} / {tabela.paginas}</span>
            <button type="button" disabled={tabela.pagina >= tabela.paginas} onClick={() => onPagina(tabela.pagina + 1)} className="rounded border px-2 py-1 disabled:opacity-40">Próxima</button>
          </div>
        </div>
      ) : null}
    </section>
  );
}

function formatarCelula(titulo: string, valor: string | number | null | undefined): string {
  if (valor == null || valor === '') {
    return titulo.toLowerCase().includes('comiss') ? 'Não disponível' : '—';
  }
  if (typeof valor === 'number' && titulo.includes('(R$)')) return formatCrmBrl(valor);
  if (typeof valor === 'number' && titulo.includes('(%)')) return `${valor.toLocaleString('pt-BR')}%`;
  return String(valor);
}
